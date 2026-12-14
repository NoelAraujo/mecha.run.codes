// Suporte do piloto: FAQ pública, tickets do aluno e administração de FAQ,
// tickets e avisos. Contratos em backend/apps/core/support.py e
// backend/config/urls.py; toda leitura e escrita passa pela API real.
//
// Integração pendente no checkout principal: importar './pages/suporte' em
// src/main.ts e acrescentar os links ao layout. Este MVP não altera main.ts,
// layout.ts nem real-data.ts.
import { rota, sinalSessao } from '../router';
import { carregarSecao } from '../section-loader';
import type { Pagina } from '../router';
import { usuarioAtual } from '../store';
import { api } from '../real-data';
import { btn, card, celula, check, campo, confirmar, dialogo, esqueleto, esqueletoTabela, h, icon, linkBtn, msg, pill, seletor, tabela, toast } from '../ui';
import type { Col } from '../ui';
import { dataHora } from '../util';

const ADMIN = { tipo: 'admin' as const };
const LIMITE_LISTA = 500;

// ---------------------------------------------------------------- tipos e cliente da API
interface Faq {
  id: number;
  title: string;
  text: string;
  tags: string;
}

interface Ticket {
  id: number;
  users_email: string;
  datetime: string;
  type: number;
  type_name: string;
  status: number;
  status_name: string;
  solved: boolean | null;
  priority: number;
  priority_name: string;
  message: string;
}

interface Aviso {
  id: number;
  type: number;
  offering_id: number | null;
  recipients: number;
  user_email: string;
  valid: string;
  title: string;
  message: string;
}

interface OfertaResumo {
  id: number;
  course_id: number;
  year: number;
  term: number;
  classroom: string | null;
}

interface EntradaFaq {
  title: string;
  text: string;
  tags: string;
}

interface EntradaTicket {
  type: number;
  priority: number;
  message: string;
}

interface EntradaAviso {
  type: number;
  recipients: number;
  offering_id: number | null;
  valid: string;
  title: string;
  message: string;
}

const TIPOS_TICKET: [string, string][] = [
  ['0', 'Bug'], ['1', 'Problema'], ['2', 'Sugestão'], ['3', 'Pedido'],
];
const PRIORIDADES: [string, string][] = [
  ['0', 'Muito alta'], ['1', 'Alta'], ['2', 'Normal'], ['3', 'Baixa'], ['4', 'Muito baixa'],
];
const STATUS_TICKET: [string, string][] = [['0', 'Aberto'], ['1', 'Fechado']];
const TIPOS_AVISO: [string, string][] = [
  ['0', 'Aviso (amarelo)'], ['1', 'Perigo (vermelho)'], ['2', 'Informação (azul)'], ['3', 'Sucesso (verde)'],
];
const DESTINATARIOS: [string, string][] = [
  ['0', 'Alunos'], ['1', 'Monitores'], ['2', 'Professores'],
];

const rotulo = (opcoes: [string, string][], valor: number): string =>
  opcoes.find(([chave]) => Number(chave) === valor)?.[1] ?? String(valor);

const dataDaValidade = (iso: string): string => {
  const [ano, mes, diaStr] = iso.split('-');
  return ano && mes && diaStr ? `${diaStr}/${mes}/${ano}` : iso;
};

const tomDoAviso = (tipo: number): '' | 'ok' | 'err' | 'warn' | 'info' =>
  tipo === 0 ? 'warn' : tipo === 1 ? 'err' : tipo === 2 ? 'info' : 'ok';

const tomDaPrioridade = (prioridade: number): '' | 'ok' | 'err' | 'warn' | 'info' =>
  prioridade <= 1 ? 'err' : prioridade === 2 ? 'warn' : 'info';

interface ErroApi extends Error {
  status?: number;
}

/** Mesma tradução de erros usada nas telas administrativas existentes. */
function mensagemDeErro(erro: unknown, padrao: string): string {
  const status = typeof erro === 'object' && erro !== null
    ? Number((erro as ErroApi).status ?? 0)
    : 0;
  if (status === 401) return 'A sessão expirou. Entre novamente para continuar.';
  if (status === 403) return 'Sua conta não tem permissão para esta operação.';
  if (status === 404) return 'O registro não foi encontrado. Ele pode ter sido removido.';
  const texto = erro instanceof Error ? erro.message.trim() : '';
  return texto && texto !== 'Failed to fetch' ? texto : padrao;
}

const listarFaq = async (busca = ''): Promise<Faq[]> => {
  const termo = busca.trim();
  const parametros = termo ? `?search=${encodeURIComponent(termo)}` : '';
  return await api(`/faq${parametros}`) as Faq[];
};
const criarFaq = async (dados: EntradaFaq): Promise<Faq> =>
  await api('/faq', { method: 'POST', body: JSON.stringify(dados) }) as Faq;
const atualizarFaq = async (id: number, dados: Partial<EntradaFaq>): Promise<Faq> =>
  await api(`/faq/${id}`, { method: 'PATCH', body: JSON.stringify(dados) }) as Faq;
const excluirFaq = async (id: number): Promise<void> => {
  await api(`/faq/${id}`, { method: 'DELETE' });
};

const listarTickets = async (): Promise<Ticket[]> => await api('/tickets') as Ticket[];
const criarTicket = async (dados: EntradaTicket): Promise<Ticket> =>
  await api('/tickets', { method: 'POST', body: JSON.stringify(dados) }) as Ticket;
const atualizarTicket = async (id: number, dados: Partial<EntradaTicket> & { status?: number; solved?: boolean }): Promise<Ticket> =>
  await api(`/tickets/${id}`, { method: 'PATCH', body: JSON.stringify(dados) }) as Ticket;
const fecharTicket = async (id: number): Promise<Ticket> =>
  await api(`/tickets/${id}/close`, { method: 'POST' }) as Ticket;
const resolverTicket = async (id: number): Promise<Ticket> =>
  await api(`/tickets/${id}/solve`, { method: 'POST' }) as Ticket;

const listarAvisos = async (): Promise<Aviso[]> => await api('/alerts') as Aviso[];
const criarAviso = async (dados: EntradaAviso): Promise<Aviso> =>
  await api('/alerts', { method: 'POST', body: JSON.stringify(dados) }) as Aviso;
const atualizarAviso = async (id: number, dados: Partial<EntradaAviso>): Promise<Aviso> =>
  await api(`/alerts/${id}`, { method: 'PATCH', body: JSON.stringify(dados) }) as Aviso;
const excluirAviso = async (id: number): Promise<void> => {
  await api(`/alerts/${id}`, { method: 'DELETE' });
};

const listarOfertas = async (): Promise<OfertaResumo[]> => await api('/offerings') as OfertaResumo[];
const rotuloOferta = (oferta: OfertaResumo): string =>
  `#${oferta.id} · ${oferta.year}/${oferta.term}${oferta.classroom ? ` · ${oferta.classroom}` : ''}`;

// ---------------------------------------------------------------- utilidades de tela
async function carregarArea<T>(
  area: HTMLElement,
  enquanto: string,
  padrao: string,
  buscar: () => Promise<T>,
  desenhar: (dados: T) => HTMLElement,
): Promise<void> {
  await carregarSecao<T>({
    chave: `suporte:${enquanto}`,
    ttlMs: 15_000,
    signal: sinalSessao(),
    buscar: () => buscar(),
    aoCarregar: () => {
      area.replaceChildren(esqueleto(enquanto, h('div', { class: 'card card-pad' }, esqueletoTabela(5, 3))));
    },
    desenhar: (dados, atualizando) => {
      area.replaceChildren(
        ...(atualizando ? [h('span', { class: 'small muted', role: 'status' }, 'Atualizando…')] : []),
        desenhar(dados),
      );
    },
    aoErro: (mensagem, repetir) => {
      area.replaceChildren(h('div', { class: 'card empty' },
        icon('alert', 28),
        h('span', { class: 'bold' }, 'Não foi possível carregar os dados'),
        h('span', { class: 'small' }, mensagem),
        btn('Tentar novamente', repetir, { ico: 'refresh' })));
    },
    erroPadrao: padrao,
  });
}

function semAcesso(): Pagina {
  return {
    titulo: 'Área de administração',
    lateral: ADMIN,
    corpo: h('div', { class: 'card empty' },
      icon('shield', 28),
      h('strong', null, 'Área restrita a administradores'),
      h('span', { class: 'small' }, 'Sua conta não tem o papel de administrador nesta instalação.'),
      linkBtn('Voltar ao início', '#/')),
  };
}

/** Rotas /admin/* recusam quem não tem o papel global de administrador. */
const soAdmin = (pagina: () => Pagina): (() => Pagina) =>
  () => (usuarioAtual()?.tipo === 'admin' ? pagina() : semAcesso());

function areaTexto(id: string, textoRotulo: string, valor: string, dica?: string): { raiz: HTMLElement; input: HTMLTextAreaElement } {
  const input = h('textarea', { id, class: 'input', rows: '7' }, valor);
  const raiz = h('div', { class: 'field' },
    h('label', { for: id }, textoRotulo),
    input,
    dica ? h('span', { id: `${id}-d`, class: 'hint' }, dica) : null);
  return { raiz, input };
}

function exibirErro(area: HTMLElement, falha: unknown, padrao: string): void {
  area.replaceChildren(msg('err', mensagemDeErro(falha, padrao)));
}

// ---------------------------------------------------------------- FAQ (público)
function cartaoPergunta(item: Faq, admin: boolean, recarregar: () => void): HTMLElement {
  const tags = item.tags.split(',').map((tag) => tag.trim()).filter(Boolean);
  return card(item.title, h('div', { class: 'col', style: 'gap:10px' },
    tags.length ? h('div', { class: 'row', style: 'gap:6px;flex-wrap:wrap' }, tags.map((tag) => pill(tag, 'info'))) : null,
    h('div', { class: 'small', style: 'white-space:pre-wrap' }, item.text)),
  admin ? h('div', { class: 'row' },
    btn('Editar', () => abrirFaq(item, recarregar), { ico: 'edit' }),
    btn('Excluir', () => confirmarExclusaoFaq(item, recarregar), { ico: 'trash', tipo: 'danger' })) : null);
}

rota('/faq', () => {
  const admin = usuarioAtual()?.tipo === 'admin';
  const area = h('div');
  const busca = h('input', {
    id: 'faq-busca', class: 'input', type: 'search',
    placeholder: 'Buscar por título, texto ou tag', 'aria-label': 'Buscar na FAQ',
    style: 'flex:1 1 240px;max-width:420px',
  });
  busca.maxLength = 350;
  const abrir = (): void => {
    void carregarArea(area, 'Carregando perguntas…', 'Não foi possível carregar a FAQ.',
      () => listarFaq(busca.value),
      (lista) => lista.length
        ? h('div', { class: 'col', style: 'gap:12px' }, lista.map((item) => cartaoPergunta(item, false, abrir)))
        : h('div', { class: 'card empty' }, 'Nenhuma pergunta encontrada.'));
  };
  busca.addEventListener('keydown', (evento) => {
    if (evento.key === 'Enter') abrir();
  });
  abrir();
  return {
    titulo: 'Perguntas frequentes',
    sub: 'Respostas para as dúvidas mais comuns sobre o mecha.run.codes',
    lateral: { tipo: 'geral' as const },
    acoes: admin ? linkBtn('Gerenciar FAQ', '#/admin/faq', { ico: 'edit' }) : null,
    corpo: h('div', { class: 'col', style: 'gap:16px' },
      h('div', { class: 'row' }, busca, btn('Buscar', abrir, { ico: 'search' })),
      admin ? msg('info', h('span', null, 'Você é administrador. ', h('a', { href: '#/admin/faq' }, 'Crie, edite ou exclua perguntas'))) : null,
      area),
  };
});

// ---------------------------------------------------------------- FAQ (admin)
function abrirFaq(item: Faq | null, recarregar: () => void): void {
  const titulo = campo({ id: 'faq-titulo', rotulo: 'Título', valor: item?.title ?? '', obrigatorio: true });
  titulo.input.maxLength = 350;
  const tags = campo({ id: 'faq-tags', rotulo: 'Tags', valor: item?.tags ?? '', dica: 'Separe por vírgulas. Até 350 caracteres.' });
  tags.input.maxLength = 350;
  const texto = areaTexto('faq-texto', 'Texto', item?.text ?? '', 'Aceita parágrafos e blocos de código.');
  const erro = h('div');
  const salvar = async (fechar: () => void): Promise<void> => {
    const dados: EntradaFaq = {
      title: titulo.input.value.trim(),
      text: texto.input.value.trim(),
      tags: tags.input.value.trim(),
    };
    if (!dados.title || !dados.text) {
      erro.replaceChildren(msg('err', 'Informe o título e o texto da pergunta.'));
      (dados.title ? texto.input : titulo.input).focus();
      return;
    }
    try {
      if (item) await atualizarFaq(item.id, dados);
      else await criarFaq(dados);
      fechar();
      toast(item ? 'Pergunta atualizada.' : 'Pergunta criada.');
      recarregar();
    } catch (falha) {
      exibirErro(erro, falha, 'Não foi possível salvar a pergunta.');
    }
  };
  dialogo(item ? 'Editar pergunta' : 'Nova pergunta', [
    erro, titulo.raiz, tags.raiz, texto.raiz,
  ], (fechar) => [
    btn('Cancelar', fechar),
    btn(item ? 'Salvar' : 'Criar pergunta', () => { void salvar(fechar); }, { tipo: 'primary' }),
  ]);
}

function confirmarExclusaoFaq(item: Faq, recarregar: () => void): void {
  confirmar('Excluir pergunta', `Excluir “${item.title}”? Esta ação não pode ser desfeita.`, 'Excluir', () => {
    void excluirFaq(item.id).then(() => {
      toast('Pergunta excluída.');
      recarregar();
    }).catch((falha) => toast(mensagemDeErro(falha, 'Não foi possível excluir a pergunta.')));
  }, true);
}

function desenharFaqAdmin(lista: Faq[], recarregar: () => void): HTMLElement {
  const colunas: Col[] = [
    { rotulo: 'Pergunta', cls: 'c-xl' },
    { rotulo: 'Tags', cls: 'c-lg' },
    { rotulo: 'Texto', cls: 'c-md' },
    { rotulo: '', cls: 'c-md', align: 'right' },
  ];
  const linhas = lista.map((item) => h('div', { class: 't-row' },
    celula('c-xl stack', [
      h('span', { class: 'bold' }, item.title),
      h('span', { class: 'small muted' }, `#${item.id}`),
    ]),
    celula('c-lg small', item.tags || '—'),
    celula('c-md small', item.text.length > 90 ? `${item.text.slice(0, 90)}…` : item.text),
    celula('c-md right', h('div', { class: 'row', style: 'justify-content:flex-end' },
      btn('Editar', () => abrirFaq(item, recarregar), { ico: 'edit', titulo: `Editar ${item.title}` }),
      btn('Excluir', () => confirmarExclusaoFaq(item, recarregar), { ico: 'trash', tipo: 'danger', titulo: `Excluir ${item.title}` })))));
  return card(null, tabela(colunas, linhas, 'Nenhuma pergunta cadastrada.',
    h('span', null, `${linhas.length} pergunta(s) · limite de ${LIMITE_LISTA} por consulta`)), null, false);
}

rota('/admin/faq', soAdmin(() => {
  const area = h('div');
  const abrir = (): void => {
    void carregarArea(area, 'Carregando perguntas…', 'Não foi possível carregar a FAQ.',
      () => listarFaq(), (lista) => desenharFaqAdmin(lista, abrir));
  };
  abrir();
  return {
    titulo: 'FAQ',
    sub: 'Perguntas frequentes publicadas na instalação',
    lateral: ADMIN,
    acoes: h('div', { class: 'row' },
      linkBtn('Ver FAQ pública', '#/faq', { ico: 'help' }),
      btn('Nova pergunta', () => abrirFaq(null, abrir), { tipo: 'primary', ico: 'plus' })),
    corpo: h('div', { class: 'col', style: 'gap:14px' },
      msg('info', 'FAQ é pública para leitura. Apenas administradores criam, editam e excluem perguntas.'),
      h('div', { class: 'row' },
        linkBtn('Tickets', '#/admin/tickets', { ico: 'mail' }),
        linkBtn('Avisos', '#/admin/avisos', { ico: 'alert' })),
      area),
  };
}));

// ---------------------------------------------------------------- tickets (aluno)
function verTicket(ticket: Ticket): void {
  dialogo(`Ticket #${ticket.id}`, h('div', { class: 'col' },
    h('div', { class: 'row' },
      pill(ticket.type_name, 'info'),
      pill(ticket.priority_name, tomDaPrioridade(ticket.priority)),
      ticket.status === 0 ? pill('Aberto', 'warn', true) : pill('Fechado', 'ok', true),
      ticket.solved ? pill('Resolvido', 'ok', true) : pill('Pendente', 'warn', true)),
    h('span', { class: 'small muted' }, `Aberto em ${dataHora(ticket.datetime)}`),
    h('div', { class: 'desc', style: 'white-space:pre-wrap' }, ticket.message)),
  (fechar) => [btn('Fechar', fechar)]);
}

function linhaTicketAluno(ticket: Ticket): HTMLElement {
  const previa = ticket.message.length > 120 ? `${ticket.message.slice(0, 120)}…` : ticket.message;
  return h('div', { class: 't-row' },
    celula('c-sm bold', `#${ticket.id}`),
    celula('c stack', [
      h('span', null, ticket.type_name),
      h('span', { class: 'small muted' }, ticket.priority_name),
    ]),
    celula('c-md small', dataHora(ticket.datetime)),
    celula('c-md', ticket.status === 0 ? pill('Aberto', 'warn', true) : pill('Fechado', 'ok', true)),
    celula('c-sm', ticket.solved ? pill('Resolvido', 'ok', true) : pill('Pendente', 'warn', true)),
    celula('c-lg small', [h('span', { title: ticket.message }, previa)]),
    celula('c-sm right', btn('Ver', () => verTicket(ticket), { ico: 'mail', titulo: `Ver ticket #${ticket.id}` })));
}

rota('/suporte', () => {
  const usuario = usuarioAtual();
  const admin = usuario?.tipo === 'admin';
  const area = h('div');
  const tipo = seletor('ticket-tipo', 'Tipo', TIPOS_TICKET, '0');
  const prioridade = seletor('ticket-prioridade', 'Prioridade', PRIORIDADES, '2');
  const mensagem = areaTexto('ticket-mensagem', 'Mensagem', '', 'Descreva o problema, o exercício e o que você já tentou.');
  const erro = h('div');
  const botao = btn('Abrir ticket', () => { void enviar(); }, { tipo: 'primary', ico: 'mail' });
  const abrir = (): void => {
    void carregarArea(area, 'Carregando tickets…', 'Não foi possível carregar seus tickets.',
      listarTickets, (lista) => card(null,
        tabela([
          { rotulo: 'Ticket', cls: 'c-sm' },
          { rotulo: 'Tipo', cls: 'c' },
          { rotulo: 'Data', cls: 'c-md' },
          { rotulo: 'Status', cls: 'c-md' },
          { rotulo: 'Resolvido', cls: 'c-sm' },
          { rotulo: 'Mensagem', cls: 'c-lg' },
          { rotulo: '', cls: 'c-sm', align: 'right' },
        ], lista.map(linhaTicketAluno), 'Você ainda não abriu nenhum ticket.',
        h('span', null, `${lista.length} ticket(s) · até ${LIMITE_LISTA} por consulta`)), null, false));
  };
  const enviar = async (): Promise<void> => {
    const texto = mensagem.input.value.trim();
    if (!texto) {
      erro.replaceChildren(msg('err', 'Descreva o problema antes de abrir o ticket.'));
      mensagem.input.focus();
      return;
    }
    botao.disabled = true;
    erro.replaceChildren();
    try {
      await criarTicket({
        type: Number(tipo.sel.value),
        priority: Number(prioridade.sel.value),
        message: texto,
      });
      mensagem.input.value = '';
      toast('Ticket enviado. A equipe responderá por aqui.');
      abrir();
    } catch (falha) {
      exibirErro(erro, falha, 'Não foi possível abrir o ticket.');
    } finally {
      botao.disabled = false;
    }
  };
  abrir();
  return {
    titulo: 'Suporte',
    sub: admin ? 'Visão do administrador: todos os tickets da instalação' : 'Abra um ticket e acompanhe as respostas',
    lateral: { tipo: 'geral' as const },
    acoes: admin ? linkBtn('Administrar tickets', '#/admin/tickets', { ico: 'edit' }) : null,
    corpo: h('div', { class: 'col', style: 'gap:18px' },
      admin
        ? msg('info', h('span', null, 'Como administrador, você vê todos os tickets. ', h('a', { href: '#/admin/tickets' }, 'Abra a administração de tickets'), ' para responder, fechar ou resolver.'))
        : msg('info', 'O ticket fica vinculado à sua conta. A resposta da equipe aparece no mesmo registro.'),
      card('Abrir novo ticket', h('div', { class: 'col' },
        erro,
        h('div', { class: 'row' }, tipo.raiz, prioridade.raiz),
        mensagem.raiz,
        h('div', { class: 'row' }, botao))),
      admin ? h('div', { class: 'row' },
        linkBtn('FAQ', '#/admin/faq', { ico: 'help' }),
        linkBtn('Avisos', '#/admin/avisos', { ico: 'alert' })) : null,
      h('h2', null, admin ? 'Todos os tickets' : 'Meus tickets'),
      area),
  };
});

// ---------------------------------------------------------------- tickets (admin)
function editarTicket(ticket: Ticket, recarregar: () => void): void {
  const tipo = seletor('ticket-admin-tipo', 'Tipo', TIPOS_TICKET, String(ticket.type));
  const prioridade = seletor('ticket-admin-prioridade', 'Prioridade', PRIORIDADES, String(ticket.priority));
  const status = seletor('ticket-admin-status', 'Status', STATUS_TICKET, String(ticket.status));
  const resolvido = check('Ticket resolvido', ticket.solved === true);
  const mensagem = areaTexto('ticket-admin-mensagem', 'Mensagem / resposta', ticket.message,
    'A tabela legada tem um único campo de texto: a resposta substitui a mensagem atual.');
  const erro = h('div');
  const salvar = async (fechar: () => void): Promise<void> => {
    const texto = mensagem.input.value.trim();
    if (!texto) {
      erro.replaceChildren(msg('err', 'A mensagem não pode ficar vazia.'));
      mensagem.input.focus();
      return;
    }
    try {
      await atualizarTicket(ticket.id, {
        type: Number(tipo.sel.value),
        priority: Number(prioridade.sel.value),
        status: Number(status.sel.value),
        solved: resolvido.input.checked,
        message: texto,
      });
      fechar();
      toast('Ticket atualizado.');
      recarregar();
    } catch (falha) {
      exibirErro(erro, falha, 'Não foi possível salvar o ticket.');
    }
  };
  dialogo(`Ticket #${ticket.id} · ${ticket.users_email}`, [
    erro,
    msg('info', `Aberto em ${dataHora(ticket.datetime)}. O texto abaixo é o registro que o aluno vê.`),
    h('div', { class: 'row' }, tipo.raiz, prioridade.raiz),
    h('div', { class: 'row' }, status.raiz, resolvido.raiz),
    mensagem.raiz,
  ], (fechar) => [
    btn('Cancelar', fechar),
    btn('Salvar ticket', () => { void salvar(fechar); }, { tipo: 'primary' }),
  ]);
}

function acaoTicket(ticket: Ticket, acao: 'close' | 'solve', recarregar: () => void): void {
  const executar = acao === 'close' ? fecharTicket : resolverTicket;
  void executar(ticket.id).then(() => {
    toast(acao === 'close' ? 'Ticket fechado.' : 'Ticket marcado como resolvido.');
    recarregar();
  }).catch((falha) => toast(mensagemDeErro(falha, 'Não foi possível atualizar o ticket.')));
}

function linhaTicketAdmin(ticket: Ticket, recarregar: () => void): HTMLElement {
  return h('div', { class: 't-row' },
    celula('c-sm bold', `#${ticket.id}`),
    celula('c stack', [
      h('span', { style: 'overflow-wrap:anywhere' }, ticket.users_email),
      h('span', { class: 'small muted' }, dataHora(ticket.datetime)),
    ]),
    celula('c', ticket.type_name),
    celula('c-md', ticket.status === 0 ? pill('Aberto', 'warn', true) : pill('Fechado', 'ok', true)),
    celula('c-sm', ticket.solved ? pill('Resolvido', 'ok', true) : pill('Pendente', 'warn', true)),
    celula('c-md', pill(ticket.priority_name, tomDaPrioridade(ticket.priority))),
    celula('c-lg', h('div', { class: 'row', style: 'flex-wrap:wrap' },
      btn('Abrir', () => editarTicket(ticket, recarregar), { ico: 'edit' }),
      ticket.status === 0 ? btn('Fechar', () => acaoTicket(ticket, 'close', recarregar), { ico: 'x', tipo: 'danger' }) : null,
      ticket.solved ? null : btn('Resolver', () => acaoTicket(ticket, 'solve', recarregar), { ico: 'check' }))));
}

function desenharTicketsAdmin(lista: Ticket[], recarregar: () => void): HTMLElement {
  const colunas: Col[] = [
    { rotulo: 'Ticket', cls: 'c-sm' },
    { rotulo: 'Aluno', cls: 'c' },
    { rotulo: 'Tipo', cls: 'c-sm' },
    { rotulo: 'Status', cls: 'c-sm' },
    { rotulo: 'Resolvido', cls: 'c-sm' },
    { rotulo: 'Prioridade', cls: 'c-md' },
    { rotulo: 'Ações', cls: 'c-lg' },
  ];
  return card(null, tabela(colunas, lista.map((ticket) => linhaTicketAdmin(ticket, recarregar)),
    'Nenhum ticket aberto.',
    h('span', null, `${lista.length} ticket(s) · abertos primeiro, por prioridade`)), null, false);
}

rota('/admin/tickets', soAdmin(() => {
  const area = h('div');
  const abrir = (): void => {
    void carregarArea(area, 'Carregando tickets…', 'Não foi possível carregar os tickets.',
      listarTickets, (lista) => desenharTicketsAdmin(lista, abrir));
  };
  abrir();
  return {
    titulo: 'Tickets',
    sub: 'Todos os tickets da instalação, abertos primeiro',
    lateral: ADMIN,
    acoes: btn('Atualizar', abrir, { ico: 'refresh' }),
    corpo: h('div', { class: 'col', style: 'gap:14px' },
      msg('info', 'Abrir permite responder e alterar tipo, prioridade, status e resolvido. A tabela legada não tem uma coluna de resposta separada; a resposta é gravada no campo de mensagem do ticket.'),
      h('div', { class: 'row' },
        linkBtn('FAQ', '#/admin/faq', { ico: 'help' }),
        linkBtn('Avisos', '#/admin/avisos', { ico: 'alert' })),
      area),
  };
}));

// ---------------------------------------------------------------- avisos (admin)
function abrirAviso(item: Aviso | null, ofertas: OfertaResumo[], recarregar: () => void): void {
  const tipo = seletor('aviso-tipo', 'Tipo', TIPOS_AVISO, String(item?.type ?? 2));
  const destinatarios = seletor('aviso-destinatarios', 'Destinatários', DESTINATARIOS, String(item?.recipients ?? 0));
  const opcoesOferta: [string, string][] = [
    ['', 'Todas as turmas'],
    ...ofertas.map((oferta): [string, string] => [String(oferta.id), rotuloOferta(oferta)]),
  ];
  if (item?.offering_id != null && !ofertas.some((oferta) => oferta.id === item.offering_id)) {
    opcoesOferta.push([String(item.offering_id), `Turma #${item.offering_id} (não encontrada)`]);
  }
  const oferta = seletor('aviso-oferta', 'Turma', opcoesOferta, item?.offering_id == null ? '' : String(item.offering_id));
  const validade = campo({ id: 'aviso-validade', rotulo: 'Válido até', tipo: 'date', valor: item?.valid ?? '', obrigatorio: true });
  const titulo = campo({ id: 'aviso-titulo', rotulo: 'Título', valor: item?.title ?? '', obrigatorio: true });
  titulo.input.maxLength = 100;
  const mensagem = campo({ id: 'aviso-mensagem', rotulo: 'Mensagem', valor: item?.message ?? '', obrigatorio: true, dica: 'Até 255 caracteres.' });
  mensagem.input.maxLength = 255;
  const erro = h('div');
  const salvar = async (fechar: () => void): Promise<void> => {
    const dados: EntradaAviso = {
      type: Number(tipo.sel.value),
      recipients: Number(destinatarios.sel.value),
      offering_id: oferta.sel.value === '' ? null : Number(oferta.sel.value),
      valid: validade.input.value,
      title: titulo.input.value.trim(),
      message: mensagem.input.value.trim(),
    };
    if (!dados.title || !dados.message || !dados.valid) {
      erro.replaceChildren(msg('err', 'Informe título, mensagem e validade.'));
      return;
    }
    try {
      if (item) await atualizarAviso(item.id, dados);
      else await criarAviso(dados);
      fechar();
      toast(item ? 'Aviso atualizado.' : 'Aviso publicado.');
      recarregar();
    } catch (falha) {
      exibirErro(erro, falha, 'Não foi possível salvar o aviso.');
    }
  };
  dialogo(item ? 'Editar aviso' : 'Novo aviso', [
    erro,
    h('div', { class: 'row' }, tipo.raiz, destinatarios.raiz),
    oferta.raiz,
    validade.raiz,
    titulo.raiz,
    mensagem.raiz,
  ], (fechar) => [
    btn('Cancelar', fechar),
    btn(item ? 'Salvar' : 'Publicar aviso', () => { void salvar(fechar); }, { tipo: 'primary' }),
  ]);
}

function confirmarExclusaoAviso(item: Aviso, recarregar: () => void): void {
  confirmar('Excluir aviso', `Excluir “${item.title}”? Esta ação não pode ser desfeita.`, 'Excluir', () => {
    void excluirAviso(item.id).then(() => {
      toast('Aviso excluído.');
      recarregar();
    }).catch((falha) => toast(mensagemDeErro(falha, 'Não foi possível excluir o aviso.')));
  }, true);
}

function linhaAviso(item: Aviso, ofertas: Map<number, OfertaResumo>, recarregar: () => void): HTMLElement {
  const oferta = item.offering_id == null ? null : ofertas.get(item.offering_id) ?? null;
  return h('div', { class: 't-row' },
    celula('c-xl stack', [
      h('span', { class: 'bold' }, item.title),
      h('span', { class: 'small muted', style: 'overflow-wrap:anywhere' }, item.message),
    ]),
    celula('c', pill(rotulo(TIPOS_AVISO, item.type), tomDoAviso(item.type))),
    celula('c-md small', dataDaValidade(item.valid)),
    celula('c-md', rotulo(DESTINATARIOS, item.recipients)),
    celula('c-lg small', oferta ? rotuloOferta(oferta) : 'Todas as turmas'),
    celula('c-md small', item.user_email),
    celula('c-md right', h('div', { class: 'row', style: 'justify-content:flex-end' },
      btn('Editar', () => abrirAviso(item, [...ofertas.values()], recarregar), { ico: 'edit', titulo: `Editar ${item.title}` }),
      btn('Excluir', () => confirmarExclusaoAviso(item, recarregar), { ico: 'trash', tipo: 'danger', titulo: `Excluir ${item.title}` }))));
}

function desenharAvisos(lista: Aviso[], ofertas: OfertaResumo[], recarregar: () => void): HTMLElement {
  const porId = new Map<number, OfertaResumo>(ofertas.map((oferta): [number, OfertaResumo] => [oferta.id, oferta]));
  const colunas: Col[] = [
    { rotulo: 'Aviso', cls: 'c-xl' },
    { rotulo: 'Tipo', cls: 'c' },
    { rotulo: 'Validade', cls: 'c-md' },
    { rotulo: 'Destinatários', cls: 'c-md' },
    { rotulo: 'Turma', cls: 'c-lg' },
    { rotulo: 'Autor', cls: 'c-md' },
    { rotulo: '', cls: 'c-md', align: 'right' },
  ];
  return card(null, tabela(colunas, lista.map((item) => linhaAviso(item, porId, recarregar)),
    'Nenhum aviso cadastrado.',
    h('span', null, `${lista.length} aviso(s) · inclui avisos vencidos`)), null, false);
}

rota('/admin/avisos', soAdmin(() => {
  const area = h('div');
  const abrir = (): void => {
    void carregarArea(area, 'Carregando avisos…', 'Não foi possível carregar os avisos.',
      async () => {
        const [avisos, ofertas] = await Promise.all([listarAvisos(), listarOfertas()]);
        return { avisos, ofertas };
      },
      (dados) => desenharAvisos(dados.avisos, dados.ofertas, abrir));
  };
  const publicar = (): void => {
    void listarOfertas().then((ofertas) => abrirAviso(null, ofertas, abrir))
      .catch((falha) => toast(mensagemDeErro(falha, 'Não foi possível carregar as turmas.')));
  };
  abrir();
  return {
    titulo: 'Avisos',
    sub: 'Comunicados por tipo, destinatários, turma e validade',
    lateral: ADMIN,
    acoes: h('div', { class: 'row' },
      btn('Atualizar', abrir, { ico: 'refresh' }),
      btn('Novo aviso', publicar, { tipo: 'primary', ico: 'plus' })),
    corpo: h('div', { class: 'col', style: 'gap:14px' },
      msg('info', 'Avisos vencidos continuam visíveis para administradores; usuários autenticados leem apenas os avisos válidos.'),
      h('div', { class: 'row' },
        linkBtn('FAQ', '#/admin/faq', { ico: 'help' }),
        linkBtn('Tickets', '#/admin/tickets', { ico: 'mail' })),
      area),
  };
}));
