// Criar/editar exercício e casos de teste (Exercises::add/edit/copy/removeAllCases, ExerciseCases).
import { baixarAnexo, baixarArquivoCaso, enviarAnexo, enviarArquivoCaso, excluirAnexo, excluirArquivoCaso, excluirPacoteCtest, enviarPacoteCtest, formatarTamanho, listarAnexos, listarArquivosCaso, obterPacoteCtest, tamanhoAnexo, tamanhoArquivoCaso, validarArquivo } from '../anexos';
import { lerZip } from '../zip';
import { interpretarCasosZip } from '../case-test-zip';
import { aplicarVisibilidadeNoCaso, visibilidadeDoCaso } from '../case-visibility';
import { draftAttachments } from '../draft-attachments';
import { getPromptReview, savePromptReview } from '../prompt-review';
import type { PromptReviewSettings } from '../prompt-review';
import { ir, rota, sinalSessao } from '../router';
import type { Pagina } from '../router';
import { estado, exercicio, gerencia, turma, usuarioAtual } from '../store';
import { createCases, deleteCase, hydrateReal, loadExerciseTeachingCases, offeringFormats, saveExercise, updateCase } from '../real-data';
import { ZIP_LANGUAGES, deleteZipProfile, getZipProfile, httpStatus, saveZipProfile, zipEntryPointError } from '../zip-profile';
import type { ZipLanguage } from '../zip-profile';
import type { Format } from '../real-data';
import type { Caso, Exercicio } from '../types';
import { btn, campo, card, check, confirmar, dialogo, esqueleto, esqueletoTabela, h, icon, markdown, msg, seletor, toast } from '../ui';
import { AGORA } from '../util';
import { validarPacoteCtest } from '../ctest-suite';
import { interpretarLimiteSubmissoes, MAX_LIMITE_SUBMISSOES } from '../submission-limits';
import { casosManuais } from '../test-groups';
import { cartaoPacote } from './pacote-testes';

const formatosIndividuais = ['c', 'cpp', 'h', 'py', 'jl', 'go', 'java', 'r', 'm'];
const extensao = (value: string): string => value.replace(/^(?:\*?\.)/, '').toLowerCase();
const local = (iso: string): string => { const d = new Date(iso); const p = (n: number): string => String(n).padStart(2, '0'); return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`; };

interface ItemAnexo { id: number; path: string }

interface FonteAnexos {
  /** Nome do conjunto de anexos, usado em rótulos acessíveis. */
  nome: string;
  /** Trecho com artigo usado nas mensagens, ex.: "o material do professor". */
  descricao: string;
  listar: () => Promise<ItemAnexo[]>;
  enviar: (arquivo: File) => Promise<ItemAnexo>;
  baixar: (item: ItemAnexo) => Promise<void>;
  excluir: (item: ItemAnexo) => Promise<void>;
  tamanho: (fileId: number) => Promise<number | null>;
  rascunho?: boolean;
}

// Lista, envio, download e exclusão de anexos reais da API (`anexos.ts`).
// Usado pelo material do professor e pelos arquivos extras de um caso; nada é simulado.
function gerenciadorAnexos(fonte: FonteAnexos, vazio: string): { raiz: HTMLElement; recarregar: () => void; ocupado: () => boolean } {
  const raiz = h('div', { class: 'col', style: 'gap:6px' });
  const entrada = h('input', { type: 'file', class: 'hide', 'aria-label': `Arquivo de ${fonte.nome}` });
  const tamanhos = new Map<number, number | null>();
  let itens: ItemAnexo[] = [];
  let carregando = false;
  let enviando = false;
  let excluindo = false;
  let erro = '';
  const textoErro = (error: unknown, padrao: string): string => error instanceof Error && error.message ? error.message : padrao;

  function desenhar(): void {
    const lista = itens.length
      ? h('div', { class: 'filelist', role: 'list', 'aria-label': fonte.nome }, itens.map((item) => {
        const bytes = tamanhos.get(item.id);
        return h('div', { class: 'file', role: 'listitem' }, h('span', { class: 'txt-ok' }, icon('file', 14)), h('span', { class: 'nm' }, item.path),
          h('span', { class: 'small muted' }, bytes == null ? null : formatarTamanho(bytes)),
          btn(icon('download', 14), () => baixar(item), { tipo: 'flat', cls: 'icon', titulo: `Baixar ${item.path}` }),
          btn(icon('trash', 14), () => excluir(item), { tipo: 'flat', cls: 'icon', titulo: `Excluir ${item.path}` }));
      }))
      : h('div', { class: 'empty' }, vazio);
    const partes: (HTMLElement | null)[] = [
      erro ? msg('err', erro) : null,
      carregando ? msg('info', `Carregando ${fonte.descricao}…`) : null,
      enviando ? msg('info', 'Enviando arquivo…') : null,
      lista,
      h('div', { class: 'row' }, entrada,
        btn(fonte.rascunho ? 'Anexar arquivo…' : 'Enviar arquivo…', () => entrada.click(), { ico: 'upload', cls: 'file-upload-action', disabled: enviando || carregando || excluindo }),
        h('span', { class: 'hint' }, 'Até 1 MB por arquivo, com nome simples (letras, números, ponto, hífen ou sublinhado).')),
    ];
    raiz.replaceChildren(...partes.filter((item): item is HTMLElement => item !== null));
  }

  async function carregar(): Promise<void> {
    carregando = true;
    erro = '';
    desenhar();
    try {
      const encontrados = await fonte.listar();
      const medidos = await Promise.all(encontrados.map((item) => fonte.tamanho(item.id)));
      itens = encontrados;
      tamanhos.clear();
      encontrados.forEach((item, i) => tamanhos.set(item.id, medidos[i] ?? null));
    } catch (error) {
      itens = [];
      tamanhos.clear();
      erro = textoErro(error, `Falha ao carregar ${fonte.descricao}.`);
    } finally {
      carregando = false;
      desenhar();
    }
  }

  function enviar(arquivo: File): void {
    if (enviando || excluindo) return;
    const problema = validarArquivo(arquivo);
    if (problema) { erro = problema; desenhar(); return; }
    void (async () => {
      enviando = true;
      erro = '';
      desenhar();
      try {
        const criado = await fonte.enviar(arquivo);
        itens = [...itens, criado];
        tamanhos.set(criado.id, arquivo.size);
        toast(fonte.rascunho ? `“${criado.path}” anexado ao rascunho` : `“${criado.path}” publicado`);
      } catch (error) {
        erro = textoErro(error, `Falha ao enviar ${fonte.descricao}.`);
      } finally {
        enviando = false;
        desenhar();
      }
    })();
  }

  function baixar(item: ItemAnexo): void {
    erro = '';
    void fonte.baixar(item).catch((error) => {
      erro = textoErro(error, `Falha ao baixar ${fonte.descricao}.`);
      desenhar();
    });
  }

  function excluir(item: ItemAnexo): void {
    confirmar('Excluir arquivo', `Excluir “${item.path}” de ${fonte.descricao}?`, 'Excluir', () => {
      if (enviando || excluindo) return;
      excluindo = true;
      void (async () => {
        erro = '';
        try {
          await fonte.excluir(item);
          itens = itens.filter((outro) => outro.id !== item.id);
          tamanhos.delete(item.id);
          toast('Arquivo excluído');
        } catch (error) {
          erro = textoErro(error, `Falha ao excluir ${fonte.descricao}.`);
        } finally {
          excluindo = false;
          desenhar();
        }
      })();
    }, true);
  }

  entrada.addEventListener('change', () => {
    const arquivo = entrada.files?.[0];
    entrada.value = '';
    if (arquivo) enviar(arquivo);
  });
  desenhar();
  return { raiz, recarregar: () => void carregar(), ocupado: () => carregando || enviando || excluindo };
}

function formulario(base: Exercicio, novo: boolean): Pagina {
  const chave = `rc-rascunho:${usuarioAtual()?.id}:${novo ? base.turmaId + ':novo' : base.id}`;
  let rascunho: (Exercicio & {
    criadoId?: number;
    ctestCaseIds?: string[];
    /** Migra a seleção do modo global usada por rascunhos de versões anteriores. */
    ctestModeEnabled?: boolean;
    promptReview?: PromptReviewSettings & { source?: boolean };
    zipConfig?: { habilitado: boolean; linguagem: ZipLanguage; entrada: string };
  }) | undefined;
  try { rascunho = JSON.parse(localStorage.getItem(chave) ?? 'null') ?? undefined; } catch { /* armazenamento indisponível */ }
  const e: Exercicio = structuredClone(rascunho ?? base);
  if (novo) e.id = base.id;
  // Casos de grupo são geridos pelo pacote; fora desta lista, salvar não os toca.
  e.casos = casosManuais(e.casos);
  let criadoId = novo ? rascunho?.criadoId : undefined;
  const ctestCaseIds = new Set(rascunho?.ctestCaseIds ?? (rascunho?.ctestModeEnabled ? e.casos.map((c) => c.id) : []));
  const usaCtest = (c: Caso): boolean => ctestCaseIds.has(c.id);
  const ctestLoading = new Set<string>();
  const ctestKey = (c: Caso): string => `${chave}:caso:${c.id}:ctest-suite`;
  const hasPendingCtest = async (c: Caso): Promise<boolean> => (await draftAttachments(ctestKey(c)).list()).length > 0;
  const originais = new Set(e.casos.flatMap((c) => c.apiId ? [c.apiId] : []));
  let casosCarregando = !novo;
  let casosFalha = '';
  const t = turma(e.turmaId)!;
  const titulo = campo({ id: 'ex-titulo', rotulo: 'Título', valor: e.titulo, obrigatorio: true });
  const desc = h('textarea', { id: 'desc', class: 'input', rows: '9' }, e.descricao);
  const revisaoRascunho = rascunho?.promptReview;
  let revisao: PromptReviewSettings = {
    enabled: !!revisaoRascunho?.enabled && (revisaoRascunho.source ?? true),
    patterns: revisaoRascunho?.patterns ?? [],
  };
  let revisaoPronta = novo;
  const statusRevisao = h('div');
  const padroes = h('textarea', { id: 'prompt-patterns', class: 'input', rows: 4,
    'aria-describedby': 'prompt-patterns-help' }, revisao.patterns.join('\n'));
  const campoPadroes = h('div', { class: 'field' },
    h('label', { for: padroes.id }, 'Marcadores a procurar'), padroes,
    h('small', { class: 'hint', id: 'prompt-patterns-help' }, 'Cadastre o comentário ou nome de variável que você definiu no enunciado ou nos arquivos de apoio. Use um trecho exato por linha (até 20). Maiúsculas e minúsculas fazem diferença.'));
  padroes.addEventListener('input', () => {
    revisao.patterns = padroes.value.split('\n').filter((linha) => linha.trim());
  });
  const opcaoDeteccao = check('Buscar marcadores nas entregas', revisao.enabled, (ativa) => {
    revisao.enabled = ativa;
    desenharRevisao();
  });
  function desenharRevisao(): void {
    opcaoDeteccao.input.disabled = !revisaoPronta;
    opcaoDeteccao.input.checked = revisao.enabled;
    campoPadroes.hidden = !revisaoPronta || !revisao.enabled;
  }
  async function carregarRevisao(): Promise<void> {
    statusRevisao.replaceChildren(msg('info', 'Carregando configuração da busca…'));
    try {
      const salva = await getPromptReview(Number(base.id));
      if (!rascunho?.promptReview) revisao = salva;
      padroes.value = revisao.patterns.join('\n');
      revisaoPronta = true;
      statusRevisao.replaceChildren();
    } catch {
      statusRevisao.replaceChildren(msg('err', 'Não foi possível carregar a configuração da busca.'),
        btn('Tentar novamente', () => { void carregarRevisao(); }));
    } finally {
      desenharRevisao();
    }
  }
  desenharRevisao();
  if (!novo) void carregarRevisao();
  const previa = h('div', { class: 'card card-pad hide', 'aria-live': 'polite' });
  const abre = h('input', { id: 'abre', class: 'input', type: 'datetime-local', value: local(e.abre) });
  const prazo = h('input', { id: 'prazo', class: 'input', type: 'datetime-local', value: local(e.prazo) });
  const limiteSub = campo({
    id: 'limite-submissoes',
    rotulo: 'Limite de submissões por aluno (opcional)',
    tipo: 'number',
    valor: e.limiteSubmissoes != null ? String(e.limiteSubmissoes) : '',
    placeholder: 'Sem limite',
    dica: `Deixe vazio para tentativas ilimitadas, ou informe um número inteiro de 1 a ${MAX_LIMITE_SUBMISSOES}.`,
  });
  limiteSub.input.min = '1';
  limiteSub.input.max = String(MAX_LIMITE_SUBMISSOES);
  limiteSub.input.step = '1';
  limiteSub.input.setAttribute('inputmode', 'numeric');
  const erro = h('div');
  const tabelaCasos = h('div');
  const avisoCtest = h('div');

  const pacoteTestes = cartaoPacote({
    exerciseId: novo ? criadoId ?? null : Number(base.id),
    chaveRascunho: chave,
    casosManuais: () => e.casos.length,
    // O caso em branco de um exercício novo não deve valer nota junto do pacote.
    aoEscolher: () => {
      e.casos = e.casos.filter((c) => c.apiId || c.entrada || c.saida || usaCtest(c));
      desenharCasos(); guardarRascunho();
    },
  });

  async function carregarPacoteCtest(c: Caso): Promise<void> {
    if (!c.apiId || ctestLoading.has(c.id) || c.ctestSuiteLoaded || c.ctestSuiteLoadFailed) return;
    ctestLoading.add(c.id);
    desenharCasos();
    try {
      c.ctestSuite = await obterPacoteCtest(Number(e.id), c.apiId);
      c.ctestSuiteLoaded = true;
      if (c.ctestSuite) {
        ctestCaseIds.add(c.id);
        guardarRascunho();
      }
    } catch {
      c.ctestSuiteLoadFailed = true;
    } finally {
      ctestLoading.delete(c.id);
      desenharCasos();
    }
  }

  function controlesCtest(c: Caso): HTMLElement {
    const seletorArquivo = h('input', { type: 'file', accept: '.zip,application/zip', class: 'hide', 'aria-label': `Pacote GoogleTest do caso ${e.casos.indexOf(c) + 1}` });
    const estado = h('div', { class: 'col', style: 'gap:4px' });
    const atualizar = async (): Promise<void> => {
      const pendente = await hasPendingCtest(c).catch(() => false);
      if (ctestLoading.has(c.id)) estado.replaceChildren(msg('info', 'Carregando pacote de testes…'));
      else if (c.ctestSuiteLoadFailed) estado.replaceChildren(msg('err', 'Não foi possível verificar o pacote CTest.'), btn('Tentar novamente', () => {
        c.ctestSuiteLoadFailed = false;
        void carregarPacoteCtest(c);
      }, { tipo: 'flat' }));
      else if (pendente) estado.replaceChildren(msg('ok', 'Novo ZIP selecionado. Ele será enviado ao salvar o exercício.'));
      else if (c.ctestSuite) estado.replaceChildren(msg('ok', `Pacote ativo · ${formatarTamanho(c.ctestSuite.size_bytes)}`));
      else estado.replaceChildren();
    };
    if (!e.tipos.some((tipo) => extensao(tipo) === 'cpp')) {
      estado.replaceChildren(msg('info', 'GoogleTest requer que o exercício aceite arquivos C++.'));
    }
    seletorArquivo.addEventListener('change', () => {
      const file = seletorArquivo.files?.[0];
      seletorArquivo.value = '';
      if (!file) return;
      const problema = validarPacoteCtest(file);
      if (problema) { estado.replaceChildren(msg('err', problema)); return; }
      void (async () => {
        const arquivos = draftAttachments(ctestKey(c));
        for (const item of await arquivos.list()) await arquivos.remove(item.id);
        await arquivos.add(file);
        guardarRascunho();
        desenharCasos();
      })().catch((error: unknown) => estado.replaceChildren(msg('err', error instanceof Error ? error.message : 'Não foi possível guardar o pacote no rascunho.')));
    });
    void atualizar();
    if (c.apiId && !c.ctestSuiteLoaded && !c.ctestSuiteLoadFailed) queueMicrotask(() => { void carregarPacoteCtest(c); });
    return h('div', { class: 'col', style: 'gap:6px' }, seletorArquivo, estado,
      btn(c.ctestSuite ? 'Substituir pacote de testes…' : 'Escolher pacote de testes…', () => seletorArquivo.click(), {
        tipo: 'flat', ico: 'upload', cls: 'file-upload-action ctest-suite-upload-action',
        disabled: ctestLoading.has(c.id) || !c.ctestSuiteLoaded && Boolean(c.apiId),
      }));
  }
  // Perfil de projeto ZIP: o backend adiciona o formato `zip` ao exercício, por
  // isso ele não entra no `allowed_files` calculado a partir de `offeringFormats`.
  const zipRascunho = rascunho?.zipConfig;
  let zipHabilitado = zipRascunho?.habilitado ?? !!rascunho?.tipos.includes('.zip');
  let zipLinguagem: ZipLanguage = zipRascunho?.linguagem ?? 'c';
  let zipPontoEntrada = zipRascunho?.entrada ?? '';
  let zipCarregando = !novo;
  let zipExistente = false;
  let zipFalha = '';
  const zipAviso = h('div');
  const zipAtivo = check('Aceitar projeto ZIP', zipHabilitado, (v) => definirZip(v));
  const zipLang = seletor('zip-lang', 'Linguagem do projeto', ZIP_LANGUAGES.map(({ value, label }): [string, string] => [value, label]), zipLinguagem);
  const zipPonto = h('input', { id: 'zip-entry', class: 'input', value: zipPontoEntrada, placeholder: 'main.py', autocomplete: 'off', maxlength: '255', 'aria-describedby': 'zip-entry-dica' });
  const zipPontoDica = h('span', { class: 'hint', id: 'zip-entry-dica' });
  const zipPontoCampo = h('div', { class: 'field' }, h('label', { for: 'zip-entry' }, 'Ponto de entrada'), zipPonto, zipPontoDica);
  const zipCampos = h('div', { class: 'col' }, zipLang.raiz, zipPontoCampo);
  zipAtivo.input.setAttribute('aria-controls', 'exercise-zip-fields');
  zipCampos.id = 'exercise-zip-fields';
  zipPonto.addEventListener('input', () => { zipPontoEntrada = zipPonto.value; });
  zipLang.sel.addEventListener('change', () => {
    zipLinguagem = zipLang.sel.value as ZipLanguage;
    sincronizarZip();
  });
  function guardarRascunho(): void {
    const limiteInterpretado = interpretarLimiteSubmissoes(limiteSub.input.value);
    const copia = { ...e, criadoId, promptReview: revisaoPronta ? revisao : rascunho?.promptReview, titulo: titulo.input.value, descricao: desc.value,
      limiteSubmissoes: limiteInterpretado.ok ? limiteInterpretado.valor : e.limiteSubmissoes,
      ctestCaseIds: [...ctestCaseIds],
      zipConfig: { habilitado: zipHabilitado, linguagem: zipLinguagem, entrada: zipPontoEntrada } };
    if (abre.value) copia.abre = new Date(abre.value).toISOString();
    if (prazo.value) copia.prazo = new Date(prazo.value).toISOString();
    try { localStorage.setItem(chave, JSON.stringify(copia)); } catch { /* armazenamento indisponível */ }
  }
  const zip = h('input', { type: 'file', accept: '.zip', class: 'hide', 'aria-label': 'ZIP de casos de teste' });
  zip.addEventListener('change', async () => {
    const file = zip.files?.[0];
    zip.value = '';
    if (!file) return;
    try {
      const entradas = await lerZip(file, 5 * 1024 ** 2);
      const importados = interpretarCasosZip(entradas);
      const casos: Caso[] = importados.map((item) => ({
        entradaTipo: item.entradaTipo,
        saidaTipo: item.saidaTipo,
        entrada: item.entrada,
        saida: item.saida,
        entradaNome: item.entradaNome,
        saidaNome: item.saidaNome,
        id: crypto.randomUUID(),
        tempoS: 3,
        peso: 1,
        visivel: false,
      }));
      try {
        for (const [index, caso] of casos.entries()) {
          const item = importados[index]!;
          if (item.entradaArquivo && caso.entradaNome) {
            const bytes = item.entradaArquivo.slice().buffer;
            await draftAttachments(`${chave}:caso:${caso.id}:entrada`).add(
              new File([bytes], caso.entradaNome),
            );
          }
          if (item.saidaArquivo && caso.saidaNome) {
            const bytes = item.saidaArquivo.slice().buffer;
            await draftAttachments(`${chave}:caso:${caso.id}:saida`).add(
              new File([bytes], caso.saidaNome),
            );
          }
        }
      } catch (error) {
        await Promise.all(casos.flatMap((caso) => [
          draftAttachments(`${chave}:caso:${caso.id}:entrada`).clear(),
          draftAttachments(`${chave}:caso:${caso.id}:saida`).clear(),
        ]));
        throw error;
      }
      e.casos.push(...casos);
      desenharCasos(); guardarRascunho(); erro.replaceChildren(); toast(`${casos.length} caso(s) importado(s)`);
    } catch (error) { erro.replaceChildren(msg('err', error instanceof Error ? error.message : 'Falha ao importar ZIP.')); }
  });

  const desenharCasos = (): void => {
    if (casosCarregando) {
      tabelaCasos.replaceChildren(esqueleto('Carregando casos de teste…', esqueletoTabela(3, 4)));
      return;
    }
    if (casosFalha) {
      tabelaCasos.replaceChildren(msg('err', h('div', { class: 'col' }, casosFalha, btn('Tentar novamente', () => { void carregarCasosDocente(); }))));
      return;
    }
    const campoCaso = (c: Caso, k: 'entrada' | 'saida', rot: string): HTMLElement => {
      const entrada = k === 'entrada';
      const tipo = entrada ? (c.entradaTipo ??= 1) : (c.saidaTipo ??= 1);
      const nome = entrada ? c.entradaNome : c.saidaNome;
      const chaveArquivo = `${chave}:caso:${c.id}:${k}`;
      const seletorTipo = h('select', { class: 'input', 'aria-label': `Formato de ${rot.toLowerCase()} do caso ${e.casos.indexOf(c) + 1}` },
        (entrada ? [['1', 'Texto pelo stdin'], ['2', 'Arquivo de texto']]
          : [['1', 'Texto no stdout'], ['2', 'Numérica no stdout'], ['4', 'Arquivo de texto']])
          .map(([value, label]) => h('option', { value, selected: String(tipo) === value }, label)));
      const conteudo = h('div', { class: 'col', style: 'gap:4px' });
      const desenharConteudo = (): void => {
        const arquivo = entrada ? c.entradaTipo === 2 : c.saidaTipo === 4;
        if (!arquivo) {
          const ta = h('textarea', { class: 'input', rows: '2', 'aria-label': `${rot} do caso ${e.casos.indexOf(c) + 1}`, style: 'min-height:56px' }, c[k]);
          ta.addEventListener('input', () => { c[k] = ta.value; });
          conteudo.replaceChildren(ta);
          return;
        }
        const seletorArquivo = h('input', { type: 'file', class: 'hide', 'aria-label': `Selecionar arquivo de ${rot.toLowerCase()} do caso ${e.casos.indexOf(c) + 1}` });
        const arquivoNome = h('span', { class: 'small muted file-upload-name', role: 'status' }, nome ?? '');
        seletorArquivo.addEventListener('change', () => {
          const file = seletorArquivo.files?.[0];
          seletorArquivo.value = '';
          if (!file) return;
          if (file.size > 1_000_000 || !/^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$/.test(file.name)) {
            toast('Use nome simples e arquivo de até 1 MB.'); return;
          }
          void (async () => {
            const attachments = draftAttachments(chaveArquivo);
            for (const current of await attachments.list()) await attachments.remove(current.id);
            await attachments.add(file);
            if (entrada) { c.entradaNome = file.name; c.entradaBase64 = undefined; }
            else { c.saidaNome = file.name; c.saidaBase64 = undefined; }
            arquivoNome.textContent = file.name;
            guardarRascunho();
          })().catch((error: unknown) => toast(error instanceof Error ? error.message : 'Falha ao guardar o arquivo do caso.'));
        });
        conteudo.replaceChildren(
          h('div', { class: 'row' }, seletorArquivo, arquivoNome,
            btn('Escolher arquivo…', () => seletorArquivo.click(), { ico: 'upload', cls: 'file-upload-action' })),
          h('small', { class: 'hint' }, entrada
            ? 'Seu código poderá ler este arquivo durante o teste.'
            : 'A correção compara este arquivo com o que seu código gerar.'),
        );
      };
      seletorTipo.addEventListener('change', () => {
        const selected = Number(seletorTipo.value);
        if (entrada) c.entradaTipo = selected === 2 ? 2 : 1;
        else c.saidaTipo = selected === 4 ? 4 : selected === 2 ? 2 : 1;
        desenharConteudo();
        guardarRascunho();
      });
      desenharConteudo();
      return h('div', { class: 'col', style: 'gap:6px' }, seletorTipo, conteudo);
    };
    const linhasCaso = e.casos.map((c, i) => {
      const numero = h('strong', { class: 'case-number' }, `Caso ${i + 1}`);
      const tempo = h('label', { class: 'field case-time' }, 'Tempo (s)', h('input', {
        class: 'input', type: 'number', min: '1', value: String(c.tempoS),
        'aria-label': `Tempo do caso ${i + 1}`,
        onchange: (ev: Event) => { c.tempoS = Number((ev.target as HTMLInputElement).value) || 1; },
      }));
      const peso = h('label', { class: 'field case-weight' }, 'Peso', h('input', {
        class: 'input', type: 'number', min: '0', max: '100', step: '1', value: String(c.peso),
        'aria-label': `Peso do caso ${i + 1}`,
        onchange: (ev: Event) => {
          const parsed = Number((ev.target as HTMLInputElement).value);
          c.peso = Number.isInteger(parsed) && parsed >= 0 && parsed <= 100 ? parsed : 1;
          (ev.target as HTMLInputElement).value = String(c.peso);
        },
      }));
      const vis = visibilidadeDoCaso(c);
      const visivel = h('fieldset', { class: 'case-visibility-group' },
        h('legend', { class: 'small muted' }, 'Mostrar ao aluno:'),
        check('Entrada', vis.mostrarEntrada, (v) => { aplicarVisibilidadeNoCaso(c, { mostrarEntrada: v }); guardarRascunho(); }).raiz,
        check('Saída esperada', vis.mostrarEsperado, (v) => { aplicarVisibilidadeNoCaso(c, { mostrarEsperado: v }); guardarRascunho(); }).raiz,
        check('Saída do aluno', vis.mostrarObtido, (v) => { aplicarVisibilidadeNoCaso(c, { mostrarObtido: v }); guardarRascunho(); }).raiz,
      );
      const acoes = h('span', { class: 'c-sm right case-actions' },
        btn(icon('file', 14), () => abrirArquivosDoCaso(c), {
          tipo: 'flat', cls: 'icon', disabled: !c.apiId,
          titulo: c.apiId ? `Arquivos do caso ${i + 1}` : 'Salve o exercício para anexar arquivos a este caso',
        }),
        btn(icon('trash', 14), () => {
          void Promise.all([
            draftAttachments(`${chave}:caso:${c.id}:entrada`).clear(),
            draftAttachments(`${chave}:caso:${c.id}:saida`).clear(),
            draftAttachments(ctestKey(c)).clear(),
          ]);
          ctestCaseIds.delete(c.id);
          e.casos.splice(i, 1); desenharCasos(); guardarRascunho();
        }, { tipo: 'flat', cls: 'icon', titulo: `Remover caso ${i + 1}` }));
      const toggleCtest = check('Usar GoogleTest / CTest neste caso', usaCtest(c), (ligado) => {
        if (ligado && !e.tipos.some((tipo) => extensao(tipo) === 'cpp')) {
          toggleCtest.input.checked = false;
          avisoCtest.replaceChildren(msg('warn', 'Inclua C++ (.cpp) nos formatos aceitos antes de ativar GoogleTest / CTest.'));
          return;
        }
        if (!ligado && usaCtest(c) && c.ctestSuite) {
          toggleCtest.input.checked = true;
          confirmar('Desativar GoogleTest / CTest neste caso', 'Ao salvar, o ZIP de testes deste caso será removido e ele voltará a comparar entrada e saída.', 'Desativar e remover ZIP', () => {
            ctestCaseIds.delete(c.id);
            toggleCtest.input.checked = false;
            avisoCtest.replaceChildren();
            desenharCasos(); guardarRascunho();
          }, true);
          return;
        }
        if (ligado) ctestCaseIds.add(c.id);
        else ctestCaseIds.delete(c.id);
        avisoCtest.replaceChildren();
        guardarRascunho(); desenharCasos();
      });
      toggleCtest.input.disabled = Boolean(c.apiId && !c.ctestSuiteLoaded && !c.ctestSuiteLoadFailed);
      const entrada = usaCtest(c)
        ? h('div', { class: 'col ctest-case-controls' },
          h('p', { class: 'hint ctest-case-help' }, 'Selecione o ZIP CMake/CTest deste caso. Todos os testes do pacote contam juntos e usam o peso definido aqui.'),
          controlesCtest(c))
        : h('div', { class: 'col standard-case-controls' }, h('strong', null, 'Entrada'), campoCaso(c, 'entrada', 'Entrada'));
      const saida = usaCtest(c)
        ? null
        : h('div', { class: 'col case-output' }, h('strong', null, 'Saída esperada'), campoCaso(c, 'saida', 'Saída'));
      return h('div', { class: 't-row test-case-grid' },
        h('div', { class: 'case-toolbar' }, numero, tempo, peso, visivel, acoes),
        h('div', { class: 'case-mode' }, toggleCtest.raiz),
        h('div', { class: usaCtest(c) ? 'case-io case-io-ctest' : 'case-io' }, entrada, saida));
    });
    tabelaCasos.replaceChildren(h('div', { class: 'test-case-list' },
      e.casos.length ? linhasCaso : h('div', { class: 'empty' }, 'Nenhum caso de teste ainda.')));
    for (const c of e.casos) {
      if (c.apiId && !c.ctestSuiteLoaded && !c.ctestSuiteLoadFailed && !ctestLoading.has(c.id)) {
        queueMicrotask(() => { void carregarPacoteCtest(c); });
      }
    }
  };
  desenharCasos();

  const tipos = h('div', { class: 'chip-list' });
  const avisoCompilacao = h('div');
  function mostrarCompilacao(): void {
    const usaC = e.tipos.some((tipo) => ['.c', '.cpp'].includes(tipo.toLowerCase()));
    const usaZipC = zipHabilitado && (zipLinguagem === 'c' || zipLinguagem === 'cpp');
    avisoCompilacao.replaceChildren(...(usaC || usaZipC ? [
      msg('info', h('div', null,
        h('strong', null, 'Compilação de C e C++'),
        h('p', null, 'Nas imagens atualizadas, a compilação direta usa ', h('code', null, '-Wall -Wextra -pedantic'),
          '. Avisos do compilador permitem que a correção prossiga. Projetos com Makefile usam as opções do projeto.'))),
    ] : []));
  }


  let formatos: Format[] | null = null;
  let carregandoFormatos = false;
  async function carregarFormatos(): Promise<void> {
    if (carregandoFormatos) return;
    carregandoFormatos = true;
    tipos.replaceChildren(msg('info', 'Carregando formatos disponíveis…'));
    try {
      formatos = (await offeringFormats(Number(e.turmaId))).filter((item) => extensao(item.extension) !== 'zip');
      const porExtensao = new Map(formatos.map((item) => [extensao(item.extension), item]));
      const chaves = formatosIndividuais.filter((key) => porExtensao.has(key));
      const existentes = new Set(novo ? [] : base.tipos.map(extensao));
      e.tipos = e.tipos.filter((tipo) => {
        const key = extensao(tipo);
        return porExtensao.has(key) && (chaves.includes(key) || existentes.has(key));
      });
      tipos.replaceChildren(...chaves.map((key) => {
        const rotulo = `.${key}`;
        const item = check(h('span', { class: 'mono' }, rotulo), e.tipos.some((tipo) => extensao(tipo) === key), (ativo) => {
          if (!ativo && key === 'cpp' && e.casos.some(usaCtest)) {
            item.input.checked = true;
            avisoCtest.replaceChildren(msg('warn', 'Desative GoogleTest / CTest nos casos antes de remover C++ dos formatos aceitos.'));
            return;
          }
          e.tipos = ativo ? [...e.tipos, rotulo] : e.tipos.filter((tipo) => extensao(tipo) !== key);
          mostrarCompilacao();
        });
        return item.raiz;
      }));
      if (!chaves.length) tipos.append(msg('warn', 'Nenhum formato individual está disponível nesta turma.'));
      mostrarCompilacao();
    } catch {
      tipos.replaceChildren(msg('err', 'Não foi possível carregar os formatos disponíveis.'),
        btn('Tentar novamente', () => { void carregarFormatos(); }));
    } finally {
      carregandoFormatos = false;
    }
  }

  function sincronizarZip(): void {
    mostrarCompilacao();
    const bloqueado = zipCarregando || !!zipFalha;
    zipAtivo.input.checked = zipHabilitado;
    zipAtivo.input.disabled = bloqueado;
    const aviso = zipFalha
      ? msg('err', h('div', { class: 'col' }, zipFalha, btn('Tentar novamente', () => { void carregarZipPerfil(); })))
      : zipCarregando ? msg('info', 'Carregando configuração do projeto ZIP…') : null;
    zipAviso.replaceChildren(...(aviso ? [aviso] : []));
    const python = zipLinguagem === 'py';
    zipCampos.hidden = bloqueado || !zipHabilitado;
    zipLang.sel.disabled = zipCampos.hidden;
    zipPontoCampo.hidden = !python;
    zipPonto.disabled = zipCampos.hidden || !python;
    zipPontoDica.textContent = 'Informe o caminho relativo do arquivo Python que inicia o programa.';
  }

  function definirZip(v: boolean): void {
    zipHabilitado = v;
    sincronizarZip();
    guardarRascunho();
  }

  async function carregarZipPerfil(): Promise<void> {
    zipCarregando = true;
    zipFalha = '';
    sincronizarZip();
    try {
      const perfil = await getZipProfile(Number(e.id));
      zipExistente = true;
      if (!zipRascunho) {
        if (!ZIP_LANGUAGES.some((item) => item.value === perfil.language)) throw new Error('Linguagem do perfil ZIP não suportada.');
        zipHabilitado = true;
        zipLinguagem = perfil.language;
        zipPontoEntrada = perfil.entry_point ?? '';
        zipLang.sel.value = zipLinguagem;
        zipPonto.value = zipPontoEntrada;
      }
    } catch (error) {
      if (httpStatus(error) !== 404) zipFalha = 'Não foi possível carregar a configuração do projeto ZIP.';
    } finally {
      zipCarregando = false;
      sincronizarZip();
    }
  }

  void carregarFormatos();
  sincronizarZip();
  if (!novo) void carregarZipPerfil();

  const temporarios = novo ? draftAttachments(chave) : null;
  const material = temporarios ? gerenciadorAnexos({
    nome: 'Arquivos de apoio do rascunho',
    descricao: 'o rascunho',
    rascunho: true,
    listar: async () => (await temporarios.list()).map(({ id, file }) => ({ id, path: file.name })),
    enviar: async (arquivo) => {
      const { id } = await temporarios.add(arquivo);
      return { id, path: arquivo.name };
    },
    baixar: async ({ id }) => {
      const item = (await temporarios.list()).find((arquivo) => arquivo.id === id);
      if (!item) throw new Error('Arquivo indisponível no rascunho.');
      const url = URL.createObjectURL(item.file);
      h('a', { href: url, download: item.file.name }).click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    },
    excluir: ({ id }) => temporarios.remove(id),
    tamanho: async (id) => (await temporarios.list()).find((item) => item.id === id)?.file.size ?? null,
  }, 'Nenhum arquivo anexado ao rascunho.') : gerenciadorAnexos({
    nome: 'Material do professor',
    descricao: 'o material do professor',
    listar: () => listarAnexos(Number(e.id)),
    enviar: (arquivo) => enviarAnexo(Number(e.id), arquivo),
    baixar: (item) => baixarAnexo(Number(e.id), item.id, item.path),
    excluir: (item) => excluirAnexo(Number(e.id), item.id),
    tamanho: (fileId) => tamanhoAnexo(Number(e.id), fileId),
  }, 'Nenhum material publicado ainda.');
  material.recarregar();

  // Arquivos extras de um caso (teaching/cases/{case_id}/files). Casos novos ainda
  // não têm id na API: o editor só os cria ao salvar o exercício.
  function abrirArquivosDoCaso(c: Caso): void {
    if (!c.apiId) return;
    const caseId = c.apiId;
    const nome = `Arquivos do caso ${e.casos.indexOf(c) + 1}`;
    const anexos = gerenciadorAnexos({
      nome,
      descricao: 'os arquivos do caso',
      listar: async () => (await listarArquivosCaso(Number(e.id), caseId))
        .filter((item) => item.path !== c.entradaNome),
      enviar: (arquivo) => enviarArquivoCaso(Number(e.id), caseId, arquivo),
      baixar: (item) => baixarArquivoCaso(Number(e.id), caseId, item.id, item.path),
      excluir: (item) => excluirArquivoCaso(Number(e.id), caseId, item.id),
      tamanho: (fileId) => tamanhoArquivoCaso(Number(e.id), caseId, fileId),
    }, 'Nenhum arquivo extra neste caso.');
    dialogo(nome, h('div', { class: 'col' }, msg('info', 'Arquivos extras que acompanham este caso de teste.'), anexos.raiz), (fechar) => btn('Fechar', fechar));
    anexos.recarregar();
  }

  async function carregarCasosDocente(): Promise<void> {
    casosCarregando = true;
    casosFalha = '';
    desenharCasos();
    try {
      const carregados = casosManuais(await loadExerciseTeachingCases(base.id, sinalSessao()));
      originais.clear();
      for (const c of carregados) if (c.apiId) originais.add(c.apiId);
      if (!rascunho) e.casos = structuredClone(carregados);
    } catch {
      casosFalha = 'Não foi possível carregar os casos de teste deste exercício.';
    } finally {
      casosCarregando = false;
      desenharCasos();
    }
  }
  if (!novo) void carregarCasosDocente();

  const textoSalvar = criadoId ? 'Concluir exercício' : novo ? 'Criar exercício' : 'Salvar alterações';
  const salvar = btn(textoSalvar, undefined, { tipo: 'primary', type: 'submit', cls: 'lg' });
  erro.tabIndex = -1;
  const mostrarErro = (conteudo: HTMLElement): void => {
    erro.replaceChildren(conteudo);
    erro.focus();
  };
  const destino = (): string => criadoId ? `/exercicio/${criadoId}` : novo ? `/turma/${e.turmaId}` : `/exercicio/${e.id}`;
  const descartar = btn('Descartar rascunho', () => {
    confirmar('Descartar rascunho', criadoId
      ? 'Apaga o rascunho local e os anexos ainda pendentes. O exercício criado permanece na turma.'
      : 'Apaga o rascunho e os arquivos anexados neste navegador.', 'Descartar', () => {
      if (salvar.disabled || material.ocupado()) return;
      salvar.disabled = true;
      material.raiz.inert = true;
      void (async () => {
        try {
          await temporarios?.clear();
          await limparArquivosDosCasos();
          await pacoteTestes.descartarPendente();
          localStorage.removeItem(chave);
          ir(destino());
        } catch {
          mostrarErro(msg('err', 'Não foi possível descartar o rascunho. Tente novamente.'));
        } finally {
          salvar.disabled = false;
          material.raiz.inert = false;
        }
      })();
    }, true);
  }, { ico: 'trash', cls: 'exercise-editor-discard' });

  async function casePayload(c: Caso): Promise<Record<string, unknown>> {
    const ctest = usaCtest(c);
    const peso = Number.isInteger(c.peso) && c.peso >= 0 && c.peso <= 100 ? c.peso : 1;
    const vis = visibilidadeDoCaso(c);
    const payload: Record<string, unknown> = {
      input_type: ctest ? 1 : c.entradaTipo ?? 1,
      output_type: ctest ? 1 : c.saidaTipo ?? 1,
      seconds: Math.max(1, Math.round(c.tempoS)),
      weight: peso,
      show_input: vis.mostrarEntrada,
      show_expected_output: vis.mostrarEsperado,
      show_user_output: vis.mostrarObtido,
      abs_error: !ctest && c.saidaTipo === 2 ? 0 : null,
    };
    const fileBase64 = async (key: string, fallback: string | undefined): Promise<string> => {
      const [pending] = await draftAttachments(key).list();
      if (!pending) {
        if (fallback !== undefined) return fallback;
        throw new Error('Selecione os arquivos de entrada e saída de texto dos casos.');
      }
      if (pending.file.size > 1_000_000) throw new Error(`O arquivo “${pending.file.name}” excede 1 MB.`);
      const bytes = new Uint8Array(await pending.file.arrayBuffer());
      if (!new TextDecoder('utf-8', { fatal: true }).decode(bytes)) { /* valida UTF-8 */ }
      let binary = '';
      for (let offset = 0; offset < bytes.length; offset += 0x8000) {
        binary += String.fromCharCode(...bytes.subarray(offset, offset + 0x8000));
      }
      return btoa(binary);
    };
    let inputBytes = 0;
    let outputBytes = 0;
    if (ctest) {
      payload.input = '';
      payload.output = '';
    } else if (c.entradaTipo === 2) {
      if (!c.entradaNome || !/^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$/.test(c.entradaNome)) {
        throw new Error(`Informe um nome simples para o arquivo de entrada do caso ${e.casos.indexOf(c) + 1}.`);
      }
      payload.input_filename = c.entradaNome;
      const encoded = await fileBase64(`${chave}:caso:${c.id}:entrada`, c.entradaBase64);
      inputBytes = atob(encoded).length;
      payload.input_base64 = encoded;
    } else {
      payload.input = c.entrada;
      inputBytes = new TextEncoder().encode(c.entrada).length;
    }
    if (ctest) {
      // CTest is the comparator for this case; stdin/stdout reference data are unused.
    } else if (c.saidaTipo === 4) {
      if (!c.saidaNome || !/^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$/.test(c.saidaNome)) {
        throw new Error(`Informe um nome simples para o arquivo de saída do caso ${e.casos.indexOf(c) + 1}.`);
      }
      payload.output_filename = c.saidaNome;
      const encoded = await fileBase64(`${chave}:caso:${c.id}:saida`, c.saidaBase64);
      outputBytes = atob(encoded).length;
      payload.output_base64 = encoded;
    } else if (c.saidaTipo === 3) {
      payload.output_base64 = c.saidaBase64;
      outputBytes = c.saidaBase64 ? atob(c.saidaBase64).length : 0;
    } else {
      payload.output = c.saida;
      outputBytes = new TextEncoder().encode(c.saida).length;
    }
    if (inputBytes + outputBytes > 1_000_000) {
      throw new Error(`A entrada e a saída do caso ${e.casos.indexOf(c) + 1} devem somar até 1 MB.`);
    }
    return payload;
  }

  async function limparArquivosDosCasos(): Promise<void> {
    await Promise.all(e.casos.flatMap((c) => [
      draftAttachments(`${chave}:caso:${c.id}:entrada`).clear(),
      draftAttachments(`${chave}:caso:${c.id}:saida`).clear(),
      draftAttachments(ctestKey(c)).clear(),
    ]));
  }

  const salvarTudo = (ev: Event): void => {
    ev.preventDefault();
    if (salvar.disabled) return;
    const problemas: string[] = [];
    if (material.ocupado()) problemas.push('Aguarde a operação com os arquivos de apoio terminar.');
    if (!titulo.input.value.trim()) problemas.push('Informe um título.');
    if (!abre.value || !prazo.value || new Date(prazo.value) <= new Date(abre.value)) problemas.push('O prazo precisa ser depois da abertura.');
    const limiteInterpretado = interpretarLimiteSubmissoes(limiteSub.input.value);
    if (!limiteInterpretado.ok) problemas.push(limiteInterpretado.erro);
    if (!formatos) problemas.push('Aguarde o carregamento dos formatos disponíveis.');
    else if (!e.tipos.length) problemas.push('Escolha pelo menos um formato de arquivo individual.');
    if (zipCarregando || zipFalha) problemas.push('A configuração ZIP precisa ser carregada antes de salvar.');
    if (zipHabilitado && zipLinguagem === 'py') {
      const problema = zipEntryPointError(zipPontoEntrada);
      if (problema) problemas.push(problema);
    }
    if (!revisaoPronta) problemas.push('Carregue a configuração da busca antes de salvar.');
    if (revisao.patterns.length > 20 || revisao.patterns.some((pattern) => [...pattern].length > 200)) {
      problemas.push('Informe até 20 padrões exatos, com até 200 caracteres por linha.');
    }
    if (!e.casos.length && !pacoteTestes.temPacote()) problemas.push('Adicione pelo menos um caso de teste ou um pacote de testes.');
    if (casosCarregando || casosFalha) problemas.push('Os casos de teste precisam ser carregados antes de salvar.');
    if (pacoteTestes.temPacote() && !e.tipos.some((tipo) => extensao(tipo) === 'cpp')) {
      problemas.push('O pacote de testes exige que o exercício aceite arquivos C++.');
    }
    if (e.casos.some(usaCtest) && !e.tipos.some((tipo) => extensao(tipo) === 'cpp')) {
      problemas.push('GoogleTest / CTest exige que o exercício aceite arquivos C++.');
    }
    for (const [index, c] of e.casos.entries()) {
      if (c.apiId && !c.ctestSuiteLoaded && !c.ctestSuiteLoadFailed) {
        problemas.push(`Aguarde a verificação do pacote do caso ${index + 1}.`);
      }
      if (c.ctestSuiteLoadFailed) problemas.push(`Não foi possível verificar o pacote CTest do caso ${index + 1}.`);
      if (!usaCtest(c)) {
        if (c.entradaTipo === 2 && !c.entradaNome) problemas.push(`Selecione o arquivo de entrada do caso ${index + 1}.`);
        if (c.saidaTipo === 4 && !c.saidaNome) problemas.push(`Selecione o arquivo de saída esperada do caso ${index + 1}.`);
      }
    }
    if (problemas.length) { mostrarErro(msg('err', h('ul', { style: 'margin:0;padding-left:18px' }, problemas.map((p) => h('li', null, p))))); return; }
    erro.replaceChildren();
    salvar.disabled = true;
    salvar.textContent = 'Salvando…';
    material.raiz.inert = true;
    e.titulo = titulo.input.value.trim(); e.descricao = desc.value; e.abre = new Date(abre.value).toISOString(); e.prazo = new Date(prazo.value).toISOString();
    e.limiteSubmissoes = limiteInterpretado.ok ? limiteInterpretado.valor : null;
    void (async () => {
        try {
          const anexosPendentes = await temporarios?.list() ?? [];
          for (const [index, c] of e.casos.entries()) {
            if (!usaCtest(c)) continue;
            const pacotePendente = await hasPendingCtest(c);
            if (!pacotePendente && !c.ctestSuite) {
              throw new Error(`Selecione o pacote CMake/CTest do caso ${index + 1} antes de salvar.`);
            }
          }
          const allowed = e.tipos.flatMap((tipo) => {
            const found = formatos?.find((item) => extensao(item.extension) === extensao(tipo));
            return found ? [found.id] : [];
          });
          if (!allowed.length) throw new Error('Nenhum formato selecionado está disponível na instalação.');
          const saved = await saveExercise(novo ? criadoId ?? null : Number(e.id), Number(e.turmaId), {
            title: e.titulo, description: e.descricao, open_date: e.abre, deadline: e.prazo,
            markdown: true, allowed_files: allowed,
            max_submissions: e.limiteSubmissoes ?? null,
          });
          const exerciseId = saved.id;
          if (novo) {
            criadoId = exerciseId;
            guardarRascunho();
          }
          if (zipHabilitado) {
            await saveZipProfile(exerciseId, {
              language: zipLinguagem,
              entry_point: zipLinguagem === 'py' ? zipPontoEntrada.trim() : '',
            });
          } else if (zipExistente) {
            try { await deleteZipProfile(exerciseId); } catch (error) { if (httpStatus(error) !== 404) throw error; }
          }
          const existing = new Set<number>();
          for (const c of e.casos) {
            const values = await casePayload(c);
            if (c.apiId) {
              await updateCase(exerciseId, c.apiId, values);
              existing.add(c.apiId);
            }
          }
          const novas = e.casos.filter((c) => !c.apiId);
          for (const c of novas) {
            const [createdId] = await createCases(exerciseId, [await casePayload(c)]);
            if (!createdId) throw new Error('A API não retornou o identificador do caso criado.');
            c.apiId = createdId;
            existing.add(createdId);
            originais.add(createdId);
            if (novo) guardarRascunho();
          }
          for (const c of e.casos) {
            if (!c.apiId) continue;
            const arquivos = draftAttachments(ctestKey(c));
            const [pendente] = await arquivos.list();
            if (usaCtest(c) && pendente) {
              await enviarPacoteCtest(exerciseId, c.apiId, pendente.file);
              await arquivos.remove(pendente.id);
              c.ctestSuite = { filename: 'ctest-suite.zip', size_bytes: pendente.file.size };
              c.ctestSuiteLoaded = true;
            } else if (!usaCtest(c) && c.ctestSuite) {
              await excluirPacoteCtest(exerciseId, c.apiId);
              c.ctestSuite = null;
              c.ctestSuiteLoaded = true;
              ctestCaseIds.delete(c.id);
            }
          }
          for (const old of originais) if (!existing.has(old)) await deleteCase(exerciseId, old);
          await pacoteTestes.enviarPendente(exerciseId);
          await limparArquivosDosCasos();
          for (const { id, file } of anexosPendentes) {
            try {
              await enviarAnexo(exerciseId, file);
              await temporarios?.remove(id);
            } catch (error) {
              const detalhe = error instanceof Error ? error.message : 'Tente novamente.';
              throw new Error(`Falha ao publicar “${file.name}”. ${detalhe}`);
            }
          }
          await savePromptReview(exerciseId, revisao);
          try {
            localStorage.removeItem(chave);
          } catch { /* armazenamento indisponível */ }
          await hydrateReal();
          toast('Exercício salvo'); ir(`/exercicio/${exerciseId}`);
        } catch (error) {
          mostrarErro(msg('err', error instanceof Error ? error.message : 'Falha ao salvar o exercício.'));
          if (criadoId) material.recarregar();
        } finally {
          salvar.disabled = false;
          salvar.textContent = criadoId ? 'Concluir exercício' : textoSalvar;
          material.raiz.inert = false;
        }
    })();
  };

  const corpo = h('form', { class: 'col exercise-editor', onsubmit: salvarTudo, oninput: () => queueMicrotask(guardarRascunho), onchange: () => queueMicrotask(guardarRascunho), novalidate: true }, erro, rascunho ? msg('info', 'Rascunho local recuperado.') : null,
    h('div', { class: 'exercise-editor-grid' },
    h('div', { class: 'col' },
    card('Geral', h('div', { class: 'col' }, titulo.raiz,
      h('div', { class: 'field' }, h('label', { for: 'desc' }, 'Descrição (Markdown)'), desc, h('div', { class: 'row' }, btn('Visualizar', () => { previa.classList.toggle('hide'); previa.replaceChildren(markdown(desc.value)); }, { ico: 'search' }), h('span', { class: 'hint' }, 'Aceita **negrito**, `código`, listas com “- ” e blocos com ```.')), previa),
      h('div', { class: 'exercise-editor-dates' },
        h('div', { class: 'field' }, h('label', { for: abre.id }, 'Abre em'), abre),
        h('div', { class: 'field' }, h('label', { for: prazo.id }, 'Prazo'), prazo)))),
    card('Envio dos alunos', h('div', { class: 'col' },
      h('fieldset', { class: 'exercise-editor-formats' }, h('legend', null, 'Formatos de arquivo individual'), tipos),
      limiteSub.raiz,
      zipAtivo.raiz, zipAviso, zipCampos)),
    card('Arquivos de apoio para os alunos', h('div', { class: 'col' },
      novo ? h('p', { class: 'hint' }, 'Os arquivos ficam neste navegador com o rascunho e são enviados ao criar o exercício.') : null,
      material.raiz)),
    card('Pacote de testes (GoogleTest)', pacoteTestes.raiz),
    card('Casos de teste', h('div', { class: 'col' }, avisoCtest, tabelaCasos,
      h('div', { class: 'row' }, btn('Adicionar caso', () => { e.casos.push({ id: `${e.id}c${Date.now()}`, entrada: '', saida: '', tempoS: 3, peso: 1, visivel: false }); desenharCasos(); guardarRascunho(); }, { ico: 'plus' }), zip, btn('Importar casos (.zip)…', () => zip.click(), { ico: 'upload' }), btn('Remover todos', () => confirmar('Remover todos os casos', 'Apaga todos os casos de teste deste exercício.', 'Remover', () => { e.casos = []; ctestCaseIds.clear(); desenharCasos(); guardarRascunho(); }, true), { tipo: 'danger', ico: 'trash' })))),
    ),
    h('aside', { class: 'col', 'aria-label': 'Revisão do exercício' },
      card('Marcadores no código entregue', h('div', { class: 'col' }, opcaoDeteccao.raiz,
        statusRevisao, campoPadroes)), avisoCompilacao)),
    h('footer', { class: 'exercise-editor-actions' },
      novo ? descartar : null,
      h('div', { class: 'exercise-editor-submit-actions' },
        btn(novo ? 'Voltar' : 'Cancelar', () => ir(destino())), salvar)));
  return { titulo: novo ? 'Novo exercício' : `Editar — ${e.titulo}`, sub: `${t.codigo} · ${t.periodo}`, lateral: { tipo: 'turma', turmaId: e.turmaId }, corpo };
}

const negado = (): Pagina => ({ titulo: 'Sem acesso', corpo: h('div', { class: 'card empty' }, 'Só professores da turma podem editar exercícios.') });

rota('/exercicio/:id/editar', (p) => { const ex = exercicio(p['id'] ?? ''); return ex && gerencia(ex.turmaId) ? formulario(ex, false) : negado(); });
rota('/turma/:id/exercicio/novo', (p) => {
  const id = p['id'] ?? '';
  if (!turma(id) || !gerencia(id)) return negado();
  const fim = new Date(AGORA.getTime() + 14 * 86_400_000);
  const base: Exercicio = { id: `e${estado.exercicios.length + 1}`, turmaId: id, titulo: '', descricao: 'Explique o problema aqui.\n\n## Entrada\n\n## Saída\n', abre: AGORA.toISOString(), prazo: fim.toISOString(), linguagem: 'C', tipos: ['.c', '.h'], multiplos: true, maxMB: 1, casosAbertos: true, arquivosProfessor: [], casos: [{ id: 'novo1', entrada: '', saida: '', tempoS: 3, peso: 1, visivel: true }] };
  return formulario(base, true);
});
