// ZIP comum, com entradas armazenadas ou Deflate. Usado na demonstração local.
export interface EntradaZip { nome: string; bytes: Uint8Array<ArrayBuffer> }

export async function lerZip(file: File, limite: number): Promise<EntradaZip[]> {
  if (file.size > limite) throw new Error('O ZIP ultrapassa o limite do exercício.');
  const data = new DataView(await file.arrayBuffer());
  const u16 = (i: number): number => data.getUint16(i, true);
  const u32 = (i: number): number => data.getUint32(i, true);
  let fim = data.byteLength - 22;
  while (fim >= Math.max(0, data.byteLength - 65557)) {
    if (u32(fim) === 0x06054b50 && fim + 22 + u16(fim + 20) === data.byteLength) break;
    fim--;
  }
  if (fim < Math.max(0, data.byteLength - 65557)) throw new Error('ZIP inválido ou incompleto.');
  const quantidade = u16(fim + 10);
  if (quantidade > 200 || u16(fim + 4) || u16(fim + 6)) throw new Error('Use um ZIP de até 200 entradas e de um único volume.');
  let pos = u32(fim + 16);
  let total = 0;
  const entradas: EntradaZip[] = [];
  const nomes = new Set<string>();
  for (let i = 0; i < quantidade; i++) {
    if (pos + 46 > fim || u32(pos) !== 0x02014b50) throw new Error('Índice do ZIP inválido.');
    const flags = u16(pos + 8), modo = u16(pos + 10), comp = u32(pos + 20), tamanho = u32(pos + 24);
    const crc = u32(pos + 16), n = u16(pos + 28), local = u32(pos + 42);
    if (pos + 46 + n > fim) throw new Error('Nome de arquivo inválido.');
    const nome = new TextDecoder().decode(new Uint8Array(data.buffer, pos + 46, n));
    const tipo = (u32(pos + 38) >>> 16) & 0xf000;
    pos += 46 + n + u16(pos + 30) + u16(pos + 32);
    const partes = nome.replace(/\/$/, '').split('/');
    if (/[\\:\x00-\x1f]/.test(nome) || partes.length > 12 || partes.some((p) => !p || p === '.' || p === '..') || ![0, 0x4000, 0x8000].includes(tipo)) throw new Error('O ZIP contém um caminho ou tipo de arquivo inválido.');
    if (nome.endsWith('/')) continue;
    const chave = nome.normalize('NFC').toLowerCase();
    if (nomes.has(chave)) throw new Error('O ZIP contém arquivos com nomes duplicados.');
    nomes.add(chave);
    total += tamanho;
    if (total > limite) throw new Error('Os arquivos descompactados ultrapassam o limite.');
    if (flags & 1 || ![0, 8].includes(modo) || local + 30 > fim || u32(local) !== 0x04034b50) throw new Error('Formato ZIP incompatível ou protegido por senha.');
    const inicio = local + 30 + u16(local + 26) + u16(local + 28);
    if (inicio + comp > fim || (modo === 0 && comp !== tamanho)) throw new Error('Arquivo ZIP incompleto.');
    const bloco = new Uint8Array(data.buffer, inicio, comp);
    const bytes = new Uint8Array(tamanho);
    if (modo === 0) bytes.set(bloco);
    else {
      const leitor = new Blob([bloco]).stream().pipeThrough(new DecompressionStream('deflate-raw')).getReader();
      let deslocamento = 0;
      try {
        while (true) {
          const { value, done } = await leitor.read();
          if (done) break;
          if (deslocamento + value.length > tamanho) throw new Error('Tamanho descompactado inválido.');
          bytes.set(value, deslocamento);
          deslocamento += value.length;
        }
      } finally { await leitor.cancel(); }
      if (deslocamento !== tamanho) throw new Error('Conteúdo do ZIP incompleto.');
    }
    if (crc32(bytes) !== crc) throw new Error('Um arquivo do ZIP está corrompido.');
    entradas.push({ nome, bytes });
  }
  if (!entradas.length) throw new Error('O ZIP não contém arquivos.');
  return entradas;
}

function crc32(bytes: Uint8Array): number {
  let crc = 0xffffffff;
  for (const b of bytes) {
    crc ^= b;
    for (let i = 0; i < 8; i++) crc = (crc >>> 1) ^ (crc & 1 ? 0xedb88320 : 0);
  }
  return (crc ^ 0xffffffff) >>> 0;
}

export function baixarZip(nome: string, arquivos: { nome: string; conteudo: string }[]): void {
  const partes: BlobPart[] = [];
  const indice: BlobPart[] = [];
  let pos = 0;
  let tamanhoIndice = 0;
  const encoder = new TextEncoder();
  for (const arquivo of arquivos) {
    const caminho = encoder.encode(arquivo.nome);
    const bytes = encoder.encode(arquivo.conteudo);
    const crc = crc32(bytes);
    const local = new DataView(new ArrayBuffer(30));
    local.setUint32(0, 0x04034b50, true);
    local.setUint16(4, 20, true);
    local.setUint16(6, 0x800, true);
    local.setUint32(14, crc, true);
    local.setUint32(18, bytes.length, true);
    local.setUint32(22, bytes.length, true);
    local.setUint16(26, caminho.length, true);
    const central = new DataView(new ArrayBuffer(46));
    central.setUint32(0, 0x02014b50, true);
    central.setUint16(4, 20, true);
    new Uint8Array(central.buffer, 6, 24).set(new Uint8Array(local.buffer, 4, 24));
    central.setUint32(42, pos, true);
    partes.push(local.buffer, caminho, bytes);
    indice.push(central.buffer, caminho);
    pos += 30 + caminho.length + bytes.length;
    tamanhoIndice += 46 + caminho.length;
  }
  const fim = new DataView(new ArrayBuffer(22));
  fim.setUint32(0, 0x06054b50, true);
  fim.setUint16(8, arquivos.length, true);
  fim.setUint16(10, arquivos.length, true);
  fim.setUint32(12, tamanhoIndice, true);
  fim.setUint32(16, pos, true);
  const url = URL.createObjectURL(new Blob([...partes, ...indice, fim.buffer], { type: 'application/zip' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = nome;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
