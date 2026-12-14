// Operação: estatísticas agregadas, auditoria e histórico de e-mails (somente leitura).
// Contratos em backend/apps/core/operations.py e backend/config/urls.py.
// Nada aqui envia e-mail nem altera logs: o corpo das mensagens e o hash de
// abertura não são devolvidos pela API, e não há ação de escrita nesta tela.
import { etapaDaEntrega, rotuloPapel } from '../admin-api';
import { api } from '../real-data';
import { rota, sinalSessao } from '../router';
import { carregarSecao } from '../section-loader';
import type { Pagina } from '../router';
import { usuarioAtual } from '../store';
import { btn, campo, card, celula, esqueleto, esqueletoCards, esqueletoTabela, h, icon, linkBtn, msg, pill, seletor, tabela } from '../ui';
import type { Col } from '../ui';
import { dataHora, ha } from '../util';

const ADMIN = { tipo: 'admin' as const };
const TAMANHO_PAGINA = 25;

// ---------------------------------------------------------------- contratos da API
interface ContagemPorPapel {
  type: number;
  count: number;
}

interface ContagemPorStatus {
  status: number;
  count: number;
}

interface EstatisticasUsuarios {
  total: number;
  confirmed: number;
  administrators: number;
  by_type: ContagemPorPapel[];
}

interface EstatisticasTurmas {
  total: number;
  active: number;
}

interface EstatisticasExercicios {
  total: number;
  open: number;
  archived: number;
}

interface EntregaRecente {
  id: number;
  user_email_id: string;
  exercise_id: number;
  exercise_title: string;
  offering_id: number;
  status: number;
  score: string | null;
  commit_time: string;
}

interface EstatisticasEntregas {
  total: number;
  last_24h: number;
  last_7d: number;
  by_status: ContagemPorStatus[];
  recent: EntregaRecente[];
}

interface EstatisticasLogs {
  total: number;
  last_24h: number;
}

interface EstatisticasMail {
  total: number;
  opened: number;
  unopened: number;
}

interface Estatisticas {
  generated_at: string;
  users: EstatisticasUsuarios;
  offerings: EstatisticasTurmas;
  exercises: EstatisticasExercicios;
  submissions: EstatisticasEntregas;
  logs: EstatisticasLogs;
  mail: EstatisticasMail;
}

interface Paginado<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

interface LogAuditoria {
  id: number;
  user_email: string;
  datetime: string;
  ip: string;
  action: string;
}

interface LogEmail {
  id: number;
  sent_to: string | null;
  subject: string | null;
  sent_date: string | null;
  opened: number | null;
  first_opened_time: string | null;
}

const listarEstatisticas = async (): Promise<Estatisticas> =>
  await api('/administration/statistics') as Estatisticas;

const parametros = (pagina: number, campos: Record<string, string>): string => {
  const q = new URLSearchParams({ page: String(pagina), page_size: String(TAMANHO_PAGINA) });
  for (const [chave, valor] of Object.entries(campos)) {
    if (valor.trim()) q.set(chave, valor.trim());
  }
  return q.toString();
};

const listarLogs = async (
  usuario: string, acao: string, pagina: number,
): Promise<Paginado<LogAuditoria>> =>
  await api(`/administration/logs?${parametros(pagina, { user_email: usuario, action: acao })}`) as Paginado<LogAuditoria>;

const listarEmails = async (
  destinatario: string, aberto: string, pagina: number,
): Promise<Paginado<LogEmail>> =>
  await api(`/administration/mail-logs?${parametros(pagina, { sent_to: destinatario, opened: aberto })}`) as Paginado<LogEmail>;

// ---------------------------------------------------------------- apoio de tela
const numero = (n: number): string => n.toLocaleString('pt-BR');

const quando = (iso: string | null): string => (iso ? dataHora(iso) : '—');

const notaDaEntrega = (score: string | null): string => {
  if (score == null || score.trim() === '') return '—';
  const valor = Number(score);
  return Number.isFinite(valor) ? valor.toFixed(1).replace('.', ',') : '—';
};

function semAcesso(): Pagina {
  return {
    titulo: 'Operação',
    lateral: ADMIN,
    corpo: h('div', { class: 'card empty' },
      icon('shield', 28),
      h('strong', null, 'Área restrita a administradores'),
      h('span', { class: 'small' }, 'Sua conta não tem o papel de administrador nesta instalação.'),
      linkBtn('Voltar ao início', '#/')),
  };
}

/** As rotas de operação recusam quem não tem o papel global de administrador. */
const soAdmin = (pagina: () => Pagina): (() => Pagina) =>
  () => (usuarioAtual()?.tipo === 'admin' ? pagina() : semAcesso());

/**
 * Desenha o carregamento, depois os dados ou a falha da API.
 * `continua` evita que uma resposta antiga sobrescreva uma busca mais nova.
 */
async function carregar<T>(
  area: HTMLElement,
  enquanto: string,
  padrao: string,
  buscar: () => Promise<T>,
  desenhar: (dados: T) => HTMLElement,
  continua: () => boolean = () => true,
): Promise<void> {
  await carregarSecao<T>({
    chave: `operacao:${enquanto}`,
    ttlMs: 15_000,
    signal: sinalSessao(),
    buscar: () => buscar(),
    aoCarregar: () => {
      if (!continua()) return;
      area.replaceChildren(esqueleto(enquanto, h('div', { class: 'col' }, esqueletoCards(3), esqueletoTabela(5, 4))));
    },
    desenhar: (dados, atualizando) => {
      if (!continua()) return;
      area.replaceChildren(
        ...(atualizando ? [h('span', { class: 'small muted', role: 'status' }, 'Atualizando…')] : []),
        desenhar(dados),
      );
    },
    aoErro: (mensagem, repetir) => {
      if (!continua()) return;
      area.replaceChildren(h('div', { class: 'card empty' },
        icon('alert', 28),
        h('span', { class: 'bold' }, 'Não foi possível carregar os dados'),
        h('span', { class: 'small' }, mensagem),
        btn('Tentar novamente', repetir, { ico: 'refresh' })));
    },
    erroPadrao: padrao,
  });
}

const cartaoNumero = (rotulo: string, valor: string, detalhe: string): HTMLElement =>
  h('div', { class: 'card stat' },
    h('span', { class: 'small muted' }, rotulo),
    h('span', { class: 'v' }, valor),
    h('span', { class: 'small muted' }, detalhe));

/** Controles de paginação para as listas paginadas da API. */
function paginacao(total: number, pagina: number, irPara: (pagina: number) => void): HTMLElement {
  const paginas = Math.max(1, Math.ceil(total / TAMANHO_PAGINA));
  return h('div', { class: 'row', style: 'justify-content:space-between;align-items:center' },
    h('span', { class: 'small muted' },
      `${numero(total)} registro(s) · página ${numero(pagina)} de ${numero(paginas)}`),
    h('div', { class: 'row' },
      btn('Anterior', () => irPara(pagina - 1), { ico: 'back', disabled: pagina <= 1 }),
      btn('Próxima', () => irPara(pagina + 1), { ico: 'chevron', disabled: pagina >= paginas })));
}

// ---------------------------------------------------------------- estatísticas
const COLUNAS_STATUS: Col[] = [
  { rotulo: 'Etapa', cls: 'c' },
  { rotulo: 'Status legado', cls: 'c-sm' },
  { rotulo: 'Entregas', cls: 'c-sm', align: 'right' },
];

const COLUNAS_RECENTES: Col[] = [
  { rotulo: 'Envio', cls: 'c-sm' },
  { rotulo: 'Autor', cls: 'c' },
  { rotulo: 'Exercício', cls: 'c-lg' },
  { rotulo: 'Turma', cls: 'c-sm' },
  { rotulo: 'Quando', cls: 'c-md' },
  { rotulo: 'Etapa', cls: 'c-md' },
  { rotulo: 'Nota', cls: 'c-sm', align: 'right' },
];

const COLUNAS_PAPEIS: Col[] = [
  { rotulo: 'Papel global', cls: 'c' },
  { rotulo: 'Contas', cls: 'c-sm', align: 'right' },
];

function desenharEstatisticas(dados: Estatisticas): HTMLElement {
  const status = [...dados.submissions.by_status].sort((a, b) => b.count - a.count);
  const papeis = [...dados.users.by_type].sort((a, b) => a.type - b.type);
  const linhasRecentes = dados.submissions.recent.map((item) => {
    const etapa = etapaDaEntrega(item.status);
    return h('a', { class: 't-row', href: `#/submissao/${item.id}` },
      celula('c-sm bold', `#${item.id}`),
      celula('c stack', h('span', { style: 'overflow-wrap:anywhere' }, item.user_email_id)),
      celula('c-lg stack', [
        h('span', null, item.exercise_title),
        h('span', { class: 'small muted' }, `Exercício #${item.exercise_id}`),
      ]),
      celula('c-sm', `#${item.offering_id}`),
      celula('c-md small', [dataHora(item.commit_time), h('br'), h('span', { class: 'muted' }, ha(item.commit_time))]),
      celula('c-md', pill(etapa.texto, etapa.tom, true)),
      celula('c-sm bold', notaDaEntrega(item.score), 'right'));
  });
  return h('div', { class: 'col', style: 'gap:18px' },
    h('div', { class: 'stats' },
      cartaoNumero('Contas', numero(dados.users.total), `${numero(dados.users.confirmed)} confirmada(s)`),
      cartaoNumero('Administradores', numero(dados.users.administrators), 'papéis 3 e 4 confirmados'),
      cartaoNumero('Turmas', numero(dados.offerings.total), `${numero(dados.offerings.active)} ativa(s) hoje`),
      cartaoNumero('Exercícios', numero(dados.exercises.total), `${numero(dados.exercises.open)} aberto(s)`),
      cartaoNumero('Entregas', numero(dados.submissions.total), `${numero(dados.submissions.last_24h)} nas últimas 24 h`),
      cartaoNumero('Entregas em 7 dias', numero(dados.submissions.last_7d), 'inclui as das últimas 24 h'),
      cartaoNumero('Logs de auditoria', numero(dados.logs.total), `${numero(dados.logs.last_24h)} nas últimas 24 h`),
      cartaoNumero('E-mails registrados', numero(dados.mail.total), `${numero(dados.mail.opened)} aberto(s)`)),
    h('div', { class: 'grid' },
      card('Entregas por etapa',
        tabela(COLUNAS_STATUS, status.map((item): HTMLElement => {
          const etapa = etapaDaEntrega(item.status);
          return h('div', { class: 't-row' },
            celula('c', pill(etapa.texto, etapa.tom, true)),
            celula('c-sm', `#${item.status}`),
            celula('c-sm bold', numero(item.count), 'right'));
        }), 'Nenhuma entrega registrada nesta instalação.')),
      card('Contas por papel',
        tabela(COLUNAS_PAPEIS, papeis.map((item) => h('div', { class: 't-row' },
          celula('c', rotuloPapel(item.type)),
          celula('c-sm bold', numero(item.count), 'right'))),
        'Nenhuma conta cadastrada.'))),
    card('Entregas recentes',
      tabela(COLUNAS_RECENTES, linhasRecentes,
        'Nenhuma entrega registrada nesta instalação.',
        h('span', { class: 'small muted' }, 'As 20 mais recentes por horário de envio.'))));
}

const secaoEstatisticas = (): HTMLElement => {
  const area = h('div');
  const abrir = (): void => {
    void carregar(area, 'Carregando estatísticas…', 'Não foi possível carregar as estatísticas.',
      listarEstatisticas, desenharEstatisticas);
  };
  abrir();
  return h('div', { class: 'col', style: 'gap:18px' },
    h('div', { class: 'row', style: 'justify-content:space-between;align-items:center' },
      h('h2', { class: 'bold' }, 'Estatísticas da instalação'),
      btn('Atualizar', abrir, { ico: 'refresh' })),
    area);
};

// ---------------------------------------------------------------- logs de auditoria
const COLUNAS_LOGS: Col[] = [
  { rotulo: 'Quando', cls: 'c-md' },
  { rotulo: 'Usuário', cls: 'c' },
  { rotulo: 'IP', cls: 'c-sm' },
  { rotulo: 'Ação', cls: 'c-lg' },
];

const secaoLogs = (): HTMLElement => {
  const area = h('div');
  const usuario = campo({ id: 'op-logs-usuario', rotulo: 'Usuário', placeholder: 'Trecho do e-mail' });
  const acao = campo({ id: 'op-logs-acao', rotulo: 'Ação', placeholder: 'Trecho da ação' });
  usuario.input.maxLength = 255;
  acao.input.maxLength = 255;
  let pagina = 1;
  let versao = 0;
  const abrir = (): void => {
    const minha = ++versao;
    void carregar(area, 'Carregando logs…', 'Não foi possível carregar os logs de auditoria.',
      () => listarLogs(usuario.input.value, acao.input.value, pagina),
      (dados) => desenharLogs(dados, pagina, (destino) => { pagina = destino; abrir(); }),
      () => minha === versao);
  };
  const aplicar = (): void => { pagina = 1; abrir(); };
  const limpar = (): void => {
    usuario.input.value = '';
    acao.input.value = '';
    aplicar();
  };
  for (const entrada of [usuario.input, acao.input]) {
    entrada.addEventListener('keydown', (evento) => {
      if (evento.key === 'Enter') aplicar();
    });
  }
  abrir();
  return card('Logs de auditoria',
    h('div', { class: 'col' },
      h('div', { class: 'row', style: 'align-items:end;flex-wrap:wrap' },
        usuario.raiz,
        acao.raiz,
        h('div', { class: 'row' },
          btn('Filtrar', aplicar, { tipo: 'primary', ico: 'search' }),
          btn('Limpar', limpar, { ico: 'x' }))),
      area));
};

function desenharLogs(
  dados: Paginado<LogAuditoria>,
  pagina: number,
  irPara: (pagina: number) => void,
): HTMLElement {
  const linhas = dados.results.map((item) => h('div', { class: 't-row' },
    celula('c-md small', [dataHora(item.datetime), h('br'), h('span', { class: 'muted' }, ha(item.datetime))]),
    celula('c stack', h('span', { style: 'overflow-wrap:anywhere' }, item.user_email)),
    celula('c-sm', item.ip || '—'),
    celula('c-lg', item.action)));
  return h('div', { class: 'col' },
    tabela(COLUNAS_LOGS, linhas,
      'Nenhum log corresponde aos filtros. A auditoria é gravada pelo sistema legado.',
      h('span', { class: 'small muted' },
        'Filtros por trecho de e-mail e de ação. Mais recentes primeiro.')),
    paginacao(dados.count, pagina, irPara));
}

// ---------------------------------------------------------------- histórico de e-mails
const COLUNAS_EMAILS: Col[] = [
  { rotulo: 'Destinatário', cls: 'c' },
  { rotulo: 'Assunto', cls: 'c-lg' },
  { rotulo: 'Enviado', cls: 'c-md' },
  { rotulo: 'Abertura', cls: 'c-md' },
];

const secaoEmails = (): HTMLElement => {
  const area = h('div');
  const destinatario = campo({ id: 'op-mail-destinatario', rotulo: 'Destinatário', placeholder: 'Trecho do e-mail' });
  destinatario.input.maxLength = 255;
  const aberto = seletor('op-mail-aberto', 'Abertura', [
    ['', 'Todos'],
    ['1', 'Abertos'],
    ['0', 'Não abertos'],
  ]);
  let pagina = 1;
  let versao = 0;
  const abrir = (): void => {
    const minha = ++versao;
    void carregar(area, 'Carregando e-mails…', 'Não foi possível carregar o histórico de e-mails.',
      () => listarEmails(destinatario.input.value, aberto.sel.value, pagina),
      (dados) => desenharEmails(dados, pagina, (destino) => { pagina = destino; abrir(); }),
      () => minha === versao);
  };
  const aplicar = (): void => { pagina = 1; abrir(); };
  const limpar = (): void => {
    destinatario.input.value = '';
    aberto.sel.value = '';
    aplicar();
  };
  destinatario.input.addEventListener('keydown', (evento) => {
    if (evento.key === 'Enter') aplicar();
  });
  aberto.sel.addEventListener('change', aplicar);
  abrir();
  return card('Histórico de e-mails',
    h('div', { class: 'col' },
      msg('info', 'Histórico somente leitura. Esta tela não envia e-mail nem altera registros. '
        + 'O corpo da mensagem e o hash de abertura não são expostos pela API; '
        + 'destinatário, assunto e aberturas vêm da tabela legada mail_logs.'),
      h('div', { class: 'row', style: 'align-items:end;flex-wrap:wrap' },
        destinatario.raiz,
        aberto.raiz,
        h('div', { class: 'row' },
          btn('Filtrar', aplicar, { tipo: 'primary', ico: 'search' }),
          btn('Limpar', limpar, { ico: 'x' }))),
      area));
};

function desenharEmails(
  dados: Paginado<LogEmail>,
  pagina: number,
  irPara: (pagina: number) => void,
): HTMLElement {
  const linhas = dados.results.map((item) => {
    const aberturas = item.opened ?? 0;
    return h('div', { class: 't-row' },
      celula('c stack', h('span', { style: 'overflow-wrap:anywhere' }, item.sent_to || '—')),
      celula('c-lg', item.subject || '—'),
      celula('c-md small', [quando(item.sent_date), item.sent_date ? h('br') : null,
        item.sent_date ? h('span', { class: 'muted' }, ha(item.sent_date)) : null]),
      celula('c-md stack', [
        aberturas > 0 ? pill(`Aberto ${numero(aberturas)}×`, 'ok', true) : pill('Não aberto', 'warn', true),
        item.first_opened_time ? h('span', { class: 'small muted' }, `1ª abertura ${dataHora(item.first_opened_time)}`) : null,
      ]));
  });
  return h('div', { class: 'col' },
    tabela(COLUNAS_EMAILS, linhas,
      'Nenhum e-mail registrado para os filtros escolhidos.',
      h('span', { class: 'small muted' },
        'Mais recentes primeiro. O corpo da mensagem não é exibido.')),
    paginacao(dados.count, pagina, irPara));
}

// ---------------------------------------------------------------- rota
rota('/admin/operacao', soAdmin(() => ({
  titulo: 'Operação',
  sub: 'Estatísticas, auditoria e histórico de e-mails (somente leitura)',
  lateral: ADMIN,
  acoes: linkBtn('Administração', '#/admin', { tipo: 'flat', ico: 'back' }),
  corpo: h('div', { class: 'col', style: 'gap:18px' },
    msg('info', 'Números agregados e consultas paginadas da instalação. '
      + 'Logs e e-mails são histórico somente leitura; esta área não envia mensagens, '
      + 'não altera registros e não expõe credenciais.'),
    secaoEstatisticas(),
    secaoLogs(),
    secaoEmails()),
})));
