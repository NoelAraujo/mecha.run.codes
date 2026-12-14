// Ponte entre a API Django e o estado usado pelas páginas do mockup.
// Este é o único cliente da API do mockup; o estado local é só cache de renderização.
// A hidratação substitui o estado por dados do servidor e o envio vai para a fila real.
import { estado } from './store';
import { limparCacheSecoes } from './section-loader';
import { parseCtestSummary } from './ctest-suite';
import type { CTestSummary } from './ctest-suite';
import type {
  Caso, Estado, EtapaSub, Exercicio, Matricula, PapelTurma, ResultadoCaso, Submissao, Turma, Usuario,
} from './types';

const API = '/api/v1';
let token = '';
let googleEnabled = false;
let csrfInFlight: Promise<{ csrf_token: string; google_enabled?: boolean }> | null = null;
let profileCache: { at: number; data: RealProfile } | null = null;
const PROFILE_TTL = 15_000;
let hidratacaoCompleta = false;
let deepInFlight: Promise<void> | null = null;

export const isHydrationComplete = (): boolean => hidratacaoCompleta;

export interface RealProfile {
  email: string;
  is_admin: boolean;
  can_create_offerings: boolean;
}

interface Offering {
  id: number;
  course_id: number;
  year: number;
  term: number;
  classroom: string | null;
}

interface ExerciseSummary {
  id: number;
  offering_id: number;
  title: string;
  description: string | null;
  open_date: string | null;
  deadline: string;
  max_submissions?: number | null;
}

interface SubmissionSummary {
  id: number;
  exercise_id: number;
  status: number;
  score: string | null;
  commit_time: string;
  user_email_id?: string;
}

interface SubmissionDetail extends SubmissionSummary {
  diagnostic?: string | null;
  diagnostic_detail?: string | null;
  execution?: { executor: string; runtime: string } | null;
}

interface SubmissionBundle extends SubmissionDetail {
  cases: CaseResult[];
  comments: Comment[];
}

interface CaseResult {
  exercise_case_id: number;
  status: number;
  cputime: string;
  memused: number;
  diagnostic?: string;
  input?: string | null;
  show_input?: boolean;
  expected_output?: string | null;
  show_expected_output?: boolean;
  user_output?: string | null;
  show_user_output?: boolean;
  user_output_state?: 'available' | 'binary' | 'unavailable' | 'withheld';
  ctest_summary?: CTestSummary | null;
  test_group?: string | null;
}

interface Comment {
  id: number;
  author_email: string;
  text: string;
  created_at: string;
}

interface ApiError extends Error {
  status: number;
}

function failure(status: number, message: string): ApiError {
  const error = new Error(message) as ApiError;
  error.status = status;
  return error;
}

function apiMessage(data: unknown): string {
  if (typeof data === 'string') return data;
  if (Array.isArray(data)) return data.map(apiMessage).filter(Boolean).join(' · ');
  if (data && typeof data === 'object') {
    const detail = (data as { detail?: unknown }).detail;
    if (detail != null) return apiMessage(detail);
    return Object.entries(data).map(([key, value]) => `${key}: ${apiMessage(value)}`).filter((item) => !item.endsWith(': ')).join(' · ');
  }
  return '';
}

async function parse(response: Response, endpoint: string): Promise<unknown> {
  const body = await response.text();
  let data: unknown = null;
  if (body.trim()) {
    try {
      data = JSON.parse(body);
    } catch {
      throw failure(response.status, `${endpoint} respondeu com HTTP ${response.status} e conteúdo fora do formato JSON. Confira se o site encaminha /api/v1 ao backend Django.`);
    }
  }
  if (!response.ok) {
    throw failure(response.status, apiMessage(data) || `Falha na API (${response.status}).`);
  }
  return data;
}

export async function sessionConfig(): Promise<{ csrf_token: string; google_enabled?: boolean }> {
  if (token) return { csrf_token: token, google_enabled: googleEnabled };
  if (csrfInFlight) return csrfInFlight;
  csrfInFlight = (api('/session/csrf') as Promise<{ csrf_token: string; google_enabled?: boolean }>)
    .then((data) => {
      token = data.csrf_token;
      googleEnabled = Boolean(data.google_enabled);
      return data;
    })
    .finally(() => { csrfInFlight = null; });
  return csrfInFlight;
}

export async function csrf(): Promise<string> {
  return (await sessionConfig()).csrf_token;
}

export async function api(path: string, init: RequestInit = {}): Promise<unknown> {
  const headers = new Headers(init.headers);
  headers.set('Accept', 'application/json');
  if (init.method && init.method !== 'GET') headers.set('X-CSRFToken', await csrf());
  if (init.body && typeof init.body === 'string') headers.set('Content-Type', 'application/json');
  const endpoint = `${API}${path}`;
  return parse(await fetch(endpoint, { ...init, headers, credentials: 'same-origin' }), endpoint);
}

/** Baixa um anexo autenticado (CSV, ZIP ou arquivo de entrega) sem expor a URL da API. */
export async function apiDownload(path: string, fallback: string): Promise<void> {
  const response = await fetch(`${API}${path}`, { headers: { Accept: '*/*' }, credentials: 'same-origin' });
  if (!response.ok) {
    const body = await response.text();
    let message = `Falha ao baixar (${response.status}).`;
    try { message = apiMessage(JSON.parse(body)) || message; } catch { /* resposta não JSON */ }
    throw failure(response.status, message);
  }
  const disposition = response.headers.get('Content-Disposition') ?? '';
  const match = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(disposition);
  let name = fallback;
  if (match?.[1]) {
    try { name = decodeURIComponent(match[1]); } catch { name = match[1]; }
  }
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement('a');
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export async function loginReal(email: string, password: string): Promise<void> {
  profileCache = null;
  await csrf();
  const data = await api('/session/login', {
    method: 'POST',
    body: JSON.stringify({ email, password }),
  }) as { csrf_token: string };
  token = data.csrf_token;
}

export async function logoutReal(): Promise<void> {
  try {
    await api('/session/logout', { method: 'POST' });
  } finally {
    token = '';
    googleEnabled = false;
    profileCache = null;
    hidratacaoCompleta = false;
    limparCacheSecoes();
  }
}

export async function hasSession(): Promise<boolean> {
  try {
    await api('/teaching/profile');
    return true;
  } catch (error) {
    if ((error as ApiError).status === 401 || (error as ApiError).status === 403) return false;
    throw error;
  }
}

const papel = (role: number): PapelTurma => role === 2 ? 'professor' : role === 1 ? 'monitor' : 'aluno';
const etapa = (status: number): EtapaSub => {
  if (status === 0 || status === 11) return 'fila';
  if (status === 1) return 'compilando';
  if (status === 2 || status === 3 || status === 10) return 'executando';
  return 'concluida';
};
const extensao = (extension: string): string => extension === 'zip' ? '.zip' : `.${extension}`;
const linguagem = (extension: string): string => ({
  c: 'C', cpp: 'C++', py: 'Python', java: 'Java', f90: 'Fortran', jl: 'Julia', cs: 'C#', go: 'Go', rs: 'Rust',
}[extension] ?? 'C');
const motivo = (diagnostic?: string): string => ({
  correct: 'Aceito',
  malformed: 'Saída malformada',
  incorrect: 'Saída diferente',
  time_limit: 'Tempo excedido',
  output_limit: 'Limite de saída excedido',
  runtime_error: 'Erro de execução',
  checker_error: 'Erro interno do corretor',
  compilation_failed: 'Falha de compilação',
}[diagnostic ?? ''] ?? 'Incorreto');

function usuario(email: string, tipo: Usuario['tipo'] = 'aluno'): Usuario {
  return { id: email, nome: email, email, nusp: '', universidade: '', tipo };
}


async function mapLimit<T, R>(
  items: T[],
  limit: number,
  fn: (item: T) => Promise<R>,
): Promise<R[]> {
  const results = new Array<R>(items.length);
  let proximo = 0;
  async function trabalhador(): Promise<void> {
    for (;;) {
      const indice = proximo++;
      if (indice >= items.length) return;
      results[indice] = await fn(items[indice]!);
    }
  }
  await Promise.all(Array.from({ length: Math.min(limit, items.length) }, trabalhador));
  return results;
}

async function optional(path: string, signal?: AbortSignal): Promise<unknown | null> {
  try { return await api(path, signal ? { signal } : {}); } catch (error) {
    if ((error as ApiError).status === 404 || (error as ApiError).status === 403) return null;
    throw error;
  }
}

function casoDe(id: string, entrada: string, saida: string, seconds: number, visible: boolean, apiId?: number,
  files: { input_type?: number; input_filename?: string | null; input_base64?: string | null;
    output_type?: number; output_filename?: string | null; output_base64?: string | null;
    weight?: number | null; show_input?: boolean; show_expected_output?: boolean; show_user_output?: boolean } = {}): Caso {
  const peso = typeof files.weight === 'number' && Number.isFinite(files.weight) && files.weight >= 0
    ? Math.round(files.weight) : 1;
  const mostrarEntrada = files.show_input ?? visible;
  const mostrarEsperado = files.show_expected_output ?? visible;
  const mostrarObtido = files.show_user_output ?? visible;
  return { id, entrada, saida, tempoS: seconds, peso,
    visivel: mostrarEntrada || mostrarEsperado || mostrarObtido,
    mostrarEntrada, mostrarEsperado, mostrarObtido,
    entradaTipo: files.input_type === 2 ? 2 : 1,
    saidaTipo: (files.output_type === 2 || files.output_type === 3 || files.output_type === 4)
      ? files.output_type : 1,
    entradaNome: files.input_filename ?? undefined,
    saidaNome: files.output_filename ?? undefined,
    entradaBase64: files.input_base64 ?? undefined,
    saidaBase64: files.output_base64 ?? undefined,
    ...(apiId ? { apiId } : {}) };
}

/** Conteúdo só entra no estado quando a API o liberou para o usuário atual. */
function casoLiberado(value: string | null | undefined, liberado: boolean | undefined): string | undefined {
  return liberado !== false && typeof value === 'string' ? value : undefined;
}

function resultadoCaso(cases: Caso[], result: CaseResult, index: number): ResultadoCaso {
  const found = cases.find((item) => item.apiId === result.exercise_case_id) ?? cases[index];
  const ok = result.status === 1;
  const entrada = casoLiberado(result.input, result.show_input);
  const esperado = casoLiberado(result.expected_output, result.show_expected_output);
  const obtido = casoLiberado(result.user_output, result.show_user_output);
  return {
    casoId: found?.id ?? `resultado-${result.exercise_case_id}`,
    n: index + 1,
    ok,
    motivo: ok ? undefined : result.test_group ? 'Testes falharam' : motivo(result.diagnostic),
    tempoS: Number(result.cputime) || 0,
    memMB: result.memused > 0 ? Math.round(result.memused / 1048576 * 10) / 10 : 0,
    entrada,
    esperado,
    obtido,
    mostrarEntrada: result.show_input !== false,
    mostrarEsperado: result.show_expected_output !== false,
    mostrarObtido: result.show_user_output !== false,
    saidaEstado: result.user_output_state,
    grupo: result.test_group ?? undefined,
    ctestSummary: parseCtestSummary(result.ctest_summary ? JSON.stringify(result.ctest_summary) : undefined) ?? undefined,
  };
}

/** Falha que impediu a execução; o motivo da recusa vem pronto da API. */
function erroDaEntrega(diagnostic?: string | null, detail?: string | null): string | undefined {
  if (diagnostic === 'forbidden_code') return detail ?? 'Entrega recusada pelo corretor.';
  return diagnostic === 'compilation_failed'
    ? 'A compilação falhou. Consulte o professor para ver o diagnóstico.' : undefined;
}

export function submissionFromBundle(
  exercise: Exercicio,
  bundle: SubmissionBundle,
  student: string,
): { submissao: Submissao; casos: Caso[] } {
  const casos = [...exercise.casos];
  const mapped = (bundle.cases ?? []).map((item, index) => {
    if (!casos[index]) {
      const id = `resultado-${item.exercise_case_id}`;
      casos.push(casoDe(id, '', '', 3, false, item.exercise_case_id));
    }
    return resultadoCaso(casos, item, index);
  });
  const diagnostic = bundle.diagnostic ?? undefined;
  return {
    casos,
    submissao: {
      id: bundle.id,
      exercicioId: exercise.id,
      alunoId: student,
      quando: bundle.commit_time,
      arquivos: [{ nome: `entrega-${bundle.id}`, tamanhoKB: 0 }],
      principal: `entrega-${bundle.id}`,
      etapa: etapa(bundle.status),
      erroCompilacao: erroDaEntrega(diagnostic, bundle.diagnostic_detail),
      resultados: mapped,
      nota: Number(bundle.score ?? 0) || 0,
      tempos: { fila: 0, compilacao: 0, execucao: mapped.reduce((sum, item) => sum + item.tempoS, 0) },
      comentarios: (bundle.comments ?? []).map((item) => ({ autor: item.author_email, texto: item.text })),
    },
  };
}

async function readProfile(): Promise<RealProfile> {
  const now = Date.now();
  if (profileCache && now - profileCache.at < PROFILE_TTL) return profileCache.data;
  const profile = await api('/teaching/profile') as RealProfile;
  profileCache = { at: now, data: profile };
  return profile;
}

export async function hydrateReal(options: { profundidade?: 'completa' | 'resumida' } = {}): Promise<boolean> {
  if (options.profundidade !== 'resumida') hidratacaoCompleta = false;
  let profile: RealProfile;
  try {
    profile = await readProfile();
  } catch (error) {
    if ((error as ApiError).status === 401 || (error as ApiError).status === 403) return false;
    throw error;
  }
  const offerings = await api('/offerings') as Offering[];
  const turmas: Turma[] = [];
  const exercicios: Exercicio[] = [];
  const matriculas: Matricula[] = [];
  const usuarios = new Map<string, Usuario>();
  const email = profile.email;
  usuarios.set(email, usuario(email, profile.is_admin ? 'admin' : profile.can_create_offerings ? 'professor' : 'aluno'));

  const porTurma = await mapLimit(offerings, 4, async (offering) => {
    const [permissions, list] = await Promise.all([
      optional(`/teaching/offerings/${offering.id}`) as Promise<
        { can_edit?: boolean; can_view_enrollments?: boolean; enrollment_code?: string | null } | null
      >,
      api(`/offerings/${offering.id}/exercises`) as Promise<ExerciseSummary[]>,
    ]);
    const canManage = Boolean(permissions?.can_view_enrollments);
    const role: PapelTurma = permissions?.can_edit ? 'professor' : canManage ? 'monitor' : 'aluno';
    const turma: Turma = {
      id: String(offering.id),
      codigo: `T${offering.id}`,
      nome: offering.classroom || `Turma ${offering.id}`,
      periodo: `${offering.year}/${offering.term}`,
      professorId: role === 'professor' ? email : '',
      codigoMatricula: permissions?.enrollment_code || '',
      descricao: '',
    };
    const [members, exList] = await Promise.all([
      canManage
        ? optional(`/offerings/${offering.id}/enrollments`) as Promise<
          { email: string; role: number; banned: boolean }[] | null
        >
        : Promise.resolve(null),
      mapLimit(list, 4, async (summary) => {
        const view = await optional(`/exercises/${summary.id}/student-view`) as {
          formats?: { extension: string; max_bytes: number }[];
          examples?: { input?: string; expected_output?: string }[];
          max_submissions?: number | null;
          submissions_used?: number;
          submissions_remaining?: number | null;
        } | null;
        const cases: Caso[] = (view?.examples ?? []).map((example, index) =>
          casoDe(`case-${index + 1}`, example.input ?? '', example.expected_output ?? '', 3, true),
        );
        const formats = view?.formats ?? [];
        const maxBytes = formats.reduce((max, item) => Math.max(max, item.max_bytes), 0);
        const exercise: Exercicio = {
          id: String(summary.id),
          turmaId: String(offering.id),
          titulo: summary.title,
          descricao: summary.description || 'Enunciado não disponível.',
          abre: summary.open_date ?? '1970-01-01T00:00:00Z',
          prazo: summary.deadline,
          linguagem: linguagem(formats[0]?.extension ?? 'c'),
          tipos: formats.length ? formats.map((item) => extensao(item.extension)) : ['.c'],
          multiplos: false,
          publico: false,
          maxMB: Math.max(1, Math.ceil(maxBytes / 1_000_000)),
          limiteSubmissoes: view?.max_submissions ?? summary.max_submissions ?? null,
          tentativasUsadas: typeof view?.submissions_used === 'number' ? view.submissions_used : undefined,
          casosAbertos: cases.some((item) => item.visivel),
          casos: cases,
          arquivosProfessor: [],
        };
        return exercise;
      }),
    ]);
    return { turma, role, members: members ?? [], exList };
  });

  for (const { turma, role, members, exList } of porTurma) {
    turmas.push(turma);
    matriculas.push({ turmaId: turma.id, usuarioId: email, papel: role, banido: false });
    for (const member of members) {
      if (member.role === 2 && !turma.professorId) turma.professorId = member.email;
      if (member.email === email) continue;
      if (!usuarios.has(member.email)) usuarios.set(member.email, usuario(member.email));
      matriculas.push({ turmaId: turma.id, usuarioId: member.email, papel: papel(member.role), banido: member.banned });
    }
    exercicios.push(...exList);
  }

  Object.assign(estado, {
    v: 4,
    usuarioId: email,
    usuarios: [...usuarios.values()],
    matriculas,
    turmas,
    exercicios,
    submissoes: [],
    tickets: [],
    avisos: [],
    avisoFechado: false,
    proximaSub: 1,
  } satisfies Partial<Estado>);

  if (options.profundidade !== 'resumida') {
    await hydrateDeepDetails();
  }
  return true;
}

/** Carrega os casos de teste detalhados de um exercício docente sob demanda. */
export async function loadExerciseTeachingCases(
  exerciseId: string,
  signal?: AbortSignal,
): Promise<Caso[]> {
  const exercise = estado.exercicios.find((item) => item.id === exerciseId);
  if (!exercise || !/^\d+$/.test(exerciseId)) return exercise?.casos ?? [];
  const id = Number(exerciseId);
  const rawCases = await optional(`/exercises/${id}/teaching/cases`, signal) as
    { id: number; cputime: number; input_type?: number; input_filename?: string | null; output_type?: number; output_filename?: string | null; show_input?: boolean; show_expected_output?: boolean; show_user_output?: boolean; test_group?: string | null; weight?: number }[] | null;
  if (!rawCases) return exercise.casos;
  const teachingCases = await mapLimit(rawCases, 4, async (item) => {
    const detail = await optional(`/exercises/${id}/teaching/cases/${item.id}`, signal) as
      { input?: string | null; output?: string | null; input_base64?: string | null; output_base64?: string | null;
        input_type?: number; input_filename?: string | null; output_type?: number; output_filename?: string | null;
        cputime?: number; weight?: number; show_input?: boolean; show_expected_output?: boolean; show_user_output?: boolean } | null;
    const showInput = Boolean(detail?.show_input ?? item.show_input);
    const showExpected = Boolean(detail?.show_expected_output ?? item.show_expected_output);
    const showUser = Boolean(detail?.show_user_output ?? item.show_user_output);
    const caso = casoDe(`case-${item.id}`, detail?.input ?? '', detail?.output ?? '',
      detail?.cputime ?? item.cputime ?? 3, showInput || showExpected || showUser, item.id,
      {
        ...(detail ?? item),
        weight: detail?.weight ?? item.weight ?? 1,
        show_input: showInput,
        show_expected_output: showExpected,
        show_user_output: showUser,
      });
    return item.test_group ? { ...caso, grupo: item.test_group } : caso;
  });
  exercise.casos = teachingCases;
  exercise.casosAbertos = teachingCases.some((item) => item.visivel);
  return teachingCases;
}

/** Carrega as entregas recentes apenas dos exercícios de uma turma específica. */
export async function loadOfferingSubmissions(
  offeringId: string,
  limit = 20,
  signal?: AbortSignal,
): Promise<void> {
  const alvos = estado.exercicios.filter((ex) => ex.turmaId === offeringId && /^\d+$/.test(ex.id));
  await mapLimit(alvos, 4, (ex) => refreshExerciseSubmissions(ex.id, limit, signal));
}

/** Carrega uma submissão individual (com casos e comentários) sob demanda. */
export async function loadSubmissionById(
  id: number,
  signal?: AbortSignal,
): Promise<Submissao | null> {
  const bundle = await api(`/submissions/${id}/bundle`, signal ? { signal } : {}) as SubmissionBundle;
  const exercise = estado.exercicios.find((item) => item.id === String(bundle.exercise_id));
  if (!exercise) return null;
  const student = bundle.user_email_id ?? estado.usuarioId ?? '';
  if (student && !estado.usuarios.some((u) => u.id === student)) {
    estado.usuarios.push(usuario(student));
  }
  const { submissao, casos } = submissionFromBundle(exercise, bundle, student);
  exercise.casos = casos;
  const idx = estado.submissoes.findIndex((s) => s.id === submissao.id);
  if (idx >= 0) estado.submissoes[idx] = submissao;
  else estado.submissoes.unshift(submissao);
  return submissao;
}

/** Completa entregas iniciais em paralelo reaproveitando o bootstrap; casos docentes carregam sob demanda. */
export async function hydrateDeepDetails(): Promise<void> {
  if (deepInFlight) return deepInFlight;
  const email = estado.usuarioId;
  if (!email) return;
  deepInFlight = (async () => {
    const usuarios = new Map<string, Usuario>(estado.usuarios.map((u) => [u.id, u]));
    const submissoes: Submissao[] = [];

    const resultados = await mapLimit(estado.exercicios, 4, async (exercise) => {
      if (!/^\d+$/.test(exercise.id)) return { exercise, bundle: [] as SubmissionBundle[] };
      const bundle = await submissionBundle(Number(exercise.id), 20, 0);
      return { exercise, bundle };
    });

    for (const { exercise, bundle } of resultados) {
      for (const item of bundle) {
        const student = item.user_email_id ?? email;
        if (!usuarios.has(student)) usuarios.set(student, usuario(student));
        const { submissao, casos } = submissionFromBundle(exercise, item, student);
        submissoes.push(submissao);
        const conhecidos = new Set(exercise.casos.map((caso) => caso.apiId ?? caso.id));
        for (const caso of casos) {
          const chave = caso.apiId ?? caso.id;
          if (!conhecidos.has(chave)) { exercise.casos.push(caso); conhecidos.add(chave); }
        }
      }
    }

    const proximo = submissoes.reduce((max, item) => Math.max(max, item.id), 0) + 1;
    estado.usuarios = [...usuarios.values()];
    estado.submissoes = submissoes;
    estado.proximaSub = proximo;
    hidratacaoCompleta = true;
    window.dispatchEvent(new CustomEvent('rc:hidratacao', { detail: 'completa' }));
  })().finally(() => { deepInFlight = null; });
  return deepInFlight;
}

export interface UploadResult {
  id: number;
  status: number;
  score: string | null;
  commit_time: string;
}

export async function addEnrollment(offeringId: number, email: string, role: number, banned = false): Promise<void> {
  await api(`/offerings/${offeringId}/enrollments`, {
    method: 'POST',
    body: JSON.stringify({ email, role, banned }),
  });
}

export async function uploadSubmission(exerciseId: number, file: File): Promise<UploadResult> {
  await csrf();
  const body = new FormData();
  body.append('file', file);
  body.append('attempt', crypto.randomUUID());
  return api(`/exercises/${exerciseId}/submissions`, { method: 'POST', body }) as Promise<UploadResult>;
}

export async function submissionDetail(id: number): Promise<SubmissionDetail> {
  return api(`/submissions/${id}`) as Promise<SubmissionDetail>;
}

export async function submissionItemBundle(id: number): Promise<SubmissionBundle> {
  return api(`/submissions/${id}/bundle`) as Promise<SubmissionBundle>;
}

export async function submissionBundle(
  exerciseId: number,
  limit = 100,
  offset = 0,
  signal?: AbortSignal,
): Promise<SubmissionBundle[]> {
  return await api(
    `/exercises/${exerciseId}/submission-bundle?limit=${limit}&offset=${offset}`,
    signal ? { signal } : {},
  ) as SubmissionBundle[];
}

/** Recarrega do servidor as entregas mais recentes de um exercício no estado local. */
export async function refreshExerciseSubmissions(
  exerciseId: string,
  limit = 100,
  signal?: AbortSignal,
): Promise<void> {
  const exercise = estado.exercicios.find((item) => item.id === exerciseId);
  if (!exercise || !/^\d+$/.test(exerciseId)) return;
  const bundle = await submissionBundle(Number(exerciseId), limit, 0, signal);
  const novas: Submissao[] = [];
  for (const item of bundle) {
    const student = item.user_email_id ?? estado.usuarioId ?? '';
    if (student && !estado.usuarios.some((u) => u.id === student)) {
      estado.usuarios.push({ id: student, nome: student, email: student, nusp: '', universidade: '', tipo: 'aluno' });
    }
    const { submissao, casos } = submissionFromBundle(exercise, item, student);
    novas.push(submissao);
    const conhecidos = new Set(exercise.casos.map((caso) => caso.apiId ?? caso.id));
    for (const caso of casos) {
      const chave = caso.apiId ?? caso.id;
      if (!conhecidos.has(chave)) { exercise.casos.push(caso); conhecidos.add(chave); }
    }
  }
  estado.submissoes = [
    ...novas,
    ...estado.submissoes.filter((s) => s.exercicioId !== exerciseId),
  ];
}

/** Carrega mais uma página do histórico e atualiza o estado sem redesenhar a rota. */
export async function loadSubmissionPage(
  exerciseId: string,
  offset: number,
  limit = 20,
): Promise<number> {
  const exercise = estado.exercicios.find((item) => item.id === exerciseId);
  if (!exercise || !/^\d+$/.test(exerciseId)) return 0;
  const bundle = await submissionBundle(Number(exerciseId), limit, offset);
  for (const item of bundle) {
    const student = item.user_email_id ?? estado.usuarioId ?? '';
    if (student && !estado.usuarios.some((u) => u.id === student)) {
      estado.usuarios.push({ id: student, nome: student, email: student, nusp: '', universidade: '', tipo: 'aluno' });
    }
    if (estado.submissoes.some((s) => s.id === item.id)) continue;
    const { submissao, casos } = submissionFromBundle(exercise, item, student);
    estado.submissoes.push(submissao);
    exercise.casos = casos;
  }
  return bundle.length;
}

export async function submissionCases(id: number): Promise<CaseResult[]> {
  return api(`/submissions/${id}/cases`) as Promise<CaseResult[]>;
}

export function mapSubmission(
  exercise: Exercicio, detail: SubmissionDetail, student: string, results: CaseResult[],
  comments: Comment[] = [],
): Submissao {
  const casos = [...exercise.casos];
  results.forEach((item, index) => {
    if (!casos[index]) {
      casos.push(casoDe(`resultado-${item.exercise_case_id}`, '', '', 3, false, item.exercise_case_id));
    }
  });
  exercise.casos = casos;
  const mapped = results.map((item, index) => resultadoCaso(casos, item, index));
  return {
    id: detail.id,
    exercicioId: exercise.id,
    alunoId: student,
    quando: detail.commit_time,
    arquivos: [{ nome: `entrega-${detail.id}`, tamanhoKB: 0 }],
    principal: `entrega-${detail.id}`,
    etapa: etapa(detail.status),
    erroCompilacao: erroDaEntrega(detail.diagnostic, detail.diagnostic_detail),
    resultados: mapped,
    nota: Number(detail.score ?? 0) || 0,
    tempos: { fila: 0, compilacao: 0, execucao: mapped.reduce((sum, item) => sum + item.tempoS, 0) },
    comentarios: comments.map((item) => ({ autor: item.author_email, texto: item.text })),
  };
}

export interface Format {
  id: number;
  name: string;
  extension: string;
}

export interface ReferenceRun {
  id: number;
  status: 'queued' | 'running' | 'succeeded' | 'failed' | 'cancelled';
  checked_cases: number;
  correct_cases: number;
  score: string | null;
  expected_score: string;
  error: string;
  results: {
    case_id: number;
    status: number | null;
    output: string;
    expected: string;
    stderr: string;
    signal: string;
  }[];
}

export interface ExercisePayload {
  title: string;
  description: string;
  open_date: string;
  deadline: string;
  markdown: boolean;
  allowed_files: number[];
  max_submissions?: number | null;
}

export async function offeringFormats(offeringId: number): Promise<Format[]> {
  return api(`/offerings/${offeringId}/teaching/formats`) as Promise<Format[]>;
}

export async function saveExercise(
  exerciseId: number | null, offeringId: number, payload: ExercisePayload,
): Promise<{ id: number }> {
  const path = exerciseId === null ? `/offerings/${offeringId}/exercises` : `/exercises/${exerciseId}`;
  return api(path, {
    method: exerciseId === null ? 'POST' : 'PATCH',
    body: JSON.stringify({ type: 0, show_before_opening: false, public: false, ...payload }),
  }) as Promise<{ id: number }>;
}

export async function updateCase(exerciseId: number, caseId: number, payload: Record<string, unknown>): Promise<void> {
  await api(`/exercises/${exerciseId}/teaching/cases/${caseId}`, {
    method: 'PATCH', body: JSON.stringify(payload),
  });
}

export async function createCases(exerciseId: number, cases: Record<string, unknown>[]): Promise<number[]> {
  const data = await api(`/exercises/${exerciseId}/teaching/cases`, {
    method: 'POST', body: JSON.stringify({ cases }),
  }) as { ids: number[] };
  return data.ids;
}

export async function deleteCase(exerciseId: number, caseId: number): Promise<void> {
  await api(`/exercises/${exerciseId}/teaching/cases/${caseId}`, { method: 'DELETE' });
}

export async function startReference(exerciseId: number, file: File): Promise<ReferenceRun> {
  await csrf();
  const body = new FormData();
  body.append('file', file);
  return api(`/exercises/${exerciseId}/teaching/reference-runs`, { method: 'POST', body }) as Promise<ReferenceRun>;
}

export async function referenceRun(exerciseId: number, runId: number): Promise<ReferenceRun> {
  return api(`/exercises/${exerciseId}/teaching/reference-runs/${runId}`) as Promise<ReferenceRun>;
}

export async function requeueSubmission(id: number): Promise<void> {
  await api(`/submissions/${id}/teaching/requeue`, { method: 'POST' });
}

export async function regradeExercise(id: number): Promise<void> {
  await api(`/exercises/${id}/teaching/jobs`, {
    method: 'POST', body: JSON.stringify({ kind: 'regrade' }),
  });
}


export async function submissionComments(id: number): Promise<Comment[]> {
  return api(`/submissions/${id}/comments`) as Promise<Comment[]>;
}

export async function addComment(id: number, text: string): Promise<void> {
  await api(`/submissions/${id}/comments`, {
    method: 'POST', body: JSON.stringify({ text }),
  });
}


export interface CatalogCourse { id: number; code: string; title: string; university_id: number }
export interface Catalog { universities: { id: number; abbreviation: string; name: string }[]; courses: CatalogCourse[] }

export async function catalog(): Promise<Catalog> {
  return api('/teaching/catalog') as Promise<Catalog>;
}

export interface OfferingPayload {
  course: number;
  year: number;
  term: number;
  classroom: string;
  end_date: string;
  visible_to_enroll: boolean;
  enrollment_code: string;
}

export async function createOffering(payload: OfferingPayload): Promise<{ id: number }> {
  return api('/teaching/offerings', { method: 'POST', body: JSON.stringify(payload) }) as Promise<{ id: number }>;
}
