import type { Child } from './ui';

export type Lateral = { tipo: 'geral' } | { tipo: 'turma'; turmaId: string } | { tipo: 'admin' };
export interface Aba { rotulo: string; href: string }

export interface Pagina {
  titulo: string;
  sub?: Child;
  acoes?: Child;
  abas?: Aba[];
  lateral?: Lateral;
  corpo: Child;
  /** Página sem barra superior nem gaveta (entrar, cadastro). */
  isolada?: boolean;
  estreita?: boolean;
}

export type Params = Record<string, string>;
type Handler = (p: Params) => Pagina;

const rotas: [string[], Handler][] = [];
export function rota(padrao: string, h: Handler): void { rotas.push([padrao.split('/').filter(Boolean), h]); }

export function caminho(): string { return (location.hash.replace(/^#/, '') || '/').split('?')[0] || '/'; }

export function resolver(path: string): { handler: Handler; params: Params } | null {
  const partes = path.split('/').filter(Boolean);
  for (const [padrao, handler] of rotas) {
    if (padrao.length !== partes.length) continue;
    const params: Params = {};
    const ok = padrao.every((seg, i) => {
      if (seg.startsWith(':')) { params[seg.slice(1)] = decodeURIComponent(partes[i]!); return true; }
      return seg === partes[i];
    });
    if (ok) return { handler, params };
  }
  return null;
}

export const ir = (path: string): void => { if (caminho() === path) window.dispatchEvent(new HashChangeEvent('hashchange')); else location.hash = path; };
export const atualizar = (): void => { window.dispatchEvent(new HashChangeEvent('hashchange')); };

// Ouvintes que vivem só enquanto a tela atual está montada.
let ctrl = new AbortController();
export function novaSessao(): void { ctrl.abort(); ctrl = new AbortController(); }
export function sinalSessao(): AbortSignal { return ctrl.signal; }
export function ouvir(alvo: EventTarget, tipo: string, fn: (e: Event) => void): void { alvo.addEventListener(tipo, fn, { signal: ctrl.signal }); }
