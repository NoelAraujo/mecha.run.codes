// Casca do site: barra superior, gaveta lateral, barra de ferramentas e abas.
import { definirTema, estado, gerencia, ajuda, turma, turmasDoUsuario, usuarioAtual } from './store';
import type { Lateral, Pagina } from './router';
import { atualizar, caminho, ir } from './router';
import { h, icon } from './ui';
import { logoutReal } from './real-data';
import type { Child } from './ui';

const atual = (href: string): string | undefined => (caminho() === href.replace(/^#/, '') ? 'page' : undefined);
const comecaCom = (href: string): string | undefined => (caminho().startsWith(href.replace(/^#/, '')) ? 'page' : undefined);

function item(rotulo: string, href: string, ico: string, ativo?: string): HTMLElement {
  return h('a', { href, 'aria-current': ativo }, icon(ico), rotulo);
}

function gaveta(l: Lateral): HTMLElement {
  const itens: Child[] = [];
  if (l.tipo === 'turma') {
    const t = turma(l.turmaId);
    const base = `#/turma/${l.turmaId}`;
    itens.push(h('a', { href: '#/turmas' }, icon('back', 14), 'Todas as turmas'), h('hr'),
      h('div', { class: 'drawer-title' }, t ? `${t.codigo} · ${t.periodo}` : 'Turma'),
      item('Exercícios', base, 'file', atual(base)),
      item('Listas', `${base}/listas`, 'book', atual(`${base}/listas`)));
    if (ajuda(l.turmaId)) itens.push(item('Progresso', `${base}/progresso`, 'chart', atual(`${base}/progresso`)));
    itens.push(item(gerencia(l.turmaId) || ajuda(l.turmaId) ? 'Notas da turma' : 'Minhas notas', `${base}/notas`, 'chart', atual(`${base}/notas`)));
    if (ajuda(l.turmaId)) itens.push(item('Participantes', `${base}/participantes`, 'users', atual(`${base}/participantes`)));
    if (gerencia(l.turmaId)) itens.push(
      item('Histórico', `${base}/historico`, 'chart', atual(`${base}/historico`)),
      item('Estatísticas', `${base}/estatisticas`, 'chart', atual(`${base}/estatisticas`)),
      item('Arquivados', `${base}/arquivados`, 'book', atual(`${base}/arquivados`)),
      item('Configurações', `${base}/config`, 'settings', atual(`${base}/config`)));
  } else if (l.tipo === 'admin') {
    itens.push(h('div', { class: 'drawer-title' }, 'Administração'));
    if (usuarioAtual()?.tipo === 'admin') {
      itens.push(
        item('Visão geral', '#/admin', 'home', atual('/admin')),
        item('Contas', '#/admin/usuarios', 'users', atual('/admin/usuarios')),
        item('Atividade', '#/admin/atividade', 'clock', atual('/admin/atividade')),
        item('Instituições', '#/admin/instituicoes', 'shield', atual('/admin/instituicoes')),
        item('Disciplinas', '#/admin/disciplinas', 'book', atual('/admin/disciplinas')),
        item('Operação', '#/admin/operacao', 'chart', atual('/admin/operacao')),
        item('E-mail (SMTP)', '#/admin/smtp', 'settings', atual('/admin/smtp')),
        item('Linguagens', '#/admin/linguagens', 'file', atual('/admin/linguagens')),
        item('Estatísticas históricas', '#/admin/estatisticas', 'chart', atual('/admin/estatisticas')),
        item('FAQ', '#/admin/faq', 'help', atual('/admin/faq')),
        item('Tickets', '#/admin/tickets', 'help', atual('/admin/tickets')),
        item('Avisos', '#/admin/avisos', 'alert', atual('/admin/avisos')));
    }
  } else {
    itens.push(item('Início', '#/', 'home', atual('/')), item('Todas as turmas', '#/turmas', 'book', atual('/turmas')), h('hr'),
      h('div', { class: 'drawer-title' }, 'Minhas turmas'),
      turmasDoUsuario().map((t) => item(`${t.codigo} · ${t.periodo}`, `#/turma/${t.id}`, 'book', comecaCom(`/turma/${t.id}`))),
      h('hr'), item('Biblioteca', '#/biblioteca', 'book', atual('/biblioteca')), item('Suporte', '#/suporte', 'help', atual('/suporte')), item('FAQ', '#/faq', 'help', atual('/faq')));
    if (usuarioAtual()?.tipo === 'admin') {
      itens.push(h('hr'), h('div', { class: 'drawer-title' }, 'Administração'),
        item('Administração', '#/admin', 'shield', comecaCom('/admin')));
    }
  }
  return h('nav', { id: 'navegacao-lateral', class: 'drawer', 'aria-label': 'Navegação lateral' }, itens);
}

function menuUsuario(): HTMLElement {
  const u = usuarioAtual()!;
  const iniciais = u.nome.split(/[\s@.]+/).filter(Boolean).slice(0, 2).map((p) => p[0]).join('').toUpperCase() || 'MR';
  const caixa = h('div', { class: 'rel' });
  let aberto: HTMLElement | null = null;
  const fechar = (): void => { aberto?.remove(); aberto = null; document.removeEventListener('click', fora); document.removeEventListener('keydown', esc); gatilho.setAttribute('aria-expanded', 'false'); };
  const fora = (e: Event): void => { if (!caixa.contains(e.target as Node)) fechar(); };
  const esc = (e: KeyboardEvent): void => { if (e.key === 'Escape') { fechar(); gatilho.focus(); } };
  const tema = (v: 'auto' | 'claro' | 'escuro', rotulo: string): HTMLElement =>
    h('button', { type: 'button', role: 'menuitemradio', 'aria-checked': String(estado.tema === v), onclick: () => { definirTema(v); fechar(); } }, rotulo);
  const gatilho = h('button', { type: 'button', class: 'btn flat', 'aria-haspopup': 'menu', 'aria-expanded': 'false', 'aria-label': `Menu de ${u.email}`,
    onclick: () => {
      if (aberto) { fechar(); return; }
      aberto = h('div', { class: 'menu', role: 'menu' },
        h('div', { class: 'hd' }, u.email),
        h('button', { type: 'button', role: 'menuitem', onclick: () => { fechar(); ir('/perfil'); } }, icon('user'), 'Meu perfil'),
        h('div', { class: 'sep' }), h('div', { class: 'hd' }, 'Tema'),
        tema('auto', 'Automático'), tema('claro', 'Claro'), tema('escuro', 'Escuro'),
        h('div', { class: 'sep' }),
        h('button', { type: 'button', role: 'menuitem', onclick: () => {
          fechar();
          void logoutReal().finally(() => { estado.usuarioId = null; ir('/entrar'); atualizar(); });
        } }, icon('logout'), 'Sair'));
      caixa.appendChild(aberto);
      gatilho.setAttribute('aria-expanded', 'true');
      setTimeout(() => { document.addEventListener('click', fora); document.addEventListener('keydown', esc); }, 0);
    } }, h('span', { 'aria-hidden': 'true', class: 'brand-mark', style: 'width:26px;height:26px;border-radius:50%' }, iniciais), h('span', { class: 'hide-sm' }, u.email));
  caixa.appendChild(gatilho);
  return caixa;
}

export function montar(p: Pagina): HTMLElement {
  if (p.isolada) return h('main', { id: 'conteudo', tabindex: '-1' }, p.corpo);
  const u = usuarioAtual();
  const lateral = p.lateral ?? { tipo: 'geral' as const };
  const nav = gaveta(lateral);
  const fundo = h('div', { class: 'drawer-backdrop', 'aria-hidden': 'true' });
  let menuAberto = false;
  const fecharMenu = (): void => {
    if (!menuAberto) return;
    menuAberto = false;
    nav.classList.remove('open');
    fundo.classList.remove('open');
    botaoMenu.setAttribute('aria-expanded', 'false');
    botaoMenu.setAttribute('aria-label', 'Abrir menu de navegação');
    document.removeEventListener('keydown', escMenu);
  };
  const escMenu = (e: KeyboardEvent): void => {
    if (e.key === 'Escape') {
      fecharMenu();
      botaoMenu.focus();
    }
  };
  const alternarMenu = (): void => {
    if (menuAberto) { fecharMenu(); return; }
    menuAberto = true;
    nav.classList.add('open');
    fundo.classList.add('open');
    botaoMenu.setAttribute('aria-expanded', 'true');
    botaoMenu.setAttribute('aria-label', 'Fechar menu de navegação');
    document.addEventListener('keydown', escMenu);
  };
  const botaoMenu = h('button', {
    type: 'button',
    class: 'btn flat drawer-toggle',
    'aria-label': 'Abrir menu de navegação',
    'aria-expanded': 'false',
    'aria-controls': 'navegacao-lateral',
    onclick: alternarMenu,
  }, icon('menu', 18));
  fundo.addEventListener('click', fecharMenu);
  nav.addEventListener('click', (e: Event) => {
    if ((e.target as HTMLElement | null)?.closest('a')) fecharMenu();
  });

  return h('div', { class: 'app' },
    h('a', { href: '#conteudo', class: 'skip-link', onclick: (e: Event) => { e.preventDefault(); const alvo = document.getElementById('conteudo'); if (alvo) alvo.focus(); } }, 'Pular para o conteúdo'),
    h('header', { class: 'topbar' },
      botaoMenu,
      h('a', { href: '#/', class: 'brand' },
        h('img', { src: 'assets/mecha-runcodes-icon.svg', alt: '', 'aria-hidden': 'true', class: 'brand-logo', width: '28', height: '28' }),
        h('span', { class: 'brand-text' }, h('em', null, 'mecha'), '.run.codes')),
      h('nav', { class: 'topnav', 'aria-label': 'Principal' },
        h('a', { href: '#/', 'aria-current': atual('/') }, 'Início'), h('a', { href: '#/turmas', 'aria-current': comecaCom('/turma') }, 'Turmas'),
        u?.tipo === 'admin' ? h('a', { href: '#/admin', 'aria-current': comecaCom('/admin') }, 'Administração') : null),
      h('span', { class: 'spacer' }), u ? menuUsuario() : null),
    h('div', { class: 'shell' }, fundo, nav,
      h('div', { class: 'content' },
        h('div', { class: 'toolbar' }, h('div', { class: 'toolbar-title' }, h('h1', { id: 'titulo', tabindex: '-1' }, p.titulo), p.sub ? h('div', { class: 'sub' }, p.sub) : null), p.acoes),
        p.abas ? h('nav', { class: 'tabs', 'aria-label': 'Seções' }, p.abas.map((a) => h('a', { href: a.href, 'aria-current': atual(a.href) }, a.rotulo))) : null,
        h('main', { id: 'conteudo', tabindex: '-1', class: `page ${p.estreita ? 'narrow' : ''}`.trim() }, p.corpo))));
}
