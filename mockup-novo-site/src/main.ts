// Ponto de entrada: registra as páginas, aplica o tema e desenha a tela pela rota (#/caminho).
import './perf';
import { mark, measure } from './perf';
import './pages/auth';
import './pages/perfil';
import './pages/stage10';
import './pages/suporte';
import './pages/biblioteca';
import './pages/operacao';
import './pages/estatisticas-historicas';
import './pages/turma-config';
import './pages/administracao';
import './pages/admin-smtp';
import './pages/admin-linguagens';
import './pages/inicio';
import './pages/turmas';
import './pages/turma';
import './pages/exercicio';
import './pages/editor';
import './pages/submissao';
import { montar } from './layout';
import { caminho, ir, novaSessao, resolver } from './router';
import { aplicarTema, usuarioAtual } from './store';
import { esqueleto, esqueletoCards, esqueletoTabela, h } from './ui';
import { hydrateDeepDetails, hydrateReal } from './real-data';

const PUBLICAS = new Set(['/entrar', '/cadastro', '/recuperar', '/redefinir']);
const SEM_CONTA = new Set(['/cadastro']);

function desenhar(): void {
  mark('route:start');
  document.querySelectorAll('dialog').forEach((d) => d.remove());
  novaSessao();
  const path = caminho();
  const publica = PUBLICAS.has(path) || path.startsWith('/confirmar/');
  const logado = usuarioAtual() !== undefined;
  if (!logado && !publica && path !== '/faq') { ir('/entrar'); return; }
  if (logado && publica) { ir('/'); return; }
  if (SEM_CONTA.has(path)) { ir('/entrar'); return; }
  const r = resolver(path);
  const pagina = r ? r.handler(r.params) : { titulo: 'Página não encontrada', corpo: h('div', { class: 'card empty' }, 'Não encontramos esta página.', h('a', { href: '#/' }, 'Voltar ao início')) };
  document.title = `${pagina.titulo} — mecha.run.codes`;
  document.getElementById('app')!.replaceChildren(montar(pagina));
  const t = document.getElementById('titulo');
  if (t) t.focus({ preventScroll: true });
  window.scrollTo(0, 0);
  mark('route:end');
  measure('route:render', 'route:start', 'route:end');
}

aplicarTema();
window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', aplicarTema);
window.addEventListener('hashchange', desenhar);
mark('boot:start');
void (async () => {
  const app = document.getElementById('app')!;
  app.replaceChildren(h('div', { class: 'page' }, esqueleto('Carregando dados do servidor…', h('div', { class: 'col' }, h('div', { class: 'skeleton skeleton-title' }), h('div', { class: 'skeleton skeleton-subtitle' }), esqueletoCards(2), esqueletoTabela(4, 3)))));
  try {
    mark('hydrate:start');
    const hidratado = await hydrateReal({ profundidade: 'resumida' });
    mark('hydrate:end');
    measure('hydrate:initial', 'hydrate:start', 'hydrate:end');
    if (hidratado) {
      if (caminho() === '/entrar') ir('/');
    } else if (caminho() !== '/faq' && !PUBLICAS.has(caminho()) && !caminho().startsWith('/confirmar/')) {
      ir('/entrar');
    }
  } catch (error) {
    app.replaceChildren(h('div', { class: 'card empty' }, `Não foi possível carregar a API: ${error instanceof Error ? error.message : String(error)}`));
    return;
  }
  if (!location.hash) location.hash = usuarioAtual() ? '/' : '/entrar';
  desenhar();
  mark('boot:end');
  measure('boot:total', 'boot:start', 'boot:end');
  if (usuarioAtual()) {
    window.setTimeout(() => {
      mark('hydrate:deep:start');
      void hydrateDeepDetails().then(() => {
        mark('hydrate:deep:end');
        measure('hydrate:deep', 'hydrate:deep:start', 'hydrate:deep:end');
      }).catch(() => { /* a visão resumida continua utilizável */ });
    }, 0);
  }
})();
