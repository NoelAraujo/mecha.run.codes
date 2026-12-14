// Camada compartilhada de carregamento por seção com cache em memória (TTL curto),
// stale-while-revalidate, AbortController por rota, timeout e retry isolado.

interface EntradaCache<T> {
  dados: T;
  expiraEm: number;
}

const cache = new Map<string, EntradaCache<unknown>>();

export const TTL_PADRAO_MS = 45_000;
export const TIMEOUT_PADRAO_MS = 9_000;

export interface OpcoesSecao<T> {
  chave: string;
  buscar: (signal: AbortSignal) => Promise<T>;
  aoCarregar: () => void;
  desenhar: (dados: T, atualizando: boolean) => void;
  aoErro: (mensagem: string, tentarNovamente: () => void) => void;
  ttlMs?: number;
  timeoutMs?: number;
  signal?: AbortSignal;
  erroPadrao?: string;
}

export function invalidarSecao(chave: string): void {
  cache.delete(chave);
}

export function limparCacheSecoes(): void {
  cache.clear();
}

export async function carregarSecao<T>(opcoes: OpcoesSecao<T>): Promise<void> {
  const {
    chave,
    buscar,
    aoCarregar,
    desenhar,
    aoErro,
    ttlMs = TTL_PADRAO_MS,
    timeoutMs = TIMEOUT_PADRAO_MS,
    signal: sinalSessao,
    erroPadrao = 'Não foi possível carregar os dados desta seção.',
  } = opcoes;

  if (sinalSessao?.aborted) return;

  const agora = Date.now();
  const emCache = cache.get(chave) as EntradaCache<T> | undefined;
  const temCacheValido = Boolean(emCache && emCache.expiraEm > agora);

  if (temCacheValido && emCache) {
    desenhar(emCache.dados, true);
  } else {
    aoCarregar();
  }

  const ctrl = new AbortController();
  let expirou = false;
  const aoAbortarSessao = (): void => { ctrl.abort(sinalSessao?.reason); };
  sinalSessao?.addEventListener('abort', aoAbortarSessao, { once: true });

  const timer = setTimeout(() => {
    expirou = true;
    ctrl.abort(new Error('timeout'));
  }, timeoutMs);

  const tentarNovamente = (): void => {
    if (sinalSessao?.aborted) return;
    void carregarSecao(opcoes);
  };

  try {
    const dados = await buscar(ctrl.signal);
    if (sinalSessao?.aborted || expirou) return;
    cache.set(chave, { dados, expiraEm: Date.now() + ttlMs });
    desenhar(dados, false);
  } catch (error) {
    if (sinalSessao?.aborted) return;
    const mensagem = expirou
      ? 'O servidor demorou demais para responder. Tente novamente.'
      : (error instanceof Error && error.message ? error.message : erroPadrao);
    if (temCacheValido && emCache) {
      // Mantém os dados em cache visíveis em vez de apagar a tela se a revalidação falhar.
      desenhar(emCache.dados, false);
    } else {
      aoErro(mensagem, tentarNovamente);
    }
  } finally {
    clearTimeout(timer);
    sinalSessao?.removeEventListener('abort', aoAbortarSessao);
  }
}
