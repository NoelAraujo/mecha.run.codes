// O mockup conectado usa o relógio do host para prazos e "há X minutos".
export const AGORA = new Date();

const fmtData = new Intl.DateTimeFormat('pt-BR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
const fmtDia = new Intl.DateTimeFormat('pt-BR', { day: '2-digit', month: '2-digit', year: 'numeric' });

export const dataHora = (iso: string): string => fmtData.format(new Date(iso)).replace(',', '');
export const dia = (iso: string): string => fmtDia.format(new Date(iso));

/** "faltam 3 dias", "encerrado há 7 dias", "abre em 31 dias"… sempre relativo a AGORA. */
export function relativo(iso: string, abre?: string): string {
  const ms = new Date(iso).getTime() - AGORA.getTime();
  const dias = Math.floor(Math.abs(ms) / 86_400_000);
  const horas = Math.floor((Math.abs(ms) % 86_400_000) / 3_600_000);
  if (abre && new Date(abre).getTime() > AGORA.getTime()) {
    const d = Math.ceil((new Date(abre).getTime() - AGORA.getTime()) / 86_400_000);
    return `abre em ${d} dia${d === 1 ? '' : 's'}`;
  }
  if (ms >= 0) return dias > 0 ? `faltam ${dias} dia${dias === 1 ? '' : 's'}` : `faltam ${horas} h`;
  return dias > 0 ? `encerrado há ${dias} dia${dias === 1 ? '' : 's'}` : 'encerrado hoje';
}

export function ha(iso: string): string {
  const min = Math.round((AGORA.getTime() - new Date(iso).getTime()) / 60_000);
  if (min < 1) return 'agora';
  if (min < 60) return `há ${min} min`;
  const h = Math.round(min / 60);
  if (h < 24) return `há ${h} h`;
  const d = Math.round(h / 24);
  return `há ${d} dia${d === 1 ? '' : 's'}`;
}

export const nota = (n: number | null | undefined): string => (n == null ? '—' : n.toFixed(1).replace('.', ','));
export const kb = (n: number): string => `${n.toFixed(1).replace('.', ',')} KB`;

export function hash(s: string): number {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); }
  return h >>> 0;
}

export function baixar(nome: string, conteudo: string, tipo = 'text/plain'): void {
  const url = URL.createObjectURL(new Blob([conteudo], { type: `${tipo};charset=utf-8` }));
  const a = document.createElement('a');
  a.href = url; a.download = nome; a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
