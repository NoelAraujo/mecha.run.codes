import { atualizar, rota } from '../router';
import { estado, salvar, usuario, usuarioAtual } from '../store';
import { btn, campo, card, celula, h, linkBtn, msg, seletor, tabela } from '../ui';
import type { Pagina } from '../router';

const lateral = { tipo: 'admin' as const };
const admin = (pagina: () => Pagina): (() => Pagina) => () => usuarioAtual()?.tipo === 'admin'
  ? pagina()
  : { titulo: 'Sem acesso', corpo: msg('warn', 'Área reservada à administração.') };

rota('/admin/instituicoes', admin(() => {
  const instituicoes = (estado.instituicoes ??= [...new Set(estado.usuarios.map((u) => u.universidade))].filter(Boolean));
  const form = (atual?: string): HTMLElement => {
    const nome = campo({ id: `instituicao-${atual ? instituicoes.indexOf(atual) : 'nova'}`, rotulo: atual ? 'Nome da instituição' : 'Nova instituição', valor: atual ?? '', obrigatorio: true });
    const erro = h('div', { role: 'status' });
    return h('form', { class: 'row', onsubmit: (ev: Event) => {
      ev.preventDefault();
      const novo = nome.input.value.trim();
      if (!novo || (novo !== atual && instituicoes.includes(novo))) { erro.replaceChildren(msg('err', 'Informe um nome novo e único.')); return; }
      if (atual) {
        instituicoes[instituicoes.indexOf(atual)] = novo;
        for (const u of estado.usuarios.filter((u) => u.universidade === atual)) u.universidade = novo;
      } else instituicoes.push(novo);
      salvar(); atualizar();
    } }, nome.raiz, btn(atual ? 'Salvar' : 'Adicionar', undefined, { type: 'submit' }), erro);
  };
  return { titulo: 'Instituições', lateral, corpo: h('div', { class: 'col' },
    card('Adicionar instituição', form()), card('Instituições cadastradas', h('div', { class: 'col' }, instituicoes.map((nome) => form(nome))))) };
}));

rota('/admin/atividade', admin(() => ({
  titulo: 'Atividade do sistema', lateral,
  corpo: card('Entregas registradas', tabela([{ rotulo: 'Envio', cls: 'c-sm' }, { rotulo: 'Autor', cls: 'c' }, { rotulo: 'Estado', cls: 'c-md' }],
    estado.submissoes.map((s) => h('a', { class: 't-row', href: `#/submissao/${s.id}` },
      celula('c-sm bold', `#${s.id}`), celula('c', usuario(s.alunoId)?.nome ?? 'Conta removida'), celula('c-md', s.etapa))), 'Nenhuma entrega.')),
})));

rota('/admin/usuarios/:id', ({ id }) => admin(() => {
  const u = usuario(id ?? '');
  if (!u) return { titulo: 'Conta indisponível', lateral, corpo: linkBtn('Voltar a usuários', '#/admin/usuarios') };
  const nome = campo({ id: 'admin-nome', rotulo: 'Nome', valor: u.nome, obrigatorio: true });
  const tipo = seletor('admin-tipo', 'Papel global', [['aluno', 'Aluno'], ['professor', 'Professor'], ['admin', 'Administrador']], u.tipo);
  return { titulo: u.nome, sub: u.email, lateral, acoes: linkBtn('Voltar a usuários', '#/admin/usuarios'),
    corpo: card('Editar conta', h('form', { class: 'col', onsubmit: (ev: Event) => {
      ev.preventDefault();
      if (!nome.input.value.trim()) return;
      u.nome = nome.input.value.trim();
      if (u.id !== usuarioAtual()?.id) u.tipo = tipo.sel.value as typeof u.tipo;
      salvar(); atualizar();
    } }, nome.raiz, u.id === usuarioAtual()?.id ? null : tipo.raiz, btn('Salvar conta', undefined, { type: 'submit', tipo: 'primary' }))) };
})());
