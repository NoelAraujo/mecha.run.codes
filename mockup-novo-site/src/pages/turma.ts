// Turma: exercícios, notas, participantes, estatísticas e configurações
// (Offerings::view/grades/stats, setProfessor/Assistant/Student, ban, mail, exportToCsv, edit/delete).
import { atualizar, ir, ouvir, rota, sinalSessao } from '../router';
import { addEnrollment, api, apiDownload, hydrateReal, isHydrationComplete, loadOfferingSubmissions } from '../real-data';
import { carregarSecao, invalidarSecao } from '../section-loader';
import type { Pagina } from '../router';
import { alunosDaTurma, exerciciosDaTurma, gerencia, ajuda, melhorNota, mediaDoAluno, papelEm, participantes, submissoesDe, turma, usuarioAtual } from '../store';
import { btn, campo, card, celula, check, confirmar, dialogo, esqueleto, esqueletoCards, esqueletoTabela, h, icon, linkBtn, msg, pill, seletor, tabela, toast } from '../ui';
import { AGORA, dataHora, dia, nota, relativo } from '../util';
import { STATUS_PROGRESSO, situacaoProgresso } from '../progresso';
import { situacao } from './inicio';
import type { StatusProgresso, SituacaoProgresso } from '../progresso';
import type { Exercicio, PapelTurma, Usuario } from '../types';

const aberto = (e: Exercicio): boolean => new Date(e.abre) <= AGORA && new Date(e.prazo) >= AGORA;

interface ResumoExercicio {
  id: number;
  offering_id: number;
  title: string;
  description: string | null;
  open_date: string | null;
  deadline: string;
}

interface ItemLista {
  exercise_id: number;
  title: string;
  position: number;
  archived: boolean;
}

interface Lista {
  id: number;
  offering_id: number;
  title: string;
  description: string;
  open_date: string;
  deadline: string;
  state: 'draft' | 'published';
  revision: number;
  published_at: string | null;
  items: ItemLista[];
  item_count: number;
}

const local = (iso: string): string => {
  const d = new Date(iso);
  const p = (n: number): string => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
};

function moldura(id: string, titulo: string, corpo: HTMLElement, extra: Partial<Pagina> = {}): Pagina {
  const t = turma(id)!;
  return { titulo: `${t.codigo} — ${t.nome}`, sub: `${t.periodo} · ${titulo}`, lateral: { tipo: 'turma', turmaId: id }, corpo, ...extra };
}

function semAcesso(): Pagina {
  return { titulo: 'Turma não encontrada', corpo: h('div', { class: 'card empty' }, icon('alert', 28), h('span', null, 'Esta turma não existe ou você não participa dela.'), linkBtn('Ver minhas turmas', '#/turmas')) };
}

function semPermissao(id: string): Pagina {
  const t = turma(id);
  return { titulo: 'Acesso restrito', sub: t ? `${t.codigo} · ${t.nome}` : '', lateral: { tipo: 'turma', turmaId: id },
    corpo: h('div', { class: 'card empty' }, icon('shield', 28), h('span', null, 'O progresso da turma é uma visão de professores e monitores.'), h('span', { class: 'small' }, 'Para acompanhar suas próprias entregas, use Minhas notas.'), linkBtn('Minhas notas', `#/turma/${id}/notas`)) };
}

const protegida = (fn: (id: string) => Pagina) => (p: Record<string, string>): Pagina => {
  const id = p['id'] ?? '';
  return turma(id) && papelEm(id) ? fn(id) : semAcesso();
};

function arquivarExercicio(e: Exercicio): void {
  confirmar('Arquivar exercício', `“${e.titulo}” sai da lista da turma. As entregas continuam guardadas e o exercício pode ser restaurado depois.`, 'Arquivar', () => {
    void (async () => {
      try {
        await api(`/exercises/${e.id}/teaching/archive`, { method: 'POST', body: JSON.stringify({ archived: true }) });
        await hydrateReal();
        toast('Exercício arquivado');
        atualizar();
      } catch (error) {
        toast(error instanceof Error ? error.message : 'Não foi possível arquivar o exercício.');
      }
    })();
  }, true);
}

function restaurarExercicio(e: ResumoExercicio, recarregar: () => void): void {
  confirmar('Restaurar exercício', `“${e.title}” volta para a lista de exercícios da turma.`, 'Restaurar', () => {
    void (async () => {
      try {
        await api(`/exercises/${e.id}/teaching/archive`, { method: 'POST', body: JSON.stringify({ archived: false }) });
        await hydrateReal();
        toast('Exercício restaurado');
        recarregar();
      } catch (error) {
        toast(error instanceof Error ? error.message : 'Não foi possível restaurar o exercício.');
      }
    })();
  });
}

function copiarExercicio(offeringId: string): void {
  const busca = h('input', { id: 'copia-busca', class: 'input', type: 'search', placeholder: 'Título do exercício', 'aria-label': 'Buscar exercício de origem' });
  const lista = h('select', { id: 'copia-lista', class: 'input', 'aria-label': 'Exercício de origem' });
  const abre = h('input', { id: 'copia-abre', class: 'input', type: 'datetime-local', value: local(new Date().toISOString()), style: 'width:auto' });
  const prazo = h('input', { id: 'copia-prazo', class: 'input', type: 'datetime-local', value: local(new Date(Date.now() + 14 * 86_400_000).toISOString()), style: 'width:auto' });
  const status = h('span', { class: 'small muted' }, 'Carregando exercícios…');
  const erro = h('div');
  let fontes: ResumoExercicio[] = [];
  let geracao = 0;
  let debounce = 0;
  const carregar = (): void => {
    const atual = ++geracao;
    status.textContent = 'Carregando exercícios…';
    void (async () => {
      try {
        const dados = await api(`/offerings/${offeringId}/teaching/sources?search=${encodeURIComponent(busca.value.trim())}`) as ResumoExercicio[];
        if (atual !== geracao) return;
        fontes = dados;
        lista.replaceChildren(...(dados.length
          ? dados.map((e) => h('option', { value: String(e.id) }, `#${e.offering_id} · ${e.title}`))
          : [h('option', { value: '' }, 'Nenhum exercício encontrado')]));
        status.textContent = dados.length ? `${dados.length} exercício(s) disponível(is).` : 'Nenhum exercício encontrado.';
      } catch (error) {
        if (atual !== geracao) return;
        status.textContent = '';
        erro.replaceChildren(msg('err', error instanceof Error ? error.message : 'Falha ao buscar exercícios.'));
      }
    })();
  };
  busca.addEventListener('input', () => { window.clearTimeout(debounce); debounce = window.setTimeout(carregar, 250); });
  carregar();
  dialogo('Copiar de outra turma', [
    erro,
    h('div', { class: 'field' }, h('label', { for: 'copia-busca' }, 'Buscar exercício'), busca, status),
    h('div', { class: 'field' }, h('label', { for: 'copia-lista' }, 'Exercício de origem'), lista),
    h('div', { class: 'row' }, h('div', { class: 'field' }, h('label', { for: 'copia-abre' }, 'Abertura'), abre), h('div', { class: 'field' }, h('label', { for: 'copia-prazo' }, 'Prazo'), prazo)),
  ], (fechar) => {
    const copiar = btn('Copiar exercício', () => {
      const source = Number(lista.value);
      if (!fontes.some((e) => e.id === source)) { erro.replaceChildren(msg('err', 'Selecione um exercício de origem.')); return; }
      if (!abre.value || !prazo.value || new Date(prazo.value) <= new Date(abre.value)) { erro.replaceChildren(msg('err', 'O prazo precisa ser depois da abertura.')); return; }
      copiar.disabled = true;
      erro.replaceChildren();
      void (async () => {
        try {
          const criado = await api(`/offerings/${offeringId}/teaching/sources`, {
            method: 'POST',
            body: JSON.stringify({ source_id: source, open_date: new Date(abre.value).toISOString(), deadline: new Date(prazo.value).toISOString() }),
          }) as { id: number };
          await hydrateReal();
          fechar();
          toast('Exercício copiado');
          ir(`/exercicio/${criado.id}`);
        } catch (error) {
          erro.replaceChildren(msg('err', error instanceof Error ? error.message : 'Não foi possível copiar o exercício.'));
        } finally { copiar.disabled = false; }
      })();
    }, { tipo: 'primary' });
    return [btn('Cancelar', fechar), copiar];
  });
}

// ---------------------------------------------------------------- exercícios
rota('/turma/:id', protegida((id) => {
  const u = usuarioAtual()!;
  const prof = gerencia(id);
  const busca = h('input', { class: 'input', type: 'search', placeholder: 'Título do exercício', 'aria-label': 'Buscar exercício', style: 'flex:1 1 220px;max-width:360px' });
  const filtro = h('select', { class: 'input', 'aria-label': 'Mostrar', style: 'width:auto' }, h('option', { value: '' }, 'Todos'), h('option', { value: 'a' }, 'Abertos'), h('option', { value: 's' }, prof ? 'Encerrados' : 'Sem envio'));
  const area = h('div');
  const alunos = alunosDaTurma(id);
  const desenhar = (): void => {
    const q = busca.value.trim().toLowerCase();
    const lista = exerciciosDaTurma(id).filter((e) => e.titulo.toLowerCase().includes(q)).filter((e) => filtro.value === '' || (filtro.value === 'a' ? aberto(e) : prof ? new Date(e.prazo) < AGORA : melhorNota(u.id, e.id) == null && new Date(e.abre) <= AGORA));
    const cols = prof
      ? [{ rotulo: 'Exercício', cls: 'c' }, { rotulo: 'Abre', cls: 'c-md' }, { rotulo: 'Prazo', cls: 'c-md' }, { rotulo: 'Envios', cls: 'c-sm', align: 'right' as const }, { rotulo: 'Ações', cls: 'c-lg', align: 'right' as const }]
      : [{ rotulo: 'Exercício', cls: 'c' }, { rotulo: 'Prazo', cls: 'c-md' }, { rotulo: 'Situação', cls: 'c-lg' }, { rotulo: 'Nota', cls: 'c-sm', align: 'right' as const }];
    const linhas = lista.map((e) => {
      if (prof) {
        const enviaram = alunos.filter((a) => melhorNota(a.id, e.id) != null).length;
        return h('a', { class: 't-row', href: `#/exercicio/${e.id}` }, celula('c bold', [e.titulo, ' ', aberto(e) ? pill('Aberto', 'ok') : null]), celula('c-md small', dia(e.abre)), celula('c-md small', dataHora(e.prazo)), celula('c-sm', `${enviaram}/${alunos.length}`, 'right'),
          celula('c-lg', h('span', { class: 'row', style: 'justify-content:flex-end;gap:10px' },
            h('span', { class: 'link', onclick: (ev: Event) => { ev.preventDefault(); ev.stopPropagation(); ir(`/exercicio/${e.id}/editar`); } }, 'Editar'),
            h('span', { class: 'link txt-err', onclick: (ev: Event) => { ev.preventDefault(); ev.stopPropagation(); arquivarExercicio(e); } }, 'Arquivar'))));
      }
      const s = situacao(e.id, u.id);
      const usadas = Math.max(e.tentativasUsadas ?? 0, submissoesDe(e.id, u.id).filter((x) => x.id > 0).length);
      const limiteInfo = e.limiteSubmissoes != null
        ? h('div', { class: 'small muted' }, `${usadas}/${e.limiteSubmissoes} tentativas`)
        : null;
      return h('a', { class: 't-row', href: `#/exercicio/${e.id}` }, celula('c bold', e.titulo), celula('c-md small', [dataHora(e.prazo), h('br'), h('span', { class: 'muted' }, relativo(e.prazo, e.abre))]), celula('c-lg', [pill(s.texto, s.tom), limiteInfo]), celula('c-sm bold', nota(melhorNota(u.id, e.id)), 'right'));
    });
    area.replaceChildren(card(null, tabela(cols, linhas, 'Nenhum exercício corresponde à busca.'), null, false));
  };
  busca.addEventListener('input', desenhar); filtro.addEventListener('change', desenhar);
  ouvir(window, 'rc:hidratacao', desenhar);
  void carregarSecao<boolean>({
    chave: `turma:${id}:entregas`,
    signal: sinalSessao(),
    buscar: async (signal) => {
      await loadOfferingSubmissions(id, 20, signal);
      return true;
    },
    aoCarregar: () => {
      if (isHydrationComplete()) desenhar();
      else area.replaceChildren(card(null, esqueleto('Carregando exercícios…', esqueletoTabela(4, 4))));
    },
    desenhar: () => { desenhar(); },
    aoErro: () => { desenhar(); },
  });
  return moldura(id, 'Exercícios', h('div', { class: 'col' }, h('div', { class: 'row' }, h('label', { class: 'bold', for: 'x' }, 'Buscar:'), busca, filtro), area),
    { acoes: prof ? [
      linkBtn('Novo exercício', `#/turma/${id}/exercicio/novo`, { tipo: 'primary', ico: 'plus' }),
      btn('Copiar de outra turma', () => copiarExercicio(id), { ico: 'copy' }),
      linkBtn('Arquivados', `#/turma/${id}/arquivados`, { ico: 'book' }),
    ] : null });
}));

// ---------------------------------------------------------------- arquivados
rota('/turma/:id/arquivados', protegida((id) => {
  if (!gerencia(id)) return semAcesso();
  const area = h('div');
  const carregar = (): void => {
    invalidarSecao(`turma:${id}:arquivados`);
    void carregarSecao<ResumoExercicio[]>({
      chave: `turma:${id}:arquivados`,
      signal: sinalSessao(),
      buscar: (signal) => api(`/offerings/${id}/teaching/archived`, { signal }) as Promise<ResumoExercicio[]>,
      aoCarregar: () => {
        area.replaceChildren(esqueleto('Carregando exercícios arquivados…', esqueletoTabela(5, 3)));
      },
      desenhar: (lista) => {
        area.replaceChildren(lista.length
          ? card(null, tabela([{ rotulo: 'Exercício', cls: 'c' }, { rotulo: 'Abre', cls: 'c-md' }, { rotulo: 'Prazo', cls: 'c-md' }, { rotulo: '', cls: 'c-lg' }],
            lista.map((e) => h('div', { class: 't-row' }, celula('c bold', e.title), celula('c-md small', e.open_date ? dia(e.open_date) : '—'), celula('c-md small', dataHora(e.deadline)),
              celula('c-lg right', btn('Restaurar', () => restaurarExercicio(e, carregar), { ico: 'refresh' })))), 'Nenhum exercício arquivado.'), null, false)
          : card(null, h('div', { class: 'empty' }, icon('book', 28), h('span', null, 'Nenhum exercício arquivado nesta turma.'), h('span', { class: 'small' }, 'Arquive um exercício na lista da turma para vê-lo aqui.'))));
      },
      aoErro: (mensagem, tentarNovamente) => {
        area.replaceChildren(msg('err', h('div', { class: 'col' }, mensagem, btn('Tentar novamente', tentarNovamente))));
      },
      erroPadrao: 'Não foi possível carregar os exercícios arquivados.',
    });
  };
  carregar();
  return moldura(id, 'Arquivados', area, { acoes: linkBtn('Voltar aos exercícios', `#/turma/${id}`) });
}));

// ---------------------------------------------------------------- listas
function estadoDaLista(lista: Lista): { rotulo: string; tom: '' | 'ok' | 'warn' | 'info' } {
  if (lista.state === 'draft') return { rotulo: 'Rascunho', tom: 'warn' };
  if (new Date(lista.open_date) > AGORA) return { rotulo: 'Publicada · abre em breve', tom: 'info' };
  if (new Date(lista.deadline) < AGORA) return { rotulo: 'Publicada · encerrada', tom: '' };
  return { rotulo: 'Publicada · aberta', tom: 'ok' };
}

function cartaoLista(lista: Lista, prof: boolean, recarregar: () => void): HTMLElement {
  const estado = estadoDaLista(lista);
  const itens = lista.items.filter((item) => prof || !item.archived);
  const arquivados = lista.items.filter((item) => item.archived);
  const corpo = h('div', { class: 'col', style: 'gap:10px' },
    lista.description ? h('p', { class: 'small muted', style: 'margin:0' }, lista.description) : null,
    h('div', { class: 'row', style: 'gap:18px' },
      h('span', { class: 'small' }, h('strong', null, 'Abertura: '), dataHora(lista.open_date)),
      h('span', { class: 'small' }, h('strong', null, 'Prazo: '), dataHora(lista.deadline)),
      h('span', { class: 'small muted' }, `${lista.item_count} exercício(s)`)),
    itens.length
      ? h('ol', { style: 'margin:0;padding-left:22px' }, itens.map((item) => h('li', null,
        h('a', { class: 'link', href: `#/exercicio/${item.exercise_id}` }, item.title),
        item.archived ? pill('Arquivado', 'warn') : null)))
      : h('span', { class: 'small muted' }, 'Nenhum exercício nesta lista.'),
    prof && arquivados.length
      ? msg('warn', `${arquivados.length} exercício(s) arquivado(s) precisam ser removidos antes de publicar.`)
      : null,
    prof
      ? h('div', { class: 'row' },
        lista.state === 'draft' ? btn('Editar', () => editarLista(String(lista.offering_id), lista, recarregar), { ico: 'edit' }) : null,
        lista.state === 'draft' ? btn('Publicar', () => publicarLista(lista, recarregar), {
          tipo: 'primary', ico: 'check', disabled: lista.item_count === 0,
          titulo: lista.item_count === 0 ? 'Adicione exercícios antes de publicar' : 'Aplicar abertura e prazo aos exercícios da lista',
        }) : null,
        btn('Excluir', () => excluirLista(lista, recarregar), { ico: 'trash', cls: 'danger' }))
      : null,
  );
  return card(h('span', { class: 'row' }, lista.title, pill(estado.rotulo, estado.tom)), corpo);
}

function publicarLista(lista: Lista, recarregar: () => void): void {
  confirmar('Publicar lista', `A abertura e o prazo desta lista serão aplicados a ${lista.item_count} exercício(s). Os demais exercícios da turma não mudam.`, 'Publicar', () => {
    void (async () => {
      try {
        const publicada = await api(`/exercise-lists/${lista.id}/publish`, {
          method: 'POST',
          body: JSON.stringify({ expected_revision: lista.revision }),
        }) as Lista;
        try { await hydrateReal(); } catch { /* a publicação já foi aplicada no servidor */ }
        dialogo('Publicação concluída', h('div', { class: 'col' },
          msg('ok', `${publicada.item_count} exercício(s) receberam a abertura e o prazo da lista.`),
          h('p', { class: 'small muted' }, `Abertura ${dataHora(publicada.open_date)} · Prazo ${dataHora(publicada.deadline)}.`),
          h('p', { class: 'small muted' }, 'Abra os exercícios para conferir os novos prazos.')),
        (fechar) => [btn('Fechar', fechar, { tipo: 'primary' })]);
        recarregar();
      } catch (error) {
        toast(error instanceof Error ? error.message : 'Não foi possível publicar a lista.');
        recarregar();
      }
    })();
  });
}

function excluirLista(lista: Lista, recarregar: () => void): void {
  confirmar('Excluir lista', `“${lista.title}” será removida. Os exercícios continuam na turma, com os prazos atuais.`, 'Excluir', () => {
    void (async () => {
      try {
        await api(`/exercise-lists/${lista.id}?expected_revision=${lista.revision}`, { method: 'DELETE' });
        toast('Lista excluída');
        recarregar();
      } catch (error) {
        toast(error instanceof Error ? error.message : 'Não foi possível excluir a lista.');
        recarregar();
      }
    })();
  }, true);
}

function editarLista(offeringId: string, lista: Lista | null, recarregar: () => void): void {
  const titulo = campo({ id: 'lista-titulo', rotulo: 'Título da lista', valor: lista?.title ?? '', obrigatorio: true });
  const descricao = h('textarea', { id: 'lista-descricao', class: 'input', rows: 3, placeholder: 'Descrição e critérios de correção (opcional)' }, lista?.description ?? '');
  const abre = campo({ id: 'lista-abre', rotulo: 'Abertura comum', tipo: 'datetime-local', valor: local(lista?.open_date ?? new Date().toISOString()) });
  const prazo = campo({ id: 'lista-prazo', rotulo: 'Prazo comum', tipo: 'datetime-local', valor: local(lista?.deadline ?? new Date(Date.now() + 7 * 86_400_000).toISOString()) });
  const erro = h('div');
  const disponiveis = exerciciosDaTurma(offeringId).slice().sort((a, b) => a.titulo.localeCompare(b.titulo));
  const selecionados: number[] = (lista?.items ?? [])
    .filter((item) => !item.archived && disponiveis.some((e) => e.id === String(item.exercise_id)))
    .map((item) => item.exercise_id);
  const areaDisponiveis = h('div', { class: 'col', style: 'gap:6px;max-height:230px;overflow:auto;padding-right:4px' });
  const areaSelecionados = h('div', { class: 'col', style: 'gap:6px;max-height:230px;overflow:auto;padding-right:4px' });
  const desenharSelecao = (): void => {
    areaDisponiveis.replaceChildren(...(disponiveis.length ? disponiveis.map((exercicio) => {
      const id = Number(exercicio.id);
      return check(h('span', { class: 'small' }, exercicio.titulo), selecionados.includes(id), (marcado) => {
        const posicao = selecionados.indexOf(id);
        if (marcado && posicao === -1) selecionados.push(id);
        if (!marcado && posicao !== -1) selecionados.splice(posicao, 1);
        desenharSelecao();
      }).raiz;
    }) : [h('span', { class: 'small muted' }, 'Nenhum exercício disponível nesta turma.')]));
    areaSelecionados.replaceChildren(...(selecionados.length ? selecionados.map((id, indice) => {
      const exercicio = disponiveis.find((e) => Number(e.id) === id);
      return h('div', { class: 'row', style: 'justify-content:space-between;gap:8px' },
        h('span', { class: 'small bold' }, `${indice + 1}. ${exercicio?.titulo ?? `Exercício ${id}`}`),
        h('span', { class: 'row', style: 'gap:2px' },
          btn('↑', () => {
            const movido = selecionados.splice(indice, 1)[0];
            if (movido != null) selecionados.splice(indice - 1, 0, movido);
            desenharSelecao();
          }, { tipo: 'flat', titulo: 'Subir', disabled: indice === 0 }),
          btn('↓', () => {
            const movido = selecionados.splice(indice, 1)[0];
            if (movido != null) selecionados.splice(indice + 1, 0, movido);
            desenharSelecao();
          }, { tipo: 'flat', titulo: 'Descer', disabled: indice === selecionados.length - 1 }),
          btn('Remover', () => { selecionados.splice(indice, 1); desenharSelecao(); }, { tipo: 'flat', cls: 'txt-err' })));
    }) : [h('span', { class: 'small muted' }, 'Marque exercícios ao lado. A ordem abaixo é a ordem da lista.')]));
  };
  desenharSelecao();
  dialogo(lista ? 'Editar lista' : 'Nova lista', [
    erro,
    titulo.raiz,
    h('div', { class: 'field' }, h('label', { for: 'lista-descricao' }, 'Descrição'), descricao),
    h('div', { class: 'row' }, abre.raiz, prazo.raiz),
    h('div', { class: 'two-col' },
      h('div', { class: 'main' }, h('div', { class: 'field' }, h('label', null, 'Exercícios da turma'), areaDisponiveis)),
      h('div', { class: 'side' }, h('div', { class: 'field' }, h('label', null, 'Selecionados e ordem'), areaSelecionados))),
  ], (fechar) => {
    let salva = lista;
    const salvar = btn('Salvar lista', () => {
      erro.replaceChildren();
      const nome = titulo.input.value.trim();
      const abertura = new Date(abre.input.value);
      const limite = new Date(prazo.input.value);
      if (!nome) { erro.replaceChildren(msg('err', 'Informe o título da lista.')); return; }
      if (!abre.input.value || !prazo.input.value || !(abertura < limite)) {
        erro.replaceChildren(msg('err', 'O prazo precisa ser depois da abertura.'));
        return;
      }
      salvar.disabled = true;
      void (async () => {
        try {
          const dados = {
            title: nome,
            description: descricao.value,
            open_date: abertura.toISOString(),
            deadline: limite.toISOString(),
          };
          let atual: Lista;
          if (salva) {
            atual = await api(`/exercise-lists/${salva.id}`, {
              method: 'PATCH',
              body: JSON.stringify({ ...dados, expected_revision: salva.revision }),
            }) as Lista;
          } else {
            atual = await api(`/offerings/${offeringId}/exercise-lists`, {
              method: 'POST',
              body: JSON.stringify(dados),
            }) as Lista;
          }
          salva = atual;
          await api(`/exercise-lists/${atual.id}/items`, {
            method: 'PUT',
            body: JSON.stringify({ exercise_ids: selecionados, expected_revision: atual.revision }),
          });
          fechar();
          toast(lista ? 'Lista atualizada' : 'Lista criada');
          recarregar();
        } catch (error) {
          erro.replaceChildren(msg('err', error instanceof Error ? error.message : 'Não foi possível salvar a lista.'));
          salvar.disabled = false;
        }
      })();
    }, { tipo: 'primary' });
    return [btn('Cancelar', fechar), salvar];
  });
}

rota('/turma/:id/listas', protegida((id) => {
  const prof = gerencia(id);
  const area = h('div');
  const recarregar = (): void => {
    invalidarSecao(`turma:${id}:listas`);
    void carregarSecao<Lista[]>({
      chave: `turma:${id}:listas`,
      signal: sinalSessao(),
      buscar: (signal) => api(`/offerings/${id}/exercise-lists`, { signal }) as Promise<Lista[]>,
      aoCarregar: () => {
        area.replaceChildren(esqueleto('Carregando listas…', esqueletoCards(2)));
      },
      desenhar: (listas) => {
        if (!listas.length) {
          area.replaceChildren(card(null, h('div', { class: 'empty' }, icon('book', 28),
            h('span', null, prof ? 'Nenhuma lista nesta turma.' : 'Nenhuma lista publicada nesta turma.'),
            h('span', { class: 'small' }, prof ? 'Crie uma lista para agrupar exercícios com abertura e prazo comuns.' : 'Quando o professor publicar uma lista, ela aparece aqui.'),
            prof ? btn('Nova lista', () => editarLista(id, null, recarregar), { tipo: 'primary', ico: 'plus' }) : linkBtn('Ver exercícios', `#/turma/${id}`))));
          return;
        }
        area.replaceChildren(h('div', { class: 'col' }, listas.map((lista) => cartaoLista(lista, prof, recarregar))));
      },
      aoErro: (mensagem, tentarNovamente) => {
        area.replaceChildren(msg('err', h('div', { class: 'col' }, mensagem, btn('Tentar novamente', tentarNovamente))));
      },
      erroPadrao: 'Não foi possível carregar as listas.',
    });
  };
  recarregar();
  return moldura(id, 'Listas', h('div', { class: 'col', style: 'gap:14px' },
    prof ? msg('info', 'A lista define a abertura e o prazo comuns. Publicar aplica essas datas somente aos exercícios dela; os demais não mudam.') : null,
    area),
  { acoes: prof ? btn('Nova lista', () => editarLista(id, null, recarregar), { tipo: 'primary', ico: 'plus' }) : linkBtn('Ver exercícios', `#/turma/${id}`) });
}));

// ---------------------------------------------------------------- notas
rota('/turma/:id/notas', protegida((id) => {
  ouvir(window, 'rc:hidratacao', () => { atualizar(); });
  if (!isHydrationComplete()) {
    return moldura(id, ajuda(id) ? 'Notas' : 'Minhas notas',
      card(null, esqueleto('Carregando notas…', esqueletoTabela(5, 4))));
  }
  const u = usuarioAtual()!;
  const exs = exerciciosDaTurma(id).filter((e) => new Date(e.abre) <= AGORA);
  if (!ajuda(id)) {
    const m = mediaDoAluno(u.id, id);
    return moldura(id, 'Minhas notas', h('div', { class: 'col' },
      h('div', { class: 'stats' }, h('div', { class: 'card stat' }, h('span', { class: 'small muted' }, 'Minha média'), h('span', { class: 'v' }, nota(m)), h('span', { class: 'small muted' }, `sobre ${exs.length} exercício(s) já abertos`))),
      card(null, tabela([{ rotulo: 'Exercício', cls: 'c' }, { rotulo: 'Envios', cls: 'c-sm', align: 'right' }, { rotulo: 'Nota', cls: 'c-sm', align: 'right' }],
        exs.map((e) => h('a', { class: 't-row', href: `#/exercicio/${e.id}` }, celula('c bold', e.titulo), celula('c-sm', String(submissoesDe(e.id, u.id).length), 'right'), celula('c-sm bold', nota(melhorNota(u.id, e.id)), 'right')))), null, false)));
  }
  const alunos = alunosDaTurma(id);
  const q = h('input', { class: 'input', type: 'search', placeholder: 'Nome ou número USP', 'aria-label': 'Buscar aluno', style: 'flex:1 1 220px;max-width:360px' });
  const area = h('div');
  const dados = (): { nome: string; nusp: string; notas: (number | null)[]; media: number | null }[] =>
    alunos.map((a) => ({ nome: a.nome, nusp: a.nusp, notas: exs.map((e) => melhorNota(a.id, e.id)), media: mediaDoAluno(a.id, id) }));
  const desenhar = (): void => {
    const f = q.value.trim().toLowerCase();
    const lista = dados().filter((d) => d.nome.toLowerCase().includes(f) || d.nusp.includes(f));
    area.replaceChildren(card(null, h('div', { class: 'table' },
      h('div', { class: 't-head', style: `min-width:${300 + exs.length * 80}px` }, h('span', { class: 'c' }, 'Aluno'), exs.map((e) => h('span', { class: 'c-sm right', title: e.titulo }, e.titulo.split(' — ')[0])), h('span', { class: 'c-sm right' }, 'Média')),
      lista.map((d) => h('div', { class: 't-row', style: `min-width:${300 + exs.length * 80}px` }, h('span', { class: 'c stack', style: 'gap:0' }, h('span', { class: 'bold' }, d.nome), h('span', { class: 'small muted' }, d.nusp)),
        d.notas.map((n) => h('span', { class: `c-sm right ${n != null && n < 5 ? 'txt-err' : ''}` }, nota(n))), h('span', { class: 'c-sm right bold' }, nota(d.media)))),
      h('div', { class: 'table-foot' }, h('span', null, `Mostrando ${lista.length} de ${alunos.length} alunos`), h('span', null, '“—” = sem envio'))), null, false));
  };
  q.addEventListener('input', desenhar); desenhar();
  const medias = dados().map((d) => d.media).filter((m): m is number => m != null);
  const media = medias.length ? medias.reduce((a, b) => a + b, 0) / medias.length : null;
  return moldura(id, 'Notas', h('div', { class: 'col' },
    h('div', { class: 'stats' },
      h('div', { class: 'card stat' }, h('span', { class: 'small muted' }, 'Média da turma'), h('span', { class: 'v' }, nota(media))),
      h('div', { class: 'card stat' }, h('span', { class: 'small muted' }, 'Média abaixo de 5'), h('span', { class: 'v' }, String(medias.filter((m) => m < 5).length)), h('span', { class: 'small muted' }, 'alunos para acompanhar')),
      h('div', { class: 'card stat' }, h('span', { class: 'small muted' }, 'Sem envio no exercício aberto'), h('span', { class: 'v' }, String(exs.filter(aberto).slice(0, 1).reduce((a, e) => a + alunos.filter((x) => melhorNota(x.id, e.id) == null).length, 0))))),
    h('div', { class: 'row' }, h('label', { class: 'bold' }, 'Buscar aluno:'), q), area),
  { acoes: gerencia(id) ? btn('Exportar CSV…', () => {
    void apiDownload(`/offerings/${id}/teaching/results.csv`, `turma-${id}-notas.csv`)
      .then(() => toast('CSV baixado'))
      .catch((error) => toast(error instanceof Error ? error.message : 'Falha ao exportar CSV.'));
  }, { ico: 'download' }) : null });
}));

// ---------------------------------------------------------------- progresso
function celulaProgresso(aluno: Usuario, ex: Exercicio, s: SituacaoProgresso): HTMLElement {
  const meta = STATUS_PROGRESSO.find((x) => x.id === s.status)!;
  const resumo = `${meta.rotulo}${s.nota != null ? ` · nota ${nota(s.nota)}` : ''}`;
  const conteudo = [pill(meta.rotulo, meta.tom), s.nota != null ? h('span', { class: 'small bold' }, `Nota ${nota(s.nota)}`) : null];
  const descricao = `${aluno.nome} · ${ex.titulo} · ${resumo}`;
  if (!s.ultima) return celula('c-lg', h('span', { class: 'stack', style: 'align-items:center', title: descricao }, conteudo), 'center');
  return celula('c-lg', h('a', {
    class: 'stack', href: `#/submissao/${s.ultima.id}`, style: 'align-items:center;gap:2px;text-decoration:none',
    title: `${descricao} · envio #${s.ultima.id} · ${dataHora(s.ultima.quando)}`,
    'aria-label': `${descricao}. Abrir envio #${s.ultima.id}.`,
  }, conteudo), 'center');
}

rota('/turma/:id/progresso', protegida((id) => {
  if (!ajuda(id)) return semPermissao(id);
  ouvir(window, 'rc:hidratacao', () => { atualizar(); });
  if (!isHydrationComplete()) {
    return moldura(id, 'Progresso da turma',
      card(null, esqueleto('Carregando progresso da turma…', esqueletoTabela(5, 4))));
  }
  const exs = exerciciosDaTurma(id);
  const alunos = participantes(id).filter((p) => p.papel === 'aluno' && !p.banido).map((p) => p.usuario).sort((a, b) => a.nome.localeCompare(b.nome));
  const linhas = alunos.map((aluno) => ({ aluno, celulas: exs.map((e) => situacaoProgresso(aluno.id, e.id)) }));
  const busca = h('input', { id: 'progresso-busca', class: 'input', type: 'search', placeholder: 'Nome ou número USP', 'aria-label': 'Buscar aluno', style: 'flex:1 1 220px;max-width:360px' });
  const filtroStatus = h('select', { id: 'progresso-status', class: 'input', 'aria-label': 'Filtrar por status', style: 'width:auto' },
    h('option', { value: '' }, 'Todos os status'), STATUS_PROGRESSO.map((s) => h('option', { value: s.id }, s.rotulo)));
  const contadores = h('div', { class: 'stats' });
  const area = h('div');
  const limpar = (): void => { busca.value = ''; filtroStatus.value = ''; desenhar(); };
  const vazio = (icone: string, texto: string, acao: HTMLElement | null): HTMLElement =>
    card(null, h('div', { class: 'empty' }, icon(icone, 28), h('span', null, texto), acao));
  const desenhar = (): void => {
    const termo = busca.value.trim().toLowerCase();
    const filtro = filtroStatus.value as StatusProgresso | '';
    const visiveis = linhas.filter((l) => (!termo || l.aluno.nome.toLowerCase().includes(termo) || l.aluno.nusp.includes(termo)) && (!filtro || l.celulas.some((c) => c.status === filtro)));
    const contagem: Record<StatusProgresso, number> = { 'sem-envio': 0, aguardando: 0, 'sem-acerto': 0, concluido: 0 };
    for (const l of visiveis) for (const c of l.celulas) contagem[c.status]++;
    contadores.replaceChildren(...STATUS_PROGRESSO.map((s) => h('div', { class: 'card stat' },
      h('span', { class: 'small muted' }, s.rotulo),
      h('span', { class: ['v', s.tom === 'ok' ? 'txt-ok' : s.tom === 'err' ? 'txt-err' : s.tom === 'warn' ? 'txt-warn' : ''].filter(Boolean).join(' ') }, String(contagem[s.id])))));
    if (!exs.length) { area.replaceChildren(vazio('file', 'Esta turma ainda não tem exercícios.', linkBtn('Ver exercícios', `#/turma/${id}`))); return; }
    if (!alunos.length) { area.replaceChildren(vazio('users', 'Nenhum aluno matriculado nesta turma.', linkBtn('Ver participantes', `#/turma/${id}/participantes`))); return; }
    if (!visiveis.length) { area.replaceChildren(vazio('search', 'Nenhum aluno corresponde aos filtros.', btn('Limpar filtros', limpar))); return; }
    const cols = [{ rotulo: 'Aluno', cls: 'c-xl' }, ...exs.map((e) => ({ rotulo: e.titulo.split(' — ')[0], cls: 'c-lg', align: 'center' as const, titulo: e.titulo }))];
    const linhasTabela = visiveis.map((l) => h('div', { class: 't-row' },
      celula('c-xl stack', [h('span', { class: 'bold' }, l.aluno.nome), h('span', { class: 'small muted' }, l.aluno.nusp)]),
      l.celulas.map((c, i) => celulaProgresso(l.aluno, exs[i]!, c))));
    const rodape = [h('span', null, `Mostrando ${visiveis.length} de ${linhas.length} aluno(s)`), h('span', null, 'Nota mínima para concluir: 5 · clique na célula para abrir a entrega')];
    area.replaceChildren(h('div', { class: 'progress-table' }, card(null, tabela(cols, linhasTabela, '', rodape), null, false)));
  };
  busca.addEventListener('input', desenhar);
  filtroStatus.addEventListener('change', desenhar);
  desenhar();
  const filtros = h('div', { class: 'row' },
    h('label', { class: 'bold', for: 'progresso-busca' }, 'Buscar aluno:'), busca,
    h('label', { class: 'bold', for: 'progresso-status' }, 'Status:'), filtroStatus,
    h('span', { class: 'small muted' }, 'O filtro de status mostra alunos com pelo menos uma célula nesse estado.'));
  const legenda = h('div', { class: 'row' },
    h('span', { class: 'bold small' }, 'Legenda:'),
    STATUS_PROGRESSO.map((s) => pill(s.rotulo, s.tom)),
    h('span', { class: 'small muted' }, 'A nota exibida é a melhor nota do aluno no exercício.'));
  return moldura(id, 'Progresso', h('div', { class: 'col', style: 'gap:18px' }, contadores, filtros, legenda, area));
}));

// ---------------------------------------------------------------- participantes
function gerenciarEmLote(id: string): void {
  const emails = h('textarea', {
    id: 'bulk-emails',
    class: 'input mono',
    rows: '6',
    placeholder: 'aluno1@usp.br\naluno2@usp.br',
    'aria-label': 'Lista de e-mails',
  });
  const acao = seletor('bulk-acao', 'Ação para todos os e-mails', [
    ['enroll:0', 'Matricular como aluno'],
    ['enroll:1', 'Matricular como monitor'],
    ['ban', 'Bloquear acesso'],
    ['unban', 'Reativar acesso'],
    ['remove', 'Remover matrícula da turma'],
  ]);
  const retorno = h('div');
  dialogo('Matrícula e remoção em lote', [
    h('p', { class: 'small muted' }, 'Informe um e-mail por linha (ou separados por vírgula). Entregas existentes nunca são apagadas.'),
    h('div', { class: 'field' }, h('label', { for: 'bulk-emails' }, 'E-mails'), emails),
    acao.raiz,
    retorno,
  ], (fechar) => {
    const executar = btn('Aplicar em lote', () => {
      const lista = emails.value
        .split(/[\s,;]+/)
        .map((item) => item.trim().toLowerCase())
        .filter(Boolean);
      const unicos = [...new Set(lista)];
      if (!unicos.length) {
        retorno.replaceChildren(msg('err', 'Informe ao menos um e-mail.'));
        return;
      }
      const valor = acao.sel.value;
      const [action, roleStr] = valor.includes(':') ? valor.split(':') : [valor, '0'];
      const role = Number(roleStr) || 0;
      executar.disabled = true;
      retorno.replaceChildren(msg('info', `Aplicando em ${unicos.length} e-mail(s)…`));
      void (async () => {
        try {
          const res = await api(`/offerings/${id}/enrollments/bulk`, {
            method: 'POST',
            body: JSON.stringify({ items: unicos.map((email) => ({ email, action, role })) }),
          }) as { applied: { email: string }[]; errors: { email: string; detail: string }[] };
          await hydrateReal();
          if (!res.errors.length) {
            fechar();
            toast(`${res.applied.length} participante(s) atualizado(s)`);
            atualizar();
            return;
          }
          retorno.replaceChildren(
            ...(res.applied.length ? [msg('ok', `${res.applied.length} operação(ões) aplicada(s).`)] : []),
            msg('warn', h('div', { class: 'col' },
              h('strong', null, `${res.errors.length} erro(s):`),
              ...res.errors.slice(0, 10).map((e) => h('span', { class: 'small' }, `${e.email}: ${e.detail}`)))),
          );
          atualizar();
        } catch (error) {
          retorno.replaceChildren(msg('err', error instanceof Error ? error.message : 'Falha na operação em lote.'));
        } finally {
          executar.disabled = false;
        }
      })();
    }, { tipo: 'primary' });
    return [btn('Fechar', fechar), executar];
  });
}

function adicionar(id: string): void {
  const email = campo({ id: 'p-email', rotulo: 'E-mail do usuário', tipo: 'email' });
  const papel = seletor('p-papel', 'Papel na turma', [['aluno', 'Aluno'], ['monitor', 'Monitor'], ['professor', 'Professor']]);
  const erro = h('div');
  dialogo('Adicionar participante', [erro, email.raiz, papel.raiz], (fechar) => [btn('Cancelar', fechar), btn('Adicionar', () => {
    const endereco = email.input.value.trim().toLowerCase();
    const role = papel.sel.value === 'professor' ? 2 : papel.sel.value === 'monitor' ? 1 : 0;
    void (async () => {
      try {
        await addEnrollment(Number(id), endereco, role);
        await hydrateReal();
        fechar();
        toast('Participante adicionado');
        atualizar();
      } catch (error) {
        erro.replaceChildren(msg('err', error instanceof Error ? error.message : 'Não foi possível adicionar.'));
      }
    })();
  }, { tipo: 'primary' })]);
}

function controleMatricula(id: string): HTMLElement {
  const status = h('span', { class: 'small muted' }, 'Verificando matrícula…');
  const rotulo = h('span', null, 'Matrícula por código');
  let aberta = false;
  let codigo: string | null = null;
  let consultado = false;
  const novoCodigo = (): string => `T${Math.random().toString(36).slice(2, 8).toUpperCase()}`;
  const alternar = btn(rotulo, () => {
    if (!consultado) return;
    alternar.disabled = true;
    void (async () => {
      try {
        const abrir = !aberta;
        const code = abrir ? (codigo ?? novoCodigo()) : undefined;
        await api(`/teaching/offerings/${id}`, {
          method: 'PATCH',
          body: JSON.stringify({ visible_to_enroll: abrir, ...(code ? { enrollment_code: code } : {}) }),
        });
        await hydrateReal();
        toast(abrir ? 'Matrícula por código aberta' : 'Matrícula por código fechada');
        atualizar();
      } catch (error) {
        toast(error instanceof Error ? error.message : 'Não foi possível alterar a matrícula.');
        alternar.disabled = false;
      }
    })();
  }, { ico: 'settings', disabled: true });
  const desenhar = (): void => {
    status.textContent = !consultado
      ? 'Verificando matrícula…'
      : aberta
        ? 'Aberta para novos alunos.'
        : codigo ? 'Fechada para novos alunos.' : 'Código ainda não gerado.';
    rotulo.textContent = aberta ? 'Fechar matrícula por código' : codigo ? 'Abrir matrícula por código' : 'Gerar código e abrir';
    alternar.disabled = !consultado;
  };
  void (async () => {
    try {
      const dados = await api(`/teaching/offerings/${id}`) as { visible_to_enroll?: boolean | null; enrollment_code?: string | null };
      codigo = dados.enrollment_code?.trim() || null;
      aberta = Boolean(dados.visible_to_enroll) && codigo !== null;
    } catch { codigo = null; aberta = false; } finally { consultado = true; desenhar(); }
  })();
  return h('div', { class: 'row', style: 'justify-content:space-between;gap:8px' }, status, alternar);
}

rota('/turma/:id/participantes', protegida((id) => {
  if (!ajuda(id)) return semAcesso();
  const t = turma(id)!;
  const pode = gerencia(id);
  const persistir = (email: string, role: number, banned: boolean): void => { void (async () => { try { await addEnrollment(Number(id), email, role, banned); await hydrateReal(); atualizar(); } catch (error) { toast(error instanceof Error ? error.message : 'Não foi possível atualizar.'); } })(); };
  const linhas = participantes(id).sort((a, b) => a.usuario.nome.localeCompare(b.usuario.nome)).map(({ usuario: u, papel, banido }) => {
    const sel = h('select', { class: 'input', 'aria-label': `Papel de ${u.nome}`, disabled: !pode || u.id === t.professorId, onchange: () => {
      persistir(u.email, sel.value === 'professor' ? 2 : sel.value === 'monitor' ? 1 : 0, banido);
    } },
      (['aluno', 'monitor', 'professor'] as PapelTurma[]).map((p) => h('option', { value: p, selected: p === papel }, { aluno: 'Aluno', monitor: 'Monitor', professor: 'Professor' }[p])));
    return h('div', { class: 't-row' }, celula('c stack', [h('span', { class: 'bold' }, u.nome), h('span', { class: 'small muted' }, `${u.email} · ${u.nusp}`)]), celula('c-lg', sel),
      celula('c-md', banido ? pill('Bloqueado', 'err') : pill('Ativo', 'ok', true)),
      celula('c-md right', pode && u.id !== t.professorId ? btn(banido ? 'Reativar' : 'Bloquear', () => confirmar(banido ? 'Reativar participante' : 'Bloquear participante', banido ? `${u.nome} volta a ter acesso à turma.` : `${u.nome} perde o acesso à turma, mas os envios ficam guardados.`, banido ? 'Reativar' : 'Bloquear', () => {
        const role = papel === 'professor' ? 2 : papel === 'monitor' ? 1 : 0;
        persistir(u.email, role, !banido);
      }, !banido), { cls: banido ? '' : 'danger' }) : null));
  });
  const codigo = h('code', { style: 'font-size:15px;font-weight:600' }, t.codigoMatricula || '—');
  const matricula = pode ? controleMatricula(id) : null;
  const rotacionarCodigo = pode
    ? btn('Gerar novo código', () => confirmar('Gerar novo código de matrícula', 'O código anterior deixará de funcionar imediatamente para novos alunos.', 'Gerar novo código', () => {
      void (async () => {
        try {
          const res = await api(`/offerings/${id}/teaching/enrollment-code/rotate`, {
            method: 'POST',
            body: JSON.stringify({}),
          }) as { enrollment_code: string };
          await hydrateReal();
          toast(`Novo código gerado: ${res.enrollment_code}`);
          atualizar();
        } catch (error) {
          toast(error instanceof Error ? error.message : 'Não foi possível gerar novo código.');
        }
      })();
    }), { ico: 'refresh' })
    : null;
  return moldura(id, 'Participantes', h('div', { class: 'two-col' },
    h('div', { class: 'main' }, card(null, tabela([{ rotulo: 'Pessoa', cls: 'c' }, { rotulo: 'Papel', cls: 'c-lg' }, { rotulo: 'Situação', cls: 'c-md' }, { rotulo: '', cls: 'c-md' }], linhas), null, false)),
    h('div', { class: 'side' }, card('Código de matrícula', h('div', { class: 'col' }, h('div', { class: 'row' }, codigo, btn('Copiar', () => { void navigator.clipboard?.writeText(t.codigoMatricula); toast('Código copiado'); }, { ico: 'copy' }), rotacionarCodigo),
      h('p', { class: 'small muted' }, 'Alunos usam este código no cartão Matrícula da tela Turmas.'), matricula)),
      pode ? card('Ações', h('div', { class: 'col' }, btn('Adicionar participante…', () => adicionar(id), { ico: 'plus' }), btn('Matrícula/remoção em lote…', () => gerenciarEmLote(id), { ico: 'users' }))) : null)));
}));

// ---------------------------------------------------------------- estatísticas
rota('/turma/:id/estatisticas', protegida((id) => {
  if (!gerencia(id)) return semAcesso();
  const alunos = alunosDaTurma(id);
  const faixas = [0, 0, 0, 0, 0];
  for (const a of alunos) { const m = mediaDoAluno(a.id, id); if (m != null) faixas[Math.min(4, Math.floor(m / 2))]!++; }
  const max = Math.max(1, ...faixas);
  const exs = exerciciosDaTurma(id).filter((e) => new Date(e.abre) <= AGORA);
  return moldura(id, 'Estatísticas', h('div', { class: 'col' },
    card('Distribuição das médias', h('div', null, h('div', { class: 'bars', role: 'img', 'aria-label': `Alunos por faixa de média: ${faixas.map((f, i) => `${i * 2} a ${i * 2 + 2}: ${f}`).join('; ')}` }, faixas.map((f) => h('div', { class: 'bar' }, h('span', { class: 'small bold' }, String(f)), h('i', { style: `height:${(f / max) * 100}%` })))),
      h('div', { class: 'bars-labels' }, ['0–2', '2–4', '4–6', '6–8', '8–10'].map((l) => h('span', null, l))))),
    card(null, tabela([{ rotulo: 'Exercício', cls: 'c' }, { rotulo: 'Enviaram', cls: 'c-md', align: 'right' }, { rotulo: 'Média', cls: 'c-sm', align: 'right' }, { rotulo: 'Maior', cls: 'c-sm', align: 'right' }],
      exs.map((e) => { const ns = alunos.map((a) => melhorNota(a.id, e.id)).filter((n): n is number => n != null); return h('a', { class: 't-row', href: `#/exercicio/${e.id}` }, celula('c bold', e.titulo), celula('c-md', `${ns.length}/${alunos.length}`, 'right'), celula('c-sm', nota(ns.length ? ns.reduce((a, b) => a + b, 0) / ns.length : null), 'right'), celula('c-sm', nota(ns.length ? Math.max(...ns) : null), 'right')); })), null, false)));
}));
