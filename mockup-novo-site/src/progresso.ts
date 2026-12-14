// Progresso aluno × exercício: situação de cada entrega, derivada do estado hidratado.
import { melhorNota, submissoesDe } from './store';
import type { Submissao } from './types';

export type StatusProgresso = 'sem-envio' | 'aguardando' | 'sem-acerto' | 'concluido';

export interface SituacaoProgresso {
  status: StatusProgresso;
  /** Melhor nota entre as entregas concluídas; nula quando ainda não há correção. */
  nota: number | null;
  /** Entrega mais recente; é o alvo do link da célula. */
  ultima: Submissao | null;
}

export const STATUS_PROGRESSO = [
  { id: 'sem-envio', rotulo: 'Sem envio', tom: '' },
  { id: 'aguardando', rotulo: 'Aguardando correção', tom: 'warn' },
  { id: 'sem-acerto', rotulo: 'Tentativa sem acerto', tom: 'err' },
  { id: 'concluido', rotulo: 'Concluído', tom: 'ok' },
] as const satisfies readonly { id: StatusProgresso; rotulo: string; tom: '' | 'ok' | 'err' | 'warn' }[];

/**
 * Situação do aluno no exercício:
 * - sem envio: nenhuma entrega;
 * - aguardando correção: a entrega mais recente ainda não foi concluída;
 * - tentativa sem acerto: há entrega concluída e a melhor nota é menor que 5;
 * - concluído: a melhor nota é maior ou igual a 5.
 */
export function situacaoProgresso(alunoId: string, exId: string): SituacaoProgresso {
  const ultima = submissoesDe(exId, alunoId)[0] ?? null;
  if (!ultima) return { status: 'sem-envio', nota: null, ultima: null };
  const nota = melhorNota(alunoId, exId);
  if (ultima.etapa !== 'concluida') return { status: 'aguardando', nota, ultima };
  return { status: nota != null && nota >= 5 ? 'concluido' : 'sem-acerto', nota, ultima };
}
