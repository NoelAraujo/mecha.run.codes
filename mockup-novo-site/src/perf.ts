// Instrumentação leve de performance do front-end.
// Não altera o fluxo: mede marcos, requisições e o tempo de renderização.
// Para capturar e ver um resumo no console:
//   localStorage.setItem('rc-profile', '1'); location.reload();
//   window.__RC_PERF__.report();

type PerfMark = { name: string; at: number };
type PerfMeasure = { name: string; duration: number; start: number };
type PerfRequest = {
  url: string;
  method: string;
  status: number;
  duration: number;
  at: number;
};

const LIMIT = 300;
let started = performance.now();
let marks: PerfMark[] = [];
let measures: PerfMeasure[] = [];
let requests: PerfRequest[] = [];

const round = (value: number): number => Math.round(value * 10) / 10;

export function mark(name: string): void {
  const at = performance.now();
  marks.push({ name, at: round(at - started) });
  if (marks.length > LIMIT) marks = marks.slice(-LIMIT);
  try { performance.mark(name); } catch { /* performance.mark indisponível */ }
}

export function measure(name: string, startMark: string, endMark: string): void {
  try {
    performance.measure(name, startMark, endMark);
    const entries = performance.getEntriesByName(name, 'measure');
    const entry = entries[entries.length - 1];
    if (!entry) return;
    measures.push({ name, duration: round(entry.duration), start: round(entry.startTime - started) });
    if (measures.length > LIMIT) measures = measures.slice(-LIMIT);
  } catch {
    // Um marco ausente não pode quebrar a tela.
  }
}

function record(url: string, method: string, status: number, startedAt: number): void {
  if (!url.includes('/api/')) return;
  const entry: PerfRequest = {
    url: url.replace(location.origin, ''),
    method,
    status,
    duration: round(performance.now() - startedAt),
    at: round(startedAt - started),
  };
  requests.push(entry);
  if (requests.length > LIMIT) requests = requests.slice(-LIMIT);
}

const nativeFetch = window.fetch.bind(window);
window.fetch = async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
  const startedAt = performance.now();
  const url = typeof input === 'string'
    ? input
    : input instanceof URL
      ? input.href
      : input.url;
  const method = init?.method ?? (input instanceof Request ? input.method : 'GET');
  try {
    const response = await nativeFetch(input, init);
    record(url, method, response.status, startedAt);
    return response;
  } catch (error) {
    record(url, method, 0, startedAt);
    throw error;
  }
};

export interface PerfSnapshot {
  marks: PerfMark[];
  measures: PerfMeasure[];
  requests: PerfRequest[];
  summary: {
    apiCount: number;
    apiTotalMs: number;
    apiMaxMs: number;
    slowest: PerfRequest[];
  };
}

export function snapshot(): PerfSnapshot {
  const slowest = [...requests].sort((a, b) => b.duration - a.duration).slice(0, 15);
  const apiTotalMs = round(requests.reduce((total, request) => total + request.duration, 0));
  const apiMaxMs = requests.reduce((max, request) => Math.max(max, request.duration), 0);
  return {
    marks, measures, requests,
    summary: { apiCount: requests.length, apiTotalMs, apiMaxMs: round(apiMaxMs), slowest },
  };
}

export function report(): void {
  const data = snapshot();
  console.groupCollapsed(`[mecha.run.codes] ${data.summary.apiCount} chamadas de API · ${data.summary.apiTotalMs} ms somados`);
  console.table(data.measures);
  console.table(data.summary.slowest.map(({ method, status, duration, url }) => ({ method, status, duration, url })));
  console.groupEnd();
}

export function clear(): void {
  marks = [];
  measures = [];
  requests = [];
  started = performance.now();
  performance.clearMarks();
  performance.clearMeasures();
}

declare global {
  interface Window {
    __RC_PERF__?: { snapshot: typeof snapshot; report: typeof report; clear: typeof clear };
  }
}

window.__RC_PERF__ = { snapshot, report, clear };
