import assert from 'node:assert/strict';
import test from 'node:test';
import { casosManuais, parcelasDaNota, pesoValido, validarRespostaPacote } from '../src/test-groups.ts';

test('casos de grupo ficam fora do editor manual, para não serem apagados ao salvar', () => {
  const casos = [{ id: 'a' }, { id: 'b', grupo: 'TspEXACT' }];
  assert.deepEqual(casosManuais(casos), [{ id: 'a' }]);
});

test('mostra quanto cada grupo vale na nota, contando os casos manuais com peso 1', () => {
  assert.deepEqual(parcelasDaNota([3, 1], 0), [7.5, 2.5]);
  assert.deepEqual(parcelasDaNota([3], 1), [7.5]);
});

test('aceita só pesos inteiros de 0 a 100', () => {
  for (const peso of [0, 1, 100]) assert.equal(pesoValido(peso), true);
  for (const peso of [-1, 101, 1.5, Number.NaN]) assert.equal(pesoValido(peso), false);
  assert.deepEqual(parcelasDaNota([0, 2], 0), [0, 10]);
  assert.deepEqual(parcelasDaNota([0], 0), [0]);
});

test('valida a resposta da API do pacote', () => {
  const ok = { groups: [{ case_id: 1, name: 'A', weight: 2, tests: 3 }], ignored: ['srcok/a.cpp'] };
  assert.deepEqual(validarRespostaPacote(ok), ok);
  assert.throws(() => validarRespostaPacote({ groups: [{ name: 'A' }], ignored: [] }), /inválida/iu);
  assert.throws(() => validarRespostaPacote(null), /inválida/iu);
});
