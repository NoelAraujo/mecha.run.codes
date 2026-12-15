// Administração acadêmica: visão geral, contas, atividade, instituições e disciplinas.
// Contratos em backend/apps/core/administration.py, backend/apps/core/teaching.py e
// backend/config/urls.py. Toda leitura e escrita passa pela API real; nada aqui é fictício.
import { rota, sinalSessao } from '../router';
import { carregarSecao } from '../section-loader';
import type { Pagina } from '../router';
import { estado, usuarioAtual } from '../store';
import { btn, campo, card, celula, check, dialogo, esqueleto, esqueletoCards, esqueletoTabela, h, icon, linkBtn, msg, pill, seletor, tabela, toast } from '../ui';
import type { Col } from '../ui';
import { dataHora, ha } from '../util';
import {
  PAPEIS, atualizarConta, atualizarDisciplina, atualizarInstituicao, criarDisciplina, criarInstituicao,
  etapaDaEntrega, listarAtividade, listarContas, listarDisciplinas, listarInstituicoes, mensagemDaApi, rotuloPapel,
} from '../admin-api';
import type {
  AtividadeAdmin, ContaAdmin, ContaAtualizacao, DisciplinaAdmin, InstituicaoAdmin, InstituicaoEntrada,
} from '../admin-api';

const ADMIN = { tipo: 'admin' as const };

const NOTA_CONTAS = 'As contas são criadas pelo operador da instalação com o comando create_account. '
  + 'Sem SMTP não há convite por e-mail, por isso esta tela não cria contas.';

const NOTA_SEM_EXCLUSAO = 'A API de administração oferece criação e edição; a exclusão de instituições e '
  + 'disciplinas não está disponível nesta versão.';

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

/** Rotas de administração recusam quem não tem o papel global de administrador. */
const soAdmin = (pagina: () => Pagina): (() => Pagina) =>
  () => (usuarioAtual()?.tipo === 'admin' ? pagina() : semAcesso());

/**
 * Desenha um carregamento, depois os dados ou a falha da API.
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
    chave: `admin:${enquanto}`,
    ttlMs: 15_000,
    signal: sinalSessao(),
    buscar: () => buscar(),
    aoCarregar: () => {
      if (!continua()) return;
      area.replaceChildren(esqueleto(enquanto, h('div', { class: 'col' }, esqueletoCards(4), esqueletoTabela(4, 4))));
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

const numero = (n: number): string => n.toLocaleString('pt-BR');

// ---------------------------------------------------------------- atividade (compartilhado)
const COLUNAS_ATIVIDADE: Col[] = [
  { rotulo: 'Envio', cls: 'c-sm' },
  { rotulo: 'Autor', cls: 'c' },
  { rotulo: 'Exercício', cls: 'c-lg' },
  { rotulo: 'Quando', cls: 'c-md' },
  { rotulo: 'Etapa', cls: 'c-md' },
  { rotulo: 'Nota', cls: 'c-sm', align: 'right' },
];

const notaDaEntrega = (score: string | null): string => {
  if (score == null || score.trim() === '') return '—';
  const valor = Number(score);
  return Number.isFinite(valor) ? valor.toFixed(1).replace('.', ',') : '—';
};

/** Nome da turma e título do exercício vêm do estado já hidratado da API. */
function exercicioDaAtividade(id: number): { titulo: string; turma: string } | null {
  const exercicio = estado.exercicios.find((e) => e.id === String(id));
  if (!exercicio) return null;
  const turma = estado.turmas.find((t) => t.id === exercicio.turmaId);
  return { titulo: exercicio.titulo, turma: turma ? `${turma.codigo} · ${turma.periodo}` : '' };
}

function linhaAtividade(item: AtividadeAdmin): HTMLElement {
  const etapa = etapaDaEntrega(item.status);
  const exercicio = exercicioDaAtividade(item.exercise_id);
  return h('a', { class: 't-row', href: `#/submissao/${item.id}` },
    celula('c-sm bold', `#${item.id}`),
    celula('c stack', [h('span', { style: 'overflow-wrap:anywhere' }, item.user_email_id)]),
    celula('c-lg stack', [
      h('span', null, exercicio?.titulo ?? `Exercício #${item.exercise_id}`),
      exercicio?.turma ? h('span', { class: 'small muted' }, exercicio.turma) : null,
    ]),
    celula('c-md small', [dataHora(item.commit_time), h('br'), h('span', { class: 'muted' }, ha(item.commit_time))]),
    celula('c-md', pill(etapa.texto, etapa.tom, etapa.tom === 'ok')),
    celula('c-sm bold', notaDaEntrega(item.score), 'right'));
}

// ---------------------------------------------------------------- visão geral
interface Resumo {
  contas: ContaAdmin[];
  atividade: AtividadeAdmin[];
  instituicoes: InstituicaoAdmin[];
  disciplinas: DisciplinaAdmin[];
}

const buscarResumo = async (): Promise<Resumo> => {
  const [contas, atividade, instituicoes, disciplinas] = await Promise.all([
    listarContas(), listarAtividade(), listarInstituicoes(), listarDisciplinas(),
  ]);
  return { contas, atividade, instituicoes, disciplinas };
};

const cartaoNumero = (rotulo: string, valor: string, detalhe: string): HTMLElement =>
  h('div', { class: 'card stat' },
    h('span', { class: 'small muted' }, rotulo),
    h('span', { class: 'v' }, valor),
    h('span', { class: 'small muted' }, detalhe));

function desenharResumo(dados: Resumo): HTMLElement {
  const comAcesso = dados.contas.filter((c) => c.type >= 3).length;
  const pendentes = dados.contas.filter((c) => !c.confirmed).length;
  const atalhos: { href: string; icone: string; titulo: string; detalhe: string }[] = [
    { href: '#/admin/usuarios', icone: 'users', titulo: 'Contas', detalhe: `${numero(dados.contas.length)} na listagem · papéis, acesso e instituição` },
    { href: '#/admin/atividade', icone: 'clock', titulo: 'Atividade', detalhe: `${numero(dados.atividade.length)} entrega(s) recente(s)` },
    { href: '#/admin/instituicoes', icone: 'shield', titulo: 'Instituições', detalhe: `${numero(dados.instituicoes.length)} cadastrada(s)` },
    { href: '#/admin/disciplinas', icone: 'book', titulo: 'Disciplinas', detalhe: `${numero(dados.disciplinas.length)} cadastrada(s)` },
    { href: '#/admin/smtp', icone: 'settings', titulo: 'E-mail (SMTP)', detalhe: 'Servidor de saída, credenciais e teste de envio' },
    { href: '#/admin/linguagens', icone: 'file', titulo: 'Linguagens', detalhe: 'Ativar ou desativar linguagens e formatos permitidos' },
    { href: '#/admin/operacao', icone: 'chart', titulo: 'Operação', detalhe: 'Logs de auditoria, e-mails enviados e métricas' },
  ];
  return h('div', { class: 'col', style: 'gap:18px' },
    h('div', { class: 'stats' },
      cartaoNumero('Contas na listagem', numero(dados.contas.length), 'a API devolve até 100 por busca'),
      cartaoNumero('Com acesso administrativo', numero(comAcesso), 'papéis 3 e 4'),
      cartaoNumero('Contas não confirmadas', numero(pendentes), 'não entram no sistema'),
      cartaoNumero('Instituições', numero(dados.instituicoes.length), 'cadastro acadêmico'),
      cartaoNumero('Disciplinas', numero(dados.disciplinas.length), 'cursos vinculados'),
      cartaoNumero('Entregas recentes', numero(dados.atividade.length), 'até 100 por consulta')),
    card('Atalhos', h('div', { class: 'grid' }, atalhos.map((a) => h('a', { class: 'card link-card', href: a.href },
      h('span', { class: 'row', style: 'gap:8px' }, icon(a.icone), h('span', { class: 'bold' }, a.titulo)),
      h('span', { class: 'small muted' }, a.detalhe))))),
    card('Entregas recentes',
      tabela(COLUNAS_ATIVIDADE, dados.atividade.slice(0, 6).map(linhaAtividade), 'Nenhuma entrega registrada na instalação.'),
      linkBtn('Ver toda a atividade', '#/admin/atividade'), false));
}

rota('/admin', soAdmin(() => {
  const area = h('div');
  const abrir = (): void => {
    void carregar(area, 'Carregando resumo…', 'Não foi possível carregar o resumo da administração.', buscarResumo, desenharResumo);
  };
  abrir();
  return {
    titulo: 'Administração',
    sub: 'Visão geral da instalação',
    lateral: ADMIN,
    acoes: btn('Atualizar', abrir, { ico: 'refresh' }),
    corpo: h('div', { class: 'col' },
      msg('info', 'Área restrita a administradores. Os números vêm da API de administração e respeitam os limites de cada consulta.'),
      area),
  };
}));

// ---------------------------------------------------------------- contas
function linhaConta(conta: ContaAdmin, eu: boolean, instituicoes: Map<number, InstituicaoAdmin>, recarregar: () => void): HTMLElement {
  const instituicao = conta.university_id == null ? null : instituicoes.get(conta.university_id) ?? null;
  return h('div', { class: 't-row' },
    celula('c stack', [
      h('span', { class: 'bold' }, `${conta.name}${eu ? ' (você)' : ''}`),
      h('span', { class: 'small muted', style: 'overflow-wrap:anywhere' }, conta.email),
    ]),
    celula('c-md', pill(rotuloPapel(conta.type), conta.type >= 2 ? 'info' : conta.type === 1 ? 'warn' : '')),
    celula('c-lg stack', [
      h('span', null, instituicao
        ? `${instituicao.abbreviation} — ${instituicao.name}`
        : conta.university_id == null ? 'Sem instituição' : `Instituição #${conta.university_id} (não encontrada)`),
      instituicao?.student_identifier_text ? h('span', { class: 'small muted' }, instituicao.student_identifier_text) : null,
    ]),
    celula('c-md', conta.confirmed ? pill('Confirmada', 'ok', true) : pill('Não confirmada', 'warn', true)),
    celula('c-md right', btn('Editar', () => editarConta(conta, [...instituicoes.values()], recarregar), { ico: 'edit', titulo: `Editar ${conta.email}` })));
}

function desenharContas(contas: ContaAdmin[], instituicoes: InstituicaoAdmin[], recarregar: () => void): HTMLElement {
  const porId = new Map<number, InstituicaoAdmin>(instituicoes.map((u): [number, InstituicaoAdmin] => [u.id, u]));
  const meuEmail = usuarioAtual()?.email.toLowerCase();
  const linhas = contas.map((conta) => linhaConta(conta, conta.email.toLowerCase() === meuEmail, porId, recarregar));
  const limite = contas.length >= 100;
  return card(null,
    tabela(
      [
        { rotulo: 'Conta', cls: 'c' },
        { rotulo: 'Papel global', cls: 'c-md' },
        { rotulo: 'Instituição', cls: 'c-lg' },
        { rotulo: 'Acesso', cls: 'c-md' },
        { rotulo: '', cls: 'c-md' },
      ],
      linhas,
      'Nenhuma conta corresponde à busca.',
      [
        h('span', null, `${numero(contas.length)} conta(s)`),
        h('span', null, limite ? 'Limite de 100 contas por busca; refine o termo.' : 'Ordenadas por nome.'),
      ]),
    null, false);
}

function editarConta(conta: ContaAdmin, instituicoes: InstituicaoAdmin[], recarregar: () => void): void {
  const eu = usuarioAtual()?.email.toLowerCase() === conta.email.toLowerCase();
  const nome = campo({ id: 'conta-nome', rotulo: 'Nome', valor: conta.name, obrigatorio: true, dica: 'Até 255 caracteres.' });
  nome.input.maxLength = 255;
  const opcoesPapel = PAPEIS.map(([valor, rotulo]): [string, string] => [String(valor), rotulo]);
  const papel = seletor('conta-papel', 'Papel global', opcoesPapel, String(conta.type));
  const acesso = check('Conta confirmada (pode entrar no sistema)', conta.confirmed);
  const opcoesInstituicao: [string, string][] = [
    ['', 'Sem instituição'],
    ...instituicoes.map((u): [string, string] => [String(u.id), `${u.abbreviation} — ${u.name}`]),
  ];
  // Preserva um vínculo legado cuja instituição não aparece na listagem.
  if (conta.university_id != null && !instituicoes.some((u) => u.id === conta.university_id)) {
    opcoesInstituicao.push([String(conta.university_id), `Instituição #${conta.university_id} (não encontrada)`]);
  }
  const original = conta.university_id == null ? '' : String(conta.university_id);
  const instituicao = seletor('conta-instituicao', 'Instituição', opcoesInstituicao, original);
  if (eu) {
    papel.sel.disabled = true;
    acesso.input.disabled = true;
  }
  const erro = h('div');
  const salvar = async (fechar: () => void): Promise<void> => {
    const name = nome.input.value.trim();
    if (!name) {
      erro.replaceChildren(msg('err', 'Informe o nome da conta.'));
      nome.input.focus();
      return;
    }
    const dados: ContaAtualizacao = { name };
    // Só envia a instituição quando o operador realmente muda a seleção.
    if (instituicao.sel.value !== original) {
      dados.university_id = instituicao.sel.value === '' ? null : Number(instituicao.sel.value);
    }
    // O backend recusa mudar o próprio papel ou suspender o próprio acesso.
    if (!eu) {
      dados.type = Number(papel.sel.value);
      dados.confirmed = acesso.input.checked;
    }
    try {
      await atualizarConta(conta.email, dados);
      fechar();
      toast('Conta atualizada');
      recarregar();
    } catch (falha) {
      erro.replaceChildren(msg('err', mensagemDaApi(falha, 'Não foi possível salvar a conta.')));
    }
  };
  dialogo(`Editar ${conta.email}`, [
    eu ? msg('info', 'Esta é a sua conta. O papel e o acesso não podem ser alterados por você; peça a outro administrador.') : null,
    erro,
    nome.raiz,
    papel.raiz,
    instituicao.raiz,
    acesso.raiz,
  ], (fechar) => [
    btn('Cancelar', fechar),
    btn('Salvar conta', () => { void salvar(fechar); }, { tipo: 'primary' }),
  ]);
}

rota('/admin/usuarios', soAdmin(() => {
  const busca = h('input', {
    id: 'busca-contas', class: 'input', type: 'search', placeholder: 'Nome ou e-mail',
    'aria-label': 'Buscar conta', style: 'flex:1 1 240px;max-width:360px',
  });
  busca.maxLength = 255;
  const area = h('div');
  let versao = 0;
  let temporizador = 0;
  const buscar = async (): Promise<{ contas: ContaAdmin[]; instituicoes: InstituicaoAdmin[] }> => {
    const [contas, instituicoes] = await Promise.all([listarContas(busca.value), listarInstituicoes()]);
    return { contas, instituicoes };
  };
  const abrir = (): void => {
    const minha = ++versao;
    void carregar(area, 'Carregando contas…', 'Não foi possível carregar as contas.', buscar,
      (dados) => desenharContas(dados.contas, dados.instituicoes, abrir),
      () => minha === versao);
  };
  busca.addEventListener('input', () => {
    window.clearTimeout(temporizador);
    temporizador = window.setTimeout(abrir, 300);
  });
  abrir();
  return {
    titulo: 'Contas',
    sub: 'Papéis globais, confirmação de acesso e instituição',
    lateral: ADMIN,
    acoes: btn('Atualizar', abrir, { ico: 'refresh' }),
    corpo: h('div', { class: 'col' },
      msg('info', NOTA_CONTAS),
      h('div', { class: 'row' }, h('label', { class: 'bold', for: 'busca-contas' }, 'Buscar:'), busca),
      area),
  };
}));

// ---------------------------------------------------------------- atividade
function desenharAtividade(lista: AtividadeAdmin[]): HTMLElement {
  if (!lista.length) {
    return card(null, tabela(COLUNAS_ATIVIDADE, [], 'Nenhuma entrega registrada na instalação.'), null, false);
  }
  const filtro = h('select', { id: 'filtro-atividade', class: 'input', 'aria-label': 'Filtrar por etapa', style: 'width:auto' },
    h('option', { value: '' }, 'Todas as etapas'),
    h('option', { value: 'fila' }, 'Na fila'),
    h('option', { value: 'andamento' }, 'Em correção'),
    h('option', { value: 'finalizada' }, 'Finalizadas'));
  const corpo = h('div');
  const desenharLinhas = (): void => {
    const escolha = filtro.value;
    const filtradas = lista.filter((item) => {
      const etapa = etapaDaEntrega(item.status).texto;
      if (escolha === 'fila') return etapa === 'Na fila';
      if (escolha === 'andamento') return etapa === 'Compilando' || etapa === 'Executando';
      if (escolha === 'finalizada') return etapa === 'Finalizada';
      return true;
    });
    corpo.replaceChildren(tabela(COLUNAS_ATIVIDADE, filtradas.map(linhaAtividade),
      'Nenhuma entrega nesta etapa.',
      [
        h('span', null, `${numero(filtradas.length)} de ${numero(lista.length)} entrega(s)`),
        h('span', null, 'Mais recentes primeiro.'),
      ]));
  };
  filtro.addEventListener('change', desenharLinhas);
  desenharLinhas();
  return h('div', { class: 'col' },
    h('div', { class: 'row' }, h('label', { class: 'bold', for: 'filtro-atividade' }, 'Etapa:'), filtro),
    card(null, corpo, null, false));
}

rota('/admin/atividade', soAdmin(() => {
  const area = h('div');
  const abrir = (): void => {
    void carregar(area, 'Carregando atividade…', 'Não foi possível carregar a atividade.', listarAtividade, desenharAtividade);
  };
  abrir();
  return {
    titulo: 'Atividade',
    sub: 'Últimas entregas registradas na instalação',
    lateral: ADMIN,
    acoes: btn('Atualizar', abrir, { ico: 'refresh' }),
    corpo: h('div', { class: 'col' },
      msg('info', 'A consulta devolve no máximo 100 entregas, das mais recentes para as mais antigas. A etapa vem do status legado da entrega.'),
      area),
  };
}));

// ---------------------------------------------------------------- instituições
const COLUNAS_INSTITUICOES: Col[] = [
  { rotulo: 'Sigla', cls: 'c-sm' },
  { rotulo: 'Instituição', cls: 'c' },
  { rotulo: 'UF', cls: 'c-sm' },
  { rotulo: 'Tipo', cls: 'c-sm' },
  { rotulo: '', cls: 'c-md' },
];

function desenharInstituicoes(lista: InstituicaoAdmin[], recarregar: () => void): HTMLElement {
  const linhas = lista.map((instituicao) => h('div', { class: 't-row' },
    celula('c-sm bold', instituicao.abbreviation),
    celula('c stack', [
      h('span', null, instituicao.name),
      instituicao.student_identifier_text
        ? h('span', { class: 'small muted' }, `Identificador do aluno: ${instituicao.student_identifier_text}`)
        : null,
    ]),
    celula('c-sm', instituicao.state ?? '—'),
    celula('c-sm', instituicao.type == null ? '—' : String(instituicao.type)),
    celula('c-md right', btn('Editar', () => editarInstituicao(instituicao, recarregar), { ico: 'edit', titulo: `Editar ${instituicao.name}` }))));
  return card(null, tabela(COLUNAS_INSTITUICOES, linhas,
    'Nenhuma instituição cadastrada. Crie a primeira em “Nova instituição”.',
    h('span', null, `${numero(lista.length)} instituição(ões)`)), null, false);
}

function editarInstituicao(atual: InstituicaoAdmin | null, recarregar: () => void): void {
  const sigla = campo({ id: 'inst-sigla', rotulo: 'Sigla', valor: atual?.abbreviation ?? '', obrigatorio: true, dica: 'Até 20 caracteres.' });
  sigla.input.maxLength = 20;
  const nome = campo({ id: 'inst-nome', rotulo: 'Nome', valor: atual?.name ?? '', obrigatorio: true, dica: 'Até 210 caracteres.' });
  nome.input.maxLength = 210;
  const identificador = campo({
    id: 'inst-identificador', rotulo: 'Texto do identificador do aluno',
    valor: atual?.student_identifier_text ?? '', dica: 'Opcional, até 40 caracteres. Ex.: Número USP.',
  });
  identificador.input.maxLength = 40;
  const uf = campo({ id: 'inst-uf', rotulo: 'UF', valor: atual?.state ?? '', dica: 'Opcional, até 5 caracteres.' });
  uf.input.maxLength = 5;
  const tipo = campo({
    id: 'inst-tipo', rotulo: 'Tipo', tipo: 'number',
    valor: atual?.type == null ? '' : String(atual.type), dica: 'Opcional. Campo legado numérico.',
  });
  const erro = h('div');
  const salvar = async (fechar: () => void): Promise<void> => {
    const abbreviation = sigla.input.value.trim();
    const name = nome.input.value.trim();
    const texto = tipo.input.value.trim();
    if (!abbreviation || !name) {
      erro.replaceChildren(msg('err', 'Informe a sigla e o nome da instituição.'));
      if (!abbreviation) sigla.input.focus();
      else nome.input.focus();
      return;
    }
    if (texto && !/^\d+$/.test(texto)) {
      erro.replaceChildren(msg('err', 'O tipo deve ser um número inteiro.'));
      tipo.input.focus();
      return;
    }
    const dados: InstituicaoEntrada = {
      abbreviation,
      name,
      student_identifier_text: identificador.input.value.trim() || null,
      state: uf.input.value.trim() || null,
      type: texto ? Number(texto) : null,
    };
    try {
      if (atual) await atualizarInstituicao(atual.id, dados);
      else await criarInstituicao(dados);
      fechar();
      toast(atual ? 'Instituição atualizada' : 'Instituição criada');
      recarregar();
    } catch (falha) {
      erro.replaceChildren(msg('err', mensagemDaApi(falha, 'Não foi possível salvar a instituição.')));
    }
  };
  dialogo(atual ? `Editar ${atual.abbreviation}` : 'Nova instituição', [
    erro,
    sigla.raiz,
    nome.raiz,
    h('div', { class: 'row' }, uf.raiz, tipo.raiz),
    identificador.raiz,
  ], (fechar) => [
    btn('Cancelar', fechar),
    btn(atual ? 'Salvar' : 'Criar instituição', () => { void salvar(fechar); }, { tipo: 'primary' }),
  ]);
}

rota('/admin/instituicoes', soAdmin(() => {
  const area = h('div');
  const abrir = (): void => {
    void carregar(area, 'Carregando instituições…', 'Não foi possível carregar as instituições.',
      listarInstituicoes, (lista) => desenharInstituicoes(lista, abrir));
  };
  abrir();
  return {
    titulo: 'Instituições',
    sub: 'Cadastro acadêmico usado por disciplinas e contas',
    lateral: ADMIN,
    acoes: btn('Nova instituição', () => editarInstituicao(null, abrir), { tipo: 'primary', ico: 'plus' }),
    corpo: h('div', { class: 'col' },
      msg('info', NOTA_SEM_EXCLUSAO),
      area),
  };
}));

// ---------------------------------------------------------------- disciplinas
const COLUNAS_DISCIPLINAS: Col[] = [
  { rotulo: 'Código', cls: 'c-sm' },
  { rotulo: 'Título', cls: 'c' },
  { rotulo: 'Instituição', cls: 'c-lg' },
  { rotulo: '', cls: 'c-md' },
];

function desenharDisciplinas(lista: DisciplinaAdmin[], instituicoes: InstituicaoAdmin[], recarregar: () => void): HTMLElement {
  const porId = new Map<number, InstituicaoAdmin>(instituicoes.map((u): [number, InstituicaoAdmin] => [u.id, u]));
  const linhas = lista.map((disciplina) => {
    const instituicao = porId.get(disciplina.university_id);
    return h('div', { class: 't-row' },
      celula('c-sm bold', disciplina.code),
      celula('c', disciplina.title),
      celula('c-lg stack', [
        h('span', null, instituicao ? instituicao.abbreviation : `Instituição #${disciplina.university_id}`),
        instituicao ? h('span', { class: 'small muted' }, instituicao.name) : null,
      ]),
      celula('c-md right', btn('Editar', () => editarDisciplina(disciplina, instituicoes, recarregar), { ico: 'edit', titulo: `Editar ${disciplina.code}` })));
  });
  return card('Disciplinas cadastradas',
    h('div', { class: 'col' },
      instituicoes.length ? null : msg('warn', h('div', { class: 'col' },
        'Cadastre uma instituição antes de criar disciplinas.',
        linkBtn('Ir para instituições', '#/admin/instituicoes'))),
      tabela(COLUNAS_DISCIPLINAS, linhas,
        'Nenhuma disciplina cadastrada.',
        h('span', null, `${numero(lista.length)} disciplina(s)`))),
    btn('Nova disciplina', () => editarDisciplina(null, instituicoes, recarregar), {
      tipo: 'primary', ico: 'plus', disabled: instituicoes.length === 0,
      titulo: instituicoes.length ? 'Criar disciplina' : 'Cadastre uma instituição primeiro',
    }));
}

function editarDisciplina(atual: DisciplinaAdmin | null, instituicoes: InstituicaoAdmin[], recarregar: () => void): void {
  if (!instituicoes.length) {
    toast('Cadastre uma instituição antes de criar disciplinas.');
    return;
  }
  const codigo = campo({ id: 'disc-codigo', rotulo: 'Código', valor: atual?.code ?? '', obrigatorio: true, dica: 'Até 16 caracteres.' });
  codigo.input.maxLength = 16;
  const titulo = campo({ id: 'disc-titulo', rotulo: 'Título', valor: atual?.title ?? '', obrigatorio: true, dica: 'Até 255 caracteres.' });
  titulo.input.maxLength = 255;
  const opcoes: [string, string][] = instituicoes.map((u): [string, string] => [String(u.id), `${u.abbreviation} — ${u.name}`]);
  const orfa = atual != null && !instituicoes.some((u) => u.id === atual.university_id);
  if (orfa) opcoes.unshift(['', 'Selecione uma instituição']);
  const selecionada = orfa ? '' : atual ? String(atual.university_id) : String(instituicoes[0].id);
  const instituicao = seletor('disc-instituicao', 'Instituição', opcoes, selecionada);
  const erro = h('div');
  const salvar = async (fechar: () => void): Promise<void> => {
    const code = codigo.input.value.trim();
    const title = titulo.input.value.trim();
    if (!code || !title) {
      erro.replaceChildren(msg('err', 'Informe o código e o título da disciplina.'));
      if (!code) codigo.input.focus();
      else titulo.input.focus();
      return;
    }
    if (!instituicao.sel.value) {
      erro.replaceChildren(msg('err', 'Selecione a instituição da disciplina.'));
      instituicao.sel.focus();
      return;
    }
    const dados = { code, title, university_id: Number(instituicao.sel.value) };
    try {
      if (atual) await atualizarDisciplina(atual.id, dados);
      else await criarDisciplina(dados);
      fechar();
      toast(atual ? 'Disciplina atualizada' : 'Disciplina criada');
      recarregar();
    } catch (falha) {
      erro.replaceChildren(msg('err', mensagemDaApi(falha, 'Não foi possível salvar a disciplina.')));
    }
  };
  dialogo(atual ? `Editar ${atual.code}` : 'Nova disciplina', [
    orfa ? msg('warn', 'A instituição atual desta disciplina não existe mais. Selecione outra para salvar.') : null,
    erro,
    codigo.raiz,
    titulo.raiz,
    instituicao.raiz,
  ], (fechar) => [
    btn('Cancelar', fechar),
    btn(atual ? 'Salvar' : 'Criar disciplina', () => { void salvar(fechar); }, { tipo: 'primary' }),
  ]);
}

rota('/admin/disciplinas', soAdmin(() => {
  const area = h('div');
  const buscar = async (): Promise<{ disciplinas: DisciplinaAdmin[]; instituicoes: InstituicaoAdmin[] }> => {
    const [disciplinas, instituicoes] = await Promise.all([listarDisciplinas(), listarInstituicoes()]);
    return { disciplinas, instituicoes };
  };
  const abrir = (): void => {
    void carregar(area, 'Carregando disciplinas…', 'Não foi possível carregar as disciplinas.', buscar,
      (dados) => desenharDisciplinas(dados.disciplinas, dados.instituicoes, abrir));
  };
  abrir();
  return {
    titulo: 'Disciplinas',
    sub: 'Cursos vinculados a uma instituição',
    lateral: ADMIN,
    acoes: btn('Atualizar', abrir, { ico: 'refresh' }),
    corpo: h('div', { class: 'col' },
      msg('info', NOTA_SEM_EXCLUSAO),
      area),
  };
}));
