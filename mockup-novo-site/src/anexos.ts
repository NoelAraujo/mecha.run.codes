// Anexos auxiliares do exercício ("material do professor") e arquivos extras de
// caso de teste. Contratos conferidos em backend/apps/core/teaching_assets.py
// (`AuxiliaryFileData`, `CaseFileData`, `upload_file`), em
// backend/apps/core/student_preview.py (`StudentViewData.auxiliary`) e em
// backend/config/urls.py:
//   GET/POST   /exercises/{id}/teaching/auxiliary
//   GET/DELETE /exercises/{id}/teaching/auxiliary/{file_id}
//   GET        /exercises/{id}/auxiliary/{file_id}          (leitura do aluno)
//   GET        /exercises/{id}/student-view                 (lista `auxiliary`)
//   GET/POST   /exercises/{id}/teaching/cases/{case_id}/files
//   GET/DELETE /exercises/{id}/teaching/cases/{case_id}/files/{file_id}
// A listagem devolve apenas `{ id, path }`; o conteúdo vem como octet-stream no
// GET do arquivo. Nenhum dado (tamanho, nome ou lista) é inventado aqui.
import { api, apiDownload } from './real-data';
import { validarMetadataCtest, validarPacoteCtest } from './ctest-suite';
import type { CTestSuiteMetadata } from './ctest-suite';

/** Anexo auxiliar do exercício, como em `AuxiliaryFileData`. */
export interface AnexoExercicio {
  id: number;
  path: string;
}

/** Arquivo extra de um caso de teste, como em `CaseFileData`. */
export interface ArquivoCaso {
  id: number;
  path: string;
}

/** Limite por arquivo aplicado em `MAX_BYTES` (teaching_assets.py). */
export const MAX_ANEXO_BYTES = 1_000_000;

/** Nome aceito pelo backend: `[A-Za-z0-9][A-Za-z0-9_.-]{0,99}`. */
const NOME_VALIDO = /^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$/;

// `api()` de real-data.ts não expõe a URL base nem os cabeçalhos da resposta;
// só o tamanho do arquivo precisa disso (ver `tamanhoArquivo`), por HEAD.
const API = '/api/v1';

const exercicio = (exerciseId: number): string => `/exercises/${exerciseId}/teaching/auxiliary`;

const caso = (exerciseId: number, caseId: number): string =>
  `/exercises/${exerciseId}/teaching/cases/${caseId}/files`;

const ctestSuite = (exerciseId: number, caseId: number): string =>
  `/exercises/${exerciseId}/teaching/cases/${caseId}/ctest-suite`;

// Rota de leitura liberada ao aluno matriculado (StudentAuxiliaryFileView).
const leitura = (exerciseId: number): string => `/exercises/${exerciseId}/auxiliary`;

/**
 * Mensagem de erro de validação do nome/tamanho, ou `null` quando o arquivo é
 * aceitável. Espelha `upload_file`: nome simples e até 1 MB.
 */
export function validarArquivo(arquivo: File): string | null {
  if (!NOME_VALIDO.test(arquivo.name)) {
    return 'Use um nome simples, com letras, números, ponto, hífen ou sublinhado (até 100 caracteres).';
  }
  if (arquivo.size > MAX_ANEXO_BYTES) return 'O arquivo deve ter até 1 MB.';
  return null;
}

/** Tamanho legível, para a lista de anexos. */
export function formatarTamanho(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  const kb = bytes / 1024;
  if (kb < 1024) return `${kb.toFixed(1).replace('.', ',')} KB`;
  return `${(kb / 1024).toFixed(1).replace('.', ',')} MB`;
}

// ------------------------------------------------------------ material do exercício
/** Lista o material do professor (GET .../teaching/auxiliary). */
export async function listarAnexos(exerciseId: number): Promise<AnexoExercicio[]> {
  return api(exercicio(exerciseId)) as Promise<AnexoExercicio[]>;
}

/** Envia um arquivo como material do professor (POST .../teaching/auxiliary). */
export async function enviarAnexo(exerciseId: number, arquivo: File): Promise<AnexoExercicio> {
  const corpo = new FormData();
  corpo.append('file', arquivo);
  return api(exercicio(exerciseId), { method: 'POST', body: corpo }) as Promise<AnexoExercicio>;
}

/** Baixa o material com a sessão do usuário (GET .../auxiliary/{file_id}). */
export async function baixarAnexo(exerciseId: number, fileId: number, nome: string): Promise<void> {
  await apiDownload(`${exercicio(exerciseId)}/${fileId}`, nome);
}

/** Exclui o material (DELETE .../auxiliary/{file_id}). */
export async function excluirAnexo(exerciseId: number, fileId: number): Promise<void> {
  await api(`${exercicio(exerciseId)}/${fileId}`, { method: 'DELETE' });
}

/** Lista o material que o aluno pode ver (GET .../student-view → `auxiliary`). */
export async function materialDoAluno(exerciseId: number): Promise<AnexoExercicio[]> {
  const view = await api(`/exercises/${exerciseId}/student-view`) as { auxiliary?: AnexoExercicio[] };
  return view.auxiliary ?? [];
}

/** Baixa o material com a sessão do aluno (GET .../auxiliary/{file_id}). */
export async function baixarAnexoDoAluno(exerciseId: number, fileId: number, nome: string): Promise<void> {
  await apiDownload(`${leitura(exerciseId)}/${fileId}`, nome);
}

// ------------------------------------------------------------ arquivos do caso
/** Lista os arquivos extras de um caso (GET .../cases/{case_id}/files). */
export async function listarArquivosCaso(exerciseId: number, caseId: number): Promise<ArquivoCaso[]> {
  return api(caso(exerciseId, caseId)) as Promise<ArquivoCaso[]>;
}

/** Envia um arquivo extra para o caso (POST .../cases/{case_id}/files). */
export async function enviarArquivoCaso(exerciseId: number, caseId: number, arquivo: File): Promise<ArquivoCaso> {
  const corpo = new FormData();
  corpo.append('file', arquivo);
  return api(caso(exerciseId, caseId), { method: 'POST', body: corpo }) as Promise<ArquivoCaso>;
}

/** Baixa o arquivo do caso com a sessão do usuário. */
export async function baixarArquivoCaso(
  exerciseId: number, caseId: number, fileId: number, nome: string,
): Promise<void> {
  await apiDownload(`${caso(exerciseId, caseId)}/${fileId}`, nome);
}

/** Exclui o arquivo do caso (DELETE .../cases/{case_id}/files/{file_id}). */
export async function excluirArquivoCaso(exerciseId: number, caseId: number, fileId: number): Promise<void> {
  await api(`${caso(exerciseId, caseId)}/${fileId}`, { method: 'DELETE' });
}

/** Estado do pacote CTest único do caso (GET dedicado). */
export async function obterPacoteCtest(exerciseId: number, caseId: number): Promise<CTestSuiteMetadata | null> {
  return validarMetadataCtest(await api(ctestSuite(exerciseId, caseId)));
}

/** Envia ou substitui o ZIP CTest associado ao caso. */
export async function enviarPacoteCtest(exerciseId: number, caseId: number, arquivo: File): Promise<CTestSuiteMetadata> {
  const problema = validarPacoteCtest(arquivo);
  if (problema) throw new Error(problema);
  const corpo = new FormData();
  corpo.append('file', arquivo);
  const metadata = validarMetadataCtest(await api(ctestSuite(exerciseId, caseId), { method: 'PUT', body: corpo }));
  if (!metadata) throw new Error('A API não confirmou o pacote CTest enviado.');
  return metadata;
}

/** Remove o pacote e retorna o caso ao modo de comparação stdin/stdout. */
export async function excluirPacoteCtest(exerciseId: number, caseId: number): Promise<void> {
  await api(ctestSuite(exerciseId, caseId), { method: 'DELETE' });
}

// ------------------------------------------------------------ tamanho (HEAD)
async function tamanhoArquivo(caminho: string): Promise<number | null> {
  try {
    const resposta = await fetch(`${API}${caminho}`, {
      method: 'HEAD', headers: { Accept: '*/*' }, credentials: 'same-origin',
    });
    const bruto = resposta.headers.get('Content-Length');
    if (!resposta.ok || bruto === null) return null;
    const bytes = Number(bruto);
    return Number.isFinite(bytes) && bytes >= 0 ? bytes : null;
  } catch {
    return null;
  }
}

/**
 * Tamanho real do anexo em bytes, obtido pelo `Content-Length` de um HEAD no
 * mesmo download. `null` quando o servidor não informa (a lista não traz tamanho).
 */
export function tamanhoAnexo(exerciseId: number, fileId: number): Promise<number | null> {
  return tamanhoArquivo(`${exercicio(exerciseId)}/${fileId}`);
}

/** Tamanho real do arquivo do caso em bytes, ou `null` quando indisponível. */
export function tamanhoArquivoCaso(exerciseId: number, caseId: number, fileId: number): Promise<number | null> {
  return tamanhoArquivo(`${caso(exerciseId, caseId)}/${fileId}`);
}

/** Tamanho do material na visão do aluno; `null` quando indisponível. */
export function tamanhoAnexoDoAluno(exerciseId: number, fileId: number): Promise<number | null> {
  return tamanhoArquivo(`${leitura(exerciseId)}/${fileId}`);
}
