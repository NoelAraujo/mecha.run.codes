import assert from 'node:assert/strict';
import test from 'node:test';
import { interpretarCasosZip } from '../src/case-test-zip.ts';
import type { EntradaZip } from '../src/zip.ts';

const bytes = (content: string): Uint8Array<ArrayBuffer> => new TextEncoder().encode(content);

test('mantém pares .in/.out e interpreta entradas e saídas em arquivo', () => {
  const casos = interpretarCasosZip([
    { nome: 'testes/1.in', bytes: bytes('stdin\n') },
    { nome: 'testes/1.out', bytes: bytes('stdout\n') },
    { nome: 'testes/2.input/entrada.txt', bytes: bytes('ler do arquivo\n') },
    { nome: 'testes/2.out', bytes: bytes('stdout do arquivo\n') },
    { nome: 'testes/3.in', bytes: bytes('stdin misto\n') },
    { nome: 'testes/3.expected/resultado.txt', bytes: bytes('arquivo esperado\n') },
    { nome: 'testes/4.input/dados.txt', bytes: bytes('arquivo e arquivo\n') },
    { nome: 'testes/4.expected/saida.txt', bytes: bytes('resultado final\n') },
  ] satisfies EntradaZip[]);

  assert.deepEqual(casos.map(({ entradaTipo, saidaTipo }) => [entradaTipo, saidaTipo]), [
    [1, 1], [2, 1], [1, 4], [2, 4],
  ]);
  assert.equal(casos[0]?.entrada, 'stdin\n');
  assert.equal(casos[1]?.entradaNome, 'entrada.txt');
  assert.equal(new TextDecoder().decode(casos[1]?.entradaArquivo), 'ler do arquivo\n');
  assert.equal(casos[2]?.saidaNome, 'resultado.txt');
  assert.equal(new TextDecoder().decode(casos[2]?.saidaArquivo), 'arquivo esperado\n');
});

test('rejeita casos sem entrada ou comparação esperada', () => {
  assert.throws(() => interpretarCasosZip([
    { nome: 'caso/1.out', bytes: bytes('stdout') },
  ]), /entrada/iu);
  assert.throws(() => interpretarCasosZip([
    { nome: 'caso/1.in', bytes: bytes('stdin') },
  ]), /saída esperada/iu);
});

test('rejeita combinações ambíguas, arquivo não UTF-8 e caso acima de 1 MB', () => {
  assert.throws(() => interpretarCasosZip([
    { nome: 'caso/1.in', bytes: bytes('stdin') },
    { nome: 'caso/1.input/entrada.txt', bytes: bytes('arquivo') },
    { nome: 'caso/1.out', bytes: bytes('stdout') },
  ]), /entrada.*ambígua/iu);
  assert.throws(() => interpretarCasosZip([
    { nome: 'caso/1.input/entrada.txt', bytes: new Uint8Array([0xff]) },
    { nome: 'caso/1.out', bytes: bytes('stdout') },
  ]), /UTF-8/iu);
  assert.throws(() => interpretarCasosZip([
    { nome: 'caso/1.in', bytes: bytes('x'.repeat(600_000)) },
    { nome: 'caso/1.expected/saida.txt', bytes: bytes('y'.repeat(500_001)) },
  ]), /1 MB/iu);
});
