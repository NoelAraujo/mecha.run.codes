// Modelos do mockup. Espelham o que existe no mecha.run.codes (Users, Offerings, Exercises, Commits...).

export type PapelTurma = 'aluno' | 'monitor' | 'professor';

export interface Usuario {
  id: string;
  nome: string;
  email: string;
  nusp: string;
  universidade: string;
  pendente?: boolean;
  /** Tipo global da conta. "admin" pode usar "Ver como". */
  tipo: 'aluno' | 'professor' | 'admin';
}

export interface Turma {
  id: string;
  codigo: string;
  nome: string;
  periodo: string;
  professorId: string;
  /** Código que o aluno digita para entrar na turma (Enrollments::enroll). */
  codigoMatricula: string;
  descricao: string;
}

export interface Matricula {
  turmaId: string;
  usuarioId: string;
  papel: PapelTurma;
  banido: boolean;
}

export interface Caso {
  id: string;
  entrada: string;
  saida: string;
  entradaTipo?: 1 | 2;
  saidaTipo?: 1 | 2 | 3 | 4;
  entradaNome?: string;
  saidaNome?: string;
  entradaBase64?: string;
  saidaBase64?: string;
  tempoS: number;
  peso: number;
  visivel: boolean;
  /** Controles independentes de visibilidade para o aluno. */
  mostrarEntrada?: boolean;
  mostrarEsperado?: boolean;
  mostrarObtido?: boolean;
  /** Grupo do pacote de testes do exercício; gerenciado só pelo pacote. */
  grupo?: string;
  /** Identificador do caso na API, quando o dado veio do servidor. */
  apiId?: number;
  /** Pacote de testes do professor; null é ausência confirmada, undefined é indisponível. */
  ctestSuite?: { filename: 'ctest-suite.zip'; size_bytes: number } | null;
  ctestSuiteLoaded?: boolean;
  ctestSuiteLoadFailed?: boolean;
}

export interface Exercicio {
  id: string;
  turmaId: string;
  titulo: string;
  /** Markdown simples (parágrafos, listas, `código`, blocos). */
  descricao: string;
  abre: string; // ISO
  prazo: string; // ISO
  linguagem: string;
  tipos: string[]; // extensões aceitas, ex.: ['.c', '.h', 'Makefile']
  multiplos: boolean;
  publico?: boolean;
  assunto?: string;
  dificuldade?: string;
  maxMB: number;
  /** Limite máximo de submissões por aluno; null ou undefined significa sem limite. */
  limiteSubmissoes?: number | null;
  /** Quantidade total de submissões já registradas pela API para o usuário atual. */
  tentativasUsadas?: number;
  casosAbertos: boolean;
  casos: Caso[];
  arquivosProfessor: { nome: string; tamanhoKB: number }[];
}

export interface ArquivoEnviado {
  nome: string;
  tamanhoKB: number;
  conteudo?: string;
}

export type EtapaSub = 'fila' | 'compilando' | 'executando' | 'concluida';

export interface ResultadoCaso {
  casoId: string;
  grupo?: string;
  n: number;
  ok: boolean;
  motivo?: string;
  tempoS: number;
  memMB: number;
  /** Entrada do caso, quando a API a libera para este usuário. */
  entrada?: string;
  esperado?: string;
  obtido?: string;
  /** A API liberou a entrada para este usuário (professor, monitor ou caso público). */
  mostrarEntrada?: boolean;
  /** A API liberou a saída esperada para este usuário. */
  mostrarEsperado?: boolean;
  /** A API liberou a saída do aluno para este usuário. */
  mostrarObtido?: boolean;
  /** Estado explícito da saída: disponível, oculta, binária, ausente ou não armazenada. */
  saidaEstado?: 'available' | 'binary' | 'not_stored' | 'unavailable' | 'withheld';
  ctestSummary?:
    | { kind: 'ctest'; passed: number; failed: number; skipped: number; failure_names: string[]; result: 'passed' | 'runtime_signal' | 'no_tests_executed' | 'execution_failed' | 'assertion_failure' | 'failed' }
    | { kind: 'ctest'; report: 'missing' | 'invalid' | 'incomplete'; result: 'failed' };
}

export interface Submissao {
  id: number;
  exercicioId: string;
  alunoId: string;
  quando: string; // ISO
  arquivos: ArquivoEnviado[];
  principal: string;
  etapa: EtapaSub;
  erroCompilacao?: string;
  /** Falha de transporte antes de a API aceitar a entrega; os arquivos continuam no formulário. */
  erroEnvio?: string;
  resultados: ResultadoCaso[];
  nota: number;
  comentarios?: { autor: string; texto: string }[];
  tempos: { fila: number; compilacao: number; execucao: number };
}

export interface Ticket {
  id: number;
  assunto: string;
  mensagem: string;
  quando: string;
  estado: 'aberto' | 'resolvido';
  autorId: string;
  respostas?: { autor: string; texto: string }[];
}

export interface Aviso {
  id: number;
  titulo: string;
  texto: string;
  nivel: 'info' | 'warn';
  ativo: boolean;
}

export interface Estado {
  v: number;
  usuarioId: string | null;
  usuarios: Usuario[];
  tema: 'auto' | 'claro' | 'escuro';
  matriculas: Matricula[];
  exercicios: Exercicio[];
  turmas: Turma[];
  submissoes: Submissao[];
  tickets: Ticket[];
  avisos: Aviso[];
  avisoFechado: boolean;
  proximaSub: number;
  instituicoes?: string[];
  listas?: { id: string; turmaId: string; titulo: string; prazo: string; exercicios: string[]; publicada: boolean }[];
}
