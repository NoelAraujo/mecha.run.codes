// Lista de turmas, criação de turma e matrícula por código (Offerings::add, Enrollments::enroll).
import { ir, rota } from '../router';
import { gerencia, papelEm, turmasDoUsuario, alunosDaTurma, exerciciosDaTurma } from '../store';
import { btn, campo, card, dialogo, h, icon, msg, toast } from '../ui';
import { api, catalog, createOffering, hydrateReal } from '../real-data';

function cardMatricula(): HTMLElement {
  const codigo = campo({ id: 'm-codigo', rotulo: 'Código de matrícula', placeholder: 'Ex.: TABC123', obrigatorio: true });
  const erro = h('div');
  const entrar = btn('Entrar na turma', () => {
    void (async () => {
      const code = codigo.input.value.trim();
      if (!code) { erro.replaceChildren(msg('err', 'Informe o código de matrícula.')); codigo.input.focus(); return; }
      entrar.disabled = true;
      erro.replaceChildren();
      try {
        const offering = await api('/enrollments', { method: 'POST', body: JSON.stringify({ code }) }) as { id: number };
        await hydrateReal();
        toast('Matrícula realizada');
        ir(`/turma/${offering.id}`);
      } catch (error) {
        erro.replaceChildren(msg('err', error instanceof Error ? error.message : 'Não foi possível entrar na turma.'));
      } finally { entrar.disabled = false; }
    })();
  }, { tipo: 'primary' });
  return card('Matrícula', h('form', { class: 'col', onsubmit: (ev: Event) => { ev.preventDefault(); entrar.click(); } },
    codigo.raiz,
    h('span', { class: 'small muted' }, 'Peça o código ao professor da turma.'),
    erro,
    entrar));
}

function novaTurma(): void {
  void (async () => {
    try {
      const data = await catalog();
      if (!data.courses.length) throw new Error('Não há disciplina disponível para criar a turma.');
      const curso = h('select', { class: 'input', 'aria-label': 'Disciplina' }, data.courses.map((c) => h('option', { value: String(c.id) }, `${c.code} — ${c.title}`)));
      const nome = campo({ id: 'n-nome', rotulo: 'Nome da turma', valor: '' });
      const ano = h('input', { class: 'input', type: 'number', value: String(new Date().getFullYear()), 'aria-label': 'Ano' });
      const periodo = h('select', { class: 'input', 'aria-label': 'Período' }, h('option', { value: '1' }, '1º período'), h('option', { value: '2', selected: true }, '2º período'));
      const fim = h('input', { class: 'input', type: 'date', value: `${new Date().getFullYear()}-12-31`, 'aria-label': 'Fim da turma' });
      const erro = h('div');
      dialogo('Nova turma', [erro, h('div', { class: 'field' }, h('label', null, 'Disciplina'), curso), nome.raiz,
        h('div', { class: 'row' }, h('div', { class: 'field' }, h('label', null, 'Ano'), ano), h('div', { class: 'field' }, h('label', null, 'Período'), periodo), h('div', { class: 'field' }, h('label', null, 'Fim'), fim))], (fechar) => [
        btn('Cancelar', fechar),
        btn('Criar turma', () => { void (async () => {
          try {
            const offering = await createOffering({ course: Number((curso as HTMLSelectElement).value), year: Number(ano.value), term: Number((periodo as HTMLSelectElement).value), classroom: nome.input.value.trim() || 'Turma', end_date: fim.value, visible_to_enroll: true, enrollment_code: `T${Date.now().toString(36).toUpperCase().slice(-6)}` });
            await hydrateReal();
            fechar();
            toast('Turma criada');
            ir(`/turma/${offering.id}`);
          } catch (error) { erro.replaceChildren(msg('err', error instanceof Error ? error.message : 'Falha ao criar a turma.')); }
        })(); }, { tipo: 'primary' }),
      ]);
    } catch (error) { toast(error instanceof Error ? error.message : 'Falha ao carregar o catálogo.'); }
  })();
}

rota('/turmas', () => {
  const turmas = turmasDoUsuario();
  const professor = turmas.some((t) => gerencia(t.id));
  return {
    titulo: 'Turmas', sub: `${turmas.length} turma(s)`,
    acoes: professor ? btn('Nova turma', novaTurma, { tipo: 'primary', ico: 'plus' }) : null,
    corpo: h('div', { class: 'two-col' },
      h('div', { class: 'main' }, turmas.length ? h('div', { class: 'grid' }, turmas.map((t) => h('a', { class: 'card link-card', href: `#/turma/${t.id}` },
        h('span', { class: 'col', style: 'gap:0' }, h('span', { class: 'bold', style: 'font-size:15px' }, `${t.codigo} · ${t.periodo}`), h('span', null, t.nome)),
        h('span', { class: 'small muted' }, t.descricao || 'Sem descrição'),
        h('span', { class: 'row small', style: 'justify-content:space-between' }, h('span', null, `${exerciciosDaTurma(t.id).length} exercícios`), h('span', null, gerencia(t.id) ? `${alunosDaTurma(t.id).length} alunos` : (papelEm(t.id) === 'monitor' ? 'Monitor' : 'Aluno'))))))
        : h('div', { class: 'card empty' }, icon('book', 28), h('span', null, 'Você ainda não está em nenhuma turma.'), h('span', { class: 'small' }, 'Peça o código de matrícula ao professor e use o cartão ao lado.'))),
      h('div', { class: 'side' }, cardMatricula())),
  };
});
