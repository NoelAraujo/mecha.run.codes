// Comparação linha a linha e caractere a caractere entre saída esperada e obtida,
// destacando diferenças sutis como espaços, tabulações, CR/LF e quebras de linha.

export interface LinhaTexto {
  numero: number;
  texto: string;
  eol: '' | '\n' | '\r\n' | '\r';
}

export interface SegmentoDiff {
  texto: string;
  difere: boolean;
}

export type TipoLinhaDiff = 'igual' | 'alterada' | 'so-esperado' | 'so-obtido';

export interface LinhaDiff {
  tipo: TipoLinhaDiff;
  esperado: LinhaTexto | null;
  obtido: LinhaTexto | null;
  esperadoSegs: SegmentoDiff[];
  obtidoSegs: SegmentoDiff[];
  eolDifere: boolean;
}

export interface ResultadoDiff {
  igual: boolean;
  linhas: LinhaDiff[];
  temDiferencaEspaco: boolean;
  temDiferencaQuebra: boolean;
  apenasEspacosOuQuebras: boolean;
  apenasMaiusculas: boolean;
}

export type TokenVisivel =
  | { kind: 'text'; raw: string }
  | { kind: 'space'; raw: ' ' }
  | { kind: 'tab'; raw: '\t' }
  | { kind: 'cr'; raw: '\r' }
  | { kind: 'nbsp'; raw: '\u00a0' };

const LIMITE_LCS_LINHAS = 40_000;
const LIMITE_LCS_CHARS = 60_000;

export function dividirLinhas(conteudo: string): LinhaTexto[] {
  if (conteudo === '') return [];
  const partes = conteudo.split('\n');
  const terminaComLf = conteudo.endsWith('\n');
  const total = terminaComLf ? partes.length - 1 : partes.length;
  const linhas: LinhaTexto[] = [];
  for (let i = 0; i < total; i += 1) {
    const parte = partes[i] ?? '';
    const temLf = i < total - 1 || terminaComLf;
    if (temLf && parte.endsWith('\r')) {
      linhas.push({ numero: i + 1, texto: parte.slice(0, -1), eol: '\r\n' });
    } else if (temLf) {
      linhas.push({ numero: i + 1, texto: parte, eol: '\n' });
    } else if (parte.endsWith('\r')) {
      linhas.push({ numero: i + 1, texto: parte.slice(0, -1), eol: '\r' });
    } else {
      linhas.push({ numero: i + 1, texto: parte, eol: '' });
    }
  }
  return linhas;
}

function agruparSegmentos(bruto: SegmentoDiff[]): SegmentoDiff[] {
  const saida: SegmentoDiff[] = [];
  for (const item of bruto) {
    if (!item.texto) continue;
    const ultimo = saida[saida.length - 1];
    if (ultimo && ultimo.difere === item.difere) {
      ultimo.texto += item.texto;
    } else {
      saida.push({ texto: item.texto, difere: item.difere });
    }
  }
  return saida;
}

function diffCaracteres(esperado: string, obtido: string): { esp: SegmentoDiff[]; obt: SegmentoDiff[] } {
  if (esperado === obtido) {
    const seg = esperado ? [{ texto: esperado, difere: false }] : [];
    return { esp: seg, obt: seg.map((s) => ({ ...s })) };
  }
  const a = [...esperado];
  const b = [...obtido];
  let inicio = 0;
  while (inicio < a.length && inicio < b.length && a[inicio] === b[inicio]) inicio += 1;
  let fimA = a.length;
  let fimB = b.length;
  while (fimA > inicio && fimB > inicio && a[fimA - 1] === b[fimB - 1]) {
    fimA -= 1;
    fimB -= 1;
  }

  const pref = a.slice(0, inicio).join('');
  const suf = a.slice(fimA).join('');
  const meioA = a.slice(inicio, fimA);
  const meioB = b.slice(inicio, fimB);

  const espBruto: SegmentoDiff[] = pref ? [{ texto: pref, difere: false }] : [];
  const obtBruto: SegmentoDiff[] = pref ? [{ texto: pref, difere: false }] : [];

  if (meioA.length === 0 || meioB.length === 0) {
    if (meioA.length) espBruto.push({ texto: meioA.join(''), difere: true });
    if (meioB.length) obtBruto.push({ texto: meioB.join(''), difere: true });
  } else if (meioA.length * meioB.length <= LIMITE_LCS_CHARS) {
    const m = meioA.length;
    const n = meioB.length;
    const dp = new Int32Array((m + 1) * (n + 1));
    const largura = n + 1;
    for (let i = m - 1; i >= 0; i -= 1) {
      for (let j = n - 1; j >= 0; j -= 1) {
        dp[i * largura + j] = meioA[i] === meioB[j]
          ? dp[(i + 1) * largura + (j + 1)]! + 1
          : Math.max(dp[(i + 1) * largura + j]!, dp[i * largura + (j + 1)]!);
      }
    }
    let i = 0;
    let j = 0;
    while (i < m && j < n) {
      if (meioA[i] === meioB[j]) {
        espBruto.push({ texto: meioA[i]!, difere: false });
        obtBruto.push({ texto: meioB[j]!, difere: false });
        i += 1;
        j += 1;
      } else if (dp[(i + 1) * largura + j]! >= dp[i * largura + (j + 1)]!) {
        espBruto.push({ texto: meioA[i]!, difere: true });
        i += 1;
      } else {
        obtBruto.push({ texto: meioB[j]!, difere: true });
        j += 1;
      }
    }
    while (i < m) { espBruto.push({ texto: meioA[i]!, difere: true }); i += 1; }
    while (j < n) { obtBruto.push({ texto: meioB[j]!, difere: true }); j += 1; }
  } else {
    espBruto.push({ texto: meioA.join(''), difere: true });
    obtBruto.push({ texto: meioB.join(''), difere: true });
  }

  if (suf) {
    espBruto.push({ texto: suf, difere: false });
    obtBruto.push({ texto: suf, difere: false });
  }
  return { esp: agruparSegmentos(espBruto), obt: agruparSegmentos(obtBruto) };
}

function montarLinha(esp: LinhaTexto | null, obt: LinhaTexto | null): LinhaDiff {
  if (esp && obt) {
    const eolDifere = esp.eol !== obt.eol;
    if (esp.texto === obt.texto && !eolDifere) {
      const segs = esp.texto ? [{ texto: esp.texto, difere: false }] : [];
      return {
        tipo: 'igual',
        esperado: esp,
        obtido: obt,
        esperadoSegs: segs,
        obtidoSegs: segs.map((s) => ({ ...s })),
        eolDifere: false,
      };
    }
    const segs = diffCaracteres(esp.texto, obt.texto);
    return {
      tipo: 'alterada',
      esperado: esp,
      obtido: obt,
      esperadoSegs: segs.esp,
      obtidoSegs: segs.obt,
      eolDifere,
    };
  }
  if (esp) {
    return {
      tipo: 'so-esperado',
      esperado: esp,
      obtido: null,
      esperadoSegs: esp.texto ? [{ texto: esp.texto, difere: true }] : [],
      obtidoSegs: [],
      eolDifere: esp.eol !== '',
    };
  }
  return {
    tipo: 'so-obtido',
    esperado: null,
    obtido: obt,
    esperadoSegs: [],
    obtidoSegs: obt && obt.texto ? [{ texto: obt.texto, difere: true }] : [],
    eolDifere: Boolean(obt && obt.eol !== ''),
  };
}

function alinharLinhas(a: LinhaTexto[], b: LinhaTexto[]): LinhaDiff[] {
  const m = a.length;
  const n = b.length;
  if (m === 0 && n === 0) return [];
  if (m * n > LIMITE_LCS_LINHAS) {
    const total = Math.max(m, n);
    const saida: LinhaDiff[] = [];
    for (let i = 0; i < total; i += 1) {
      saida.push(montarLinha(a[i] ?? null, b[i] ?? null));
    }
    return saida;
  }

  const iguais = (x: LinhaTexto, y: LinhaTexto): boolean => x.texto === y.texto && x.eol === y.eol;
  const largura = n + 1;
  const dp = new Int32Array((m + 1) * largura);
  for (let i = m - 1; i >= 0; i -= 1) {
    for (let j = n - 1; j >= 0; j -= 1) {
      dp[i * largura + j] = iguais(a[i]!, b[j]!)
        ? dp[(i + 1) * largura + (j + 1)]! + 1
        : Math.max(dp[(i + 1) * largura + j]!, dp[i * largura + (j + 1)]!);
    }
  }

  const linhas: LinhaDiff[] = [];
  let i = 0;
  let j = 0;
  const removidas: LinhaTexto[] = [];
  const inseridas: LinhaTexto[] = [];

  const despejarPendentes = (): void => {
    const pares = Math.max(removidas.length, inseridas.length);
    for (let k = 0; k < pares; k += 1) {
      linhas.push(montarLinha(removidas[k] ?? null, inseridas[k] ?? null));
    }
    removidas.length = 0;
    inseridas.length = 0;
  };

  while (i < m && j < n) {
    if (iguais(a[i]!, b[j]!)) {
      despejarPendentes();
      linhas.push(montarLinha(a[i]!, b[j]!));
      i += 1;
      j += 1;
    } else if (dp[(i + 1) * largura + j]! >= dp[i * largura + (j + 1)]!) {
      removidas.push(a[i]!);
      i += 1;
    } else {
      inseridas.push(b[j]!);
      j += 1;
    }
  }
  while (i < m) { removidas.push(a[i]!); i += 1; }
  while (j < n) { inseridas.push(b[j]!); j += 1; }
  despejarPendentes();
  return linhas;
}

const TEM_ESPACO_HORIZONTAL = /[ \t\u00a0\v\f]/;

export function compararSaidas(esperado = '', obtido = ''): ResultadoDiff {
  const igual = esperado === obtido;
  const linhas = alinharLinhas(dividirLinhas(esperado), dividirLinhas(obtido));

  let temDiferencaEspaco = false;
  let temDiferencaQuebra = false;

  for (const linha of linhas) {
    if (linha.tipo === 'igual') continue;
    if (linha.eolDifere) temDiferencaQuebra = true;
    if ((linha.tipo === 'so-esperado' || linha.tipo === 'so-obtido') &&
        ((linha.esperado?.texto ?? '') === '' && (linha.obtido?.texto ?? '') === '')) {
      temDiferencaQuebra = true;
    }
    for (const seg of [...linha.esperadoSegs, ...linha.obtidoSegs]) {
      if (seg.difere && TEM_ESPACO_HORIZONTAL.test(seg.texto)) {
        temDiferencaEspaco = true;
      }
    }
  }

  const apenasEspacosOuQuebras = !igual && esperado.replace(/\s+/g, '') === obtido.replace(/\s+/g, '');
  const apenasMaiusculas = !igual && !apenasEspacosOuQuebras &&
    esperado.toLocaleLowerCase('pt-BR') === obtido.toLocaleLowerCase('pt-BR');

  return {
    igual,
    linhas,
    temDiferencaEspaco,
    temDiferencaQuebra,
    apenasEspacosOuQuebras,
    apenasMaiusculas,
  };
}

export function descreverDiferencas(diff: ResultadoDiff): string[] {
  if (diff.igual) return [];
  const avisos: string[] = [];
  if (diff.apenasEspacosOuQuebras) {
    if (diff.temDiferencaEspaco && diff.temDiferencaQuebra) {
      avisos.push('O texto visível coincide: a diferença está apenas em espaços em branco e quebras de linha.');
    } else if (diff.temDiferencaEspaco) {
      avisos.push('O texto visível coincide: a diferença está apenas em espaços em branco ou tabulações.');
    } else {
      avisos.push('O texto visível coincide: a diferença está apenas em quebras de linha (ex.: linha vazia extra ou falta de quebra no final).');
    }
    return avisos;
  }
  if (diff.apenasMaiusculas) {
    avisos.push('Os textos diferem apenas entre maiúsculas e minúsculas.');
  }
  if (diff.temDiferencaEspaco) {
    avisos.push('Há diferença em espaços em branco ou tabulações (destacados com · e →).');
  }
  if (diff.temDiferencaQuebra) {
    avisos.push('Há diferença em quebras de linha (destacadas com ↵).');
  }
  return avisos;
}

export function tokenizarVisivel(texto: string): TokenVisivel[] {
  const tokens: TokenVisivel[] = [];
  let acumulado = '';
  const despejar = (): void => {
    if (acumulado) {
      tokens.push({ kind: 'text', raw: acumulado });
      acumulado = '';
    }
  };
  for (const ch of texto) {
    if (ch === ' ') {
      despejar();
      tokens.push({ kind: 'space', raw: ' ' });
    } else if (ch === '\t') {
      despejar();
      tokens.push({ kind: 'tab', raw: '\t' });
    } else if (ch === '\r') {
      despejar();
      tokens.push({ kind: 'cr', raw: '\r' });
    } else if (ch === '\u00a0') {
      despejar();
      tokens.push({ kind: 'nbsp', raw: '\u00a0' });
    } else {
      acumulado += ch;
    }
  }
  despejar();
  return tokens;
}
