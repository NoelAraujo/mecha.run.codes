import assert from 'node:assert/strict';
import test from 'node:test';

import {
  aplicarVisibilidadeNoCaso,
  resumoVisibilidadeCaso,
  visibilidadeDoCaso,
} from '../src/case-visibility.ts';
import type { Caso } from '../src/types.ts';

function casoBase(overrides: Partial<Caso> = {}): Caso {
  return {
    id: 'c1',
    entrada: '1',
    saida: '2',
    tempoS: 2,
    peso: 1,
    visivel: false,
    ...overrides,
  };
}

test('visibilidadeDoCaso usa bandeiras independentes e preserva compatibilidade com rascunho legado', () => {
  assert.deepEqual(visibilidadeDoCaso(casoBase({ visivel: true })), {
    mostrarEntrada: true,
    mostrarEsperado: true,
    mostrarObtido: true,
  });

  assert.deepEqual(visibilidadeDoCaso(casoBase({ visivel: false })), {
    mostrarEntrada: false,
    mostrarEsperado: false,
    mostrarObtido: false,
  });

  assert.deepEqual(
    visibilidadeDoCaso(casoBase({
      visivel: false,
      mostrarEntrada: true,
      mostrarEsperado: false,
      mostrarObtido: true,
    })),
    {
      mostrarEntrada: true,
      mostrarEsperado: false,
      mostrarObtido: true,
    },
  );
});

test('aplicarVisibilidadeNoCaso atualiza cada bandeira de forma independente e sincroniza visivel', () => {
  const c = casoBase({ visivel: false });
  aplicarVisibilidadeNoCaso(c, { mostrarObtido: true });
  assert.equal(c.mostrarEntrada, false);
  assert.equal(c.mostrarEsperado, false);
  assert.equal(c.mostrarObtido, true);
  assert.equal(c.visivel, true);

  aplicarVisibilidadeNoCaso(c, { mostrarObtido: false });
  assert.equal(c.mostrarObtido, false);
  assert.equal(c.visivel, false);
});

test('resumoVisibilidadeCaso distingue Visível, Parcial e Fechado', () => {
  const fechado = resumoVisibilidadeCaso({
    mostrarEntrada: false,
    mostrarEsperado: false,
    mostrarObtido: false,
  });
  assert.equal(fechado.rotulo, 'Fechado');
  assert.equal(fechado.tom, '');

  const parcial = resumoVisibilidadeCaso({
    mostrarEntrada: true,
    mostrarEsperado: false,
    mostrarObtido: true,
  });
  assert.equal(parcial.rotulo, 'Parcial');
  assert.equal(parcial.tom, 'info');
  assert.match(parcial.detalhe, /Entrada/);
  assert.match(parcial.detalhe, /Saída do aluno/);
  assert.doesNotMatch(parcial.detalhe, /Saída esperada/);

  const visivel = resumoVisibilidadeCaso({
    mostrarEntrada: true,
    mostrarEsperado: true,
    mostrarObtido: true,
  });
  assert.equal(visivel.rotulo, 'Visível');
  assert.equal(visivel.tom, 'info');
});
