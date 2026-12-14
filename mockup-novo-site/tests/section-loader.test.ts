import assert from 'node:assert/strict';
import test from 'node:test';

import {
  carregarSecao,
  invalidarSecao,
  limparCacheSecoes,
} from '../src/section-loader.ts';

test('mostra esqueleto, entrega dados e reaproveita cache com stale-while-revalidate', async () => {
  limparCacheSecoes();
  const eventos: string[] = [];
  let chamadas = 0;

  await carregarSecao<string>({
    chave: 'teste:recurso',
    ttlMs: 30_000,
    buscar: async () => {
      chamadas += 1;
      return `v${chamadas}`;
    },
    aoCarregar: () => { eventos.push('skeleton'); },
    desenhar: (dados, atualizando) => { eventos.push(`${dados}:${atualizando ? 'stale' : 'fresh'}`); },
    aoErro: (msg) => { eventos.push(`erro:${msg}`); },
  });

  assert.deepEqual(eventos, ['skeleton', 'v1:fresh']);

  eventos.length = 0;
  await carregarSecao<string>({
    chave: 'teste:recurso',
    ttlMs: 30_000,
    buscar: async () => {
      chamadas += 1;
      return `v${chamadas}`;
    },
    aoCarregar: () => { eventos.push('skeleton'); },
    desenhar: (dados, atualizando) => { eventos.push(`${dados}:${atualizando ? 'stale' : 'fresh'}`); },
    aoErro: (msg) => { eventos.push(`erro:${msg}`); },
  });

  assert.deepEqual(eventos, ['v1:stale', 'v2:fresh']);

  invalidarSecao('teste:recurso');
  eventos.length = 0;
  await carregarSecao<string>({
    chave: 'teste:recurso',
    ttlMs: 30_000,
    buscar: async () => 'v3',
    aoCarregar: () => { eventos.push('skeleton'); },
    desenhar: (dados, atualizando) => { eventos.push(`${dados}:${atualizando ? 'stale' : 'fresh'}`); },
    aoErro: (msg) => { eventos.push(`erro:${msg}`); },
  });
  assert.deepEqual(eventos, ['skeleton', 'v3:fresh']);
});

test('dispara erro com retry em falha e em timeout', async () => {
  limparCacheSecoes();
  let falhar = true;
  let retryFn: (() => void) | null = null;
  const erros: string[] = [];
  const dados: string[] = [];

  await carregarSecao<string>({
    chave: 'teste:erro',
    buscar: async () => {
      if (falhar) throw new Error('Falha simulada');
      return 'recuperado';
    },
    aoCarregar: () => {},
    desenhar: (v) => { dados.push(v); },
    aoErro: (msg, tentar) => { erros.push(msg); retryFn = tentar; },
  });

  assert.deepEqual(erros, ['Falha simulada']);
  assert.ok(retryFn);

  falhar = false;
  (retryFn as () => void)();
  await new Promise((r) => setTimeout(r, 15));
  assert.deepEqual(dados, ['recuperado']);

  const timeoutErros: string[] = [];
  await carregarSecao<string>({
    chave: 'teste:timeout',
    timeoutMs: 25,
    buscar: (signal) => new Promise((_resolve, reject) => {
      signal.addEventListener('abort', () => reject(signal.reason ?? new Error('abort')));
    }),
    aoCarregar: () => {},
    desenhar: () => { assert.fail('não deveria desenhar após timeout'); },
    aoErro: (msg) => { timeoutErros.push(msg); },
  });
  assert.equal(timeoutErros.length, 1);
  assert.match(timeoutErros[0]!, /demorou demais/i);
});

test('ignora resposta e erro quando a rota muda (AbortSignal da sessão)', async () => {
  limparCacheSecoes();
  const sessao = new AbortController();
  let desenhou = false;
  let errou = false;

  const p = carregarSecao<string>({
    chave: 'teste:abort',
    signal: sessao.signal,
    buscar: async () => {
      await new Promise((r) => setTimeout(r, 30));
      return 'tardio';
    },
    aoCarregar: () => {},
    desenhar: () => { desenhou = true; },
    aoErro: () => { errou = true; },
  });
  sessao.abort();
  await p;
  assert.equal(desenhou, false);
  assert.equal(errou, false);
});
