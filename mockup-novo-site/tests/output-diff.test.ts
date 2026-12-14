import assert from 'node:assert/strict';
import test from 'node:test';

import { compararSaidas, descreverDiferencas, tokenizarVisivel } from '../src/output-diff.ts';

test('identifica diferença exata de espaço no fim da linha', () => {
  const diff = compararSaidas('42\n', '42 \n');
  assert.equal(diff.igual, false);
  assert.equal(diff.apenasEspacosOuQuebras, true);
  assert.equal(diff.temDiferencaEspaco, true);
  assert.equal(diff.linhas.length, 1);

  const linha = diff.linhas[0]!;
  assert.equal(linha.tipo, 'alterada');
  assert.deepEqual(linha.esperadoSegs, [{ texto: '42', difere: false }]);
  assert.deepEqual(linha.obtidoSegs, [
    { texto: '42', difere: false },
    { texto: ' ', difere: true },
  ]);
  assert.equal(linha.eolDifere, false);

  const avisos = descreverDiferencas(diff);
  assert.ok(avisos.some((a) => /espaços? em branco/i.test(a)));
});

test('destaca tabulação no lugar de espaço e espaços duplos no meio da linha', () => {
  const diffTab = compararSaidas('a b\n', 'a\tb\n');
  assert.equal(diffTab.temDiferencaEspaco, true);
  assert.equal(diffTab.apenasEspacosOuQuebras, true);
  assert.deepEqual(diffTab.linhas[0]!.esperadoSegs, [
    { texto: 'a', difere: false },
    { texto: ' ', difere: true },
    { texto: 'b', difere: false },
  ]);
  assert.deepEqual(diffTab.linhas[0]!.obtidoSegs, [
    { texto: 'a', difere: false },
    { texto: '\t', difere: true },
    { texto: 'b', difere: false },
  ]);

  const diffDuplo = compararSaidas('ola mundo', 'ola  mundo');
  assert.equal(diffDuplo.temDiferencaEspaco, true);
  assert.equal(diffDuplo.apenasEspacosOuQuebras, true);
  assert.deepEqual(diffDuplo.linhas[0]!.obtidoSegs, [
    { texto: 'ola ', difere: false },
    { texto: ' ', difere: true },
    { texto: 'mundo', difere: false },
  ]);
});

test('detecta diferença de quebra de linha no final e CRLF vs LF', () => {
  const semNovaLinha = compararSaidas('ok\n', 'ok');
  assert.equal(semNovaLinha.igual, false);
  assert.equal(semNovaLinha.temDiferencaQuebra, true);
  assert.equal(semNovaLinha.apenasEspacosOuQuebras, true);
  assert.equal(semNovaLinha.linhas[0]!.eolDifere, true);
  assert.equal(semNovaLinha.linhas[0]!.esperado?.eol, '\n');
  assert.equal(semNovaLinha.linhas[0]!.obtido?.eol, '');

  const crlf = compararSaidas('ok\n', 'ok\r\n');
  assert.equal(crlf.igual, false);
  assert.equal(crlf.temDiferencaQuebra, true);
  assert.equal(crlf.apenasEspacosOuQuebras, true);
  assert.equal(crlf.linhas[0]!.eolDifere, true);
  assert.equal(crlf.linhas[0]!.obtido?.eol, '\r\n');
});

test('alinha linhas quando há inserção ou remoção sem deslocar todo o resto', () => {
  const diff = compararSaidas('1\n2\n3\n', '1\n\n2\n3\n');
  assert.equal(diff.linhas.length, 4);
  assert.equal(diff.linhas[0]!.tipo, 'igual');
  assert.equal(diff.linhas[1]!.tipo, 'so-obtido');
  assert.equal(diff.linhas[1]!.obtido?.texto, '');
  assert.equal(diff.linhas[2]!.tipo, 'igual');
  assert.equal(diff.linhas[3]!.tipo, 'igual');
  assert.equal(diff.temDiferencaQuebra, true);
});

test('destaca diferenças de caracteres mantendo prefixo e sufixo iguais e detecta maiúsculas/minúsculas', () => {
  const diff = compararSaidas('Resultado: Sim\n', 'Resultado: sim\n');
  assert.equal(diff.apenasEspacosOuQuebras, false);
  assert.equal(diff.apenasMaiusculas, true);
  assert.deepEqual(diff.linhas[0]!.esperadoSegs, [
    { texto: 'Resultado: ', difere: false },
    { texto: 'S', difere: true },
    { texto: 'im', difere: false },
  ]);
  assert.deepEqual(diff.linhas[0]!.obtidoSegs, [
    { texto: 'Resultado: ', difere: false },
    { texto: 's', difere: true },
    { texto: 'im', difere: false },
  ]);
  const avisos = descreverDiferencas(diff);
  assert.ok(avisos.some((a) => /maiúsculas/i.test(a)));
});

test('trata saída completamente vazia como estado explícito sem quebrar', () => {
  const diff = compararSaidas('42\n', '');
  assert.equal(diff.igual, false);
  assert.equal(diff.linhas.length, 1);
  assert.equal(diff.linhas[0]!.tipo, 'so-esperado');
  assert.equal(diff.linhas[0]!.obtido, null);

  const ambosVazios = compararSaidas('', '');
  assert.equal(ambosVazios.igual, true);
  assert.equal(ambosVazios.linhas.length, 0);
});

test('tokeniza espaços, tabs e NBSP preservando texto real para cópia', () => {
  const tokens = tokenizarVisivel('a \t\u00a0b');
  assert.deepEqual(tokens, [
    { kind: 'text', raw: 'a' },
    { kind: 'space', raw: ' ' },
    { kind: 'tab', raw: '\t' },
    { kind: 'nbsp', raw: '\u00a0' },
    { kind: 'text', raw: 'b' },
  ]);
});

test('faz fallback seguro sem travar para saídas grandes', () => {
  const a = Array.from({ length: 300 }, (_, i) => `linha ${i}`).join('\n');
  const b = Array.from({ length: 300 }, (_, i) => (i === 150 ? `linha ${i} ` : `linha ${i}`)).join('\n');
  const diff = compararSaidas(a, b);
  assert.equal(diff.linhas.length, 300);
  assert.equal(diff.linhas[150]!.tipo, 'alterada');
  assert.equal(diff.temDiferencaEspaco, true);
});
