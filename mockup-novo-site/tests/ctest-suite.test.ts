import assert from 'node:assert/strict';
import test from 'node:test';
import { MAX_CTEST_SUITE_BYTES, validarPacoteCtest, validarMetadataCtest } from '../src/ctest-suite.ts';

test('aceita só ZIP com tamanho limitado para o pacote do professor', () => {
  assert.equal(validarPacoteCtest({ name: 'testes.zip', size: MAX_CTEST_SUITE_BYTES }), null);
  assert.match(validarPacoteCtest({ name: 'testes.tar', size: 10 }) ?? '', /ZIP/iu);
  assert.match(validarPacoteCtest({ name: 'testes.zip', size: MAX_CTEST_SUITE_BYTES + 1 }) ?? '', /10 MB/iu);
});

test('valida o estado do pacote sem inferir presença pelo nome', () => {
  assert.deepEqual(validarMetadataCtest({ filename: 'ctest-suite.zip', size_bytes: 42 }), {
    filename: 'ctest-suite.zip', size_bytes: 42,
  });
  assert.equal(validarMetadataCtest(null), null);
  assert.equal(validarMetadataCtest({ filename: null, size_bytes: 0 }), null);
  assert.throws(() => validarMetadataCtest({ filename: 'outro.zip', size_bytes: 42 }), /inválida/iu);
  assert.throws(() => validarMetadataCtest({ filename: 'ctest-suite.zip', size_bytes: -1 }), /inválida/iu);
});

test('mostra resumo compacto de CTest e limita a lista de falhas', async () => {
  const { parseCtestSummary } = await import('../src/ctest-suite.ts');
  const names = Array.from({ length: 25 }, (_, index) => `falha-${index}`);
  const result = parseCtestSummary(JSON.stringify({ kind: 'ctest', passed: 300, failed: 25, skipped: 1, failure_names: names, result: 'assertion_failure' }));
  assert.ok(result && 'failure_names' in result);
  assert.equal(result?.passed, 300);
  assert.equal(result?.failed, 25);
  assert.equal(result?.skipped, 1);
  assert.equal(result?.failure_names.length, 20);
  assert.equal(parseCtestSummary('{"kind":"ctest","passed":-1}'), null);
  assert.deepEqual(parseCtestSummary('{"kind":"ctest","report":"missing","result":"failed"}'), { kind: 'ctest', report: 'missing', result: 'failed' });
  assert.deepEqual(parseCtestSummary('{"kind":"ctest","report":"invalid","result":"failed"}'), { kind: 'ctest', report: 'invalid', result: 'failed' });
  assert.deepEqual(parseCtestSummary(JSON.stringify({ kind: 'ctest', passed: 0, failed: 1, skipped: 0, failure_names: ['suite'], result: 'runtime_signal' })), {
    kind: 'ctest', passed: 0, failed: 1, skipped: 0, failure_names: ['suite'], result: 'runtime_signal',
  });
  for (const status of ['no_tests_executed', 'execution_failed', 'assertion_failure', 'passed'] as const) {
    assert.equal(parseCtestSummary(JSON.stringify({ kind: 'ctest', passed: 0, failed: 0, skipped: 0, failure_names: [], result: status }))?.result, status);
  }
});
