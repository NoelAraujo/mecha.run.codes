/** Conteúdo de stdin/stdout ou de um arquivo anexado ao caso de teste. */
export type CaseFieldContent =
  | { kind: 'text'; text: string }
  | { kind: 'file'; filename: string; text: string; base64: string }
  | { kind: 'file-unavailable'; filename: string }
  | { kind: 'file-invalid'; filename: string };

export function bytesFromBase64(encoded: string): Uint8Array {
  const binary = atob(encoded);
  return Uint8Array.from(binary, (character) => character.charCodeAt(0));
}

export function downloadCaseFile(filename: string, encoded: string): void {
  const bytes = bytesFromBase64(encoded);
  const exactBytes = new ArrayBuffer(bytes.byteLength);
  new Uint8Array(exactBytes).set(bytes);
  const url = URL.createObjectURL(new Blob([exactBytes], { type: 'application/octet-stream' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function caseFieldContent(
  text: string,
  base64: string | undefined,
  filename: string | undefined,
  isFile: boolean,
): CaseFieldContent {
  if (!isFile) return { kind: 'text', text };
  const name = filename || 'arquivo sem nome';
  if (base64 === undefined) return { kind: 'file-unavailable', filename: name };
  try {
    const content = new TextDecoder('utf-8', { fatal: true }).decode(bytesFromBase64(base64));
    return { kind: 'file', filename: name, text: content, base64 };
  } catch {
    return { kind: 'file-invalid', filename: name };
  }
}
