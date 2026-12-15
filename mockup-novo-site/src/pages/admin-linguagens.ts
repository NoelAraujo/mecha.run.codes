// Administração de linguagens, formatos permitidos e compilação local de imagens.
import {
  atualizarLinguagemAdmin,
  atualizarLinguagensEmLote,
  atualizarVersoesLinguagens,
  compilarLinguagemAdmin,
  listarLinguagensAdmin,
  mensagemDaApi,
  type LinguagemAdmin,
} from '../admin-api';
import { rota, sinalSessao } from '../router';
import { usuarioAtual } from '../store';
import { btn, esqueleto, esqueletoCards, h, msg, pill, toast } from '../ui';

const LATERAL = { tipo: 'admin' as const };
type Filtro = 'todas' | 'instaladas' | 'disponiveis';

function seloImagem(item: LinguagemAdmin): HTMLElement {
  if (item.image_status === 'ready') return pill('Pronta', 'ok', true);
  if (item.image_status === 'building' || item.image_status === 'queued') return pill('Instalando', 'info');
  if (item.image_status === 'failed') return pill('Erro', 'err');
  if (item.image_status === 'not_required') return pill('Arquivo', '');
  return pill('Não instalada', 'warn');
}

function corpoProgresso(item: LinguagemAdmin, onRecompilar?: () => void): HTMLElement {
  if (item.image_status === 'not_required') {
    return h('span', { class: 'small muted' }, 'Formato de arquivo · não requer imagem do motor.');
  }
  const pct = Math.max(0, Math.min(100, item.build_progress));
  const cor = item.image_status === 'ready'
    ? 'var(--ok)'
    : item.image_status === 'failed'
      ? 'var(--err)'
      : item.image_status === 'building' || item.image_status === 'queued'
        ? 'var(--accent)'
        : 'var(--border)';
  const rotulo = item.image_status === 'building' || item.image_status === 'queued'
    ? `${item.build_stage || 'Compilando…'} (${pct}%)`
    : item.image_status === 'ready'
      ? (item.installed_version ? `Pronta · v${item.installed_version} · 100%` : 'Imagem local pronta · 100%')
      : item.image_status === 'failed'
        ? `${item.build_stage || 'Falha na compilação'} (${pct}%)`
        : item.build_stage && item.build_stage !== 'Não instalada'
          ? `${item.build_stage} · 0%`
          : 'Imagem não instalada · 0%';

  return h('div', { class: 'col', style: 'gap:6px' },
    h('div', {
      role: 'progressbar',
      'aria-valuenow': String(pct),
      'aria-valuemin': '0',
      'aria-valuemax': '100',
      'aria-label': `Progresso de ${item.name}: ${rotulo}`,
      style: 'height:6px;width:100%;background:var(--bg-alt);border:1px solid var(--border-soft);border-radius:999px;overflow:hidden',
    },
    h('div', {
      style: `height:100%;width:${pct}%;background:${cor};transition:width 240ms ease`,
    })),
    h('div', { class: 'row', style: 'justify-content:space-between;align-items:center;gap:6px' },
      h('span', {
        class: `small ${item.image_status === 'failed' ? 'err' : 'muted'}`,
        title: item.build_error || rotulo,
        style: 'white-space:nowrap;overflow:hidden;text-overflow:ellipsis',
      }, rotulo),
      item.image_status === 'ready' && onRecompilar
        ? btn('', onRecompilar, { ico: 'refresh', cls: 'flat lang-rebuild-btn', titulo: `Recompilar imagem de ${item.name}` })
        : null,
    ),
  );
}

function prioridadeOrdenacao(item: LinguagemAdmin): number {
  if (item.image_status === 'building' || item.image_status === 'queued') return 0;
  if (item.image_status === 'ready') return 1;
  if (item.image_status === 'not_required') return 2;
  if (item.image_status === 'failed') return 3;
  return 4;
}

function telaLinguagens(itensIniciais: LinguagemAdmin[], recarregar: () => void): HTMLElement {
  let itens = [...itensIniciais];
  let busca = '';
  let filtro: Filtro = 'todas';
  const versoesSelecionadas = new Map<number, string>();
  let timer: number | null = null;
  const sinal = sinalSessao();
  const feedback = h('div');
  const barraFiltros = h('div', { class: 'segmented', role: 'tablist', 'aria-label': 'Filtrar linguagens' });
  const areaGrade = h('div');

  const pararPolling = (): void => {
    if (timer !== null) {
      window.clearTimeout(timer);
      timer = null;
    }
  };
  sinal.addEventListener('abort', pararPolling);

  const agendarPollingSeNecessario = (): void => {
    pararPolling();
    if (sinal.aborted) return;
    const emAndamento = itens.some((i) => i.image_status === 'building' || i.image_status === 'queued');
    if (!emAndamento) return;
    timer = window.setTimeout(() => {
      void (async () => {
        if (sinal.aborted) return;
        try {
          itens = await listarLinguagensAdmin();
          if (!sinal.aborted) desenhar();
        } catch {
          // Mantém último estado visível e tenta novamente no próximo ciclo.
        }
        agendarPollingSeNecessario();
      })();
    }, 1500);
  };

  const ehInstalada = (i: LinguagemAdmin): boolean =>
    i.image_status === 'ready' || i.image_status === 'not_required';

  const desenhar = (): void => {
    const instaladasTotal = itens.filter(ehInstalada).length;
    const disponiveisTotal = itens.length - instaladasTotal;

    const botaoFiltro = (id: Filtro, rotulo: string): HTMLElement => btn(
      rotulo,
      () => { filtro = id; desenhar(); },
      { tipo: filtro === id ? 'primary' : undefined },
    );
    barraFiltros.replaceChildren(
      botaoFiltro('todas', `Todas (${itens.length})`),
      botaoFiltro('instaladas', `Instaladas (${instaladasTotal})`),
      botaoFiltro('disponiveis', `Catálogo (${disponiveisTotal})`),
    );

    const termo = busca.trim().toLowerCase();
    const filtrados = itens
      .filter((i) => {
        if (filtro === 'instaladas' && !ehInstalada(i)) return false;
        if (filtro === 'disponiveis' && ehInstalada(i)) return false;
        if (!termo) return true;
        return i.name.toLowerCase().includes(termo)
          || i.extension.toLowerCase().includes(termo)
          || i.build_stage.toLowerCase().includes(termo);
      })
      .sort((a, b) => prioridadeOrdenacao(a) - prioridadeOrdenacao(b) || a.name.localeCompare(b.name, 'pt-BR'));

    if (!filtrados.length) {
      areaGrade.replaceChildren(h('div', { class: 'card empty' }, 'Nenhuma linguagem encontrada para o filtro informado.'));
      return;
    }

    const cartoes = filtrados.map((item) => {
      const alternar = (chkEl?: HTMLInputElement): void => {
        void (async () => {
          if (chkEl) chkEl.disabled = true;
          feedback.replaceChildren();
          try {
            const atualizado = await atualizarLinguagemAdmin(item.id, !item.available);
            itens = itens.map((x) => (x.id === item.id ? atualizado : x));
            toast(`${atualizado.name}: ${atualizado.available ? 'ativada' : 'desativada'}`);
            desenhar();
          } catch (erro) {
            if (chkEl) {
              chkEl.checked = item.available;
              chkEl.disabled = false;
            }
            feedback.replaceChildren(msg('err', mensagemDaApi(erro, 'Não foi possível atualizar a linguagem.')));
          }
        })();
      };

      const versaoAtual = versoesSelecionadas.get(item.id)
        ?? (item.installed_version || item.available_versions[0] || '');

      // Se o usuário selecionou outra versão diferente da instalada/em build,
      // projeta o estado visual do cartão para aquela versão específica.
      const outraVersaoSelecionada = Boolean(
        item.available_versions.length > 1
        && versaoAtual
        && item.image_status === 'ready'
        && item.installed_version
        && versaoAtual !== item.installed_version,
      );
      const itemExibido: LinguagemAdmin = outraVersaoSelecionada
        ? {
          ...item,
          image_status: 'missing',
          build_progress: 0,
          build_stage: `v${versaoAtual} não instalada (atual: v${item.installed_version})`,
          build_error: '',
          available: false,
        }
        : item;

      const compilar = (): void => {
        void (async () => {
          feedback.replaceChildren();
          const versao = versoesSelecionadas.get(item.id) ?? versaoAtual;
          try {
            const atualizado = await compilarLinguagemAdmin(item.id, versao || undefined);
            itens = itens.map((x) => (x.id === item.id ? atualizado : x));
            toast(`Instalando ${item.name}${versao ? ` (${versao})` : ''}…`);
            desenhar();
            agendarPollingSeNecessario();
          } catch (erro) {
            feedback.replaceChildren(msg('err', mensagemDaApi(erro, `Não foi possível iniciar o build de ${item.name}.`)));
          }
        })();
      };

      const emBuild = itemExibido.image_status === 'building' || itemExibido.image_status === 'queued';
      const podeAlternar = ehInstalada(itemExibido);
      const seletorVersao = item.available_versions.length > 1
        ? h('div', { class: 'row', style: 'align-items:center;justify-content:space-between;gap:8px' },
          h('label', { class: 'small muted', for: `lang-ver-${item.id}` }, 'Compilador / Versão'),
          h('select', {
            id: `lang-ver-${item.id}`,
            class: 'input',
            disabled: emBuild,
            style: 'width:auto;min-width:118px;padding:3px 8px;height:28px;font-size:12px',
            onchange: (e: Event) => {
              versoesSelecionadas.set(item.id, (e.target as HTMLSelectElement).value);
              desenhar();
            },
          }, item.available_versions.map((v) => h('option', { value: v, selected: v === versaoAtual }, v))),
        )
        : item.available_versions.length === 1
          ? h('div', { class: 'row', style: 'align-items:center;justify-content:space-between;gap:8px' },
            h('span', { class: 'small muted' }, 'Compilador / Versão'),
            h('code', { class: 'small' }, item.available_versions[0]),
          )
          : null;

      let rodape: HTMLElement;
      if (emBuild) {
        rodape = h('div', { class: 'lang-card-foot' },
          btn(`Instalando… (${itemExibido.build_progress}%)`, () => {}, { disabled: true }),
        );
      } else if (!podeAlternar) {
        const rotuloBotao = itemExibido.image_status === 'failed'
          ? 'Tentar novamente'
          : outraVersaoSelecionada
            ? `Instalar ${versaoAtual}`
            : 'Instalar';
        rodape = h('div', { class: 'lang-card-foot' },
          btn(rotuloBotao, compilar, { tipo: 'primary' }),
        );
      } else {
        const chk = h('input', {
          type: 'checkbox',
          checked: item.available,
          'aria-label': `${item.available ? 'Desativar' : 'Ativar'} ${item.name}`,
          onchange: (e: Event) => alternar(e.target as HTMLInputElement),
        });
        rodape = h('div', { class: 'lang-card-foot' },
          h('label', { class: 'toggle-control' },
            chk,
            h('span', { class: 'toggle-track', 'aria-hidden': 'true' }),
            h('span', { class: item.available ? 'bold' : 'muted' }, item.available ? 'Ativado' : 'Desativado'),
          ),
          h('span', { class: 'small muted' }, item.available ? 'Visível para docentes' : 'Oculto em novos exercícios'),
        );
      }

      return h('div', { class: 'lang-card' },
        h('div', { class: 'lang-card-head' },
          h('div', { class: 'col', style: 'gap:2px;min-width:0' },
            h('span', { class: 'bold', style: 'overflow:hidden;text-overflow:ellipsis;white-space:nowrap', title: item.name }, item.name),
            h('code', { class: 'small muted' }, `.${item.extension}`),
          ),
          seloImagem(itemExibido),
        ),
        seletorVersao,
        corpoProgresso(itemExibido, itemExibido.image_status === 'ready' && item.image_slug ? compilar : undefined),
        rodape,
      );
    });

    areaGrade.replaceChildren(h('div', { class: 'lang-grid' }, cartoes));
  };

  const aplicarLote = (ids: number[], available: boolean, rotulo: string): void => {
    if (!ids.length) return;
    void (async () => {
      feedback.replaceChildren(msg('info', `${rotulo}…`));
      try {
        await atualizarLinguagensEmLote(ids, available);
        toast(rotulo);
        recarregar();
      } catch (erro) {
        feedback.replaceChildren(msg('err', mensagemDaApi(erro, 'Não foi possível atualizar em lote.')));
      }
    })();
  };

  const campoBusca = h('input', {
    type: 'search',
    class: 'input',
    placeholder: 'Buscar linguagem ou extensão (.py, .cpp, .omp.c)…',
    oninput: (e: Event) => {
      busca = (e.target as HTMLInputElement).value;
      desenhar();
    },
  });

  const barraTopo = h('div', { class: 'col', style: 'gap:10px' },
    h('div', { class: 'lang-toolbar' },
      barraFiltros,
      h('div', { class: 'row', style: 'gap:4px;flex-wrap:wrap' },
        btn('Ativar instaladas', () => aplicarLote(itens.filter(ehInstalada).map((i) => i.id), true, 'Linguagens instaladas ativadas'), { cls: 'flat' }),
        btn('Desativar todas', () => aplicarLote(itens.map((i) => i.id), false, 'Todas as linguagens desativadas'), { cls: 'flat' }),
      ),
    ),
    campoBusca,
  );

  desenhar();
  agendarPollingSeNecessario();
  return h('div', { class: 'col', style: 'gap:12px' },
    feedback,
    barraTopo,
    areaGrade,
  );
}

async function carregar(area: HTMLElement): Promise<void> {
  if (usuarioAtual()?.tipo !== 'admin') {
    area.replaceChildren(msg('err', 'Esta área é restrita a administradores.'));
    return;
  }
  area.replaceChildren(esqueleto('Carregando linguagens…', esqueletoCards(6)));
  try {
    const itens = await listarLinguagensAdmin();
    area.replaceChildren(telaLinguagens(itens, () => void carregar(area)));
  } catch (erro) {
    area.replaceChildren(h('div', { class: 'card empty' },
      h('span', { class: 'bold' }, 'Não foi possível carregar as linguagens'),
      h('span', { class: 'small' }, mensagemDaApi(erro, 'Tente novamente em instantes.')),
      btn('Tentar novamente', () => void carregar(area), { ico: 'refresh' })));
  }
}

rota('/admin/linguagens', () => {
  const area = h('div', { class: 'col' });
  const botaoAtualizar = btn('Atualizar versões', () => {
    void (async () => {
      const el = botaoAtualizar as HTMLButtonElement;
      el.disabled = true;
      el.textContent = 'Consultando…';
      try {
        const res = await atualizarVersoesLinguagens();
        const qtd = res.updated_slugs.length;
        toast(qtd > 0 ? `Versões atualizadas (${qtd} linguagens)` : 'Tudo já está na versão mais recente');
        area.replaceChildren(telaLinguagens(res.languages, () => void carregar(area)));
      } catch (erro) {
        toast(mensagemDaApi(erro, 'Não foi possível consultar as versões mais recentes.'));
      } finally {
        el.disabled = false;
        el.textContent = 'Atualizar versões';
      }
    })();
  }, { ico: 'refresh' });
  void carregar(area);
  return {
    titulo: 'Linguagens e formatos',
    sub: 'Instale imagens locais e controle quais linguagens podem ser usadas nos exercícios',
    acoes: botaoAtualizar,
    lateral: LATERAL,
    corpo: area,
  };
});
