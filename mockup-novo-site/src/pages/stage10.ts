// Etapa 10: tokens pessoais revogáveis, autorização PKCE da CLI pelo navegador e aprovação de planos.
import { api, hydrateReal } from '../real-data';
import { ir, rota } from '../router';
import { usuarioAtual } from '../store';
import { btn, campo, card, celula, check, confirmar, esqueleto, esqueletoTabela, h, linkBtn, msg, pill, tabela, toast } from '../ui';
import { dataHora } from '../util';

interface ApiTokenItem {
  id: number;
  name: string;
  prefix: string;
  scopes: string[];
  created_at: string;
  last_used_at: string | null;
  expires_at: string | null;
  revoked_at: string | null;
  active: boolean;
}

interface ActionPlan {
  id: string;
  kind: 'publish_list' | 'update_deadline' | 'bulk_regrade';
  offering_id: number;
  target_id: number;
  summary: {
    title?: string;
    open_date?: string;
    deadline?: string;
    item_count?: number;
    items?: { exercise_id: number; title: string; position: number }[];
  };
  expected_revision: number | null;
  created_by: string;
  created_at: string;
  expires_at: string;
  approved_by: string;
  executed_at: string | null;
  status: 'pending' | 'executed' | 'expired' | 'invalidated';
  approval_url: string;
}

const ESCOPOS: [string, string][] = [
  ['read', 'Leitura (read)'],
  ['drafts:write', 'Criar e editar rascunhos (drafts:write)'],
  ['validate', 'Validar solução de referência (validate)'],
  ['publish', 'Publicar listas e aprovar planos (publish)'],
];

function hashParams(): URLSearchParams {
  const raw = location.hash.includes('?') ? location.hash.slice(location.hash.indexOf('?') + 1) : '';
  return new URLSearchParams(raw);
}

export function cartaoTokensPessoais(): HTMLElement {
  const lista = h('div', { class: 'col' }, esqueleto('Carregando tokens…', esqueletoTabela(2, 4)));
  const recemCriado = h('div');
  const erro = h('div');
  const nome = campo({ id: 'token-nome', rotulo: 'Nome do token', placeholder: 'Ex.: Notebook CLI ou MCP local', obrigatorio: true });
  const selecionados = new Set<string>(['read', 'drafts:write', 'validate']);
  const caixas = ESCOPOS.map(([escopo, rotulo]) =>
    check(rotulo, selecionados.has(escopo), (marcado) => {
      if (marcado) selecionados.add(escopo);
      else selecionados.delete(escopo);
    }).raiz);
  const criarBtn = btn('Gerar token pessoal', () => criar(), { tipo: 'primary', ico: 'plus' });

  async function recarregar(): Promise<void> {
    try {
      const tokens = await api('/auth/tokens') as ApiTokenItem[];
      if (!tokens.length) {
        lista.replaceChildren(h('div', { class: 'empty' }, h('span', null, 'Nenhum token pessoal criado ainda.')));
        return;
      }
      lista.replaceChildren(tabela(
        [
          { rotulo: 'Token', cls: 'c' },
          { rotulo: 'Escopos', cls: 'c-lg' },
          { rotulo: 'Estado', cls: 'c-sm' },
          { rotulo: '', cls: 'c-sm', align: 'right' },
        ],
        tokens.map((t) => h('div', { class: 't-row' },
          celula('c stack', [
            h('span', { class: 'bold' }, t.name),
            h('span', { class: 'small muted mono' }, `${t.prefix}… · criado ${dataHora(t.created_at)}${t.last_used_at ? ` · usado ${dataHora(t.last_used_at)}` : ''}`),
          ]),
          celula('c-lg', h('span', { class: 'small mono' }, t.scopes.join(', '))),
          celula('c-sm', t.active ? pill('Ativo', 'ok', true) : pill(t.revoked_at ? 'Revogado' : 'Expirado', 'err')),
          celula('c-sm right', t.active ? btn('Revogar', () => confirmar('Revogar token pessoal', `O token “${t.name}” (${t.prefix}…) perderá o acesso imediatamente.`, 'Revogar', () => {
            void api(`/auth/tokens/${t.id}`, { method: 'DELETE' })
              .then(() => { toast('Token revogado'); return recarregar(); })
              .catch((error) => toast(error instanceof Error ? error.message : 'Falha ao revogar token.'));
          }, true), { cls: 'danger' }) : null))),
      ));
    } catch (error) {
      lista.replaceChildren(msg('err', error instanceof Error ? error.message : 'Não foi possível carregar os tokens pessoais.'));
    }
  }

  function criar(): void {
    erro.replaceChildren();
    const rotulo = nome.input.value.trim();
    if (!rotulo) { erro.replaceChildren(msg('err', 'Informe um nome para identificar o token.')); return; }
    if (!selecionados.size) { erro.replaceChildren(msg('err', 'Selecione ao menos um escopo.')); return; }
    criarBtn.disabled = true;
    void (async () => {
      try {
        const criado = await api('/auth/tokens', {
          method: 'POST',
          body: JSON.stringify({ name: rotulo, scopes: [...selecionados] }),
        }) as ApiTokenItem & { token: string };
        nome.input.value = '';
        recemCriado.replaceChildren(msg('ok', h('div', { class: 'col' },
          h('strong', null, 'Token criado — copie agora, ele não será exibido novamente:'),
          h('div', { class: 'row' },
            h('code', { class: 'mono', style: 'word-break:break-all' }, criado.token),
            btn('Copiar', () => { void navigator.clipboard?.writeText(criado.token); toast('Token copiado'); }, { ico: 'copy' })))));
        toast('Token pessoal criado');
        await recarregar();
      } catch (error) {
        erro.replaceChildren(msg('err', error instanceof Error ? error.message : 'Não foi possível criar o token.'));
      } finally {
        criarBtn.disabled = false;
      }
    })();
  }

  void recarregar();
  return card('Tokens pessoais (CLI e MCP)', h('div', { class: 'col' },
    h('p', { class: 'small muted' }, 'Use tokens pessoais revogáveis na CLI (`RUNCODES_TOKEN`) ou no servidor MCP. Cada requisição continua validando suas matrículas e permissões atuais.'),
    recemCriado,
    erro,
    nome.raiz,
    h('div', { class: 'col', style: 'gap:6px' }, h('span', { class: 'label' }, 'Escopos'), ...caixas),
    h('div', { class: 'row' }, criarBtn),
    lista));
}

rota('/autorizar-cli', () => {
  const params = hashParams();
  const codeChallenge = params.get('code_challenge') ?? '';
  const redirectUri = params.get('redirect_uri') ?? '';
  const state = params.get('state') ?? '';
  const label = params.get('label') ?? 'runcodes CLI';
  const scopes = (params.get('scopes') ?? 'read,drafts:write,validate')
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean);
  const saida = h('div');

  if (!codeChallenge || !redirectUri) {
    return {
      titulo: 'Autorizar CLI',
      estreita: true,
      corpo: card('Pedido inválido', h('div', { class: 'col' },
        msg('err', 'Faltam parâmetros PKCE (`code_challenge` e `redirect_uri`) neste link.'),
        linkBtn('Voltar ao início', '#/'))),
    };
  }

  const autorizar = btn('Autorizar e voltar para a CLI', () => {
    autorizar.disabled = true;
    saida.replaceChildren(msg('info', 'Gerando código de uso único…'));
    void (async () => {
      try {
        const res = await api('/auth/cli/authorize', {
          method: 'POST',
          body: JSON.stringify({
            code_challenge: codeChallenge,
            code_challenge_method: 'S256',
            redirect_uri: redirectUri,
            label,
            scopes,
          }),
        }) as { code: string; redirect_uri: string };
        const destino = new URL(res.redirect_uri);
        destino.searchParams.set('code', res.code);
        if (state) destino.searchParams.set('state', state);
        saida.replaceChildren(msg('ok', 'Autorizado! Redirecionando para a CLI local…'));
        location.assign(destino.toString());
      } catch (error) {
        saida.replaceChildren(msg('err', error instanceof Error ? error.message : 'Não foi possível autorizar a CLI.'));
        autorizar.disabled = false;
      }
    })();
  }, { tipo: 'primary' });

  return {
    titulo: 'Autorizar acesso da CLI',
    sub: usuarioAtual()?.email,
    estreita: true,
    corpo: card('Confirmar login da CLI', h('div', { class: 'col' },
      h('p', null, `O aplicativo “${label}” pediu acesso à sua conta (${usuarioAtual()?.email}) com os escopos abaixo:`),
      h('div', { class: 'row' }, scopes.map((s) => pill(s, 'info'))),
      h('p', { class: 'small muted' }, `Retorno local: ${redirectUri}. Você poderá revogar este token a qualquer momento em Meu perfil.`),
      saida,
      h('div', { class: 'row' }, autorizar, linkBtn('Cancelar', '#/'))),
    ),
  };
});

rota('/planos/:id', ({ id }) => {
  const planId = id ?? '';
  const area = h('div', { class: 'col' }, esqueleto('Carregando plano…', esqueletoTabela(3, 3)));

  async function carregar(): Promise<void> {
    try {
      const plano = await api(`/action-plans/${planId}`) as ActionPlan;
      const itens = plano.summary.items ?? [];
      const estadoPill = plano.status === 'pending'
        ? pill('Pendente de aprovação', 'warn')
        : plano.status === 'executed'
          ? pill('Executado', 'ok', true)
          : pill(plano.status === 'expired' ? 'Expirado' : 'Invalidado', 'err');
      const erro = h('div');
      let aprovar: HTMLButtonElement | null = null;
      if (plano.status === 'pending') {
        const botaoAprovar = btn('Aprovar e publicar lista', () => {
          botaoAprovar.disabled = true;
          erro.replaceChildren(msg('info', 'Executando plano…'));
          void (async () => {
            try {
              await api(`/action-plans/${planId}/approve`, { method: 'POST', body: JSON.stringify({}) });
              await hydrateReal();
              toast('Plano aprovado e lista publicada');
              await carregar();
            } catch (error) {
              erro.replaceChildren(msg('err', error instanceof Error ? error.message : 'Não foi possível aprovar o plano.'));
              botaoAprovar.disabled = false;
            }
          })();
        }, { tipo: 'primary' });
        aprovar = botaoAprovar;
      }

      area.replaceChildren(card(`Plano de publicação · ${plano.summary.title ?? `#${plano.target_id}`}`, h('div', { class: 'col' },
        h('div', { class: 'row' }, estadoPill, h('span', { class: 'small muted' }, `Preparado por ${plano.created_by} · expira em ${dataHora(plano.expires_at)}`)),
        plano.summary.open_date && plano.summary.deadline
          ? msg('info', `As datas serão aplicadas a ${itens.length} exercício(s): abertura ${dataHora(plano.summary.open_date)} · prazo ${dataHora(plano.summary.deadline)}.`)
          : null,
        itens.length ? tabela(
          [{ rotulo: '#', cls: 'c-sm' }, { rotulo: 'Exercício', cls: 'c' }],
          itens.map((it) => h('div', { class: 't-row' }, celula('c-sm mono', String(it.position)), celula('c bold', `${it.title} (#${it.exercise_id})`))),
        ) : null,
        plano.executed_at ? msg('ok', `Aprovado por ${plano.approved_by} em ${dataHora(plano.executed_at)}.`) : null,
        erro,
        h('div', { class: 'row' }, aprovar, btn('Abrir turma', () => ir(`/turma/${plano.offering_id}/listas`))))));
    } catch (error) {
      area.replaceChildren(msg('err', error instanceof Error ? error.message : 'Plano não encontrado ou sem permissão.'));
    }
  }

  void carregar();
  return { titulo: 'Revisão e aprovação de plano', estreita: true, corpo: area };
});
