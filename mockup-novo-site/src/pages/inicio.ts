// Página inicial: o que fazer agora (prazos) e atalhos para as turmas (Pages::home_student).
import { atualizar, ouvir, rota } from '../router';
import { estado, exerciciosDaTurma, gerencia, melhorNota, salvar, turmasDoUsuario, usuarioAtual, mediaDoAluno, alunosDaTurma } from '../store';
import { isHydrationComplete } from '../real-data';
import { card, celula, esqueleto, esqueletoTabela, h, linkBtn, msg, pill, tabela } from '../ui';
import { AGORA, dataHora, ha, nota, relativo } from '../util';

export function situacao(exId: string, alunoId: string): { texto: string; tom: '' | 'ok' | 'err' | 'warn' | 'info' } {
  const e = estado.exercicios.find((x) => x.id === exId)!;
  const n = melhorNota(alunoId, exId);
  const aberto = new Date(e.abre) <= AGORA && new Date(e.prazo) >= AGORA;
  if (new Date(e.abre) > AGORA) return { texto: 'Ainda não abriu', tom: 'warn' };
  if (n != null) return { texto: aberto ? `Enviado · nota ${nota(n)}` : `Encerrado · nota ${nota(n)}`, tom: n >= 7 ? 'ok' : n >= 5 ? 'warn' : 'err' };
  return aberto ? { texto: 'Sem envio', tom: 'err' } : { texto: 'Encerrado · sem envio', tom: '' };
}

rota('/', () => {
  ouvir(window, 'rc:hidratacao', () => { atualizar(); });
  const u = usuarioAtual()!;
  const professor = turmasDoUsuario().some((t) => gerencia(t.id));
  const aviso = estado.avisos.find((a) => a.ativo);
  const partes: (HTMLElement | null)[] = [
    aviso && !estado.avisoFechado ? msg(aviso.nivel === 'warn' ? 'warn' : 'info', h('span', null, h('strong', null, `${aviso.titulo}: `), aviso.texto), () => { estado.avisoFechado = true; salvar(); atualizar(); }) : null,
  ];

  if (professor || u.tipo === 'admin') {
    const turmas = turmasDoUsuario().filter((t) => gerencia(t.id));
    const recentes = estado.submissoes.filter((s) => turmas.some((t) => exerciciosDaTurma(t.id).some((e) => e.id === s.exercicioId))).slice(0, 6);
    const hoje = new Date();
    const enviosHoje = estado.submissoes.filter((s) => new Date(s.quando).toDateString() === hoje.toDateString());
    const alunosHoje = new Set(enviosHoje.map((s) => s.alunoId)).size;
    partes.push(
      h('div', { class: 'stats' },
        h('div', { class: 'card stat' }, h('span', { class: 'small muted' }, 'Turmas que leciono'), h('span', { class: 'v' }, String(turmas.length))),
        h('div', { class: 'card stat' }, h('span', { class: 'small muted' }, 'Exercícios abertos'), h('span', { class: 'v' }, String(turmas.flatMap((t) => exerciciosDaTurma(t.id)).filter((e) => new Date(e.abre) <= AGORA && new Date(e.prazo) >= AGORA).length))),
        h('div', { class: 'card stat' }, h('span', { class: 'small muted' }, 'Envios hoje'), h('span', { class: 'v' }, String(enviosHoje.length)), h('span', { class: 'small muted' }, `${alunosHoje} aluno(s) diferente(s)`))),
      card('Minhas turmas', h('div', { class: 'grid' }, turmas.map((t) => h('a', { class: 'card link-card', href: `#/turma/${t.id}` },
        h('span', { class: 'col', style: 'gap:0' }, h('span', { class: 'bold', style: 'font-size:15px' }, t.codigo), h('span', null, t.nome)),
        h('span', { class: 'small muted' }, `${alunosDaTurma(t.id).length} alunos · ${exerciciosDaTurma(t.id).length} exercícios`),
        h('span', { class: 'small' }, `Código de matrícula: `, h('code', null, t.codigoMatricula)))))),
      card('Envios recentes', !isHydrationComplete() && !recentes.length
        ? esqueleto('Carregando envios recentes…', esqueletoTabela(4, 4))
        : tabela(
          [{ rotulo: 'Aluno', cls: 'c' }, { rotulo: 'Exercício', cls: 'c' }, { rotulo: 'Quando', cls: 'c-md' }, { rotulo: 'Nota', cls: 'c-sm', align: 'right' }],
          recentes.map((s) => h('a', { class: 't-row', href: `#/submissao/${s.id}` }, celula('c', estado.usuarios.find((x) => x.id === s.alunoId)?.nome ?? '?'), celula('c', estado.exercicios.find((e) => e.id === s.exercicioId)?.titulo ?? ''), celula('c-md muted', ha(s.quando)), celula('c-sm bold', s.erroCompilacao ? 'erro' : nota(s.nota), 'right'))),
          'Nenhum envio ainda.'), null, false));
  } else {
    const turmas = turmasDoUsuario();
    const prazos = turmas.flatMap((t) => exerciciosDaTurma(t.id).map((e) => ({ e, t }))).filter(({ e }) => new Date(e.abre) <= AGORA && new Date(e.prazo) >= AGORA).sort((a, b) => a.e.prazo.localeCompare(b.e.prazo));
    partes.push(
      card('Próximos prazos', tabela(
        [{ rotulo: 'Exercício', cls: 'c-xl' }, { rotulo: 'Prazo', cls: 'c-md' }, { rotulo: 'Situação', cls: 'c' }],
        prazos.map(({ e, t }) => { const s = situacao(e.id, u.id); return h('a', { class: 't-row', href: `#/exercicio/${e.id}` },
          h('span', { class: 'c-xl stack', style: 'gap:0' }, h('span', { class: 'bold' }, e.titulo), h('span', { class: 'small muted' }, `${t.codigo} · ${t.periodo}`)),
          celula('c-md small', [dataHora(e.prazo), h('br'), h('span', { class: 'muted' }, relativo(e.prazo))]), celula('c', pill(s.texto, s.tom))); }),
        'Nenhum exercício aberto agora.'), null, false),
      h('div', { class: 'col', style: 'gap:8px' }, h('h2', null, 'Minhas turmas'),
        h('div', { class: 'grid' }, turmas.map((t) => { const m = mediaDoAluno(u.id, t.id); return h('a', { class: 'card link-card', href: `#/turma/${t.id}` },
          h('span', { class: 'col', style: 'gap:0' }, h('span', { class: 'bold', style: 'font-size:15px' }, t.codigo), h('span', null, t.nome)),
          h('span', { class: 'small muted' }, (() => { const prof = t.professorId ? estado.usuarios.find((x) => x.id === t.professorId) : undefined; return prof ? `Prof. ${prof.nome.replace(/^Profa?\.\s*/, '')}` : ''; })()),
          h('span', { class: 'row small', style: 'justify-content:space-between' }, h('span', null, ((n) => (n === 0 ? 'Nenhum exercício aberto' : n === 1 ? '1 exercício aberto' : `${n} exercícios abertos`))(exerciciosDaTurma(t.id).filter((e) => new Date(e.abre) <= AGORA && new Date(e.prazo) >= AGORA).length)), h('span', { class: 'bold' }, m == null ? 'Sem notas' : `Média ${nota(m)}`))); }))),
      h('div', { class: 'row' }, linkBtn('Entrar em outra turma', '#/turmas', { ico: 'plus' })));
  }
  return { titulo: `Olá, ${u.nome.split(' ')[0]}`, sub: professor ? 'Visão do professor' : 'O que precisa da sua atenção', corpo: h('div', { class: 'col', style: 'gap:18px' }, partes) };
});
