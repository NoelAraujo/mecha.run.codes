/** Pacote de testes do exercício: um ZIP, um caso por grupo, nota dividida por peso. */
export interface GrupoTeste {
  case_id: number;
  name: string;
  weight: number;
  tests: number;
}

export interface PacoteExercicio {
  groups: GrupoTeste[];
  ignored: string[];
}

export function casosManuais<T extends { grupo?: string }>(casos: T[]): T[] {
  return casos.filter((caso) => !caso.grupo);
}

export function pesoValido(peso: number): boolean {
  return Number.isInteger(peso) && peso >= 0 && peso <= 100;
}

/** Pontos de 0 a 10 de cada grupo; cada caso manual do exercício vale peso 1. */
export function parcelasDaNota(pesos: number[], casosSemGrupo: number): number[] {
  const total = pesos.reduce((soma, peso) => soma + peso, casosSemGrupo);
  return pesos.map((peso) => (total ? (10 * peso) / total : 0));
}

export function validarRespostaPacote(value: unknown): PacoteExercicio {
  const item = value as Partial<PacoteExercicio> | null;
  const grupoValido = (g: GrupoTeste): boolean => Boolean(g) && typeof g.name === 'string'
    && Number.isSafeInteger(g.case_id) && pesoValido(g.weight) && Number.isSafeInteger(g.tests);
  if (!item || !Array.isArray(item.groups) || !item.groups.every(grupoValido)
    || !Array.isArray(item.ignored) || !item.ignored.every((nome) => typeof nome === 'string')) {
    throw new Error('A resposta do pacote de testes é inválida.');
  }
  return { groups: item.groups, ignored: item.ignored };
}
