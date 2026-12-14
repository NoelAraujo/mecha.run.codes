// Dados fictícios de exemplo. Nada aqui é real: nomes, números USP, turmas e notas são inventados.
import type { Caso, Estado, Exercicio, Matricula, ResultadoCaso, Submissao, Turma, Usuario } from './types';

export const VERSAO_DADOS = 3;

const U = (id: string, nome: string, nusp: string, tipo: Usuario['tipo'] = 'aluno'): Usuario =>
  ({ id, nome, email: `${nome.toLowerCase().normalize('NFD').replace(/[^a-z ]/g, '').replace(/\s+/g, '.')}@exemplo.edu.br`, nusp, universidade: 'Universidade Exemplo', tipo });

export const ALUNO_DEMO = 'u1';
export const PROF_DEMO = 'p1';
export const ADMIN_DEMO = 'ad1';

const usuarios: Usuario[] = [
  U('u1', 'Aluno Exemplo', '1000000'),
  U('u2', 'Ana Souza', '1000001'), U('u3', 'Bruno Lima', '1000002'), U('u4', 'Carla Mendes', '1000003'),
  U('u5', 'Diego Rocha', '1000004'), U('u6', 'Elisa Prado', '1000005'), U('u7', 'Felipe Nunes', '1000006'),
  U('u8', 'Gabriela Alves', '1000007'), U('u9', 'Henrique Dias', '1000008'), U('u10', 'Isabela Ramos', '1000009'),
  U('p1', 'Profa. Helena Duarte', '0200001', 'professor'),
  U('p2', 'Prof. Rafael Monteiro', '0200002', 'professor'),
  U('ad1', 'Administração', '0000001', 'admin'),
];

const turmas: Turma[] = [
  { id: 't1', codigo: 'SCC0201', nome: 'Introdução à Ciência da Computação II', periodo: '2026/2', professorId: 'p1', codigoMatricula: 'ICC2-26B', descricao: 'Estruturas de dados, recursão, ordenação e ponteiros em C.' },
  { id: 't2', codigo: 'SME0130', nome: 'Redes complexas', periodo: '2026/2', professorId: 'p2', codigoMatricula: 'REDES-26B', descricao: 'Grafos, métricas de centralidade e modelos de rede.' },
  { id: 't3', codigo: 'SCC0230', nome: 'Inteligência artificial', periodo: '2026/2', professorId: 'p1', codigoMatricula: 'IA-26B', descricao: 'Busca, aprendizado e agentes.' },
  { id: 't4', codigo: 'SCC0222', nome: 'Laboratório de Introdução à Ciência da Computação', periodo: '2026/2', professorId: 'p2', codigoMatricula: 'LAB1-26B', descricao: 'Primeiros programas em C.' },
];

const matriculas: Matricula[] = [];
const mat = (turmaId: string, usuarioId: string, papel: Matricula['papel'] = 'aluno'): void => { matriculas.push({ turmaId, usuarioId, papel, banido: false }); };
['u1', 'u2', 'u3', 'u4', 'u5', 'u6', 'u7', 'u8', 'u9', 'u10'].forEach((u) => mat('t1', u));
matriculas.find((m) => m.turmaId === 't1' && m.usuarioId === 'u9')!.papel = 'monitor';
mat('t1', 'p1', 'professor');
['u1', 'u2', 'u3', 'u5', 'u6'].forEach((u) => mat('t3', u));
mat('t3', 'p1', 'professor');
['u1', 'u4', 'u7', 'u8'].forEach((u) => mat('t2', u));
mat('t2', 'p2', 'professor');
mat('t4', 'p2', 'professor');

function casosDe(pref: string, defs: [string, string, number, boolean?][], peso: number[] = []): Caso[] {
  return defs.map(([entrada, saida, tempoS, visivel], i) => ({ id: `${pref}c${i + 1}`, entrada, saida, tempoS, peso: peso[i] ?? 1, visivel: visivel ?? i < 2 }));
}

const e1Casos = casosDe('e1', [
  ['5\n42 7 19 3 8', '3 7 8 19 42', 3],
  ['1\n9', '9', 3],
  ['10\n10 9 8 7 6 5 4 3 2 1', '1 2 3 4 5\n6 7 8 9 10', 3, false],
  ['100000\n(números aleatórios)', '(100000 números em ordem crescente)', 3, false],
  ['15\n3 1 2 6 5 4 9 8 7 12 11 10 15 14 13', '1 2 3 4 5\n6 7 8 9 10\n11 12 13 14 15', 3, true],
  ['100000\n(ordem decrescente)', '(100000 números em ordem crescente)', 3, false],
], [1, 1, 2, 2, 1, 1]);

const ex = (o: Partial<Exercicio> & Pick<Exercicio, 'id' | 'turmaId' | 'titulo' | 'prazo' | 'abre'>): Exercicio => ({
  descricao: 'Leia a entrada, processe e imprima a saída no formato do exemplo.\n\n## Entrada\n\nA primeira linha traz um inteiro `N`.\n\n## Saída\n\nUma linha com o resultado.',
  linguagem: 'C', tipos: ['.c', '.h', 'Makefile', '.zip'], multiplos: true, maxMB: 1, casosAbertos: true,
  casos: casosDe(`${o.id}`, [['3\n1 2 3', '6', 2], ['1\n5', '5', 2], ['4\n0 0 0 0', '0', 2]]), arquivosProfessor: [], ...o,
});

const exercicios: Exercicio[] = [
  ex({
    id: 'e1', turmaId: 't1', titulo: 'Lista 3 — Ordenação de vetores', abre: '2026-11-28T08:00:00-03:00', prazo: '2026-12-12T23:59:00-03:00',
    descricao: 'Leia um inteiro `N` e, em seguida, `N` números inteiros. Imprima-os em ordem crescente, separados por espaço, **cinco por linha**.\n\nA solução precisa terminar em até 3 segundos para `N = 100000`, então um algoritmo O(n²) não passa nos casos maiores.\n\n## Organização do código\n\nSepare o programa em pelo menos dois arquivos:\n\n- `ordenacao.c` e `ordenacao.h`: a função `void ordenar(int *v, int n)`.\n- `main.c`: leitura, chamada de `ordenar` e impressão.\n\nSem Makefile, os `.c` são compilados juntos com `gcc -O2 -lm`.\n\n## Exemplo\n\n```\nentrada:\n5\n42 7 19 3 8\n\nsaída:\n3 7 8 19 42\n```',
    casos: e1Casos, arquivosProfessor: [{ nome: 'ordenacao.h', tamanhoKB: 0.6 }, { nome: 'casos-abertos.zip', tamanhoKB: 3.2 }],
  }),
  ex({ id: 'e2', turmaId: 't1', titulo: 'Lista 2 — Recursão', abre: '2026-11-14T08:00:00-03:00', prazo: '2026-12-02T23:59:00-03:00' }),
  ex({ id: 'e3', turmaId: 't1', titulo: 'Lista 1 — Ponteiros', abre: '2026-11-03T08:00:00-03:00', prazo: '2026-11-21T23:59:00-03:00' }),
  ex({ id: 'e4', turmaId: 't1', titulo: 'Prova prática 1', abre: '2026-11-14T14:00:00-03:00', prazo: '2026-11-14T16:00:00-03:00', multiplos: false, tipos: ['.c'] }),
  ex({ id: 'e5', turmaId: 't1', titulo: 'Lista 4 — Listas encadeadas', abre: '2027-01-05T08:00:00-03:00', prazo: '2027-01-19T23:59:00-03:00' }),
  ex({ id: 'e6', turmaId: 't2', titulo: 'Lista de exercícios 5', abre: '2026-12-01T08:00:00-03:00', prazo: '2026-12-14T18:00:00-03:00', linguagem: 'Python', tipos: ['.py'] }),
  ex({ id: 'e7', turmaId: 't3', titulo: 'Projeto — Árvores binárias', abre: '2026-12-01T08:00:00-03:00', prazo: '2026-12-19T23:59:00-03:00' }),
];

function resultados(e: Exercicio, falhas: Record<number, string>): ResultadoCaso[] {
  return e.casos.map((c, i) => {
    const n = i + 1;
    const motivo = falhas[n];
    const r: ResultadoCaso = { casoId: c.id, n, ok: !motivo, tempoS: motivo?.startsWith('Tempo') ? e.casos[i]!.tempoS : 0.02 + i * 0.07, memMB: 1.2 + i * 1.4 };
    if (motivo) {
      r.motivo = motivo;
      if (motivo.startsWith('Saída')) { r.esperado = c.saida; r.obtido = c.saida.replace(/(\d+) (\d+) (\d+)$/, '$1 $3 $2'); }
    }
    return r;
  });
}

const notaDe = (e: Exercicio, rs: ResultadoCaso[]): number => {
  const total = e.casos.reduce((a, c) => a + c.peso, 0);
  const ok = rs.reduce((a, r) => a + (r.ok ? (e.casos.find((c) => c.id === r.casoId)?.peso ?? 0) : 0), 0);
  return total ? Math.round((ok / total) * 100) / 10 : 0;
};

function sub(id: number, exId: string, quando: string, falhas: Record<number, string>, arquivos: string[], erro?: string): Submissao {
  const e = exercicios.find((x) => x.id === exId)!;
  const rs = erro ? [] : resultados(e, falhas);
  return {
    id, exercicioId: exId, alunoId: 'u1', quando, principal: arquivos[0] ?? 'main.c',
    arquivos: arquivos.map((nome, i) => ({ nome, tamanhoKB: 0.8 + i * 1.3 })),
    etapa: 'concluida', erroCompilacao: erro, resultados: rs, nota: erro ? 0 : notaDe(e, rs),
    tempos: { fila: 0.4, compilacao: 1.2, execucao: erro ? 0 : 6.8 },
  };
}

const ERRO_H = "main.c:3:10: fatal error: ordenacao.h: No such file or directory\n    3 | #include \"ordenacao.h\"\n      |          ^~~~~~~~~~~~~~\ncompilation terminated.";

const submissoes: Submissao[] = [
  sub(4821, 'e1', '2026-12-09T13:54:00-03:00', { 5: 'Saída diferente na linha 3', 6: 'Tempo excedido (limite de 3 s)' }, ['main.c', 'ordenacao.c', 'ordenacao.h']),
  sub(4790, 'e1', '2026-12-08T21:14:00-03:00', { 4: 'Tempo excedido (limite de 3 s)', 5: 'Saída diferente na linha 3', 6: 'Tempo excedido (limite de 3 s)' }, ['main.c', 'ordenacao.c', 'ordenacao.h']),
  sub(4755, 'e1', '2026-12-08T20:02:00-03:00', {}, ['main.c', 'ordenacao.c'], ERRO_H),
  sub(4700, 'e2', '2026-12-02T20:30:00-03:00', {}, ['main.c']),
  sub(4600, 'e3', '2026-11-21T19:10:00-03:00', { 2: 'Saída diferente na linha 1' }, ['main.c']),
  sub(4500, 'e4', '2026-11-14T15:40:00-03:00', { 3: 'Tempo excedido (limite de 2 s)' }, ['main.c']),
];

// Notas dos demais alunos (só para a visão do professor). Nulo = sem envio.
export const NOTAS_BASE: Record<string, Record<string, number | null>> = {
  u2: { e1: 8.5, e2: 10, e3: 9, e4: 10 }, u3: { e1: 7.5, e2: 10, e3: 8, e4: 8.5 },
  u4: { e1: null, e2: 6, e3: 7, e4: 10 }, u5: { e1: 5, e2: 9, e3: 8, e4: 8 },
  u6: { e1: 3, e2: 5, e3: 4, e4: 10 }, u7: { e1: null, e2: null, e3: 4, e4: 6 },
  u8: { e1: 10, e2: 10, e3: 10, e4: 10 }, u9: { e1: null, e2: null, e3: 3, e4: 4 },
  u10: { e1: 7.5, e2: 8, e3: 8, e4: 9 },
};

export function semente(): Estado {
  return {
    v: VERSAO_DADOS, usuarioId: null, tema: 'auto',
    usuarios: structuredClone(usuarios), matriculas: structuredClone(matriculas), turmas: structuredClone(turmas),
    exercicios: structuredClone(exercicios), submissoes: structuredClone(submissoes),
    tickets: [
      { id: 31, assunto: 'Não consigo enviar um arquivo .cpp', mensagem: 'O envio recusa meu arquivo. O exercício aceita C++?', quando: '2026-12-05T10:20:00-03:00', estado: 'resolvido', autorId: 'u1' },
    ],
    avisos: [
      { id: 1, titulo: 'Novidade', texto: 'Agora é possível enviar vários arquivos de uma vez. Escolha todos os .c e .h juntos na página do exercício.', nivel: 'info', ativo: true },
      { id: 2, titulo: 'Manutenção', texto: 'O corretor ficará fora do ar no sábado, das 02:00 às 04:00.', nivel: 'warn', ativo: false },
    ],
    avisoFechado: false, proximaSub: 4900,
  };
}
