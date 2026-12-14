import type { EntradaZip } from './zip';

const MAX_CASE_BYTES = 1_000_000;
const SAFE_FILENAME = /^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$/;

export interface CasoZipImportado {
  entradaTipo: 1 | 2;
  saidaTipo: 1 | 4;
  entrada: string;
  saida: string;
  entradaNome?: string;
  entradaArquivo?: Uint8Array<ArrayBuffer>;
  saidaNome?: string;
  saidaArquivo?: Uint8Array<ArrayBuffer>;
}

interface GrupoCaso {
  nome: string;
  stdin?: Uint8Array<ArrayBuffer>;
  stdout?: Uint8Array<ArrayBuffer>;
  arquivosEntrada: { nome: string; bytes: Uint8Array<ArrayBuffer> }[];
  arquivosEsperados: { nome: string; bytes: Uint8Array<ArrayBuffer> }[];
}

function textoUtf8(bytes: Uint8Array<ArrayBuffer>, path: string): string {
  try {
    return new TextDecoder('utf-8', { fatal: true }).decode(bytes);
  } catch {
    throw new Error(`O arquivo “${path}” não está codificado em UTF-8.`);
  }
}

function pathValido(path: string): boolean {
  const partes = path.split('/');
  return !path.startsWith('/')
    && !/[\\:\x00-\x1f]/.test(path)
    && partes.length <= 12
    && partes.every((parte) => parte && parte !== '.' && parte !== '..');
}

/**
 * Interpreta casos no ZIP sem alterar a interface:
 * `N.in` + `N.out` continuam sendo stdin/stdout.
 * `N.input/arquivo.txt` e `N.expected/arquivo.txt` declaram arquivos no cwd.
 */
export function interpretarCasosZip(entries: EntradaZip[]): CasoZipImportado[] {
  const grupos = new Map<string, GrupoCaso>();
  const nomesNormalizados = new Set<string>();
  const grupo = (nome: string): GrupoCaso => {
    const chave = nome.toLocaleLowerCase('en');
    let atual = grupos.get(chave);
    if (!atual) {
      atual = { nome, arquivosEntrada: [], arquivosEsperados: [] };
      grupos.set(chave, atual);
    }
    return atual;
  };

  for (const entry of entries) {
    const path = entry.nome;
    if (!pathValido(path)) throw new Error(`Caminho inválido no ZIP: “${path}”.`);
    const pathKey = path.normalize('NFC').toLocaleLowerCase('en');
    if (nomesNormalizados.has(pathKey)) {
      throw new Error(`O ZIP contém nomes duplicados: “${path}”.`);
    }
    nomesNormalizados.add(pathKey);

    const fileMatch = /^(.*)\.(input|expected)\/([^/]+)$/i.exec(path);
    if (fileMatch) {
      const [, stem, kind, filename] = fileMatch;
      if (!stem || !filename || !SAFE_FILENAME.test(filename)) {
        throw new Error(`Use um nome simples para o arquivo de caso: “${path}”.`);
      }
      const target = kind!.toLowerCase() === 'input' ? 'arquivosEntrada' : 'arquivosEsperados';
      grupo(stem!)[target].push({ nome: filename, bytes: entry.bytes });
      continue;
    }

    const streamMatch = /^(.*)\.(in|out)$/i.exec(path);
    if (!streamMatch || !streamMatch[1]) {
      throw new Error(
        `Arquivo “${path}” sem padrão de caso. Use N.in/N.out e, para arquivos, N.input/nome.txt ou N.expected/nome.txt.`,
      );
    }
    const current = grupo(streamMatch[1]);
    const stream = streamMatch[2]!.toLowerCase();
    if (stream === 'in') {
      if (current.stdin) throw new Error(`Entrada stdin duplicada para “${streamMatch[1]}”.`);
      current.stdin = entry.bytes;
    } else {
      if (current.stdout) throw new Error(`Saída stdout duplicada para “${streamMatch[1]}”.`);
      current.stdout = entry.bytes;
    }
  }

  if (!grupos.size) throw new Error('O ZIP não contém casos de teste.');
  return [...grupos.values()]
    .sort((left, right) => left.nome.localeCompare(right.nome, 'pt-BR', { numeric: true, sensitivity: 'base' }))
    .map((item) => {
      if (item.arquivosEntrada.length > 1) {
        throw new Error(`O caso “${item.nome}” contém mais de um arquivo de entrada.`);
      }
      if (item.arquivosEsperados.length > 1) {
        throw new Error(`O caso “${item.nome}” contém mais de um arquivo de saída esperada.`);
      }
      const inputFile = item.arquivosEntrada[0];
      const expectedFile = item.arquivosEsperados[0];
      if (item.stdin && inputFile) {
        throw new Error(`O caso “${item.nome}” tem entrada ambígua: stdin e arquivo.`);
      }
      if (item.stdout && expectedFile) {
        throw new Error(`O caso “${item.nome}” tem saída ambígua: stdout e arquivo esperado.`);
      }
      if (!item.stdin && !inputFile) {
        throw new Error(`O caso “${item.nome}” precisa de entrada .in ou arquivo dentro de .input/.`);
      }
      if (!item.stdout && !expectedFile) {
        throw new Error(`O caso “${item.nome}” precisa de saída esperada .out ou arquivo dentro de .expected/.`);
      }

      const stdinBytes = item.stdin?.byteLength ?? 0;
      const stdoutBytes = item.stdout?.byteLength ?? 0;
      const inputBytes = inputFile?.bytes.byteLength ?? 0;
      const expectedBytes = expectedFile?.bytes.byteLength ?? 0;
      if (stdinBytes + stdoutBytes + inputBytes + expectedBytes > MAX_CASE_BYTES) {
        throw new Error(`A entrada e a saída esperada do caso “${item.nome}” excedem 1 MB.`);
      }

      const inputText = item.stdin ? textoUtf8(item.stdin, `${item.nome}.in`) : '';
      const outputText = item.stdout ? textoUtf8(item.stdout, `${item.nome}.out`) : '';
      if (inputFile) textoUtf8(inputFile.bytes, `${item.nome}.input/${inputFile.nome}`);
      if (expectedFile) textoUtf8(expectedFile.bytes, `${item.nome}.expected/${expectedFile.nome}`);

      return {
        entradaTipo: inputFile ? 2 : 1,
        saidaTipo: expectedFile ? 4 : 1,
        entrada: inputText,
        saida: outputText,
        ...(inputFile ? { entradaNome: inputFile.nome, entradaArquivo: inputFile.bytes } : {}),
        ...(expectedFile ? { saidaNome: expectedFile.nome, saidaArquivo: expectedFile.bytes } : {}),
      };
    });
}
