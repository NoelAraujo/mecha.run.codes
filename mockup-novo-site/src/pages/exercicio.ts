// Exercício: enunciado, envio de VÁRIOS arquivos, resultado ao vivo, diferença esperado/obtido e histórico
// (Exercises::view/viewProfessor/commit/casesTable, Commits::details). Professor: resumo e casos.
import { baixarZip, lerZip } from '../zip';
import { caseFieldContent, downloadCaseFile, type CaseFieldContent } from '../case-files';
import { resumoVisibilidadeCaso, visibilidadeDoCaso } from '../case-visibility';
import { aceita, enviar, procurarMain } from '../grading';
import { baixarAnexo, baixarAnexoDoAluno, formatarTamanho, listarAnexos, materialDoAluno, tamanhoAnexo, tamanhoAnexoDoAluno, type AnexoExercicio } from '../anexos';
import { ir, ouvir, rota, sinalSessao } from '../router';
import { carregarSecao } from '../section-loader';
import type { Pagina } from '../router';
import { alunosDaTurma, exercicio, gerencia, ajuda, melhorNota, papelEm, submissoesDe, turma, usuarioAtual } from '../store';
import { api, apiDownload, hydrateReal, isHydrationComplete, loadExerciseTeachingCases, loadSubmissionPage, referenceRun, refreshExerciseSubmissions, regradeExercise, startReference, type ReferenceRun } from '../real-data';
import type { ArquivoEnviado, Caso, Exercicio, Submissao } from '../types';
import { compararSaidas, descreverDiferencas, tokenizarVisivel } from '../output-diff';
import type { LinhaDiff, LinhaTexto, SegmentoDiff } from '../output-diff';
import { cotaSubmissoes, textoTentativas } from '../submission-limits';
import { btn, campo, card, celula, check, confirmar, dialogo, esqueleto, esqueletoTabela, esqueletoTexto, h, icon, linkBtn, markdown, msg, pill, tabela, toast } from '../ui';
import { AGORA, dataHora, ha, kb, nota, relativo } from '../util';
import { httpStatus } from '../zip-profile';

const aberto = (e: Exercicio): boolean => new Date(e.abre) <= AGORA && new Date(e.prazo) >= AGORA;

const tentativasDoAluno = (ex: Exercicio, alunoId: string): number => Math.max(
  ex.tentativasUsadas ?? 0,
  submissoesDe(ex.id, alunoId).filter((s) => s.id > 0).length,
);

// ---------------------------------------------------------------- resultado (compartilhado com /submissao/:id)
function renderSegmentos(segs: SegmentoDiff[], lado: 'esperado' | 'obtido'): (HTMLElement | string)[] {
  const nos: (HTMLElement | string)[] = [];
  for (const seg of segs) {
    const tokens = tokenizarVisivel(seg.texto).map((tok): HTMLElement | string => {
      if (tok.kind === 'text') return tok.raw;
      if (tok.kind === 'space') return h('span', { class: 'diff-ws diff-ws-space', title: 'Espaço' }, ' ');
      if (tok.kind === 'tab') return h('span', { class: 'diff-ws diff-ws-tab', title: 'Tabulação (\\t)' }, '\t');
      if (tok.kind === 'nbsp') return h('span', { class: 'diff-ws diff-ws-nbsp', title: 'Espaço não separável (NBSP)' }, '\u00a0');
      return h('span', { class: 'diff-ws diff-ws-cr', title: 'Retorno de carro (\\r)' }, '␍');
    });
    if (seg.difere) {
      const rotulo = lado === 'esperado' ? 'Trecho esperado' : 'Trecho diferente no seu programa';
      nos.push(h('mark', { class: 'diff-mark', 'aria-label': rotulo }, tokens));
    } else {
      nos.push(...tokens);
    }
  }
  return nos;
}

function renderEol(linha: LinhaTexto, difere: boolean): HTMLElement | null {
  const cls = difere ? 'diff-eol diff-eol-diff' : 'diff-eol';
  if (linha.eol === '\r\n') return h('span', { class: cls, title: 'Quebra de linha Windows (\\r\\n)', 'aria-hidden': difere ? undefined : 'true' }, '␍↵');
  if (linha.eol === '\n') return h('span', { class: cls, title: 'Quebra de linha (\\n)', 'aria-hidden': difere ? undefined : 'true' }, '↵');
  if (linha.eol === '\r') return h('span', { class: cls, title: 'Retorno de carro (\\r)', 'aria-hidden': difere ? undefined : 'true' }, '␍');
  if (difere) return h('span', { class: 'diff-eol diff-eol-diff diff-eol-missing', title: 'Sem quebra de linha no final' }, 'sem ↵');
  return null;
}

function renderColunaDiff(
  linhas: LinhaDiff[],
  lado: 'esperado' | 'obtido',
  vazio: boolean,
  rotuloAria: string,
): HTMLElement {
  const clsDif = lado === 'esperado' ? 'add' : 'del';
  if (vazio && !linhas.length) {
    return h('pre', { class: 'code diff-code', tabindex: '0', 'aria-label': rotuloAria },
      h('span', { class: 'diff-empty-note' }, '(saída vazia)'));
  }
  const corpo = linhas.map((row) => {
    const info = lado === 'esperado' ? row.esperado : row.obtido;
    const segs = lado === 'esperado' ? row.esperadoSegs : row.obtidoSegs;
    if (!info) {
      return h('span', { class: 'diff-line diff-empty', 'aria-label': 'Linha ausente' },
        h('span', { class: 'diff-ln', 'aria-hidden': 'true' }, ''),
        h('span', { class: 'diff-text' }, ' '));
    }
    const linhaDifere = row.tipo !== 'igual';
    const textoNos = renderSegmentos(segs, lado);
    const eolNo = renderEol(info, row.eolDifere);
    return h('span', { class: `diff-line ${linhaDifere ? clsDif : ''}` },
      h('span', { class: 'diff-ln', 'aria-hidden': 'true' }, String(info.numero)),
      h('span', { class: 'diff-text' }, textoNos, eolNo));
  });
  return h('pre', { class: 'code diff-code', tabindex: '0', 'aria-label': rotuloAria },
    vazio ? [h('span', { class: 'diff-empty-note' }, '(saída vazia)'), ...corpo] : corpo);
}

export function linhasDiff(esperado = '', obtido = ''): { esp: HTMLElement; obt: HTMLElement } {
  const diff = compararSaidas(esperado, obtido);
  return {
    esp: renderColunaDiff(diff.linhas, 'esperado', esperado === '', 'Saída esperada'),
    obt: renderColunaDiff(diff.linhas, 'obtido', obtido === '', 'Saída obtida'),
  };
}

export function painelDiff(
  esperado = '',
  obtido = '',
  rotulos: { esperado?: string; obtido?: string } = {},
): HTMLElement {
  const diff = compararSaidas(esperado, obtido);
  const avisos = descreverDiferencas(diff);
  const mostrarTodosInicial = diff.apenasEspacosOuQuebras;
  const espRotulo = rotulos.esperado ?? 'Esperado';
  const obtRotulo = rotulos.obtido ?? 'Obtido';
  const wrap = h('div', { class: `diff-wrap${mostrarTodosInicial ? ' diff-show-all-ws' : ''}` });
  const alternar = check('Mostrar todos os espaços e quebras', mostrarTodosInicial, (ativo) => {
    wrap.classList.toggle('diff-show-all-ws', ativo);
  });
  const legenda = h('span', { class: 'diff-legend', 'aria-label': 'Legenda de caracteres invisíveis' },
    h('span', null, h('code', null, '·'), ' espaço'),
    h('span', null, h('code', null, '→'), ' tab'),
    h('span', null, h('code', null, '↵'), ' quebra'));
  wrap.append(
    h('div', { class: 'diff-toolbar' }, alternar.raiz, legenda),
    ...(avisos.length ? [msg('warn', h('span', null, avisos.join(' ')))] : []),
    h('div', { class: 'diff' },
      h('div', null, h('div', { class: 'small muted' }, espRotulo), renderColunaDiff(diff.linhas, 'esperado', esperado === '', espRotulo)),
      h('div', null, h('div', { class: 'small muted' }, obtRotulo), renderColunaDiff(diff.linhas, 'obtido', obtido === '', obtRotulo))),
  );
  return wrap;
}

function detalheCaso(c: Caso, ex: Exercicio, s: Submissao): HTMLElement {
  const r = s.resultados.find((x) => x.casoId === c.id);
  const n = ex.casos.indexOf(c) + 1;
  const nome = r?.grupo ?? c.grupo ?? `Caso ${n}`;
  if (!r) return h('div', { class: 'case-row' }, h('span', { class: s.etapa === 'concluida' ? 'case-ico' : 'spin', 'aria-hidden': 'true' }), h('span', { class: 'bold', style: 'min-width:60px' }, nome), h('span', { class: 'muted grow' }, s.etapa === 'concluida' ? 'Não executado (erro de compilação)' : 'Aguardando…'));
  const liberado = Boolean(c.visivel && ex.casosAbertos);
  const entrada = liberado && typeof c.entrada === 'string' && c.entrada !== '' ? c.entrada : null;
  const saida = liberado && typeof c.saida === 'string' && c.saida !== '' ? c.saida : null;
  const saidaEstado = r.saidaEstado ?? (r.obtido != null ? 'available' : 'unavailable');
  const resumo = h('summary', null, h('span', { class: `case-ico ${r.ok ? 'ok' : 'err'}`, 'aria-hidden': 'true' }, icon(r.ok ? 'check' : 'x', 11)), h('span', { class: 'bold', style: 'min-width:60px' }, nome),
    h('span', { class: 'grow' }, r.ok ? 'Aceito' : `Rejeitado · ${r.motivo}`, liberado ? null : h('span', { class: 'small muted' }, ' · fechado')),
    h('span', { class: 'mono muted' }, `${r.tempoS.toFixed(2).replace('.', ',')} s · ${r.memMB.toFixed(1).replace('.', ',')} MB`), icon('chevron', 12));
  const corpo = h('div', { class: 'case-body' });
  if (gerencia(ex.turmaId) && r.ctestSummary) {
    const resumo = r.ctestSummary;
    if ('report' in resumo) {
      const motivoRelatorio = {
        missing: 'O CTest não produziu o relatório esperado.',
        invalid: 'O CTest produziu um relatório inválido.',
        incomplete: 'O relatório CTest não contém um resultado completo.',
      }[resumo.report];
      corpo.append(msg('warn', h('div', null, h('strong', null, 'Resultado GoogleTest / CTest: '), motivoRelatorio)));
    } else {
      const falhas = resumo.failure_names.length
        ? h('ul', { class: 'ctest-failures' }, resumo.failure_names.map((nome) => h('li', { class: 'mono' }, nome)))
        : null;
      const resultado = {
        passed: 'Todos os testes executados passaram.',
        runtime_signal: 'O programa terminou por sinal durante a execução dos testes.',
        no_tests_executed: 'Nenhum teste foi executado; o caso foi reprovado.',
        execution_failed: 'A execução do CTest falhou antes de concluir os testes.',
        assertion_failure: 'Uma ou mais asserções dos testes falharam.',
        failed: 'Os testes não passaram.',
      }[resumo.result];
      corpo.append(h('section', { class: 'ctest-result-summary', 'aria-label': 'Resumo dos testes GoogleTest' },
        h('strong', null, 'GoogleTest / CTest'),
        h('p', null, `${resumo.passed} passaram · ${resumo.failed} falharam · ${resumo.skipped} ignorados`),
        msg(resumo.result === 'passed' ? 'ok' : 'warn', resultado),
        falhas,
        resumo.failed > resumo.failure_names.length
          ? h('span', { class: 'small muted' }, `Mostrando ${resumo.failure_names.length} de ${resumo.failed} falhas.`)
          : null));
    }
  }
  if (!liberado) {
    corpo.append(msg('info', 'Caso fechado: o professor não liberou a entrada nem a saída esperada deste caso. O resultado e a nota continuam válidos.'));
  } else if (r.ok) {
    const paineis: HTMLElement[] = [];
    if (entrada != null) paineis.push(h('div', null, h('div', { class: 'small muted' }, 'Entrada'), h('pre', { class: 'code', tabindex: '0' }, entrada)));
    if (saida != null) paineis.push(h('div', null, h('div', { class: 'small muted' }, 'Saída esperada'), h('pre', { class: 'code', tabindex: '0' }, saida)));
    if (paineis.length) corpo.append(h('div', { class: 'diff' }, paineis));
    corpo.append(msg('ok', 'Caso aceito: a saída do seu programa foi igual à esperada. O motor não guarda uma cópia separada da saída dos casos corretos.'));
  } else if (saidaEstado === 'withheld') {
    if (r.esperado != null) corpo.append(h('div', null, h('div', { class: 'small muted' }, 'Esperado'), h('pre', { class: 'code', tabindex: '0' }, r.esperado)));
    corpo.append(msg('info', 'O professor não liberou a saída do seu programa para comparação neste caso.'));
  } else if (saidaEstado === 'binary') {
    if (r.esperado != null) corpo.append(h('div', null, h('div', { class: 'small muted' }, 'Esperado'), h('pre', { class: 'code', tabindex: '0' }, r.esperado)));
    corpo.append(msg('info', 'A saída do seu programa é binária e não é exibida como texto.'));
  } else if (saidaEstado === 'unavailable' || r.obtido == null) {
    if (r.esperado != null) corpo.append(h('div', null, h('div', { class: 'small muted' }, 'Esperado'), h('pre', { class: 'code', tabindex: '0' }, r.esperado)));
    corpo.append(msg('info', 'A saída do seu programa não está disponível para comparação neste caso.'));
  } else if (r.esperado != null) {
    corpo.append(painelDiff(r.esperado, r.obtido, { esperado: 'Esperado', obtido: 'Saída do seu programa' }));
  } else {
    corpo.append(h('p', { class: 'muted' }, r.motivo?.startsWith('Tempo') ? 'O programa passou do limite de tempo. Procure um algoritmo mais eficiente para entradas grandes.' : 'Este é um caso fechado: o professor não mostra a entrada nem a saída esperada.'));
  }
  return h('details', { class: 'case' }, resumo, corpo);
}

export function painelResultado(ex: Exercicio, s: Submissao, titulo = 'Última submissão'): HTMLElement {
  const etapas: [string, boolean, boolean][] = [['Na fila', s.etapa !== 'fila', s.etapa === 'fila'], ['Compilação', s.etapa === 'executando' || s.etapa === 'concluida', s.etapa === 'compilando'], ['Execução', s.etapa === 'concluida' && !s.erroCompilacao, s.etapa === 'executando']];
  const feito = s.etapa === 'concluida';
  const ok = s.resultados.filter((r) => r.ok).length;
  const meta = s.id > 0 ? `#${s.id} · ${ha(s.quando)} · ${s.arquivos.length} arquivo(s)` : 'Enviando…';
  const corpo: HTMLElement[] = [
    h('div', { class: 'result-meta small muted' }, meta),
    h('ol', { class: 'steps', 'aria-label': 'Etapas da correção' }, etapas.map(([nome, done, now], i) => h('li', { class: done ? 'done' : now ? 'now' : '' },
      done ? icon('check', 14) : now ? h('span', { class: 'spin', 'aria-hidden': 'true' }) : h('span', { class: 'dot', style: 'opacity:.35', 'aria-hidden': 'true' }), nome,
      done && feito ? h('span', { class: 'muted small' }, `${[s.tempos.fila, s.tempos.compilacao, s.tempos.execucao][i]!.toFixed(1).replace('.', ',')} s`) : null))),
  ];
  if (s.erroEnvio) {
    corpo.push(msg('err', h('div', null, h('strong', null, 'Não foi possível enviar. '), 'A seleção continua no formulário; tente novamente.')), h('pre', { class: 'code' }, s.erroEnvio));
  } else if (s.erroCompilacao) {
    corpo.push(msg('err', h('div', null, h('strong', null, s.erroCompilacao.startsWith('Uso não permitido') ? 'Entrega recusada. ' : 'Não compilou. '), 'Corrija o erro abaixo e envie de novo.')), h('pre', { class: 'code', 'aria-label': 'Saída do compilador' }, s.erroCompilacao));
    if (/No such file or directory/.test(s.erroCompilacao)) corpo.push(msg('info', 'Dica: com vários arquivos, envie também os cabeçalhos (.h) que o seu código inclui.'));
  } else {
    corpo.push(h('div', { class: 'card', style: 'overflow:hidden' }, ex.casos.map((c) => detalheCaso(c, ex, s))));
  }
  return card(titulo, h('div', { class: 'col' },
    h('div', { class: 'score-box' },
      h('div', { class: 'col', style: 'gap:2px' }, h('span', { class: 'small muted' }, 'Nota'), h('span', { class: 'score' }, feito && !s.erroEnvio ? nota(s.nota) : '—', h('span', { class: 'muted', style: 'font-size:15px;font-weight:400' }, ' / 10'))),
      h('div', { class: 'grow col', style: 'gap:6px;min-width:0' },
        h('div', { class: 'seg', role: 'img', 'aria-label': `${ok} de ${ex.casos.length} casos corretos` }, ex.casos.map((c) => { const r = s.resultados.find((x) => x.casoId === c.id); return h('i', { class: r ? (r.ok ? 'ok' : 'err') : '' }); })),
        h('span', { class: 'bold' }, s.erroEnvio ? 'Entrega não recebida' : s.erroCompilacao ? 'Sem casos executados' : `${ok} de ${ex.casos.length} casos corretos`))),
    ...corpo), s.id > 0 ? linkBtn('Comparar casos', `#/submissao/${s.id}/comparar`, { tipo: 'flat' }) : null);
}

// ---------------------------------------------------------------- enunciado e exemplos
const casosPublicos = (ex: Exercicio): Caso[] =>
  ex.casosAbertos ? ex.casos.filter((c) => c.visivel && (c.entrada !== '' || c.saida !== '')) : [];

function copiarTexto(texto: string, rotulo: string): void {
  const aviso = (ok: boolean): void => toast(ok ? `${rotulo} copiada.` : 'Selecione o texto e copie manualmente.');
  if (!navigator.clipboard?.writeText) { aviso(false); return; }
  void navigator.clipboard.writeText(texto).then(() => aviso(true)).catch(() => aviso(false));
}

function exemploIo(c: Caso, indice: number): HTMLElement {
  const numero = indice > 0 ? ` ${indice + 1}` : '';
  return h('div', { class: 'io-example' },
    h('div', { class: 'io-pane' },
      h('div', { class: 'io-label' }, h('span', null, `Entrada de exemplo${numero}`), btn(icon('copy', 13), () => copiarTexto(c.entrada, 'Entrada'), { tipo: 'flat', cls: 'icon', titulo: 'Copiar entrada' })),
      h('pre', { class: 'code io-code', tabindex: '0', 'aria-label': `Entrada de exemplo${numero}` }, c.entrada || '—')),
    h('div', { class: 'io-pane' },
      h('div', { class: 'io-label' }, h('span', null, 'Saída esperada'), btn(icon('copy', 13), () => copiarTexto(c.saida, 'Saída'), { tipo: 'flat', cls: 'icon', titulo: 'Copiar saída' })),
      h('pre', { class: 'code io-code', tabindex: '0', 'aria-label': 'Saída esperada' }, c.saida || '—')));
}

function cartaoEnunciado(ex: Exercicio): HTMLElement {
  const casos = casosPublicos(ex);
  const bloco = h('section', { class: 'io-block', 'aria-labelledby': 'io-title' },
    h('div', { class: 'io-head' }, h('h3', { id: 'io-title' }, 'Entrada e saída esperadas'), casos.length ? pill(`${casos.length} exemplo${casos.length === 1 ? '' : 's'} público${casos.length === 1 ? '' : 's'}`, 'info') : null),
    h('p', { class: 'hint' }, 'O programa lê da entrada padrão (stdin) e escreve na saída padrão (stdout).'));
  if (!casos.length) {
    bloco.append(msg('info', 'O professor não liberou exemplos de entrada e saída. A correção usará casos fechados.'));
  } else {
    bloco.append(exemploIo(casos[0]!, 0));
    if (casos.length > 1) {
      bloco.append(h('details', { class: 'io-more' }, h('summary', null, `Ver outros ${casos.length - 1} exemplo${casos.length === 2 ? '' : 's'}`), ...casos.slice(1).map((c, i) => exemploIo(c, i + 1))));
    }
    bloco.append(h('div', { class: 'io-foot' },
      h('span', { class: 'small muted' }, 'Casos fechados não mostram entrada nem saída.'),
      btn('Baixar casos abertos', () => {
        baixarZip(`casos-abertos-${ex.id}.zip`, casos.map((c, i) => [{ nome: `caso-${i + 1}.in`, conteudo: c.entrada }, { nome: `caso-${i + 1}.out`, conteudo: c.saida }]).flat());
      }, { tipo: 'flat', ico: 'download' })));
  }
  return card('Enunciado', h('div', { class: 'brief-body' }, h('div', { class: 'brief-desc' }, markdown(ex.descricao)), bloco));
}

// ---------------------------------------------------------------- envio
function cartaoEnvio(ex: Exercicio, aoEnviar: (s: Submissao) => void): HTMLElement {
  const u = usuarioAtual()!;
  if (!aberto(ex)) {
    const usadas = tentativasDoAluno(ex, u.id);
    const infoCota = textoTentativas(cotaSubmissoes(ex.limiteSubmissoes, usadas));
    const mensagem = new Date(ex.abre) > AGORA
      ? `Este exercício ainda não abriu. Ele fica disponível a partir de ${dataHora(ex.abre)}.`
      : `Este exercício foi encerrado em ${dataHora(ex.prazo)} e não aceita novos envios.`;
    return card('Enviar solução', h('div', { class: 'col' },
      msg('warn', mensagem),
      h('span', { class: 'small muted' }, `${infoCota.resumo} · ${infoCota.detalhe}`),
      h('span', { class: 'small muted' }, 'Você ainda pode consultar o enunciado, o resultado anterior e o material do professor.')));
  }
  let arquivos: ArquivoEnviado[] = [];
  let principal = '';
  let projeto = '';
  let falha = '';
  let origem: File | undefined;
  let lendo = false;
  let enviando = false;
  let recibo: Submissao | undefined;
  const raiz = h('div');
  const input = h('input', { type: 'file', multiple: ex.multiplos, class: 'hide', 'aria-label': 'Arquivo da solução', onchange: () => { void adicionar(Array.from(input.files ?? [])); input.value = ''; } });
  async function adicionar(fs: File[]): Promise<void> {
    if (lendo || !fs.length) return;
    lendo = true;
    falha = '';
    desenhar();
    try {
      const zip = fs.find((f) => /\.zip$/i.test(f.name));
      if (zip) {
        if (!aceita(ex, zip.name) || fs.length !== 1) throw new Error('Selecione um único ZIP permitido pelo exercício.');
        const entradas = await lerZip(zip, ex.maxMB * 1024 ** 2);
        arquivos = entradas.map(({ nome, bytes }) => ({ nome, tamanhoKB: bytes.length / 1024, conteudo: new TextDecoder().decode(bytes) }));
        origem = zip;
        projeto = zip.name;
      } else {
        if (projeto) arquivos = [];
        projeto = '';
        origem = fs.length === 1 ? fs[0] : undefined;
        for (const f of fs) {
          const texto = f.size < 200_000 && /\.(c|h|py|txt|cpp|java)$|^makefile$/i.test(f.name) ? await f.text() : undefined;
          arquivos = arquivos.filter((a) => a.nome !== f.name).concat({ nome: f.name, tamanhoKB: f.size / 1024, conteudo: texto });
        }
      }
      principal = '';
    } catch (error) {
      falha = error instanceof Error ? error.message : 'Falha ao ler os arquivos.';
    } finally {
      lendo = false;
      desenhar();
      const acao = raiz.querySelector<HTMLButtonElement>('.btn.primary');
      if (acao && !acao.disabled) acao.focus();
      else raiz.querySelector<HTMLElement>('.dropzone')?.focus();
    }
  }
  function desenhar(): void {
    const usadas = tentativasDoAluno(ex, u.id);
    const cota = cotaSubmissoes(ex.limiteSubmissoes, usadas);
    const infoCota = textoTentativas(cota);
    const avisoTentativas = msg(infoCota.tom, h('span', null, h('strong', null, infoCota.resumo), ' · ', infoCota.detalhe));
    const mensagemRecibo = !recibo ? null : recibo.id > 0
      ? msg('ok', h('span', null, 'Entrega recebida · ', h('a', { href: `#/submissao/${recibo.id}` }, `Recibo #${recibo.id}`)))
      : recibo.erroEnvio ? msg('err', 'O envio falhou. A seleção continua aqui; tente novamente.') : msg('info', 'Enviando para a correção…');
    if (cota.estado === 'esgotado' && !enviando) {
      raiz.replaceChildren(h('div', { class: 'col' },
        avisoTentativas,
        mensagemRecibo,
        h('span', { class: 'small muted' }, 'Você ainda pode consultar o enunciado, o histórico, os resultados anteriores e o material do professor.')));
      return;
    }
    const bons = arquivos.filter((a) => aceita(ex, a.nome.slice(a.nome.lastIndexOf('/') + 1)));
    const total = bons.reduce((a, f) => a + f.tamanhoKB, 0);
    const makefile = bons.some((a) => /(^|\/)Makefile$/.test(a.nome));
    const candidatos = bons.filter((a) => /\.(c|py|cpp|java)$/.test(a.nome));
    if (!principal || !candidatos.some((a) => a.nome === principal)) principal = procurarMain(bons) ?? '';
    const erros: string[] = [];
    if (!ex.multiplos && !projeto && bons.length > 1) erros.push('Este exercício aceita um arquivo só. Remova os outros.');
    if (projeto && arquivos.length !== bons.length) erros.push('O ZIP contém arquivos que este exercício não aceita.');
    if (projeto && !makefile && !candidatos.length) erros.push('O ZIP precisa conter um arquivo de entrada ou Makefile.');
    if (total > ex.maxMB * 1024) erros.push(`O total passa de ${ex.maxMB} MB.`);
    const pode = bons.length > 0 && !erros.length && !lendo && !enviando;
    const sel = h('select', { id: 'principal', class: 'input mono', onchange: () => { principal = (sel as HTMLSelectElement).value; desenhar(); raiz.querySelector<HTMLSelectElement>('#principal')?.focus(); } }, candidatos.map((a) => h('option', { value: a.nome, selected: a.nome === principal }, a.nome + (a.nome === procurarMain(bons) ? ' (detectado)' : ''))));
    const comando = makefile ? 'make all && make -s run' : ex.linguagem === 'Python' ? `python ${principal || 'main.py'}` : `gcc ${candidatos.filter((a) => a.nome.endsWith('.c')).map((a) => a.nome).join(' ') || '*.c'} -O2 -lm`;
    const zona = h('div', { class: 'dropzone', tabindex: '-1', ondragover: (e: DragEvent) => { e.preventDefault(); zona.classList.add('over'); }, ondragleave: () => zona.classList.remove('over'),
      ondrop: (e: DragEvent) => { e.preventDefault(); zona.classList.remove('over'); void adicionar(Array.from(e.dataTransfer?.files ?? [])); } },
      icon('upload', 22), h('span', null, ex.multiplos ? 'Arraste todos os arquivos aqui' : 'Arraste o arquivo aqui'), btn(ex.multiplos ? 'Escolher arquivos…' : 'Escolher arquivo…', () => input.click(), { cls: 'lg' }),
      h('span', { class: 'small muted' }, `${ex.tipos.join(' · ')} · até ${ex.maxMB} MB no total`));
    const ajudaTexto = enviando ? 'Enviando os arquivos…' : !bons.length ? 'Escolha um arquivo para liberar o envio.' : erros.length ? 'Corrija os avisos acima para liberar o envio.' : 'Tudo pronto. A entrega será corrigida automaticamente.';
    const ajuda = h('span', { id: 'envio-ajuda', class: 'hint', role: 'status' }, ajudaTexto);
    const acao = btn(enviando ? 'Enviando…' : 'Enviar para correção', () => {
      if (!pode) return;
      const s = enviar(ex, u.id, bons, principal, origem);
      recibo = s; falha = ''; enviando = true;
      desenhar();
      aoEnviar(s);
    }, { tipo: 'primary', cls: 'lg block', disabled: !pode });
    acao.setAttribute('aria-describedby', 'envio-ajuda');
    raiz.replaceChildren(h('div', { class: 'col' }, avisoTentativas, input, zona, lendo ? msg('info', 'Lendo arquivos…') : null, falha ? msg('err', falha) : null,
      projeto ? h('div', { class: 'field' }, h('strong', null, projeto), h('pre', { class: 'code', 'aria-label': 'Árvore do projeto' }, arquivos.map((a) => a.nome).sort().join('\n'))) : null,
      mensagemRecibo,
      arquivos.length ? h('div', { class: 'filelist', role: 'list', 'aria-label': 'Arquivos selecionados' }, arquivos.map((a) => { const ok = aceita(ex, a.nome.slice(a.nome.lastIndexOf('/') + 1)); return h('div', { class: `file ${ok ? '' : 'bad'}`, role: 'listitem' },
        h('span', { class: ok ? 'txt-ok' : 'txt-err' }, icon(ok ? 'check' : 'x', 14)), h('span', { class: 'nm' }, a.nome, ok ? null : h('div', { class: 'txt-err bold', style: 'font-family:var(--font)' }, 'Tipo não aceito: será ignorado')),
        h('span', { class: 'small muted' }, kb(a.tamanhoKB)), btn(icon('x', 14), () => { arquivos = arquivos.filter((x) => x !== a); if (!arquivos.length) origem = undefined; projeto = ''; desenhar(); }, { tipo: 'flat', cls: 'icon', titulo: `Remover ${a.nome}` })); })) : null,
      erros.map((e) => msg('err', e)),
      candidatos.length ? h('div', { class: 'field' }, h('label', { for: 'principal' }, ex.linguagem === 'Python' ? 'Arquivo principal' : 'Arquivo com a função main'), sel, h('span', { class: 'hint mono' }, `$ ${comando}`)) : null,
      acao, ajuda,
      arquivos.length && arquivos.length !== bons.length ? h('span', { class: 'small muted center' }, `${arquivos.length - bons.length} arquivo(s) será(ão) ignorado(s) · ${kb(total)} de ${ex.maxMB} MB`) : null));
  }
  ouvir(window, 'rc:submissao', () => {
    if (recibo) {
      if (recibo.id > 0) {
        arquivos = []; projeto = ''; origem = undefined; enviando = false;
      } else if (recibo.erroEnvio) {
        enviando = false;
      }
    }
    desenhar();
  });
  ouvir(window, 'rc:hidratacao', () => { desenhar(); });
  desenhar();
  return card('Enviar solução', raiz);
}

// ---------------------------------------------------------------- páginas
const ctx = (ex: Exercicio): { sub: string; t: ReturnType<typeof turma> } => ({ sub: `${turma(ex.turmaId)?.codigo} · prazo ${dataHora(ex.prazo)} · ${relativo(ex.prazo, ex.abre)}`, t: turma(ex.turmaId) });

interface FonteMaterial {
  listar: (exerciseId: number) => Promise<AnexoExercicio[]>;
  baixar: (exerciseId: number, fileId: number, nome: string) => Promise<void>;
  tamanho: (exerciseId: number, fileId: number) => Promise<number | null>;
}

// Material do professor: anexos reais (`anexos.ts`). A equipe usa a rota de
// gerenciamento; o aluno usa `student-view` + a rota de leitura autenticada, que
// o backend só libera quando o exercício está visível para a turma.
const MATERIAL_EQUIPE: FonteMaterial = { listar: listarAnexos, baixar: baixarAnexo, tamanho: tamanhoAnexo };
const MATERIAL_ALUNO: FonteMaterial = { listar: materialDoAluno, baixar: baixarAnexoDoAluno, tamanho: tamanhoAnexoDoAluno };

function cartaoMaterial(ex: Exercicio, fonte: FonteMaterial): HTMLElement {
  const id = Number(ex.id);
  const lista = h('div', { class: 'col', style: 'gap:6px' }, esqueleto('Carregando material do professor…', esqueletoTexto(3)));
  const cartao = card('Material do professor', lista);
  void (async () => {
    try {
      const anexos = await fonte.listar(id);
      if (!anexos.length) { cartao.classList.add('hide'); return; }
      const tamanhos = await Promise.all(anexos.map((anexo) => fonte.tamanho(id, anexo.id)));
      lista.replaceChildren(...anexos.map((anexo, i) => {
        const bytes = tamanhos[i];
        return h('div', { class: 'row', style: 'gap:8px' }, icon('file', 14), h('span', { class: 'grow', style: 'overflow-wrap:anywhere' }, anexo.path),
          bytes == null ? null : h('span', { class: 'small muted' }, formatarTamanho(bytes)),
          btn(icon('download', 14), () => {
            void fonte.baixar(id, anexo.id, anexo.path).catch((error) => {
              toast(error instanceof Error && error.message ? error.message : 'Falha ao baixar o material do professor.');
            });
          }, { tipo: 'flat', cls: 'icon', titulo: `Baixar ${anexo.path}` }));
      }));
    } catch (error) {
      const status = httpStatus(error);
      if (status === 403 || status === 404) { cartao.classList.add('hide'); return; }
      lista.replaceChildren(msg('err', error instanceof Error && error.message ? error.message : 'Falha ao carregar o material do professor.'));
    }
  })();
  return cartao;
}

function visaoAluno(ex: Exercicio): Pagina {
  const u = usuarioAtual()!;
  const hist = (): Submissao[] => submissoesDe(ex.id, u.id);
  const resultado = h('div', { id: 'resultado', class: 'col', 'aria-busy': 'false' });
  const anuncio = h('div', { class: 'sr-only', role: 'status', 'aria-live': 'polite', 'aria-atomic': 'true' });
  const historico = h('div');
  let carregandoMais = false;
  let temMais = true;
  const verResultado = (): void => {
    const reduzir = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    resultado.scrollIntoView({ behavior: reduzir ? 'auto' : 'smooth', block: 'start' });
    const titulo = resultado.querySelector('h2');
    if (titulo) { titulo.setAttribute('tabindex', '-1'); titulo.focus({ preventScroll: true }); }
  };
  const desenharResultado = (): void => {
    const ultima = hist()[0];
    resultado.setAttribute('aria-busy', String(Boolean(ultima && ultima.etapa !== 'concluida')));
    const carregando = !ultima && !isHydrationComplete();
    resultado.replaceChildren(ultima
      ? painelResultado(ex, ultima, 'Resultado da última submissão')
      : carregando
        ? card('Resultado da última submissão', esqueleto('Carregando resultado…', h('div', { class: 'col' }, esqueletoTexto(3), esqueletoTabela(3, 3))))
        : card('Resultado da última submissão', h('div', { class: 'empty' }, icon('upload', 26), h('span', null, 'Você ainda não enviou nada para este exercício.'), h('span', { class: 'small' }, 'Envie seu primeiro arquivo para ver a nota e os casos aqui.'))));
    if (!hist().length && !isHydrationComplete()) {
      historico.replaceChildren(card('Histórico', esqueleto('Carregando histórico…', esqueletoTabela(3, 3))));
      return;
    }
    const carregarMais = hist().length >= 20 && temMais
      ? btn(carregandoMais ? 'Carregando…' : 'Carregar mais', () => {
        if (carregandoMais) return;
        carregandoMais = true;
        desenharResultado();
        void loadSubmissionPage(ex.id, hist().length)
          .then((quantidade) => { temMais = quantidade === 20; })
          .catch((error) => toast(error instanceof Error ? error.message : 'Falha ao carregar mais entregas.'))
          .finally(() => { carregandoMais = false; desenharResultado(); });
      }, { tipo: 'flat', disabled: carregandoMais })
      : null;
    historico.replaceChildren(card('Histórico', tabela([{ rotulo: 'Envio', cls: 'c-sm' }, { rotulo: 'Quando', cls: 'c' }, { rotulo: 'Nota', cls: 'c-md', align: 'right' }],
      hist().map((s) => {
        const rotulo = s.id > 0 ? `#${s.id}` : 'Enviando…';
        const situacao = s.etapa !== 'concluida' ? 'Em correção' : s.erroEnvio ? 'falha no envio' : s.erroCompilacao ? (s.erroCompilacao.startsWith('Uso não permitido') ? 'recusada' : 'erro de compilação') : nota(s.nota);
        const linha = [celula('c-sm bold', rotulo), celula('c muted', ha(s.quando)), celula('c-md bold', situacao, 'right')];
        return s.id > 0 ? h('a', { class: 't-row', href: `#/submissao/${s.id}` }, linha) : h('div', { class: 't-row' }, linha);
      }), 'Nenhum envio ainda.', carregarMais), null, false));
    anuncio.textContent = !ultima ? 'Nenhuma entrega ainda.'
      : ultima.erroEnvio ? 'Falha no envio. A seleção continua no formulário.'
        : ultima.etapa !== 'concluida' ? 'Correção em andamento.'
          : ultima.erroCompilacao ? 'Correção concluída com erro de compilação.'
            : `Correção concluída: nota ${nota(ultima.nota)}. ${ultima.resultados.filter((r) => r.ok).length} de ${ultima.resultados.length} casos corretos.`;
  };
  desenharResultado();
  ouvir(window, 'rc:submissao', () => { desenharResultado(); });
  ouvir(window, 'rc:hidratacao', () => { desenharResultado(); });
  void carregarSecao<boolean>({
    chave: `aluno:exercicio:${ex.id}:entregas`,
    signal: sinalSessao(),
    buscar: async (signal) => {
      await refreshExerciseSubmissions(ex.id, 20, signal);
      return true;
    },
    aoCarregar: () => { desenharResultado(); },
    desenhar: () => { desenharResultado(); },
    aoErro: () => { desenharResultado(); },
  });
  const aceitos = card('O que pode enviar', h('div', { class: 'col', style: 'gap:8px' }, h('div', { class: 'chip-list' }, ex.tipos.map((t) => pill(t, 'info'))),
    ex.limiteSubmissoes != null
      ? h('span', { class: 'small' }, `Limite: ${ex.limiteSubmissoes} ${ex.limiteSubmissoes === 1 ? 'tentativa' : 'tentativas'} por aluno.`)
      : h('span', { class: 'small muted' }, 'Sem limite de tentativas.'),
    ex.multiplos ? h('span', { class: 'small muted' }, 'Pode enviar vários arquivos de uma vez. Sem Makefile, compilamos todos os .c juntos.') : h('span', { class: 'small muted' }, 'Este exercício aceita um arquivo só.')));
  return {
    titulo: ex.titulo, sub: ctx(ex).sub, lateral: { tipo: 'turma', turmaId: ex.turmaId },
    acoes: [aberto(ex) ? pill('Aberto', 'ok', true) : pill(new Date(ex.abre) > AGORA ? 'Ainda não abriu' : 'Encerrado', 'warn')],
    corpo: h('div', { class: 'exercise-page' },
      h('div', { class: 'exercise-workbench' },
        h('div', { class: 'exercise-brief' }, cartaoEnunciado(ex)),
        h('div', { class: 'exercise-submit' }, cartaoEnvio(ex, () => { desenharResultado(); window.setTimeout(verResultado, 50); toast('Enviado. Acompanhe a correção.'); }))),
      anuncio,
      resultado,
      h('div', { class: 'two-col exercise-secondary' },
        h('div', { class: 'main' }, historico),
        h('div', { class: 'side' }, aceitos, cartaoMaterial(ex, MATERIAL_ALUNO)))),
  };
}

// Exportações são servidas pela API: o navegador não monta mais CSV nem ZIP.
const baixarDaApi = (caminho: string, nome: string): void => {
  void apiDownload(caminho, nome).catch((error) => {
    toast(error instanceof Error && error.message ? error.message : 'Falha ao baixar o arquivo.');
  });
};

function abasProf(ex: Exercicio): { rotulo: string; href: string }[] {
  const b = `#/exercicio/${ex.id}`;
  return [{ rotulo: 'Resumo', href: b }, { rotulo: 'Casos de teste', href: `${b}/casos` }];
}

function visaoProfessor(ex: Exercicio, aba: 'resumo' | 'casos'): Pagina {
  const alunos = alunosDaTurma(ex.turmaId);
  const pode = gerencia(ex.turmaId);
  const limitePill = ex.limiteSubmissoes != null
    ? pill(`Limite: ${ex.limiteSubmissoes} ${ex.limiteSubmissoes === 1 ? 'tentativa' : 'tentativas'}`, 'info')
    : null;
  const reprocessarBtn = pode
    ? btn('Reprocessar entregas', () => {
      const total = alunos.flatMap((a) => submissoesDe(ex.id, a.id)).filter((s) => s.etapa === 'concluida').length;
      if (!total) { toast('Não há entregas concluídas para reprocessar.'); return; }
      confirmar('Reprocessar entregas', `Repetir a correção de ${total} entrega(s)?`, 'Reprocessar', () => {
        void regradeExercise(Number(ex.id)).then(() => toast('Entregas colocadas na fila')).catch((error) => toast(error instanceof Error ? error.message : 'Falha ao reprocessar.'));
      });
    })
    : null;
  const atualizarBotaoReprocessar = (): void => {
    if (!reprocessarBtn) return;
    const total = alunos.flatMap((a) => submissoesDe(ex.id, a.id)).filter((s) => s.etapa === 'concluida').length;
    reprocessarBtn.hidden = total === 0;
  };
  atualizarBotaoReprocessar();
  const excluirExercicio = (): void => {
    const codigo = `E${ex.id}`;
    const confirmacao = campo({ id: `excluir-ex-${ex.id}`, rotulo: `Digite ${codigo} para confirmar`, placeholder: codigo, autocomplete: 'off' });
    const erro = h('div');
    dialogo('Excluir exercício definitivamente', [
      h('p', null, `Esta ação remove permanentemente “${ex.titulo}”, seus casos de teste e arquivos auxiliares.`),
      msg('warn', 'Entregas de alunos nunca são apagadas por cascata. Se houver qualquer entrega, o servidor recusa com erro 409 e sugere arquivar o exercício.'),
      confirmacao.raiz,
      erro,
    ], (fechar) => {
      const confirmarBtn = btn('Excluir definitivamente', () => {
        erro.replaceChildren();
        confirmarBtn.disabled = true;
        void (async () => {
          try {
            await api(`/exercises/${ex.id}`, {
              method: 'DELETE',
              body: JSON.stringify({ confirmation: confirmacao.input.value.trim() }),
            });
            await hydrateReal();
            fechar();
            toast(`Exercício ${codigo} excluído`);
            ir(`/turma/${ex.turmaId}`);
          } catch (error) {
            erro.replaceChildren(msg('err', error instanceof Error ? error.message : 'Não foi possível excluir o exercício.'));
            confirmarBtn.disabled = false;
          }
        })();
      }, { tipo: 'danger', ico: 'trash', disabled: true });
      confirmacao.input.addEventListener('input', () => {
        confirmarBtn.disabled = confirmacao.input.value.trim().toUpperCase() !== codigo.toUpperCase();
      });
      return [btn('Cancelar', fechar), confirmarBtn];
    });
  };
  const base = { titulo: ex.titulo, sub: ctx(ex).sub, lateral: { tipo: 'turma' as const, turmaId: ex.turmaId }, abas: abasProf(ex),
    acoes: [aberto(ex) ? pill('Aberto', 'ok', true) : pill('Encerrado', 'warn'), limitePill, linkBtn('Prévia do aluno', `#/exercicio/${ex.id}/previa`), pode ? linkBtn('Validar referência', `#/exercicio/${ex.id}/validar`) : null, pode ? linkBtn('Editar', `#/exercicio/${ex.id}/editar`, { ico: 'edit' }) : null, reprocessarBtn, pode ? btn('Baixar notas (CSV)', () => baixarDaApi(`/exercises/${ex.id}/teaching/results.csv`, `exercise-${ex.id}.csv`), { ico: 'download' }) : null, pode ? btn('Baixar entregas (ZIP)', () => baixarDaApi(`/exercises/${ex.id}/teaching/submissions.zip`, `exercise-${ex.id}.zip`), { ico: 'download' }) : null, pode ? btn('Baixar casos (ZIP)', () => baixarDaApi(`/exercises/${ex.id}/teaching/cases.zip`, `exercise-${ex.id}-cases.zip`), { ico: 'download' }) : null, pode ? btn('Excluir exercício', excluirExercicio, { tipo: 'danger', ico: 'trash' }) : null] };
  if (aba === 'casos') {
    const painelCaso = (rotulo: string, conteudo: CaseFieldContent): HTMLElement => {
      const arquivo = conteudo.kind === 'file' || conteudo.kind === 'file-unavailable' || conteudo.kind === 'file-invalid';
      const titulo = arquivo ? `${rotulo} · ${conteudo.filename}` : rotulo;
      let corpo: HTMLElement | null = null;
      if (conteudo.kind === 'file-unavailable') {
        corpo = msg('warn', 'O arquivo não está disponível para visualização ou download.');
      } else if (conteudo.kind === 'file-invalid') {
        corpo = msg('warn', 'Não foi possível ler o arquivo de teste.');
      } else if (conteudo.kind === 'text') {
        corpo = h('pre', { class: 'code', tabindex: '0', 'aria-label': titulo }, conteudo.text || '(sem conteúdo)');
      }
      const baixar = conteudo.kind === 'file'
        ? btn('Baixar arquivo', () => {
          try {
            downloadCaseFile(conteudo.filename, conteudo.base64);
          } catch {
            toast('Não foi possível baixar este arquivo de teste.');
          }
        }, { tipo: 'flat', ico: 'download', cls: 'case-file-download' })
        : null;
      return h('div', { class: 'case-file-panel' },
        h('div', { class: 'case-file-heading' }, h('div', { class: 'small muted' }, titulo)),
        baixar, corpo);
    };
    const resumoEntrada = (conteudo: CaseFieldContent): string => {
      if (conteudo.kind === 'file') return `Arquivo: ${conteudo.filename}`;
      if (conteudo.kind === 'file-unavailable') return `Arquivo indisponível: ${conteudo.filename}`;
      if (conteudo.kind === 'file-invalid') return `Arquivo inválido: ${conteudo.filename}`;
      const primeiraLinha = conteudo.text.split(/\r?\n/, 1)[0];
      return primeiraLinha ? `stdin: ${primeiraLinha}` : 'stdin vazio';
    };
    const areaCasos = h('div', { class: 'col' });
    const renderizarCasos = (casos: Caso[], atualizando: boolean): void => {
      areaCasos.replaceChildren(
        ...(atualizando ? [h('span', { class: 'small muted', role: 'status' }, 'Atualizando casos…')] : []),
        card(null, h('div', null, casos.map((c, i) => {
          const entrada = caseFieldContent(c.entrada, c.entradaBase64, c.entradaNome, c.entradaTipo === 2);
          const saida = caseFieldContent(c.saida, c.saidaBase64, c.saidaNome, c.saidaTipo === 4);
          const entradaRotulo = entrada.kind === 'file' || entrada.kind === 'file-unavailable' || entrada.kind === 'file-invalid'
            ? 'Arquivo de entrada' : 'Entrada padrão (stdin)';
          const saidaRotulo = saida.kind === 'file' || saida.kind === 'file-unavailable' || saida.kind === 'file-invalid'
            ? 'Arquivo esperado' : 'Saída esperada (stdout)';
          const vis = resumoVisibilidadeCaso(visibilidadeDoCaso(c));
          const visPill = pill(vis.rotulo, vis.tom);
          visPill.title = vis.detalhe;
          return h('details', { class: 'case' },
            h('summary', null,
              h('span', { class: 'bold', style: 'min-width:60px' }, c.grupo ?? `Caso ${i + 1}`),
              h('span', { class: 'grow mono muted' }, c.grupo ? 'Grupo de testes' : resumoEntrada(entrada)),
              visPill,
              h('span', { class: 'small muted' }, `peso ${c.peso} · ${c.tempoS} s`)),
            h('div', { class: 'case-body' }, h('div', { class: 'diff' },
              painelCaso(entradaRotulo, entrada), painelCaso(saidaRotulo, saida))));
        })), null, false),
      );
    };
    void carregarSecao<Caso[]>({
      chave: `exercicio:${ex.id}:casos-docente`,
      signal: sinalSessao(),
      buscar: (signal) => loadExerciseTeachingCases(ex.id, signal),
      aoCarregar: () => {
        areaCasos.replaceChildren(card(null, esqueleto('Carregando casos de teste…', esqueletoTabela(4, 3))));
      },
      desenhar: (casos, atualizando) => { renderizarCasos(casos, atualizando); },
      aoErro: (mensagem, tentarNovamente) => {
        areaCasos.replaceChildren(msg('err', h('div', { class: 'col' }, mensagem, btn('Tentar novamente', tentarNovamente))));
      },
      erroPadrao: 'Não foi possível carregar os casos de teste.',
    });
    return { ...base, corpo: h('div', { class: 'col' }, h('p', { class: 'muted' }, 'Casos fechados não aparecem para os alunos. Os marcados como visíveis podem ser baixados por eles.'), areaCasos) };
  }
  const resumo = h('div', { class: 'col' });
  const renderizarResumo = (atualizando: boolean): void => {
    atualizarBotaoReprocessar();
    const listaAlunos = alunosDaTurma(ex.turmaId);
    const notas = listaAlunos.map((a) => ({ a, n: melhorNota(a.id, ex.id), subs: submissoesDe(ex.id, a.id) }));
    const enviaram = notas.filter((x) => x.n != null);
    const media = enviaram.length ? enviaram.reduce((s, x) => s + (x.n ?? 0), 0) / enviaram.length : null;
    resumo.replaceChildren(
      ...(atualizando ? [h('span', { class: 'small muted', role: 'status' }, 'Atualizando entregas…')] : []),
      h('div', { class: 'stats' },
        h('div', { class: 'card stat' }, h('span', { class: 'small muted' }, 'Enviaram'), h('span', { class: 'v' }, `${enviaram.length}/${listaAlunos.length}`)),
        h('div', { class: 'card stat' }, h('span', { class: 'small muted' }, 'Média'), h('span', { class: 'v' }, nota(media))),
        h('div', { class: 'card stat' }, h('span', { class: 'small muted' }, 'Notas 10'), h('span', { class: 'v' }, String(enviaram.filter((x) => x.n === 10).length)))),
      card(null, tabela([{ rotulo: 'Aluno', cls: 'c' }, { rotulo: 'Envios', cls: 'c-sm', align: 'right' }, { rotulo: 'Último envio', cls: 'c-md' }, { rotulo: 'Melhor nota', cls: 'c-md', align: 'right' }],
        notas.map(({ a, n, subs }) => { const alvo = subs[0] ? `#/submissao/${subs[0].id}` : null; const contagem = ex.limiteSubmissoes != null ? `${subs.length}/${ex.limiteSubmissoes}` : String(subs.length || (n != null ? '—' : '0')); const linha = [celula('c stack', [h('span', { class: 'bold' }, a.nome), h('span', { class: 'small muted' }, a.nusp)]), celula('c-sm', contagem, 'right'), celula('c-md small muted', subs[0] ? ha(subs[0].quando) : n != null ? 'anterior' : 'sem envio'), celula('c-md bold', nota(n), 'right')];
          return alvo ? h('a', { class: 't-row', href: alvo }, linha) : h('div', { class: 't-row' }, linha); })), null, false),
    );
  };
  ouvir(window, 'rc:hidratacao', () => { renderizarResumo(false); });
  void carregarSecao<boolean>({
    chave: `exercicio:${ex.id}:entregas`,
    signal: sinalSessao(),
    buscar: async (signal) => {
      await refreshExerciseSubmissions(ex.id, 100, signal);
      return true;
    },
    aoCarregar: () => {
      if (isHydrationComplete()) {
        renderizarResumo(true);
      } else {
        resumo.replaceChildren(card(null, esqueleto('Carregando entregas dos alunos…', esqueletoTabela(4, 3))));
      }
    },
    desenhar: (_ok, atualizando) => { renderizarResumo(atualizando); },
    aoErro: (mensagem, tentarNovamente) => {
      resumo.replaceChildren(msg('err', h('div', { class: 'col' }, mensagem, btn('Tentar novamente', tentarNovamente))));
    },
    erroPadrao: 'Não foi possível carregar as entregas deste exercício.',
  });
  return { ...base, corpo: h('div', { class: 'col' }, resumo, pode ? cartaoMaterial(ex, MATERIAL_EQUIPE) : null) };
}

rota('/exercicio/:id', (p) => {
  const ex = exercicio(p['id'] ?? '');
  if (!ex || !papelEm(ex.turmaId)) return { titulo: 'Exercício não encontrado', corpo: h('div', { class: 'card empty' }, 'Este exercício não existe ou você não tem acesso.') };
  return ajuda(ex.turmaId) ? visaoProfessor(ex, 'resumo') : visaoAluno(ex);
});
rota('/exercicio/:id/casos', (p) => {
  const ex = exercicio(p['id'] ?? '');
  if (!ex || !ajuda(ex.turmaId)) return { titulo: 'Sem acesso', corpo: h('div', { class: 'card empty' }, 'Esta página é só para professores e monitores.') };
  return visaoProfessor(ex, 'casos');
});


rota('/exercicio/:id/previa', ({ id }) => {
  const ex = exercicio(id ?? '');
  if (!ex || !ajuda(ex.turmaId)) return { titulo: 'Sem acesso', corpo: msg('warn', 'Esta prévia é destinada à equipe da turma.') };
  return { titulo: ex.titulo, sub: 'Prévia do aluno', lateral: { tipo: 'turma', turmaId: ex.turmaId },
    acoes: linkBtn('Voltar ao exercício', `#/exercicio/${ex.id}`),
    corpo: h('div', { class: 'col' }, card('Enunciado', markdown(ex.descricao)), card('Envio', h('div', { class: 'col' },
      h('p', null, `Formatos: ${ex.tipos.join(', ')} · limite de ${ex.maxMB} MB`),
      h('p', null, ex.limiteSubmissoes != null ? `Tentativas: máximo de ${ex.limiteSubmissoes} ${ex.limiteSubmissoes === 1 ? 'tentativa' : 'tentativas'} por aluno` : 'Tentativas: sem limite'),
      h('p', null, `Prazo: ${dataHora(ex.prazo)}`),
      ex.casosAbertos ? ex.casos.filter((c) => c.visivel).map((c, i) => h('details', null, h('summary', null, `Caso público ${i + 1}`), h('pre', { class: 'code' }, c.entrada), h('pre', { class: 'code' }, c.saida))) : null))) };
});

function validacaoReal(ex: Exercicio): Pagina {
  const selector = h('input', { type: 'file', id: 'solucao-referencia', 'aria-label': 'Arquivo da solução de referência' });
  const saida = h('div', { role: 'status', 'aria-live': 'polite' });
  const botao = btn('Executar referência', async () => {
    const file = selector.files?.[0];
    if (!file) { saida.replaceChildren(msg('err', 'Selecione a solução de referência.')); return; }
    botao.disabled = true;
    saida.replaceChildren(msg('info', 'Enviando a referência para a fila isolada…'));
    try {
      let run: ReferenceRun = await startReference(Number(ex.id), file);
      const render = (): void => {
        const score = Number(run.score ?? 0).toFixed(2).replace('.', ',');
        const ok = run.correct_cases;
        const total = run.checked_cases;
        saida.replaceChildren(
          msg(run.status === 'succeeded' ? 'ok' : run.status === 'failed' ? 'err' : 'info',
            run.status === 'succeeded' ? `Nota ${score} · ${ok} de ${total} casos corretos` : run.status === 'failed' ? run.error : 'Executando…'),
          ...(run.results ?? []).map((item) => h('div', { class: 'case-row' },
            h('span', { class: `case-ico ${item.status === 1 ? 'ok' : 'err'}`, 'aria-hidden': 'true' }, icon(item.status === 1 ? 'check' : 'x', 11)),
            h('span', { class: 'bold', style: 'min-width:70px' }, `Caso ${item.case_id}`),
            h('span', { class: 'grow' }, item.status === 1 ? 'Aceito' : item.stderr || item.signal || 'Rejeitado'),
            item.expected || item.output ? h('details', null, h('summary', null, 'Saída'), painelDiff(item.expected ?? '', item.output ?? '')) : null)),
        );
      };
      render();
      for (;;) {
        if (['succeeded', 'failed', 'cancelled'].includes(run.status)) break;
        await new Promise((resolve) => setTimeout(resolve, 1000));
        run = await referenceRun(Number(ex.id), run.id);
        render();
      }
      if (run.status === 'succeeded' && Number(run.score) === 10) toast('Referência aprovada');
    } catch (error) {
      saida.replaceChildren(msg('err', error instanceof Error ? error.message : 'Falha na validação.'));
    } finally {
      botao.disabled = false;
    }
  }, { tipo: 'primary' });
  return {
    titulo: 'Validar solução de referência', sub: ex.titulo, lateral: { tipo: 'turma', turmaId: ex.turmaId },
    acoes: linkBtn('Voltar ao exercício', `#/exercicio/${ex.id}`),
    corpo: card('Solução de referência', h('div', { class: 'col' },
      msg('info', 'A solução roda em uma fila isolada, com a mesma imagem e os mesmos limites da correção oficial. A nota dos alunos não é alterada.'),
      h('label', { for: 'solucao-referencia' }, 'Arquivo da solução'), selector, botao, saida)),
  };
}

rota('/exercicio/:id/validar', ({ id }) => {
  const ex = exercicio(id ?? '');
  if (!ex || !gerencia(ex.turmaId)) return { titulo: 'Sem acesso', corpo: msg('warn', 'Esta função é destinada ao professor da turma.') };
  return validacaoReal(ex);
});

rota('/exercicio/:id/exemplos', ({ id }) => {
  const ex = exercicio(id ?? '');
  const casos = ex?.casosAbertos ? ex.casos.filter((c) => c.visivel) : [];
  if (!ex || !papelEm(ex.turmaId) || !casos.length) return { titulo: 'Exemplos indisponíveis', corpo: msg('warn', 'Este exercício não tem exemplos públicos disponíveis.') };
  const selecao = h('select', { id: 'exemplo-publico', class: 'input' },
    casos.map((_, i) => h('option', { value: String(i) }, `Caso público ${i + 1}`)));
  const resultado = h('div', { role: 'status', 'aria-live': 'polite' });
  let execucao: number | undefined;
  const cancelar = btn('Cancelar execução', () => {
    window.clearTimeout(execucao);
    execucao = undefined;
    cancelar.disabled = true;
    rodar.disabled = false;
    resultado.replaceChildren(msg('warn', 'Execução cancelada.'));
  }, { disabled: true });
  const rodar = btn('Rodar exemplo', () => {
    const caso = casos[Number(selecao.value)];
    if (!caso) return;
    rodar.disabled = true;
    cancelar.disabled = false;
    resultado.replaceChildren(msg('info', 'Executando exemplo…'));
    execucao = window.setTimeout(() => {
      execucao = undefined;
      rodar.disabled = false;
      cancelar.disabled = true;
      resultado.replaceChildren(h('div', { class: 'diff' },
        h('div', null, h('strong', null, 'Entrada'), h('pre', { class: 'code' }, caso.entrada)),
        h('div', null, h('strong', null, 'Saída de exemplo'), h('pre', { class: 'code' }, caso.saida))));
    }, 900);
  }, { tipo: 'primary' });
  return { titulo: 'Rodar exemplos', sub: ex.titulo, lateral: { tipo: 'turma', turmaId: ex.turmaId },
    acoes: linkBtn('Voltar ao exercício', `#/exercicio/${ex.id}`),
    corpo: card('Execução de prática', h('div', { class: 'col' },
      msg('info', 'Demonstração da execução local planejada. O resultado é simulado e não gera entrega ou nota.'),
      h('label', { for: selecao.id }, 'Caso de teste'), selecao, h('div', { class: 'row' }, rodar, cancelar), resultado)) };
});
