// Biblioteca de exercícios públicos: busca, detalhe e cópia para uma turma.
// Listas com prazo comum e duplicação de listas ainda não fazem parte desta entrega.
import { ir, rota, sinalSessao } from '../router';
import { carregarSecao } from '../section-loader';
import { api, hydrateReal } from '../real-data';
import { turmasDoUsuario } from '../store';
import type { Turma } from '../types';
import {
  btn, campo, card, dialogo, esqueleto, esqueletoCards, esqueletoTexto, h, icon, linkBtn, markdown, msg, pill, seletor, toast,
} from '../ui';

interface LibraryOffering {
  id: number;
  course_id: number;
  course: string;
  year: number;
  term: number;
  classroom: string | null;
}

interface LibraryFormat {
  id: number;
  name: string;
  extension: string;
}

interface PublicExercise {
  id: number;
  title: string;
  description: string | null;
  markdown: boolean;
  source_offering: LibraryOffering;
  formats: LibraryFormat[];
  case_count: number;
  can_copy: boolean;
}

const resumo = (texto: string | null): string => {
  const limpo = (texto ?? '').replace(/\s+/g, ' ').trim();
  return limpo.length > 220 ? `${limpo.slice(0, 217)}…` : limpo;
};

const turmaFiltro = (t: Turma): string => `${t.codigo} · ${t.periodo}${t.nome ? ` · ${t.nome}` : ''}`;

const origem = (o: LibraryOffering): string =>
  `T${o.id} · ${o.year}/${o.term}${o.classroom ? ` · ${o.classroom}` : ''}${o.course ? ` · ${o.course}` : ''}`;

/** Valor de `datetime-local` no fuso do navegador. */
const local = (data: Date): string => {
  const p = (n: number): string => String(n).padStart(2, '0');
  return `${data.getFullYear()}-${p(data.getMonth() + 1)}-${p(data.getDate())}T${p(data.getHours())}:${p(data.getMinutes())}`;
};

const erro = (falha: unknown, padrao: string): HTMLElement =>
  msg('err', falha instanceof Error ? falha.message : padrao);

async function destinosDeCopia(): Promise<LibraryOffering[]> {
  return api('/library/offerings') as Promise<LibraryOffering[]>;
}

function abrirCopia(exercicio: PublicExercise): void {
  const status = h('div', { class: 'col' });
  const destino = h('select', { id: 'biblioteca-destino', class: 'input', 'aria-label': 'Turma de destino' },
    h('option', { value: '' }, 'Carregando turmas…'));
  const abre = h('input', {
    id: 'biblioteca-abre', class: 'input', type: 'datetime-local',
    value: local(new Date()), style: 'width:auto', 'aria-label': 'Abertura',
  });
  const prazo = h('input', {
    id: 'biblioteca-prazo', class: 'input', type: 'datetime-local',
    value: local(new Date(Date.now() + 14 * 86_400_000)), style: 'width:auto', 'aria-label': 'Prazo',
  });
  const form = h('div', { class: 'col' },
    msg('info', 'A cópia cria um exercício novo na turma escolhida. A abertura e o prazo abaixo são só da cópia.'),
    status,
    h('div', { class: 'field' }, h('label', { for: 'biblioteca-destino' }, 'Turma de destino'), destino),
    h('div', { class: 'row' },
      h('div', { class: 'field' }, h('label', { for: 'biblioteca-abre' }, 'Abertura'), abre),
      h('div', { class: 'field' }, h('label', { for: 'biblioteca-prazo' }, 'Prazo'), prazo)));
  let destinos: LibraryOffering[] = [];
  let fecharDialogo: () => void = () => {};

  const copiar = btn('Copiar exercício', () => {
    const escolhida = Number(destino.value);
    if (!destinos.some((t) => t.id === escolhida)) {
      status.replaceChildren(msg('err', 'Selecione uma turma de destino.'));
      return;
    }
    if (!abre.value || !prazo.value || new Date(prazo.value) <= new Date(abre.value)) {
      status.replaceChildren(msg('err', 'O prazo precisa ser depois da abertura.'));
      return;
    }
    copiar.disabled = true;
    status.replaceChildren(msg('info', 'Copiando exercício…'));
    void (async () => {
      try {
        const criado = await api(`/library/exercises/${exercicio.id}/copy`, {
          method: 'POST',
          body: JSON.stringify({
            offering_id: escolhida,
            open_date: new Date(abre.value).toISOString(),
            deadline: new Date(prazo.value).toISOString(),
            show_before_opening: false,
          }),
        }) as { id: number };
        try {
          await hydrateReal();
        } catch {
          // A cópia já foi concluída; a próxima navegação recarrega o estado.
        }
        fecharDialogo();
        toast('Exercício copiado para a turma escolhida.');
        ir(`/exercicio/${criado.id}`);
      } catch (falha) {
        copiar.disabled = false;
        status.replaceChildren(erro(falha, 'Não foi possível copiar o exercício.'));
      }
    })();
  }, { tipo: 'primary', ico: 'copy', disabled: true });

  dialogo('Copiar para uma turma', form, (fechar) => {
    fecharDialogo = fechar;
    return [btn('Cancelar', fechar), copiar];
  });

  void (async () => {
    try {
      destinos = await destinosDeCopia();
      destino.replaceChildren(...(destinos.length
        ? destinos.map((t) => h('option', { value: String(t.id) }, origem(t)))
        : [h('option', { value: '' }, 'Você não leciona nenhuma turma')]));
      status.replaceChildren(destinos.length
        ? msg('ok', `${destinos.length} turma(s) disponível(is) como professor.`)
        : msg('warn', 'A cópia é exclusiva para professores; você ainda não leciona nenhuma turma.'));
      copiar.disabled = !destinos.length;
    } catch (falha) {
      status.replaceChildren(erro(falha, 'Não foi possível carregar suas turmas.'));
    }
  })();
}

function cartao(e: PublicExercise): HTMLElement {
  return card(
    h('a', { href: `#/biblioteca/${e.id}` }, e.title),
    h('div', { class: 'col' },
      h('p', { class: 'muted' }, resumo(e.description) || 'Enunciado não disponível.'),
      h('div', { class: 'row' }, e.formats.map((f) => pill(f.name, 'info'))),
      h('span', { class: 'small muted' }, `Origem: ${origem(e.source_offering)} · ${e.case_count} caso(s)`),
      h('div', { class: 'row' },
        linkBtn('Ver enunciado', `#/biblioteca/${e.id}`, { ico: 'book' }),
        e.can_copy
          ? btn('Copiar para uma turma', () => abrirCopia(e), { tipo: 'primary', ico: 'copy' })
          : null)),
  );
}

rota('/biblioteca', () => {
  const busca = campo({
    id: 'biblioteca-busca', rotulo: 'Buscar', tipo: 'search',
    placeholder: 'Título ou descrição', dica: 'A busca consulta título e descrição dos exercícios públicos.',
  });
  const formato = seletor('biblioteca-formato', 'Formato', [['', 'Todos os formatos']]);
  const turma = seletor('biblioteca-turma', 'Turma de origem', [
    ['', 'Todas as turmas'],
    ...turmasDoUsuario().map((t): [string, string] => [t.id, turmaFiltro(t)]),
  ]);
  const resultados = h('div', { class: 'grid', role: 'status', 'aria-live': 'polite' });
  const contagem = h('span', { class: 'small muted' }, '');
  let geracao = 0;
  let debounce = 0;

  const desenhar = (): void => {
    const atual = ++geracao;
    const termo = busca.input.value.trim();
    const parametros = new URLSearchParams();
    if (termo) parametros.set('search', termo);
    if (formato.sel.value) parametros.append('extension', formato.sel.value);
    if (turma.sel.value) parametros.set('offering', turma.sel.value);
    const query = parametros.toString();
    void carregarSecao<PublicExercise[]>({
      chave: `biblioteca:lista:${query}`,
      signal: sinalSessao(),
      buscar: (signal) => api(`/library/exercises?${query}`, { signal }) as Promise<PublicExercise[]>,
      aoCarregar: () => {
        if (atual !== geracao) return;
        resultados.replaceChildren(esqueleto('Carregando exercícios públicos…', esqueletoCards(6)));
      },
      desenhar: (encontrados) => {
        if (atual !== geracao) return;
        contagem.textContent = encontrados.length
          ? `${encontrados.length} exercício(s) encontrado(s).`
          : 'Nenhum exercício encontrado.';
        resultados.replaceChildren(...(encontrados.length
          ? encontrados.map(cartao)
          : [card(null, h('div', { class: 'empty' }, icon('book', 28), h('span', null, 'Nenhum exercício público corresponde aos filtros.')))]));
      },
      aoErro: (mensagem, tentarNovamente) => {
        if (atual !== geracao) return;
        contagem.textContent = '';
        resultados.replaceChildren(msg('err', h('div', { class: 'col' }, mensagem, btn('Tentar novamente', tentarNovamente))));
      },
      erroPadrao: 'Não foi possível carregar a biblioteca.',
    });
  };

  busca.input.addEventListener('input', () => {
    window.clearTimeout(debounce);
    debounce = window.setTimeout(desenhar, 250);
  });
  formato.sel.addEventListener('change', desenhar);
  turma.sel.addEventListener('change', desenhar);

  void (async () => {
    try {
      const disponiveis = await api('/library/formats') as LibraryFormat[];
      formato.sel.replaceChildren(
        h('option', { value: '' }, 'Todos os formatos'),
        ...disponiveis.map((f) => h('option', { value: f.extension }, `${f.name} (${f.extension})`)),
      );
    } catch {
      // O filtro de formato é opcional; a listagem continua sem ele.
    }
  })();
  desenhar();

  return {
    titulo: 'Biblioteca de exercícios',
    sub: 'Exercícios públicos para consultar e copiar para as suas turmas.',
    acoes: linkBtn('Ir para minhas turmas', '#/turmas', { ico: 'book' }),
    corpo: h('div', { class: 'col' },
      msg('info', 'Listas com prazo comum, duplicação de listas e publicação em lote ainda não estão nesta entrega. Por enquanto, a biblioteca mostra exercícios públicos e copia um exercício por vez.'),
      card(null, h('div', { class: 'col' },
        h('div', { class: 'row' }, busca.raiz, formato.raiz, turma.raiz),
        contagem)),
      resultados),
  };
});

rota('/biblioteca/:id', ({ id = '' }) => {
  const area = h('div');
  void carregarSecao<PublicExercise>({
    chave: `biblioteca:item:${id}`,
    signal: sinalSessao(),
    buscar: (signal) => api(`/library/exercises/${encodeURIComponent(id)}`, { signal }) as Promise<PublicExercise>,
    aoCarregar: () => {
      area.replaceChildren(esqueleto('Carregando exercício…', h('div', { class: 'card card-pad' }, esqueletoTexto(5))));
    },
    desenhar: (exercicio) => {
      const corpo = h('div', { class: 'col' },
        h('div', { class: 'row' },
          exercicio.formats.map((f) => pill(f.name, 'info')),
          pill(`${exercicio.case_count} caso(s)`, '', true)),
        h('p', { class: 'small muted' }, `Turma de origem: ${origem(exercicio.source_offering)}`),
        exercicio.description
          ? markdown(exercicio.description)
          : msg('info', 'Este exercício ainda não tem enunciado.'),
        msg('info', 'O enunciado público não inclui os casos de teste. Ao copiar, você define a abertura e o prazo da nova versão.'),
        exercicio.can_copy
          ? btn('Copiar para uma turma', () => abrirCopia(exercicio), { tipo: 'primary', ico: 'copy' })
          : null);
      area.replaceChildren(card(exercicio.title, corpo, linkBtn('Voltar à biblioteca', '#/biblioteca', { ico: 'back' })));
    },
    aoErro: (mensagem, tentarNovamente) => {
      area.replaceChildren(card('Exercício indisponível',
        h('div', { class: 'col' },
          msg('err', mensagem),
          h('div', { class: 'row' }, btn('Tentar novamente', tentarNovamente), linkBtn('Voltar à biblioteca', '#/biblioteca', { ico: 'back' })))));
    },
    erroPadrao: 'Este exercício não existe ou não está público.',
  });

  return {
    titulo: 'Exercício da biblioteca',
    sub: 'Enunciado público',
    acoes: linkBtn('Voltar à biblioteca', '#/biblioteca', { ico: 'back' }),
    corpo: area,
  };
});
