/** Contratos do pacote CTest do professor. A API mantém um único ZIP por caso. */
export const MAX_CTEST_SUITE_BYTES = 10_000_000;

export interface CTestSuiteMetadata {
  filename: 'ctest-suite.zip';
  size_bytes: number;
}

export function validarPacoteCtest(file: Pick<File, 'name' | 'size'>): string | null {
  if (!file.name.toLowerCase().endsWith('.zip')) return 'Selecione um pacote ZIP do CTest.';
  if (file.size === 0) return 'O pacote ZIP está vazio.';
  if (file.size > MAX_CTEST_SUITE_BYTES) return 'O pacote deve ter até 10 MB.';
  return null;
}

/** null representa ausência explícita; undefined continua sendo indisponível. */
export function validarMetadataCtest(value: unknown): CTestSuiteMetadata | null {
  if (value === null) return null;
  if (!value || typeof value !== 'object') throw new Error('A resposta do pacote CTest é inválida.');
  const item = value as { filename?: unknown; size_bytes?: unknown };
  if (item.filename === null && item.size_bytes === 0) return null;
  if (item.filename !== 'ctest-suite.zip' || !Number.isSafeInteger(item.size_bytes) || (item.size_bytes as number) <= 0) {
    throw new Error('A resposta do pacote CTest é inválida.');
  }
  return { filename: 'ctest-suite.zip', size_bytes: item.size_bytes as number };
}

export interface CTestSummaryCounts {
  kind: 'ctest';
  passed: number;
  failed: number;
  skipped: number;
  failure_names: string[];
  result: 'passed' | 'runtime_signal' | 'no_tests_executed' | 'execution_failed' | 'assertion_failure' | 'failed';
}

export interface CTestSummaryReport {
  kind: 'ctest';
  report: 'missing' | 'invalid' | 'incomplete';
  result: 'failed';
}

export type CTestSummary = CTestSummaryCounts | CTestSummaryReport;

const CTEST_RESULTS: readonly CTestSummaryCounts['result'][] = [
  'passed', 'runtime_signal', 'no_tests_executed', 'execution_failed', 'assertion_failure', 'failed',
];

function isCtestResult(value: unknown): value is CTestSummaryCounts['result'] {
  return typeof value === 'string' && CTEST_RESULTS.some((result) => result === value);
}

export function parseCtestSummary(value?: string): CTestSummary | null {
  if (!value) return null;
  try {
    const item: unknown = JSON.parse(value);
    if (!item || typeof item !== 'object') return null;
    const summary = item as Record<string, unknown>;
    if (summary.kind !== 'ctest') return null;
    if (summary.report === 'missing' || summary.report === 'invalid' || summary.report === 'incomplete') {
      if (summary.result !== 'failed') return null;
      return { kind: 'ctest', report: summary.report, result: 'failed' };
    }
    if (summary.report !== undefined
      || typeof summary.passed !== 'number' || !Number.isSafeInteger(summary.passed) || summary.passed < 0
      || typeof summary.failed !== 'number' || !Number.isSafeInteger(summary.failed) || summary.failed < 0
      || typeof summary.skipped !== 'number' || !Number.isSafeInteger(summary.skipped) || summary.skipped < 0
      || !Array.isArray(summary.failure_names)
      || summary.failure_names.some((name) => typeof name !== 'string')
      || !isCtestResult(summary.result)) return null;
    return {
      kind: 'ctest', passed: summary.passed, failed: summary.failed, skipped: summary.skipped,
      failure_names: summary.failure_names.slice(0, 20).map((name) => name.slice(0, 200)),
      result: summary.result,
    };
  } catch {
    return null;
  }
}
