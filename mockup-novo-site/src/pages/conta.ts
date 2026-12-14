// Perfil (Users::profile), suporte (Tickets) e administração (Alerts, Users, Stats, fila do corretor).
import { atualizar, rota } from '../router';
import { definirTema, estado, salvar, usuarioAtual } from '../store';
import { btn, campo, card, celula, check, h, icon, linkBtn, msg, pill, seletor, tabela, toast } from '../ui';
import { dataHora } from '../util';

rota('/perfil', () => {
  const u = usuarioAtual()!;
  const nome = campo({ id: 'p-nome', rotulo: 'Nome', valor: u.nome });
  const email = campo({ id: 'p-email', rotulo: 'E-mail', valor: u.email, tipo: 'email' });
  const nusp = campo({ id: 'p-nusp', rotulo: 'Número USP / matrícula', valor: u.nusp });
  const tema = seletor('p-tema', 'Tema', [['auto', 'Automático (segue o sistema)'], ['claro', 'Claro'], ['escuro', 'Escuro']], estado.tema);
  const atual = campo({ id: 's-atual', rotulo: 'Senha atual', tipo: 'password', autocomplete: 'current-password' });
  const nova = campo({ id: 's-nova', rotulo: 'Nova senha', tipo: 'password', autocomplete: 'new-password', dica: 'Mínimo de 8 caracteres.' });
  const saidaSenha = h('div');
  return { titulo: 'Meu perfil', sub: u.email, estreita: true, corpo: h('div', { class: 'col' },
    card('Dados pessoais', h('form', { class: 'col', novalidate: true, onsubmit: (e: Event) => { e.preventDefault(); u.nome = nome.input.value.trim() || u.nome; u.email = email.input.value.trim() || u.email; u.nusp = nusp.input.value.trim(); salvar(); toast('Perfil atualizado'); atualizar(); } },
      nome.raiz, email.raiz, nusp.raiz, h('div', { class: 'field' }, h('span', { class: 'label' }, 'Universidade'), h('span', null, u.universidade)), btn('Salvar', undefined, { tipo: 'primary', type: 'submit' }))),
    card('Aparência', h('div', { class: 'col' }, tema.raiz, btn('Aplicar tema', () => { definirTema(tema.sel.value as 'auto' | 'claro' | 'escuro'); toast('Tema aplicado'); }))),
    card('Alterar senha', h('form', { class: 'col', novalidate: true, onsubmit: (e: Event) => { e.preventDefault(); saidaSenha.replaceChildren(nova.input.value.length >= 8 && atual.input.value ? msg('ok', 'Senha alterada.') : msg('err', 'Informe a senha atual e uma nova senha de pelo menos 8 caracteres.')); } },
      saidaSenha, atual.raiz, nova.raiz, btn('Alterar senha', undefined, { type: 'submit' }))),
    card('Notificações', h('div', { class: 'col' }, check('Avisar por e-mail quando um exercício estiver perto do prazo', true).raiz, check('Avisar quando uma correção terminar', false).raiz))) };
});

rota('/suporte', () => {
  const u = usuarioAtual()!;
  const assunto = campo({ id: 't-ass', rotulo: 'Assunto' });
  const texto = h('textarea', { id: 't-msg', class: 'input', rows: '5' });
  const meus = estado.tickets.filter((t) => t.autorId === u.id || u.tipo === 'admin');
  return { titulo: 'Suporte', sub: 'Pergunte à equipe do mecha.run.codes', acoes: linkBtn('Perguntas frequentes', '#/faq'), lateral: { tipo: 'geral' }, corpo: h('div', { class: 'two-col' },
    h('div', { class: 'main' }, card('Meus chamados', tabela([{ rotulo: '#', cls: 'c-sm' }, { rotulo: 'Assunto', cls: 'c' }, { rotulo: 'Aberto em', cls: 'c-md' }, { rotulo: 'Estado', cls: 'c-md' }],
      meus.map((t) => h('a', { class: 't-row', href: `#/suporte/${t.id}` }, celula('c-sm bold', `#${t.id}`), celula('c stack', [h('span', { class: 'bold' }, t.assunto), h('span', { class: 'small muted' }, t.mensagem)]), celula('c-md small', dataHora(t.quando)), celula('c-md', pill(t.estado === 'aberto' ? 'Aberto' : 'Resolvido', t.estado === 'aberto' ? 'warn' : 'ok')))), 'Você não tem chamados.'), null, false)),
    h('div', { class: 'side' }, card('Novo chamado', h('form', { class: 'col', novalidate: true, onsubmit: (e: Event) => {
      e.preventDefault();
      if (!assunto.input.value.trim() || !texto.value.trim()) { toast('Preencha o assunto e a mensagem'); return; }
      estado.tickets.unshift({ id: 32 + estado.tickets.length, assunto: assunto.input.value.trim(), mensagem: texto.value.trim(), quando: new Date('2026-12-09T14:00:00-03:00').toISOString(), estado: 'aberto', autorId: u.id });
      salvar(); toast('Chamado aberto'); atualizar(); } },
      assunto.raiz, h('div', { class: 'field' }, h('label', { for: 't-msg' }, 'Mensagem'), texto), btn('Abrir chamado', undefined, { tipo: 'primary', type: 'submit', ico: 'mail' }))))) };
});

// ---------------------------------------------------------------- administração
const semAdmin = (): { titulo: string; corpo: HTMLElement } => ({ titulo: 'Sem acesso', corpo: h('div', { class: 'card empty' }, icon('alert', 28), 'Esta área é só para administradores.') });

rota('/admin', () => {
  if (usuarioAtual()?.tipo !== 'admin') return semAdmin();
  const titulo = campo({ id: 'a-tit', rotulo: 'Título' });
  const texto = h('textarea', { id: 'a-txt', class: 'input', rows: '3' });
  return { titulo: 'Avisos do site', sub: 'Aparecem na página inicial de todos', lateral: { tipo: 'admin' }, corpo: h('div', { class: 'two-col' },
    h('div', { class: 'main' }, card(null, tabela([{ rotulo: 'Aviso', cls: 'c' }, { rotulo: 'Tipo', cls: 'c-md' }, { rotulo: 'Ativo', cls: 'c-sm center' }],
      estado.avisos.map((a) => h('div', { class: 't-row' }, celula('c stack', [h('span', { class: 'bold' }, a.titulo), h('span', { class: 'small muted' }, a.texto)]), celula('c-md', pill(a.nivel === 'warn' ? 'Atenção' : 'Informação', a.nivel === 'warn' ? 'warn' : 'info')),
        celula('c-sm center', check(h('span', { class: 'sr-only' }, `Aviso ${a.titulo} ativo`), a.ativo, (v) => { a.ativo = v; estado.avisoFechado = false; salvar(); }).raiz)))), null, false)),
    h('div', { class: 'side' }, card('Novo aviso', h('form', { class: 'col', novalidate: true, onsubmit: (e: Event) => { e.preventDefault(); if (!titulo.input.value.trim()) return; estado.avisos.push({ id: estado.avisos.length + 1, titulo: titulo.input.value.trim(), texto: texto.value, nivel: 'info', ativo: true }); salvar(); atualizar(); } },
      titulo.raiz, h('div', { class: 'field' }, h('label', { for: 'a-txt' }, 'Texto'), texto), btn('Publicar', undefined, { tipo: 'primary', type: 'submit' }))))) };
});

rota('/admin/usuarios', () => {
  if (usuarioAtual()?.tipo !== 'admin') return semAdmin();
  return { titulo: 'Usuários', sub: `${estado.usuarios.length} contas`, lateral: { tipo: 'admin' }, corpo: card(null, tabela([{ rotulo: 'Nome', cls: 'c' }, { rotulo: 'E-mail', cls: 'c' }, { rotulo: 'Tipo', cls: 'c-md' }],
    estado.usuarios.map((u) => h('a', { class: 't-row', href: `#/admin/usuarios/${u.id}` }, celula('c bold', u.nome), celula('c small muted', u.email), celula('c-md', pill(u.tipo === 'admin' ? 'Administrador' : u.tipo === 'professor' ? 'Professor' : 'Aluno', u.tipo === 'aluno' ? '' : 'info'))))), null, false) };
});

rota('/admin/corretor', () => {
  if (usuarioAtual()?.tipo !== 'admin') return semAdmin();
  const emFila = estado.submissoes.filter((s) => s.etapa !== 'concluida').length;
  return { titulo: 'Corretor', sub: 'Estado da fila e dos nós de execução (valores de exemplo)', lateral: { tipo: 'admin' }, corpo: h('div', { class: 'col' },
    h('div', { class: 'stats' },
      h('div', { class: 'card stat' }, h('span', { class: 'small muted' }, 'Na fila agora'), h('span', { class: 'v' }, String(emFila))),
      h('div', { class: 'card stat' }, h('span', { class: 'small muted' }, 'Corrigidos hoje'), h('span', { class: 'v' }, '412')),
      h('div', { class: 'card stat' }, h('span', { class: 'small muted' }, 'Tempo médio'), h('span', { class: 'v' }, '8,4 s')),
      h('div', { class: 'card stat' }, h('span', { class: 'small muted' }, 'Nós ativos'), h('span', { class: 'v' }, '3/4'), h('span', { class: 'small txt-warn' }, '1 em manutenção'))),
    card('Fila da demonstração', h('div', { class: 'col' },
      estado.submissoes.filter((s) => s.etapa !== 'concluida').map((s) => linkBtn(`Envio #${s.id} · ${s.etapa}`, `#/submissao/${s.id}`)),
      !emFila ? h('p', { class: 'muted' }, 'Nenhuma entrega em correção.') : null,
      linkBtn('Ver atividade', '#/admin/atividade')))) };
});

rota('/suporte/:id', ({ id }) => {
  const u = usuarioAtual()!;
  const t = estado.tickets.find((x) => x.id === Number(id) && (x.autorId === u.id || u.tipo === 'admin'));
  if (!t) return { titulo: 'Chamado indisponível', corpo: linkBtn('Voltar ao suporte', '#/suporte') };
  const resposta = h('textarea', { id: 'resposta-chamado', class: 'input', rows: '4', required: true });
  return { titulo: t.assunto, sub: `Chamado #${t.id} · ${t.estado}`, estreita: true,
    acoes: [linkBtn('Voltar ao suporte', '#/suporte'), u.tipo === 'admin' ? btn(t.estado === 'aberto' ? 'Resolver' : 'Reabrir', () => {
      t.estado = t.estado === 'aberto' ? 'resolvido' : 'aberto'; salvar(); atualizar();
    }) : null],
    corpo: h('div', { class: 'col' }, card('Mensagem inicial', h('p', null, t.mensagem)),
      ...(t.respostas ?? []).map((r) => card(r.autor, h('p', null, r.texto))),
      t.estado === 'aberto' ? card('Responder', h('form', { class: 'col', onsubmit: (ev: Event) => {
        ev.preventDefault();
        if (!resposta.value.trim()) return;
        (t.respostas ??= []).push({ autor: u.nome, texto: resposta.value.trim() }); salvar(); atualizar();
      } }, h('label', { for: resposta.id }, 'Mensagem'), resposta, btn('Enviar resposta', undefined, { type: 'submit', tipo: 'primary' }))) : null) };
});

rota('/faq', () => ({
  titulo: 'Perguntas frequentes', estreita: true, isolada: !usuarioAtual(),
  corpo: card(null, h('div', { class: 'col' }, !usuarioAtual() ? linkBtn('Voltar para entrar', '#/entrar') : null, [
    ['Como entro em uma turma?', 'Abra Turmas e informe o código de matrícula enviado pelo professor.'],
    ['Como acompanho minha entrega?', 'No exercício, abra o recibo ou localize a entrega no histórico. O número identifica a tentativa.'],
    ['Quando posso enviar um ZIP?', 'Quando o exercício listar .zip entre os formatos aceitos. A prévia mostra os arquivos e subpastas antes do envio.'],
    ['Por que alguns casos não mostram a saída?', 'O professor decide quais casos de teste ficam abertos para a turma.'],
  ].map(([pergunta, resposta]) => h('details', null, h('summary', null, pergunta), h('p', null, resposta))))),
}));
