// Estado de renderização do mockup; os dados vêm da API e o tema fica no navegador.
import { NOTAS_BASE, VERSAO_DADOS, semente } from './data';
import type { Exercicio, Estado, PapelTurma, Submissao, Turma, Usuario } from './types';
import { AGORA } from './util';

const CHAVE = 'runcodes-mockup-novo-site';
const TEMA_CHAVE = `${CHAVE}:tema`;

function comTema(e: Estado): Estado {
  try {
    const tema = localStorage.getItem(TEMA_CHAVE);
    if (tema === 'auto' || tema === 'claro' || tema === 'escuro') e.tema = tema;
  } catch { /* armazenamento indisponível */ }
  return e;
}

function carregar(): Estado {
  try {
    const bruto = localStorage.getItem(CHAVE);
    if (bruto) {
      const e = JSON.parse(bruto) as Estado;
      if (e.v === VERSAO_DADOS) return comTema(e);
    }
  } catch { /* usa a semente */ }
  return comTema(semente());
}

export let estado: Estado = carregar();

/** O mockup é conectado à API; o estado local é apenas um cache de renderização. */
export function salvar(): void {}

export function restaurar(): void {
  const usuarioId = estado.usuarioId;
  const tema = estado.tema;
  estado = semente();
  try {
    for (const chave of Object.keys(localStorage).filter((key) => key.startsWith('rc-rascunho:'))) localStorage.removeItem(chave);
  } catch { /* armazenamento indisponível */ }
  estado.usuarioId = usuarioId;
  estado.tema = tema;
  salvar();
}

// ---------- consultas ----------
export const usuario = (id: string): Usuario | undefined => estado.usuarios.find((u) => u.id === id);
export const turma = (id: string): Turma | undefined => estado.turmas.find((t) => t.id === id);
export const exercicio = (id: string): Exercicio | undefined => estado.exercicios.find((e) => e.id === id);
export const submissao = (id: number): Submissao | undefined => estado.submissoes.find((s) => s.id === id);
export const usuarioAtual = (): Usuario | undefined => (estado.usuarioId ? usuario(estado.usuarioId) : undefined);

/** Papel do usuário atual numa turma. Administradores enxergam tudo como professor. */
export function papelEm(turmaId: string): PapelTurma | null {
  const u = usuarioAtual();
  if (!u) return null;
  if (u.tipo === 'admin') return 'professor';
  const m = estado.matriculas.find((x) => x.turmaId === turmaId && x.usuarioId === u.id && !x.banido);
  return m ? m.papel : null;
}
export const gerencia = (turmaId: string): boolean => { const p = papelEm(turmaId); return p === 'professor'; };
export const ajuda = (turmaId: string): boolean => { const p = papelEm(turmaId); return p === 'professor' || p === 'monitor'; };

export function turmasDoUsuario(): Turma[] {
  const u = usuarioAtual();
  if (!u) return [];
  if (u.tipo === 'admin') return estado.turmas;
  return estado.turmas.filter((t) => papelEm(t.id) !== null);
}
export const turmasQueLeciona = (): Turma[] => turmasDoUsuario().filter((t) => gerencia(t.id));

export const participantes = (turmaId: string): { usuario: Usuario; papel: PapelTurma; banido: boolean }[] =>
  estado.matriculas.filter((m) => m.turmaId === turmaId).flatMap((m) => { const u = usuario(m.usuarioId); return u ? [{ usuario: u, papel: m.papel, banido: m.banido }] : []; });
export const alunosDaTurma = (turmaId: string): Usuario[] => participantes(turmaId).filter((p) => p.papel !== 'professor' && !p.banido).map((p) => p.usuario);

export const exerciciosDaTurma = (turmaId: string): Exercicio[] => estado.exercicios.filter((e) => e.turmaId === turmaId);
export const submissoesDe = (exId: string, alunoId: string): Submissao[] =>
  estado.submissoes.filter((s) => s.exercicioId === exId && s.alunoId === alunoId).sort((a, b) => b.id - a.id);

export function melhorNota(alunoId: string, exId: string): number | null {
  const proprias = estado.submissoes.filter((s) => s.exercicioId === exId && s.alunoId === alunoId && s.etapa === 'concluida');
  if (proprias.length) return Math.max(...proprias.map((s) => s.nota));
  return NOTAS_BASE[alunoId]?.[exId] ?? null;
}

/** Média das notas dos exercícios já abertos; sem envio conta 0 só depois do prazo. */
export function mediaDoAluno(alunoId: string, turmaId: string): number | null {
  const notas: number[] = [];
  for (const e of exerciciosDaTurma(turmaId)) {
    if (new Date(e.abre) > AGORA) continue;
    const n = melhorNota(alunoId, e.id);
    if (n != null) notas.push(n);
    else if (new Date(e.prazo) < AGORA) notas.push(0);
  }
  return notas.length ? notas.reduce((a, b) => a + b, 0) / notas.length : null;
}

export function definirTema(t: Estado['tema']): void { estado.tema = t; try { localStorage.setItem(TEMA_CHAVE, t); } catch { /* armazenamento indisponível */ } aplicarTema(); }
export function aplicarTema(): void {
  const escuro = estado.tema === 'escuro' || (estado.tema === 'auto' && window.matchMedia('(prefers-color-scheme: dark)').matches);
  document.documentElement.dataset.theme = escuro ? 'dark' : 'light';
}
