// Cartão do editor: um ZIP de testes por exercício, com um peso por grupo.
import { draftAttachments } from '../draft-attachments';
import { validarPacoteCtest } from '../ctest-suite';
import { api, regradeExercise } from '../real-data';
import { parcelasDaNota, pesoValido, validarRespostaPacote } from '../test-groups';
import type { PacoteExercicio } from '../test-groups';
import { btn, confirmar, h, msg } from '../ui';

const rota = (exerciseId: number): string => `/exercises/${exerciseId}/teaching/test-suite`;
const texto = (error: unknown): string => (error instanceof Error ? error.message : 'Não foi possível concluir a operação.');

async function enviar(exerciseId: number, file: File): Promise<PacoteExercicio> {
  const corpo = new FormData();
  corpo.append('file', file);
  return validarRespostaPacote(await api(rota(exerciseId), { method: 'PUT', body: corpo }));
}

export interface CartaoPacote {
  raiz: HTMLElement;
  /** Há grupos salvos ou um ZIP aguardando a criação do exercício. */
  temPacote: () => boolean;
  descartarPendente: () => Promise<void>;
  /** Envia o ZIP escolhido antes de o exercício existir. */
  enviarPendente: (exerciseId: number) => Promise<void>;
}

export function cartaoPacote(opcoes: {
  exerciseId: number | null;
  chaveRascunho: string;
  casosManuais: () => number;
  aoEscolher: () => void;
}): CartaoPacote {
  const { exerciseId } = opcoes;
  const rascunho = draftAttachments(`${opcoes.chaveRascunho}:pacote-testes`);
  let pacote: PacoteExercicio = { groups: [], ignored: [] };
  let pendente = '';
  let ocupado = false;
  const aviso = h('div', { 'aria-live': 'polite' });
  const lista = h('div', { class: 'col', style: 'gap:6px' });
  const seletor = h('input', { type: 'file', accept: '.zip,application/zip', class: 'hide', 'aria-label': 'ZIP de testes do exercício' });
  const escolher = btn('Escolher ZIP de testes…', () => seletor.click(), { tipo: 'flat', ico: 'upload' });

  async function executar(andamento: string, acao: () => Promise<void>): Promise<void> {
    if (ocupado) return;
    ocupado = true;
    escolher.disabled = true;
    aviso.replaceChildren(msg('info', andamento));
    try {
      await acao();
    } catch (error) {
      aviso.replaceChildren(msg('err', texto(error)));
    } finally {
      ocupado = false;
      escolher.disabled = false;
      desenhar();
    }
  }

  function desenhar(): void {
    const parcelas = parcelasDaNota(pacote.groups.map((g) => g.weight), opcoes.casosManuais());
    lista.replaceChildren(
      ...pacote.groups.map((grupo, i) => h('label', { class: 'row', style: 'justify-content:space-between;gap:8px' },
        h('span', { class: 'grow' }, h('strong', null, grupo.name),
          h('span', { class: 'small muted' }, ` · ${grupo.tests} teste(s) declarado(s) · ${parcelas[i]!.toFixed(2).replace('.', ',')} pontos`)),
        h('input', {
          class: 'input', type: 'number', min: '0', max: '100', step: '1', style: 'width:80px',
          value: String(grupo.weight), 'aria-label': `Peso do grupo ${grupo.name}`,
          onchange: (event: Event) => {
            // Impede que o peso entre no rascunho do formulário.
            event.stopPropagation();
            const peso = Number((event.target as HTMLInputElement).value);
            if (!pesoValido(peso)) { aviso.replaceChildren(msg('err', 'Use um peso inteiro de 0 a 100.')); desenhar(); return; }
            void executar('Salvando peso…', async () => {
              pacote = validarRespostaPacote(await api(rota(exerciseId!), {
                method: 'PATCH', body: JSON.stringify({ groups: [{ name: grupo.name, weight: peso }] }),
              }));
              aviso.replaceChildren(msg('ok', 'Peso salvo. Para aplicar às entregas já corrigidas, use “Reprocessar entregas”.'));
            });
          },
        }))),
      ...(pacote.groups.length ? [btn('Reprocessar entregas', () => confirmar('Reprocessar entregas', 'Repete a correção da última entrega de cada aluno com os testes e pesos atuais.', 'Reprocessar', () => {
        void executar('Colocando na fila…', async () => {
          await regradeExercise(exerciseId!);
          aviso.replaceChildren(msg('ok', 'Entregas colocadas na fila de correção.'));
        });
      }))] : []),
      ...(pacote.groups.length ? [btn('Remover pacote', () => confirmar('Remover pacote de testes', 'Remove todos os grupos deste pacote. Os casos manuais continuam.', 'Remover', () => {
        void executar('Removendo…', async () => {
          await api(rota(exerciseId!), { method: 'DELETE' });
          pacote = { groups: [], ignored: [] };
          aviso.replaceChildren(msg('ok', 'Pacote removido.'));
        });
      }, true), { tipo: 'danger', ico: 'trash' })] : []),
    );
  }

  seletor.addEventListener('change', (event) => {
    event.stopPropagation();
    const file = seletor.files?.[0];
    seletor.value = '';
    if (!file) return;
    const problema = validarPacoteCtest(file);
    if (problema) { aviso.replaceChildren(msg('err', problema)); return; }
    void executar('Enviando pacote…', async () => {
      if (exerciseId === null) {
        for (const item of await rascunho.list()) await rascunho.remove(item.id);
        await rascunho.add(file);
        pendente = file.name;
        opcoes.aoEscolher();
        aviso.replaceChildren(msg('ok', `“${file.name}” será enviado ao criar o exercício. Depois, edite-o para ajustar os pesos.`));
        return;
      }
      pacote = await enviar(exerciseId, file);
      const ignorados = pacote.ignored.length ? ` ${pacote.ignored.length} arquivo(s) não usados na correção foram descartados.` : '';
      aviso.replaceChildren(msg('ok', `${pacote.groups.length} grupo(s) de teste.${ignorados}`));
    });
  });

  if (exerciseId === null) {
    void rascunho.list().then(([item]) => {
      if (!item) return;
      pendente = item.file.name;
      aviso.replaceChildren(msg('ok', `“${pendente}” será enviado ao criar o exercício.`));
    }).catch((error: unknown) => aviso.replaceChildren(msg('err', texto(error))));
  } else {
    void executar('Carregando pacote…', async () => {
      pacote = validarRespostaPacote(await api(rota(exerciseId)));
      aviso.replaceChildren();
    });
  }

  return {
    raiz: h('div', { class: 'col', style: 'gap:8px' },
      h('p', { class: 'hint' }, 'Compacte a pasta do laboratório (CMakeLists.txt, test/, lib/, data/). Cada grupo GoogleTest (o primeiro nome em TEST ou TEST_F) vale conforme o peso. O gabarito em src*/ não é armazenado. O exercício precisa aceitar C++.'),
      seletor, aviso, lista, escolher),
    temPacote: () => pacote.groups.length > 0 || pendente !== '',
    descartarPendente: async () => { for (const item of await rascunho.list()) await rascunho.remove(item.id); },
    enviarPendente: async (id) => {
      const [item] = await rascunho.list();
      if (!item) return;
      await enviar(id, item.file);
      await rascunho.remove(item.id);
      pendente = '';
    },
  };
}
