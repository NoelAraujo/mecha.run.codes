// Perfil de projeto ZIP por exercício (backend/apps/core/zip_views.py).
// O perfil é o que habilita o formato ZIP no exercício; a API de formatos
// (TeachingFormats) exclui `zip`, então ele nunca entra em `allowed_files`.
import { api } from './real-data';

export type ZipLanguage = 'c' | 'cpp' | 'py';

export interface ZipProfile {
  language: ZipLanguage;
  entry_point: string;
}

export interface ZipProfilePayload {
  language: ZipLanguage;
  entry_point: string;
}

export const ZIP_LANGUAGES: readonly { value: ZipLanguage; label: string }[] = [
  { value: 'c', label: 'C' },
  { value: 'cpp', label: 'C++' },
  { value: 'py', label: 'Python' },
];

// Rota implementada em backend/config/urls.py (e documentada no openapi.yaml).
const caminho = (exerciseId: number): string => `/teaching/exercises/${exerciseId}/zip-profile`;

export async function getZipProfile(exerciseId: number): Promise<ZipProfile> {
  return api(caminho(exerciseId)) as Promise<ZipProfile>;
}

export async function saveZipProfile(exerciseId: number, profile: ZipProfilePayload): Promise<ZipProfile> {
  return api(caminho(exerciseId), {
    method: 'PUT',
    body: JSON.stringify(profile),
  }) as Promise<ZipProfile>;
}

export async function deleteZipProfile(exerciseId: number): Promise<void> {
  await api(caminho(exerciseId), { method: 'DELETE' });
}

const CARACTERES_VALIDOS = /^[\p{L}\p{N}_\u0300-\u036f.+\-/]+$/u;

/**
 * Valida o ponto de entrada como caminho relativo dentro do ZIP.
 * Espelha a validação de `ZipProfileData` no backend (até 8 níveis,
 * sem `..`, sem caminho absoluto e apenas caracteres seguros).
 */
export function zipEntryPointError(entry: string): string | null {
  const valor = entry.trim();
  if (!valor) return 'Informe o ponto de entrada do projeto Python (por exemplo, main.py).';
  if (valor.startsWith('/') || /^[A-Za-z]:/.test(valor)) return 'Use um caminho relativo dentro do ZIP, sem começar com “/”.';
  if (valor.includes('\\')) return 'Use barras (/) como separador de pastas.';
  const partes = valor.split('/');
  if (partes.length > 8) return 'O ponto de entrada pode ter no máximo 8 níveis de pastas.';
  if (partes.some((parte) => !parte || parte === '.' || parte === '..')) return 'O ponto de entrada não pode conter “.”, “..” nem barras repetidas.';
  if (!CARACTERES_VALIDOS.test(valor)) return 'Use apenas letras, números, ponto, hífen, mais, sublinhado e barra.';
  return null;
}

/** Lê o `status` HTTP que `api()` anexa às falhas, sem depender do tipo privado. */
export function httpStatus(error: unknown): number | undefined {
  if (typeof error !== 'object' || error === null || !('status' in error)) return undefined;
  const status = (error as { status?: unknown }).status;
  return typeof status === 'number' ? status : undefined;
}
