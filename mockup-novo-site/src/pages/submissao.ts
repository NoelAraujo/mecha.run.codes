// Detalhe de um envio (Commits::details): arquivos, etapas, casos e comparação.
import { atualizar, ouvir, rota, sinalSessao } from '../router';
import { ajuda, exercicio, gerencia, papelEm, submissao, usuario, usuarioAtual } from '../store';
import { addComment, api, apiDownload, hydrateReal, loadSubmissionById, requeueSubmission } from '../real-data';
import { carregarSecao } from '../section-loader';
import { btn, campo, card, celula, confirmar, esqueleto, esqueletoTabela, esqueletoTexto, h, linkBtn, msg, pill, tabela, toast } from '../ui';
import type { ResultadoCaso, Submissao } from '../types';
import { reviewSubmission } from '../prompt-review';
import { dataHora, kb } from '../util';
import { painelDiff, painelResultado } from './exercicio';

function revisaoDaEntrega(id: number): HTMLElement {
  const area = h('div');
  const carregar = (): void => {
    void reviewSubmission(id).then(({ alerts, partial }) => {
      const avisos = alerts.map(({ matches }) =>
        h('li', null, matches === 1 ? '1 arquivo contém um marcador cadastrado' : `${matches} arquivos contêm marcadores cadastrados`));
      area.replaceChildren(...(avisos.length || partial ? [
        card('Marcadores no código entregue', h('div', { class: 'col' },
          avisos.length ? msg('warn', h('ul', null, avisos)) : null,
          partial ? msg('info', 'A revisão cobriu apenas o conteúdo textual que pôde ser lido dentro dos limites.') : null)),
      ] : []));
    }).catch(() => {
      area.replaceChildren(msg('err', h('div', { class: 'col' },
        'Não foi possível revisar a entrega.', btn('Tentar novamente', carregar))));
    });
  };
  carregar();
  ouvir(window, 'rc:submissao', (event) => {
    if ((event as CustomEvent<number>).detail === id) carregar();
  });
  return area;
}

/** A API devolve o arquivo original da entrega, ou o ZIP quando o envio foi um projeto. */
function botaoBaixarEntrega(id: number): HTMLButtonElement {
  const botao = btn('Baixar entrega', () => {
    botao.disabled = true;
    void apiDownload(`/submissions/${id}/file`, `entrega-${id}.zip`)
      .catch((error) => toast(error instanceof Error && error.message ? error.message : 'Falha ao baixar o arquivo da entrega.'))
      .finally(() => { botao.disabled = false; });
  }, { ico: 'download', titulo: `Baixar o arquivo original da entrega #${id}` });
  return botao;
}

/** A nota manual só existe em exercícios de avaliação manual (type = 1). */
async function aceitaNotaManual(exercicioId: string): Promise<boolean> {
  try {
    const dados = await api(`/exercises/${exercicioId}`) as { type?: number };
    return dados.type === 1;
  } catch {
    return false; // sem a confirmação do tipo, o cartão não é exibido
  }
}

function cartaoNotaManual(s: Submissao): HTMLElement {
  const nota = campo({
    id: `nota-manual-${s.id}`, rotulo: 'Nota (0 a 10)', tipo: 'number', valor: String(s.nota),
    dica: 'Nota de 0 a 10, com passo de 0,1.',
  });
  nota.input.min = '0';
  nota.input.max = '10';
  nota.input.step = '0.1';
  nota.input.setAttribute('inputmode', 'decimal');
  const erro = h('div');
  let salvando = false;
  const salvar = btn('Salvar nota', undefined, { tipo: 'primary', type: 'submit' });
  return card('Nota manual', h('form', { class: 'col', novalidate: true, onsubmit: (ev: Event) => {
    ev.preventDefault();
    if (salvando) return;
    const valor = Number(nota.input.value.trim().replace(',', '.'));
    if (!nota.input.value.trim() || !Number.isFinite(valor) || valor < 0 || valor > 10) {
      erro.replaceChildren(msg('err', 'Informe uma nota entre 0 e 10.'));
      nota.input.focus();
      return;
    }
    erro.replaceChildren();
    salvando = true;
    salvar.disabled = true;
    salvar.textContent = 'Salvando…';
    void api(`/submissions/${s.id}/teaching/grade`, {
      method: 'PATCH', body: JSON.stringify({ score: valor }),
    }).then(async () => {
      toast('Nota salva.');
      await hydrateReal();
      atualizar();
    }).catch((error) => {
      const texto = error instanceof Error && error.message ? error.message : 'Falha ao salvar a nota.';
      erro.replaceChildren(msg('err', texto));
      toast(texto);
      salvando = false;
      salvar.disabled = false;
      salvar.textContent = 'Salvar nota';
    });
  } }, nota.raiz, erro, salvar));
}

function esqueletoEnvio(titulo: string, rotulo: string): HTMLElement {
  return card(titulo, esqueleto(rotulo, h('div', { class: 'col' },
    esqueletoTexto(3), esqueletoTabela(3, 3))));
}

rota('/submissao/:id', (p) => {
  const id = Number(p['id']);
  const s = submissao(id);
  const ex = s ? exercicio(s.exercicioId) : undefined;
  const u = usuarioAtual()!;
  const pode = s && ex && (s.alunoId === u.id || u.tipo === 'admin' || papelEm(ex.turmaId) === 'professor' || papelEm(ex.turmaId) === 'monitor');
  if (!s) {
    const area = h('div');
    void carregarSecao<Submissao | null>({
      chave: `submissao:${id}`,
      signal: sinalSessao(),
      buscar: (signal) => loadSubmissionById(id, signal),
      aoCarregar: () => { area.replaceChildren(esqueletoEnvio('Envio', 'Carregando envio…')); },
      desenhar: (carregada) => {
        if (carregada) atualizar();
        else area.replaceChildren(h('div', { class: 'card empty' }, 'Este envio não existe ou você não tem acesso.'));
      },
      aoErro: (mensagem, tentarNovamente) => {
        area.replaceChildren(msg('err', h('div', { class: 'col' }, mensagem, btn('Tentar novamente', tentarNovamente))));
      },
      erroPadrao: 'Não foi possível carregar este envio.',
    });
    return { titulo: `Envio #${id}`, corpo: area };
  }
  if (!ex || !pode) return { titulo: 'Envio não encontrado', corpo: h('div', { class: 'card empty' }, 'Este envio não existe ou você não tem acesso.') };
  const autor = usuario(s.alunoId);
  const revisao = ajuda(ex.turmaId) || u.tipo === 'admin' ? revisaoDaEntrega(s.id) : null;
  const resultado = h('div', null, painelResultado(ex, s, 'Resultado'));
  ouvir(window, 'rc:submissao', (ev) => {
    if ((ev as CustomEvent<number>).detail === s.id) resultado.replaceChildren(painelResultado(ex, s, 'Resultado'));
  });
  const comentario = h('textarea', { id: 'comentario-envio', class: 'input', rows: '4' });
  const podeComentar = ['professor', 'monitor'].includes(papelEm(ex.turmaId) ?? '');
  const comentarios = card('Feedback da equipe', h('div', { class: 'col' },
    s.comentarios?.length ? s.comentarios.map((c) => h('div', null, h('strong', null, c.autor), h('p', null, c.texto))) : h('p', { class: 'muted' }, 'Ainda não há comentários.'),
    podeComentar ? h('form', { class: 'col', onsubmit: (ev: Event) => {
      ev.preventDefault();
      const texto = comentario.value.trim();
      if (!texto) return;
      void addComment(s.id, texto).then(async () => { await hydrateReal(); atualizar(); }).catch((error) => toast(error instanceof Error ? error.message : 'Falha ao publicar.'));
    } }, h('label', { for: comentario.id }, 'Novo comentário'), comentario, btn('Publicar comentário', undefined, { type: 'submit', tipo: 'primary' })) : null));
  const arquivos = card('Arquivos enviados', tabela([{ rotulo: 'Arquivo', cls: 'c' }, { rotulo: 'Tamanho', cls: 'c-md', align: 'right' }],
    s.arquivos.map((a) => h('div', { class: 't-row' }, celula('c mono', `${a.nome}${a.nome === s.principal ? '  (principal)' : ''}`), celula('c-md small muted', kb(a.tamanhoKB), 'right')))), botaoBaixarEntrega(s.id), false);
  // A edição da nota é exclusiva de professores da turma e de entregas concluídas.
  const notaManual = h('div');
  if (gerencia(ex.turmaId) && s.etapa === 'concluida') {
    void aceitaNotaManual(ex.id).then((manual) => { if (manual) notaManual.replaceChildren(cartaoNotaManual(s)); });
  }
  return {
    titulo: `Envio #${s.id}`, sub: `${ex.titulo} · ${autor?.nome ?? ''} · ${dataHora(s.quando)}`, lateral: { tipo: 'turma', turmaId: ex.turmaId },
    acoes: [botaoBaixarEntrega(s.id), gerencia(ex.turmaId) && s.etapa === 'concluida' ? btn('Reprocessar', () => confirmar('Reprocessar envio', 'A correção vai executar novamente.', 'Reprocessar', () => {
      void requeueSubmission(s.id).then(async () => { await hydrateReal(); atualizar(); }).catch((error) => toast(error instanceof Error ? error.message : 'Falha ao reprocessar.'));
    })) : null, linkBtn('Comparar todos os casos', `#/submissao/${s.id}/comparar`), linkBtn('Voltar ao exercício', `#/exercicio/${ex.id}`)],
    corpo: h('div', { class: 'two-col' }, h('div', { class: 'main col' }, resultado, comentarios),
      h('div', { class: 'side' }, arquivos, revisao, notaManual)),
  };
});

// ---------------------------------------------------------------- comparação de casos
/** Um caso da entrega, com entrada, esperado e obtido lado a lado quando a API libera. */
function comparacaoCaso(r: ResultadoCaso): HTMLElement {
  const mostraEntrada = r.mostrarEntrada !== false && r.entrada != null;
  const mostraEsperado = r.mostrarEsperado !== false && r.esperado != null;
  const mostraObtido = r.mostrarObtido !== false && r.obtido != null;
  const corpo: HTMLElement[] = [
    h('div', { class: 'row', style: 'display:flex;flex-wrap:wrap;gap:8px;align-items:center' },
      h('strong', null, r.grupo ?? `Caso ${r.n}`),
      r.ok ? pill('Aceito', 'ok', true) : pill(`Rejeitado · ${r.motivo ?? 'Incorreto'}`, 'err', true),
      h('span', { class: 'muted small' }, `${r.tempoS.toFixed(2).replace('.', ',')} s · ${r.memMB.toFixed(1).replace('.', ',')} MB`)),
  ];
  if (mostraEntrada) {
    corpo.push(h('div', null, h('div', { class: 'small muted' }, 'Entrada'), h('pre', { class: 'code' }, r.entrada ?? '')));
  }
  const saidaNaoArmazenada = r.ok && (r.obtido == null || r.obtido === '');
  if (mostraEsperado && mostraObtido && !saidaNaoArmazenada) {
    corpo.push(painelDiff(r.esperado ?? '', r.obtido ?? ''));
  } else if (saidaNaoArmazenada) {
    if (mostraEsperado) corpo.push(h('div', null, h('div', { class: 'small muted' }, 'Esperado'), h('pre', { class: 'code' }, r.esperado ?? '')));
    corpo.push(msg('info', 'Caso aceito: a saída do aluno é igual à esperada. O motor não guarda uma cópia separada da saída dos casos corretos.'));
  } else {
    if (mostraEsperado) corpo.push(h('div', null, h('div', { class: 'small muted' }, 'Esperado'), h('pre', { class: 'code' }, r.esperado ?? '')));
    if (mostraObtido) corpo.push(h('div', null, h('div', { class: 'small muted' }, 'Obtido'), h('pre', { class: 'code' }, r.obtido ?? '')));
    if (!mostraEsperado && !mostraObtido) {
      corpo.push(r.mostrarEsperado === false || r.mostrarObtido === false
        ? msg('info', 'O professor optou por não revelar as saídas deste caso.')
        : msg('warn', 'As saídas deste caso não estão disponíveis para comparação.'));
    } else {
      if (r.mostrarEsperado === false) corpo.push(msg('info', 'A saída esperada não foi revelada neste caso.'));
      if (r.mostrarObtido === false) corpo.push(msg('info', 'A saída do aluno não foi revelada neste caso.'));
    }
  }
  if (!mostraEntrada && r.mostrarEntrada === false) {
    corpo.push(msg('info', 'A entrada deste caso também não foi revelada.'));
  }
  return h('section', { class: 'card' }, h('div', { class: 'card-pad col' }, corpo));
}

rota('/submissao/:id/comparar', (p) => {
  const id = Number(p['id']);
  const s = submissao(id);
  const ex = s ? exercicio(s.exercicioId) : undefined;
  const u = usuarioAtual()!;
  const pode = s && ex && (s.alunoId === u.id || u.tipo === 'admin' || papelEm(ex.turmaId) === 'professor' || papelEm(ex.turmaId) === 'monitor');
  if (!s) {
    const area = h('div');
    void carregarSecao<Submissao | null>({
      chave: `submissao:${id}`,
      signal: sinalSessao(),
      buscar: (signal) => loadSubmissionById(id, signal),
      aoCarregar: () => { area.replaceChildren(esqueletoEnvio('Comparação de casos', 'Carregando casos…')); },
      desenhar: (carregada) => {
        if (carregada) atualizar();
        else area.replaceChildren(h('div', { class: 'card empty' }, 'Este envio não existe ou você não tem acesso.'));
      },
      aoErro: (mensagem, tentarNovamente) => {
        area.replaceChildren(msg('err', h('div', { class: 'col' }, mensagem, btn('Tentar novamente', tentarNovamente))));
      },
      erroPadrao: 'Não foi possível carregar os casos deste envio.',
    });
    return { titulo: `Comparar casos · Envio #${id}`, corpo: area };
  }
  if (!ex || !pode) return { titulo: 'Envio não encontrado', corpo: h('div', { class: 'card empty' }, 'Este envio não existe ou você não tem acesso.') };
  const autor = usuario(s.alunoId);
  const casos = [...s.resultados].sort((a, b) => a.n - b.n);
  const acertos = casos.filter((r) => r.ok).length;
  return {
    titulo: `Comparar casos · Envio #${s.id}`,
    sub: `${ex.titulo} · ${autor?.nome ?? ''} · ${acertos} de ${casos.length} casos corretos`,
    lateral: { tipo: 'turma', turmaId: ex.turmaId },
    acoes: [linkBtn('Voltar ao envio', `#/submissao/${s.id}`), linkBtn('Voltar ao exercício', `#/exercicio/${ex.id}`)],
    corpo: h('div', { class: 'col' },
      ajuda(ex.turmaId)
        ? msg('info', 'Como professor, monitor ou administrador, você vê todos os casos, inclusive os que não são revelados aos alunos.')
        : msg('info', 'A API libera a entrada e as saídas apenas dos casos que o professor escolheu revelar.'),
      casos.length
        ? h('div', { class: 'col' }, casos.map(comparacaoCaso))
        : card('Casos corrigidos', 'Nenhum caso foi executado nesta entrega.', null)),
  };
});
