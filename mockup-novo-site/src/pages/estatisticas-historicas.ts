// Histórico de entregas e notas por turma/exercício/período.
// Contratos em backend/apps/core/stats.py e backend/config/urls.py.
// A tela só lê a API: professor vê a própria turma; administrador vê qualquer
// turma ou o consolidado de todas. Não altera entregas, notas nem matrículas.
import { mensagemDaApi } from '../admin-api';
import { api } from '../real-data';
import { rota } from '../router';
import type { Pagina } from '../router';
import { gerencia, papelEm, turma, usuarioAtual } from '../store';
import { btn, card, celula, campo, esqueleto, esqueletoCards, esqueletoTabela, h, icon, linkBtn, msg, pill, seletor, tabela } from '../ui';
import type { Child, Col } from '../ui';
import { dia, nota } from '../util';

// ---------------------------------------------------------------- contratos da API
interface Totais {
  submissions: number;
  students: number;
  graded: number;
  pending: number;
  completed_students: number;
  enrolled_students: number;
  completion_rate: number | null;
  mean: number | null;
  median: number | null;
  min: number | null;
  max: number | null;
  timings: {
    queue: { samples: number; mean_seconds: number | null; median_seconds: number | null };
    grading: { samples: number; mean_seconds: number | null; median_seconds: number | null };
  };
}

interface SerieDia {
  date: string;
  total: number;
  students: number;
  graded: number;
  mean: number | null;
  median: number | null;
  by_status: Record<string, number>;
}

interface ContagemStatus { status: number; label: string; count: number }

interface FaixaNota { label: string; from: number; to: number; count: number; share: number }

interface ExercicioHistorico {
  id: number;
  title: string;
  deadline: string;
  offering_id: number;
  submissions: number;
  students: number;
  graded: number;
  completed_students: number;
  completion_rate: number | null;
  mean: number | null;
  median: number | null;
  previous: { submissions: number; students: number; graded: number; mean: number | null; median: number | null };
}

interface OfertaResumo {
  id: number;
  year: number;
  term: number;
  classroom: string | null;
  course_id: number;
  course_code: string;
  course_title: string;
}

interface TurmaHistorico extends OfertaResumo {
  submissions: number;
  students: number;
  graded: number;
  completed_students: number;
  enrolled_students: number;
  completion_rate: number | null;
  mean: number | null;
  median: number | null;
}

interface PeriodoHistorico {
  period: string;
  offerings: number;
  submissions: number;
  students: number;
  graded: number;
  mean: number | null;
  median: number | null;
}

interface Comparacao { current: number | null; previous: number | null; delta: number | null }

interface RespostaHistorico {
  scope: {
    offering: OfertaResumo | null;
    exercise: { id: number; title: string; deadline: string } | null;
    start: string;
    end: string;
    bucket: 'day' | 'week';
    timezone: string;
    approval_threshold: number;
  };
  limits: {
    max_range_days: number;
    default_range_days: number;
    max_exercises: number;
    max_offerings: number;
    truncated: { exercises: boolean; offerings: boolean; periods: boolean };
  };
  totals: Totais;
  by_day: SerieDia[];
  by_status: ContagemStatus[];
  grades: {
    samples: number;
    distribution: FaixaNota[];
    mean: number | null;
    median: number | null;
    min: number | null;
    max: number | null;
  };
  by_exercise: ExercicioHistorico[];
  by_offering: TurmaHistorico[];
  by_period: PeriodoHistorico[];
  previous_period: { start: string; end: string; totals: Totais };
  comparison: Record<'submissions' | 'students' | 'graded' | 'mean' | 'median' | 'completion_rate', Comparacao>;
}

interface Filtros {
  offering: string;
  exercise: string;
  start: string;
  end: string;
  bucket: 'day' | 'week';
}

const STATUS: Record<number, string> = {
  0: 'Na fila',
  1: 'Compilando',
  2: 'Executando',
  3: 'Executando',
  4: 'Corrigida',
  5: 'Concluída',
  6: 'Erro de execução',
  7: 'Aguardando nota',
  9: 'Erro do corretor',
  10: 'Executando',
  11: 'Na fila',
};

const DIAS_PADRAO = 90;
const MAX_DIAS = 366;

// ---------------------------------------------------------------- formatação
const numero = (n: number | null | undefined): string => (n == null ? '—' : n.toLocaleString('pt-BR'));
const percentual = (n: number | null): string => (n == null ? '—' : `${(n * 100).toFixed(0)}%`);
const segundos = (n: number | null): string => {
  if (n == null) return '—';
  return n < 60 ? `${n.toFixed(1).replace('.', ',')} s` : `${(n / 60).toFixed(1).replace('.', ',')} min`;
};
const rotuloCurto = (iso: string): string => {
  const [, mes, diaMes] = iso.split('-');
  return `${diaMes}/${mes}`;
};
const delta = (n: number | null, unidade = ''): string => {
  if (n == null) return '—';
  const sinal = n > 0 ? '+' : '';
  return `${sinal}${n.toLocaleString('pt-BR', { maximumFractionDigits: 2 })}${unidade}`;
};

const isoHoje = (): string => {
  const d = new Date();
  const p = (n: number): string => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
};
const isoDiasAtras = (dias: number): string => {
  const d = new Date();
  d.setDate(d.getDate() - dias);
  const p = (n: number): string => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
};

// ---------------------------------------------------------------- gráficos CSS
interface PontoGrafico { rotulo: string; valor: number; titulo: string }

function grafico(pontos: PontoGrafico[], aria: string, vazio: string): HTMLElement {
  if (!pontos.some((p) => p.valor > 0)) {
    return h('div', { class: 'empty' }, icon('chart', 28), h('span', null, vazio));
  }
  const max = Math.max(...pontos.map((p) => p.valor), 1);
  const mostrarValor = pontos.length <= 16;
  const passo = Math.max(1, Math.ceil(pontos.length / 6));
  const mostrarRotulo = (i: number): boolean =>
    pontos.length <= 12 || i === 0 || i === pontos.length - 1 || i % passo === 0;
  const espaco = pontos.length > 60 ? 1 : pontos.length > 30 ? 3 : 8;
  return h('div', null,
    h('div', { class: 'bars', role: 'img', 'aria-label': aria, style: `gap:${espaco}px` },
      pontos.map((p) => h('div', { class: 'bar', title: p.titulo },
        mostrarValor ? h('span', { class: 'small muted', style: 'font-size:10px;white-space:nowrap' }, numero(p.valor)) : null,
        h('i', { style: `height:${(p.valor / max) * 100}%` })))),
    h('div', { class: 'bars-labels', style: `gap:${espaco}px` },
      pontos.map((p, i) => h('span', {
        style: 'flex:1 1 0;min-width:0;text-align:center;overflow:hidden;white-space:nowrap',
      }, mostrarRotulo(i) ? p.rotulo : ''))));
}

const cartaoNumero = (rotulo: string, valor: string, detalhe?: string): HTMLElement =>
  h('div', { class: 'card stat' },
    h('span', { class: 'small muted' }, rotulo),
    h('span', { class: 'v' }, valor),
    detalhe ? h('span', { class: 'small muted' }, detalhe) : null);

// ---------------------------------------------------------------- tabelas
const colunasExercicios: Col[] = [
  { rotulo: 'Exercício', cls: 'c-xl' },
  { rotulo: 'Entregas', cls: 'c-sm', align: 'right' },
  { rotulo: 'Alunos', cls: 'c-sm', align: 'right' },
  { rotulo: 'Notas', cls: 'c-sm', align: 'right' },
  { rotulo: 'Média', cls: 'c-sm', align: 'right' },
  { rotulo: 'Mediana', cls: 'c-sm', align: 'right' },
  { rotulo: 'Conclusão', cls: 'c-md', align: 'right' },
  { rotulo: 'Média antes', cls: 'c-md', align: 'right' },
];

const linhasExercicios = (exercicios: ExercicioHistorico[]): HTMLElement[] =>
  exercicios.map((e) => h('a', { class: 't-row', href: `#/exercicio/${e.id}`, title: `Abrir ${e.title}` },
    celula('c-xl', h('span', { class: 'stack' },
      h('span', { class: 'bold' }, e.title),
      h('span', { class: 'small muted' }, `prazo ${dia(e.deadline)}`))),
    celula('c-sm', numero(e.submissions), 'right'),
    celula('c-sm', numero(e.students), 'right'),
    celula('c-sm', numero(e.graded), 'right'),
    celula('c-sm', nota(e.mean), 'right'),
    celula('c-sm', nota(e.median), 'right'),
    celula('c-md', percentual(e.completion_rate), 'right'),
    celula('c-md', nota(e.previous.mean), 'right')));

const linhasOfertas = (ofertas: TurmaHistorico[]): HTMLElement[] =>
  ofertas.map((o) => h('a', { class: 't-row', href: `#/turma/${o.id}/historico`, title: `Abrir histórico de ${o.course_code}` },
    celula('c-xl', h('span', { class: 'stack' },
      h('span', { class: 'bold' }, `${o.course_code} · ${o.course_title}`),
      h('span', { class: 'small muted' }, `#${o.id} · ${o.year}/${o.term}${o.classroom ? ` · ${o.classroom}` : ''}`))),
    celula('c-sm', numero(o.submissions), 'right'),
    celula('c-sm', numero(o.students), 'right'),
    celula('c-sm', numero(o.graded), 'right'),
    celula('c-sm', nota(o.mean), 'right'),
    celula('c-md', percentual(o.completion_rate), 'right')));

const linhasPeriodos = (periodos: PeriodoHistorico[]): HTMLElement[] =>
  periodos.map((p) => h('div', { class: 't-row' },
    celula('c-lg', h('span', { class: 'bold' }, p.period)),
    celula('c-sm', numero(p.offerings), 'right'),
    celula('c-sm', numero(p.submissions), 'right'),
    celula('c-sm', numero(p.students), 'right'),
    celula('c-sm', nota(p.mean), 'right'),
    celula('c-sm', nota(p.median), 'right')));

function tabelaComparacao(dados: RespostaHistorico): HTMLElement {
  const chaves: (keyof RespostaHistorico['comparison'])[] = [
    'submissions', 'students', 'graded', 'mean', 'median', 'completion_rate',
  ];
  const rotulos: Record<string, string> = {
    submissions: 'Entregas',
    students: 'Alunos ativos',
    graded: 'Corrigidas',
    mean: 'Média',
    median: 'Mediana',
    completion_rate: 'Conclusão',
  };
  const formatar = (chave: string, valor: number | null): string =>
    chave === 'mean' || chave === 'median' ? nota(valor)
      : chave === 'completion_rate' ? percentual(valor)
        : numero(valor);
  const linhas = chaves.map((chave) => {
    const item = dados.comparison[chave];
    const variacao = chave === 'completion_rate' && item.delta != null
      ? `${item.delta > 0 ? '+' : ''}${(item.delta * 100).toFixed(1).replace('.', ',')} p.p.`
      : delta(item.delta);
    return h('div', { class: 't-row' },
      celula('c-lg', rotulos[chave] ?? chave),
      celula('c-sm', formatar(chave, item.current), 'right'),
      celula('c-sm', formatar(chave, item.previous), 'right'),
      celula('c-md', variacao, 'right'));
  });
  return tabela(
    [
      { rotulo: 'Métrica', cls: 'c-lg' },
      { rotulo: 'Período atual', cls: 'c-sm', align: 'right' },
      { rotulo: 'Período anterior', cls: 'c-sm', align: 'right' },
      { rotulo: 'Variação', cls: 'c-md', align: 'right' },
    ],
    linhas,
    'Sem dados para comparar.',
    h('span', null, `Anterior: ${dia(dados.previous_period.start)} a ${dia(dados.previous_period.end)}`),
  );
}

// ---------------------------------------------------------------- tela compartilhada
const opcoesExercicio = (dados: RespostaHistorico): [string, string][] =>
  dados.by_exercise.map((e) => [String(e.id), `${e.title}${e.submissions ? ` (${e.submissions})` : ''}`]);

function telaHistorico(
  buscar: (filtros: Filtros) => Promise<RespostaHistorico>,
  opcoes: { escopo: boolean },
): { raiz: HTMLElement; carregar: () => void; oferta: HTMLSelectElement | null } {
  const hoje = isoHoje();
  const inicio = campo({
    id: 'hist-inicio', rotulo: 'De', tipo: 'date', valor: isoDiasAtras(DIAS_PADRAO - 1),
  });
  const fim = campo({ id: 'hist-fim', rotulo: 'Até', tipo: 'date', valor: hoje });
  const bucket = seletor('hist-bucket', 'Agrupamento', [['day', 'Diário'], ['week', 'Semanal']], 'day');
  const exercicio = seletor('hist-exercicio', 'Exercício', [['', 'Todos os exercícios']]);
  const oferta = opcoes.escopo
    ? seletor('hist-oferta', 'Turma', [['', 'Todas as turmas']])
    : null;
  const area = h('div');
  const status = h('span', { class: 'small muted' }, '');
  let geracao = 0;

  const lerFiltros = (): Filtros => ({
    offering: oferta?.sel.value ?? '',
    exercise: exercicio.sel.value,
    start: inicio.input.value,
    end: fim.input.value,
    bucket: bucket.sel.value === 'week' ? 'week' : 'day',
  });

  const intervaloInvalido = (filtros: Filtros): string | null => {
    if (!filtros.start || !filtros.end) return 'Informe a data inicial e a final.';
    const dias = (Date.parse(filtros.end) - Date.parse(filtros.start)) / 86_400_000 + 1;
    if (!Number.isFinite(dias) || dias < 1) return 'A data inicial deve ser anterior ou igual à final.';
    if (dias > MAX_DIAS) return `O intervalo deve ter no máximo ${MAX_DIAS} dias.`;
    return null;
  };

  const atualizarExercicios = (dados: RespostaHistorico): void => {
    const atual = exercicio.sel.value;
    const itens = opcoesExercicio(dados);
    exercicio.sel.replaceChildren(
      h('option', { value: '' }, 'Todos os exercícios'),
      ...itens.map(([valor, rotulo]) => h('option', { value: valor }, rotulo)),
    );
    exercicio.sel.value = itens.some(([valor]) => valor === atual) ? atual : '';
  };

  const controles = h('div', { class: 'col', style: 'gap:12px' },
    h('div', { class: 'row', style: 'align-items:flex-end;flex-wrap:wrap;gap:12px' },
      oferta?.raiz,
      exercicio.raiz,
      inicio.raiz,
      fim.raiz,
      bucket.raiz,
      btn('Aplicar filtros', () => carregar(), { tipo: 'primary', ico: 'search' })),
    h('div', { class: 'row', style: 'flex-wrap:wrap;gap:8px;align-items:center' },
      h('span', { class: 'small muted' }, 'Atalhos:'),
      [30, 90, 180, 365].map((dias) => btn(`${dias} dias`, () => {
        inicio.input.value = isoDiasAtras(dias - 1);
        fim.input.value = hoje;
        carregar();
      }, { cls: 'flat' })),
      h('span', { class: 'small muted' }, 'Período anterior é calculado com a mesma duração.'),
      status));

  const desenhar = (dados: RespostaHistorico): HTMLElement => {
    const total = dados.totals;
    const vazio = total.submissions === 0
      ? msg('info', 'Nenhuma entrega no período selecionado. Ajuste as datas, o exercício ou a turma.')
      : null;
    const statusResumo = dados.by_status.length
      ? h('div', { class: 'row', style: 'flex-wrap:wrap;gap:6px;align-items:center' },
        h('span', { class: 'small muted' }, 'Status:'),
        dados.by_status.map((s) => pill(`${s.label}: ${numero(s.count)}`,
          s.status === 5 ? 'ok' : s.status === 4 || s.status === 6 || s.status === 9 ? 'err' : 'warn')))
      : null;

    const serie = grafico(
      dados.by_day.map((item) => {
        const detalhe = Object.entries(item.by_status)
          .map(([chave, valor]) => `${STATUS[Number(chave)] ?? `Status ${chave}`}: ${valor}`)
          .join(' · ');
        return {
          rotulo: rotuloCurto(item.date),
          valor: item.total,
          titulo: `${dia(item.date)} · ${item.total} entrega(s)${detalhe ? ` · ${detalhe}` : ''}`,
        };
      }),
      'Entregas por período',
      'Sem entregas no período.',
    );

    const distribuicao = grafico(
      dados.grades.distribution.map((faixa) => ({
        rotulo: faixa.label,
        valor: faixa.count,
        titulo: `${faixa.label}: ${faixa.count} nota(s) (${percentual(faixa.share)})`,
      })),
      'Distribuição das notas',
      'Sem notas publicadas no período.',
    );

    const tabelaExercicios = tabela(
      colunasExercicios,
      linhasExercicios(dados.by_exercise),
      'Nenhum exercício encontrado para os filtros.',
      h('span', null, `${dados.by_exercise.length} exercício(s)`),
    );

    const cards = h('div', { class: 'stats' },
      cartaoNumero('Entregas', numero(total.submissions), `${numero(total.students)} aluno(s) ativo(s)`),
      cartaoNumero('Média', nota(total.mean), `mediana ${nota(total.median)}`),
      cartaoNumero('Conclusão', percentual(total.completion_rate), `${numero(total.completed_students)} de ${numero(total.enrolled_students)} aluno(s)`),
      cartaoNumero('Pendentes', numero(total.pending), `${numero(total.graded)} corrigida(s)`),
      cartaoNumero('Fila (média)', segundos(total.timings.queue.mean_seconds), `mediana ${segundos(total.timings.queue.median_seconds)} · ${numero(total.timings.queue.samples)} amostra(s)`),
      cartaoNumero('Correção (média)', segundos(total.timings.grading.mean_seconds), `mediana ${segundos(total.timings.grading.median_seconds)} · ${numero(total.timings.grading.samples)} amostra(s)`));

    const notas = card('Notas',
      h('div', { class: 'col', style: 'gap:12px' },
        h('div', { class: 'row', style: 'gap:18px;flex-wrap:wrap' },
          h('span', null, `Amostras: ${numero(dados.grades.samples)}`),
          h('span', null, `Média: ${nota(dados.grades.mean)}`),
          h('span', null, `Mediana: ${nota(dados.grades.median)}`),
          h('span', null, `Mínima: ${nota(dados.grades.min)}`),
          h('span', null, `Máxima: ${nota(dados.grades.max)}`)),
        distribuicao));

    const avisos: Child[] = [];
    if (dados.limits.truncated.exercises) {
      avisos.push(msg('warn', `A lista foi limitada aos ${dados.limits.max_exercises} exercícios com mais entregas. Refine os filtros para ver os demais.`));
    }
    if (dados.scope.offering == null && dados.limits.truncated.offerings) {
      avisos.push(msg('warn', `A visão global foi limitada às ${dados.limits.max_offerings} turmas com mais entregas. Selecione uma turma para ver o detalhe.`));
    }

    const blocos: Child[] = [
      cards,
      statusResumo,
      avisos,
      vazio,
      card('Entregas por período', serie),
      h('div', { class: 'two-col' },
        h('div', { class: 'main' }, notas),
        h('div', { class: 'side' }, card('Período anterior', tabelaComparacao(dados)))),
      card('Exercícios', tabelaExercicios),
    ];

    if (dados.by_period.length > 1 || dados.scope.offering == null) {
      blocos.push(card('Períodos', tabela(
        [
          { rotulo: 'Período', cls: 'c-lg' },
          { rotulo: 'Turmas', cls: 'c-sm', align: 'right' },
          { rotulo: 'Entregas', cls: 'c-sm', align: 'right' },
          { rotulo: 'Alunos', cls: 'c-sm', align: 'right' },
          { rotulo: 'Média', cls: 'c-sm', align: 'right' },
          { rotulo: 'Mediana', cls: 'c-sm', align: 'right' },
        ],
        linhasPeriodos(dados.by_period),
        'Nenhum período com entregas.',
      )));
    }

    if (dados.scope.offering == null) {
      blocos.push(card('Turmas', tabela(
        [
          { rotulo: 'Turma', cls: 'c-xl' },
          { rotulo: 'Entregas', cls: 'c-sm', align: 'right' },
          { rotulo: 'Alunos', cls: 'c-sm', align: 'right' },
          { rotulo: 'Corrigidas', cls: 'c-sm', align: 'right' },
          { rotulo: 'Média', cls: 'c-sm', align: 'right' },
          { rotulo: 'Conclusão', cls: 'c-md', align: 'right' },
        ],
        linhasOfertas(dados.by_offering),
        'Nenhuma turma com entregas no período.',
      )));
    }

    return h('div', { class: 'col', style: 'gap:18px' }, blocos);
  };

  const carregar = (): void => {
    const filtros = lerFiltros();
    const erro = intervaloInvalido(filtros);
    if (erro) {
      area.replaceChildren(msg('warn', erro));
      return;
    }
    const atual = ++geracao;
    status.textContent = 'Carregando…';
    area.replaceChildren(esqueleto('Carregando histórico…', h('div', { class: 'col' }, esqueletoCards(2, 'skeleton-chart'), esqueletoTabela(5, 4))));
    void (async () => {
      try {
        const dados = await buscar(filtros);
        if (atual !== geracao) return;
        atualizarExercicios(dados);
        status.textContent = `Período: ${dia(dados.scope.start)} a ${dia(dados.scope.end)}.`;
        area.replaceChildren(desenhar(dados));
      } catch (falha) {
        if (atual !== geracao) return;
        status.textContent = '';
        area.replaceChildren(h('div', { class: 'card empty' },
          icon('alert', 28),
          h('span', { class: 'bold' }, 'Não foi possível carregar o histórico'),
          h('span', { class: 'small' }, mensagemDaApi(falha, 'Tente novamente em instantes.')),
          btn('Tentar novamente', () => carregar(), { ico: 'refresh' })));
      }
    })();
  };

  const raiz = h('div', { class: 'col', style: 'gap:18px' },
    card('Filtros', controles), area);
  carregar();
  return { raiz, carregar, oferta: oferta?.sel ?? null };
}

// ---------------------------------------------------------------- rotas
const consulta = (filtros: Filtros, global: boolean): string => {
  const q = new URLSearchParams({ start: filtros.start, end: filtros.end, bucket: filtros.bucket });
  if (filtros.exercise) q.set('exercise', filtros.exercise);
  if (global && filtros.offering) q.set('offering', filtros.offering);
  return q.toString();
};

const buscarTurma = (id: string) => async (filtros: Filtros): Promise<RespostaHistorico> =>
  await api(`/offerings/${id}/teaching/statistics/history?${consulta(filtros, false)}`) as RespostaHistorico;

const buscarAdmin = async (filtros: Filtros): Promise<RespostaHistorico> =>
  await api(`/administration/statistics/history?${consulta(filtros, true)}`) as RespostaHistorico;

function semAcesso(mensagem: string): Pagina {
  return {
    titulo: 'Histórico',
    lateral: { tipo: 'geral' },
    corpo: h('div', { class: 'card empty' },
      icon('shield', 28),
      h('strong', null, 'Área restrita'),
      h('span', { class: 'small' }, mensagem),
      linkBtn('Voltar ao início', '#/')),
  };
}

function paginaTurma(id: string): Pagina {
  const t = turma(id);
  if (!t || !papelEm(id)) {
    return semAcesso('Esta turma não existe ou você não participa dela.');
  }
  if (!gerencia(id)) {
    return semAcesso('O histórico completo é restrito a professores e administradores.');
  }
  const tela = telaHistorico(buscarTurma(id), { escopo: false });
  return {
    titulo: `${t.codigo} — ${t.nome}`,
    sub: `${t.periodo} · Histórico de entregas e notas`,
    lateral: { tipo: 'turma', turmaId: id },
    corpo: tela.raiz,
  };
}

function carregarOfertas(sel: HTMLSelectElement): void {
  void (async () => {
    try {
      const ofertas = await api('/offerings') as { id: number; year: number; term: number; classroom: string | null }[];
      const atual = sel.value;
      sel.replaceChildren(
        h('option', { value: '' }, 'Todas as turmas'),
        ...ofertas.map((o) => h('option', { value: String(o.id) },
          `#${o.id} · ${o.year}/${o.term}${o.classroom ? ` · ${o.classroom}` : ''}`)));
      sel.value = ofertas.some((o) => String(o.id) === atual) ? atual : '';
    } catch {
      // O consolidado continua disponível mesmo sem a lista de turmas.
    }
  })();
}

function paginaAdmin(): Pagina {
  if (usuarioAtual()?.tipo !== 'admin') {
    return semAcesso('A visão consolidada é restrita a administradores.');
  }
  const tela = telaHistorico(buscarAdmin, { escopo: true });
  // Preenche o seletor de turmas depois de montar a tela; a primeira carga usa
  // "todas as turmas" e continua válida se a lista falhar.
  if (tela.oferta) carregarOfertas(tela.oferta);
  return {
    titulo: 'Estatísticas históricas',
    sub: 'Entregas, notas e conclusão por turma, exercício e período',
    lateral: { tipo: 'admin' },
    corpo: tela.raiz,
  };
}

rota('/turma/:id/historico', (p) => paginaTurma(p['id'] ?? ''));
rota('/admin/estatisticas', () => paginaAdmin());
