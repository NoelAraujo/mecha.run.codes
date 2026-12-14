// Envio de submissão para a API e acompanhamento do processamento assíncrono.
import { estado } from './store';
import { submissionFromBundle, submissionItemBundle, uploadSubmission } from './real-data';
import type { ArquivoEnviado, Exercicio, Submissao } from './types';
import { AGORA } from './util';

export const aceita = (ex: Exercicio, nome: string): boolean =>
  ex.tipos.some((t) => (t.startsWith('.') ? nome.toLowerCase().endsWith(t) : nome === t));

export function procurarMain(arquivos: ArquivoEnviado[]): string | undefined {
  const comMain = arquivos.find((a) => a.conteudo && /\bmain\s*\(/.test(a.conteudo));
  return (comMain ?? arquivos.find((a) => a.nome.endsWith('.c') || a.nome.endsWith('.py')))?.nome;
}

const espera = (ms: number): Promise<void> => new Promise((r) => setTimeout(r, ms));

/** Cria a submissão local e envia o arquivo para a API; a tela acompanha o processamento. */
export function enviar(ex: Exercicio, alunoId: string, arquivos: ArquivoEnviado[], principal: string, origem?: File): Submissao {
  const s: Submissao = {
    id: -Date.now(), exercicioId: ex.id, alunoId, quando: AGORA.toISOString(), arquivos, principal,
    etapa: 'fila', resultados: [], nota: 0, tempos: { fila: 0, compilacao: 0, execucao: 0 },
  };
  estado.submissoes.unshift(s);
  void enviarReal(ex, s, origem);
  return s;
}

const etapaReal = (status: number): Submissao['etapa'] => {
  if (status === 0 || status === 11) return 'fila';
  if (status === 1) return 'compilando';
  if (status === 2 || status === 3 || status === 10) return 'executando';
  return 'concluida';
};

const POLL_INTERVALS_MS = [120, 150, 200, 300, 500, 800, 1000] as const;

async function enviarReal(ex: Exercicio, s: Submissao, origem?: File): Promise<void> {
  const avisar = (): void => { window.dispatchEvent(new CustomEvent('rc:submissao', { detail: s.id })); };
  try {
    if (!origem) throw new Error('Envie um arquivo permitido por vez.');
    if (!/^\d+$/.test(ex.id)) throw new Error('Exercício sem identificador da API.');
    const receipt = await uploadSubmission(Number(ex.id), origem);
    const jaRegistrada = estado.submissoes.some((item) => item.id === receipt.id);
    s.id = receipt.id;
    s.quando = receipt.commit_time;
    s.etapa = etapaReal(receipt.status);
    if (!jaRegistrada) {
      ex.tentativasUsadas = Math.max(
        (ex.tentativasUsadas ?? 0) + 1,
        estado.submissoes.filter((item) => item.exercicioId === ex.id && item.alunoId === s.alunoId && item.id > 0).length,
      );
    }
    avisar();
    for (let tentativa = 0; ; tentativa += 1) {
      const esperaMs = POLL_INTERVALS_MS[Math.min(tentativa, POLL_INTERVALS_MS.length - 1)]!;
      await espera(esperaMs);
      const bundle = await submissionItemBundle(receipt.id);
      s.etapa = etapaReal(bundle.status);
      if (s.etapa === 'concluida') {
        const { submissao: mapped, casos } = submissionFromBundle(ex, bundle, s.alunoId);
        ex.casos = casos;
        s.resultados = mapped.resultados;
        s.nota = mapped.nota;
        s.erroCompilacao = mapped.erroCompilacao;
        s.tempos = mapped.tempos;
        s.quando = mapped.quando;
        s.comentarios = mapped.comentarios;
        avisar();
        return;
      }
      avisar();
    }
  } catch (error) {
    s.etapa = 'concluida';
    s.erroEnvio = error instanceof Error ? error.message : String(error);
    s.erroCompilacao = undefined;
    s.nota = 0;
    avisar();
  }
}
