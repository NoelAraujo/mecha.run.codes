// Regras e formatação da cota de submissões por exercício na interface.

export const MAX_LIMITE_SUBMISSOES = 1000;

export type EstadoCotaSubmissoes =
  | { estado: 'ilimitado'; usadas: number }
  | { estado: 'disponivel'; limite: number; usadas: number; restantes: number }
  | { estado: 'ultima'; limite: number; usadas: number; restantes: 1 }
  | { estado: 'esgotado'; limite: number; usadas: number; restantes: 0 };

export type InterpretacaoLimite =
  | { ok: true; valor: number | null }
  | { ok: false; erro: string };

export function interpretarLimiteSubmissoes(bruto: string): InterpretacaoLimite {
  const limpo = bruto.trim();
  if (limpo === '') return { ok: true, valor: null };
  if (!/^\d+$/.test(limpo)) {
    return { ok: false, erro: `Informe um número inteiro entre 1 e ${MAX_LIMITE_SUBMISSOES}, ou deixe vazio para sem limite.` };
  }
  const valor = Number(limpo);
  if (!Number.isSafeInteger(valor) || valor < 1 || valor > MAX_LIMITE_SUBMISSOES) {
    return { ok: false, erro: `O limite de submissões deve ficar entre 1 e ${MAX_LIMITE_SUBMISSOES}.` };
  }
  return { ok: true, valor };
}

export function cotaSubmissoes(
  limite: number | null | undefined,
  usadas: number,
): EstadoCotaSubmissoes {
  const seguras = Math.max(0, Math.floor(usadas));
  if (limite == null) {
    return { estado: 'ilimitado', usadas: seguras };
  }
  const restantes = Math.max(0, limite - seguras);
  if (restantes === 0) {
    return { estado: 'esgotado', limite, usadas: seguras, restantes: 0 };
  }
  if (restantes === 1) {
    return { estado: 'ultima', limite, usadas: seguras, restantes: 1 };
  }
  return { estado: 'disponivel', limite, usadas: seguras, restantes };
}

export function textoTentativas(cota: EstadoCotaSubmissoes): {
  resumo: string;
  detalhe: string;
  tom: 'info' | 'warn' | 'err';
} {
  switch (cota.estado) {
    case 'ilimitado': {
      const resumo = cota.usadas === 0
        ? 'Nenhuma tentativa enviada'
        : cota.usadas === 1
          ? '1 tentativa enviada'
          : `${cota.usadas} tentativas enviadas`;
      return { resumo, detalhe: 'Sem limite de tentativas.', tom: 'info' };
    }
    case 'disponivel':
      return {
        resumo: `Tentativas: ${cota.usadas} de ${cota.limite}`,
        detalhe: `Restam ${cota.restantes} tentativas.`,
        tom: 'info',
      };
    case 'ultima':
      return {
        resumo: `Tentativas: ${cota.usadas} de ${cota.limite}`,
        detalhe: 'Resta apenas 1 tentativa.',
        tom: 'warn',
      };
    case 'esgotado': {
      const palavra = cota.limite === 1 ? 'tentativa' : 'tentativas';
      return {
        resumo: `Tentativas: ${cota.usadas} de ${cota.limite}`,
        detalhe: `Você atingiu o limite de ${cota.limite} ${palavra} para este exercício.`,
        tom: 'err',
      };
    }
  }
}
