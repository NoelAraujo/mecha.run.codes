// Cliente tipado da administração acadêmica.
// Contratos conferidos em backend/apps/core/administration.py,
// backend/apps/core/teaching.py e backend/config/urls.py. Nenhum endpoint é inventado aqui:
// contas (GET/PATCH), atividade (GET) e instituições/disciplinas (GET/POST/PATCH).
import { api } from './real-data';

/** Conta devolvida por GET/PATCH /administration/accounts (AccountData). */
export interface ContaAdmin {
  email: string;
  name: string;
  type: number;
  confirmed: boolean;
  university_id: number | null;
}

/** Campos editáveis de uma conta; `email` é somente leitura na API. */
export interface ContaAtualizacao {
  name?: string;
  type?: number;
  confirmed?: boolean;
  university_id?: number | null;
}

/** Entrega devolvida por GET /administration/activity (ActivityData). */
export interface AtividadeAdmin {
  id: number;
  exercise_id: number;
  user_email_id: string;
  status: number;
  score: string | null;
  commit_time: string;
}

/** Instituição devolvida por /administration/universities (UniversityData). */
export interface InstituicaoAdmin {
  id: number;
  abbreviation: string;
  name: string;
  student_identifier_text: string | null;
  type: number | null;
  state: string | null;
}

export type InstituicaoEntrada = Omit<InstituicaoAdmin, 'id'>;

/** Disciplina/curso devolvida por /administration/courses (CourseData). */
export interface DisciplinaAdmin {
  id: number;
  code: string;
  title: string;
  university_id: number;
}

export type DisciplinaEntrada = Omit<DisciplinaAdmin, 'id'>;

/** Níveis globais de users.type, conforme deploy/verification/legacy-contract.md. */
export const PAPEIS: [number, string][] = [
  [0, 'Aluno'],
  [1, 'Assistente global (sem uso)'],
  [2, 'Professor'],
  [3, 'Administrador'],
  [4, 'Desenvolvedor'],
];

export const rotuloPapel = (type: number): string =>
  PAPEIS.find(([valor]) => valor === type)?.[1] ?? `Papel ${type}`;

/** Etapa derivada do status legado de commits, como no restante do site. */
export function etapaDaEntrega(status: number): { texto: string; tom: 'ok' | 'warn' | 'info' } {
  if (status === 0 || status === 11) return { texto: 'Na fila', tom: 'warn' };
  if (status === 1) return { texto: 'Compilando', tom: 'info' };
  if (status === 2 || status === 3 || status === 10) return { texto: 'Executando', tom: 'info' };
  return { texto: 'Finalizada', tom: 'ok' };
}

interface ErroComStatus {
  status?: unknown;
}

/**
 * Mensagem para a tela. Os detalhes de 401/403/404 saem da API em inglês,
 * então esses três casos recebem texto próprio; validações do backend já vêm em português.
 */
export function mensagemDaApi(erro: unknown, padrao: string): string {
  const status = typeof erro === 'object' && erro !== null && 'status' in erro
    ? Number((erro as ErroComStatus).status ?? 0)
    : 0;
  if (status === 401) return 'A sessão expirou. Entre novamente para continuar.';
  if (status === 403) return 'Sua conta não tem permissão de administração nesta instalação.';
  if (status === 404) return 'O registro não foi encontrado. Ele pode ter sido removido.';
  const texto = erro instanceof Error ? erro.message.trim() : '';
  return texto && texto !== 'Failed to fetch' ? texto : padrao;
}

export async function listarContas(busca = ''): Promise<ContaAdmin[]> {
  const termo = busca.trim();
  const parametros = termo ? `?search=${encodeURIComponent(termo)}` : '';
  return await api(`/administration/accounts${parametros}`) as ContaAdmin[];
}

export async function atualizarConta(email: string, dados: ContaAtualizacao): Promise<ContaAdmin> {
  return await api(`/administration/accounts/${encodeURIComponent(email)}`, {
    method: 'PATCH',
    body: JSON.stringify(dados),
  }) as ContaAdmin;
}

export async function listarAtividade(): Promise<AtividadeAdmin[]> {
  return await api('/administration/activity') as AtividadeAdmin[];
}

export async function listarInstituicoes(): Promise<InstituicaoAdmin[]> {
  return await api('/administration/universities') as InstituicaoAdmin[];
}

export async function criarInstituicao(dados: InstituicaoEntrada): Promise<InstituicaoAdmin> {
  return await api('/administration/universities', {
    method: 'POST',
    body: JSON.stringify(dados),
  }) as InstituicaoAdmin;
}

export async function atualizarInstituicao(id: number, dados: Partial<InstituicaoEntrada>): Promise<InstituicaoAdmin> {
  return await api(`/administration/universities/${id}`, {
    method: 'PATCH',
    body: JSON.stringify(dados),
  }) as InstituicaoAdmin;
}

export async function listarDisciplinas(): Promise<DisciplinaAdmin[]> {
  return await api('/administration/courses') as DisciplinaAdmin[];
}

export async function criarDisciplina(dados: DisciplinaEntrada): Promise<DisciplinaAdmin> {
  return await api('/administration/courses', {
    method: 'POST',
    body: JSON.stringify(dados),
  }) as DisciplinaAdmin;
}

export async function atualizarDisciplina(id: number, dados: Partial<DisciplinaEntrada>): Promise<DisciplinaAdmin> {
  return await api(`/administration/courses/${id}`, {
    method: 'PATCH',
    body: JSON.stringify(dados),
  }) as DisciplinaAdmin;
}

export interface SmtpConfigAdmin {
  source: 'database' | 'env' | 'none';
  configured: boolean;
  host: string;
  port: number;
  username: string;
  has_password: boolean;
  use_tls: boolean;
  use_ssl: boolean;
  from_email: string;
  timeout: number;
  updated_at: string | null;
  updated_by: string;
}

export interface SmtpConfigEntrada {
  host: string;
  port: number;
  username: string;
  password?: string;
  clear_password?: boolean;
  use_tls: boolean;
  use_ssl: boolean;
  from_email: string;
  timeout: number;
}

export interface SmtpTesteResultado {
  ok: boolean;
  mode: 'check_only' | 'send';
  source: 'database' | 'env' | 'none';
  host: string;
  port: number;
  detail: string;
}

export async function obterConfigSmtp(): Promise<SmtpConfigAdmin> {
  return await api('/administration/smtp') as SmtpConfigAdmin;
}

export async function salvarConfigSmtp(dados: SmtpConfigEntrada): Promise<SmtpConfigAdmin> {
  return await api('/administration/smtp', {
    method: 'PUT',
    body: JSON.stringify(dados),
  }) as SmtpConfigAdmin;
}

export async function resetarConfigSmtp(): Promise<SmtpConfigAdmin> {
  return await api('/administration/smtp', { method: 'DELETE' }) as SmtpConfigAdmin;
}

export async function testarConfigSmtp(dados: { check_only?: boolean; recipient?: string }): Promise<SmtpTesteResultado> {
  return await api('/administration/smtp/test', {
    method: 'POST',
    body: JSON.stringify(dados),
  }) as SmtpTesteResultado;
}

export interface LinguagemAdmin {
  id: number;
  name: string;
  extension: string;
  available: boolean;
  image_slug: string | null;
  image_status: 'ready' | 'building' | 'queued' | 'missing' | 'failed' | 'not_required';
  build_progress: number;
  build_stage: string;
  build_error: string;
  installed_version: string;
  available_versions: string[];
}

export async function listarLinguagensAdmin(): Promise<LinguagemAdmin[]> {
  return await api('/administration/languages') as LinguagemAdmin[];
}

export async function atualizarLinguagemAdmin(id: number, available: boolean): Promise<LinguagemAdmin> {
  return await api(`/administration/languages/${id}`, {
    method: 'PATCH',
    body: JSON.stringify({ available }),
  }) as LinguagemAdmin;
}

export async function compilarLinguagemAdmin(id: number, version?: string): Promise<LinguagemAdmin> {
  return await api(`/administration/languages/${id}/build`, {
    method: 'POST',
    body: JSON.stringify(version ? { version } : {}),
  }) as LinguagemAdmin;
}

export async function atualizarLinguagensEmLote(ids: number[], available: boolean): Promise<{ updated: number; available: boolean }> {
  return await api('/administration/languages/bulk', {
    method: 'POST',
    body: JSON.stringify({ ids, available }),
  }) as { updated: number; available: boolean };
}

export async function atualizarVersoesLinguagens(): Promise<{
  updated_slugs: string[];
  errors: Record<string, string>;
  languages: LinguagemAdmin[];
}> {
  return await api('/administration/languages/refresh-versions', {
    method: 'POST',
  }) as {
    updated_slugs: string[];
    errors: Record<string, string>;
    languages: LinguagemAdmin[];
  };
}
