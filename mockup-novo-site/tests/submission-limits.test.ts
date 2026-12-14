import assert from 'node:assert/strict';
import test from 'node:test';

import {
  cotaSubmissoes,
  interpretarLimiteSubmissoes,
  MAX_LIMITE_SUBMISSOES,
  textoTentativas,
} from '../src/submission-limits.ts';

test('interpreta campo de limite vazio como ilimitado e valida inteiros positivos', () => {
  assert.deepEqual(interpretarLimiteSubmissoes(''), { ok: true, valor: null });
  assert.deepEqual(interpretarLimiteSubmissoes('   '), { ok: true, valor: null });
  assert.deepEqual(interpretarLimiteSubmissoes('1'), { ok: true, valor: 1 });
  assert.deepEqual(interpretarLimiteSubmissoes(String(MAX_LIMITE_SUBMISSOES)), {
    ok: true,
    valor: MAX_LIMITE_SUBMISSOES,
  });

  for (const invalido of ['0', '-1', '1.5', '1,5', 'abc', String(MAX_LIMITE_SUBMISSOES + 1)]) {
    const res = interpretarLimiteSubmissoes(invalido);
    assert.equal(res.ok, false, `esperava rejeição para "${invalido}"`);
  }
});

test('modela os quatro estados de cota de submissões explicitamente', () => {
  assert.deepEqual(cotaSubmissoes(null, 3), { estado: 'ilimitado', usadas: 3 });
  assert.deepEqual(cotaSubmissoes(undefined, 0), { estado: 'ilimitado', usadas: 0 });

  assert.deepEqual(cotaSubmissoes(5, 2), {
    estado: 'disponivel',
    limite: 5,
    usadas: 2,
    restantes: 3,
  });
  assert.deepEqual(cotaSubmissoes(5, 4), {
    estado: 'ultima',
    limite: 5,
    usadas: 4,
    restantes: 1,
  });
  assert.deepEqual(cotaSubmissoes(5, 5), {
    estado: 'esgotado',
    limite: 5,
    usadas: 5,
    restantes: 0,
  });
  // Professor reduziu o limite depois de entregas já realizadas.
  assert.deepEqual(cotaSubmissoes(2, 5), {
    estado: 'esgotado',
    limite: 2,
    usadas: 5,
    restantes: 0,
  });
});

test('formata resumo, detalhe e tom adequados para cada estado da cota', () => {
  const ilimitado = textoTentativas(cotaSubmissoes(null, 2));
  assert.equal(ilimitado.tom, 'info');
  assert.match(ilimitado.resumo, /2 tentativas/);

  const disponivel = textoTentativas(cotaSubmissoes(5, 2));
  assert.equal(disponivel.tom, 'info');
  assert.match(disponivel.resumo, /2 de 5/);
  assert.match(disponivel.detalhe, /3 tentativas/);

  const ultima = textoTentativas(cotaSubmissoes(5, 4));
  assert.equal(ultima.tom, 'warn');
  assert.match(ultima.detalhe, /1 tentativa/);

  const esgotado = textoTentativas(cotaSubmissoes(1, 1));
  assert.equal(esgotado.tom, 'err');
  assert.match(esgotado.detalhe, /1 tentativa/);
});
