// Entrar na instalação, recuperação e redefinição de senha.
//
// SMTP e OAuth Google NÃO foram validados no piloto: a recuperação só funciona
// com SMTP real e o botão Google aparece apenas quando a API anuncia que as
// quatro variáveis RUNCODES_GOOGLE_* estão configuradas. Ver
// deploy/verification/identity-pending.md. A tela não inventa credenciais nem
// chama o Google em teste.
import { ir, rota } from '../router';
import { api, hydrateDeepDetails, hydrateReal, loginReal, sessionConfig } from '../real-data';
import { mark, measure } from '../perf';
import { btn, campo, esqueletoCards, esqueletoTabela, h, linkBtn, msg } from '../ui';

function cartao(titulo: string, subtitulo: string, corpo: HTMLElement[]): HTMLElement {
  return h('div', { class: 'auth-wrap' }, h('div', { class: 'auth-card' },
    h('div', { class: 'titlebar' },
      h('img', { src: 'assets/mecha-runcodes-icon.svg', alt: '', 'aria-hidden': 'true', class: 'brand-logo', width: '16', height: '16', style: 'border-radius:3px' }),
      `${titulo} — mecha.run.codes`),
    h('div', { class: 'auth-body' },
      h('div', { class: 'col', style: 'align-items:center;text-align:center;gap:6px' },
        h('img', { src: 'assets/mecha-runcodes-icon.svg', alt: 'mecha.run.codes', class: 'brand-logo', width: '64', height: '64', style: 'border-radius:14px' }),
        h('h1', { id: 'titulo', tabindex: '-1' }, titulo), h('span', { class: 'muted' }, subtitulo)),
      ...corpo)));
}

/** Mensagem curta para a tela; o backend responde validações em português. */
function erroDaApi(erro: unknown, padrao: string): string {
  const status = typeof erro === 'object' && erro !== null && 'status' in erro
    ? Number((erro as { status?: unknown }).status ?? 0) : 0;
  if (status === 401) return 'A sessão expirou. Entre novamente para continuar.';
  const texto = erro instanceof Error ? erro.message.trim() : '';
  return texto && texto !== 'Failed to fetch' ? texto : padrao;
}

interface ConfiguracaoPublica {
  csrf_token: string;
  /** Derivado de RUNCODES_GOOGLE_* no backend; ver apps/core/identity.py. */
  google_enabled?: boolean;
}

/**
 * Mostra "Entrar com Google" só quando a instalação tem o fluxo configurado.
 * A rota /api/v1/session/google já existe e redireciona para o Google; a
 * validação externa do OAuth é pendência do piloto.
 */
async function oferecerGoogle(destino: HTMLElement): Promise<void> {
  try {
    const config = await sessionConfig() as ConfiguracaoPublica;
    if (config.google_enabled !== true) return;
    destino.replaceChildren(
      h('a', { class: 'btn lg block', href: '/api/v1/session/google' }, 'Entrar com Google'),
      h('span', { class: 'small muted' }, 'Use a conta Google institucional cadastrada pela equipe.'));
  } catch {
    // Sem configuração pública legível a tela segue só com e-mail e senha.
  }
}

rota('/entrar', () => {
  const email = campo({ id: 'email', rotulo: 'E-mail', tipo: 'email', placeholder: 'voce@exemplo.com', autocomplete: 'username' });
  const senha = campo({ id: 'senha', rotulo: 'Senha', tipo: 'password', placeholder: '••••••••', autocomplete: 'current-password' });
  const erro = h('div');
  const google = h('div', { class: 'col', style: 'gap:8px' });
  void oferecerGoogle(google);
  const enviar = (e: Event): void => {
    e.preventDefault();
    const overlay = h('div', { class: 'loading-overlay', role: 'status', 'aria-busy': 'true' },
      h('span', { class: 'sr-only' }, 'Carregando sua turma…'),
      h('div', { class: 'page' },
        h('div', { class: 'skeleton skeleton-title', 'aria-hidden': 'true' }),
        h('div', { class: 'skeleton skeleton-subtitle', 'aria-hidden': 'true' }),
        esqueletoCards(2),
        esqueletoTabela(4, 3)));
    void (async () => {
      const m = email.input.value.trim().toLowerCase();
      if (!m) { erro.replaceChildren(msg('err', 'Informe o e-mail para entrar.')); email.input.focus(); return; }
      if (!senha.input.value) { erro.replaceChildren(msg('err', 'Informe a senha.')); senha.input.focus(); return; }
      erro.replaceChildren(msg('info', 'Entrando…'));
      try {
        mark('login:start');
        mark('login:auth:start');
        await loginReal(m, senha.input.value);
        mark('login:auth:end');
        measure('login:authenticate', 'login:auth:start', 'login:auth:end');
        document.body.appendChild(overlay);
        mark('login:hydrate:start');
        if (!(await hydrateReal({ profundidade: 'resumida' }))) throw new Error('A sessão não foi reconhecida.');
        mark('login:hydrate:end');
        measure('login:hydrate', 'login:hydrate:start', 'login:hydrate:end');
        measure('login:total', 'login:start', 'login:hydrate:end');
        ir('/');
        window.setTimeout(() => {
          mark('login:deep:start');
          void hydrateDeepDetails().then(() => {
            mark('login:deep:end');
            measure('login:deep', 'login:deep:start', 'login:deep:end');
          }).catch(() => { /* a home resumida continua utilizável */ });
        }, 0);
      } catch (error) {
        overlay.remove();
        erro.replaceChildren(msg('err', erroDaApi(error, 'Não foi possível entrar.')));
      } finally {
        overlay.remove();
      }
    })();
  };
  return { titulo: 'Entrar', isolada: true, corpo: cartao('Entrar no mecha.run.codes', 'Acesso à instalação do piloto', [
    h('form', { class: 'col', onsubmit: enviar, novalidate: true }, erro, email.raiz, senha.raiz,
      btn('Entrar', undefined, { tipo: 'primary', cls: 'lg block', type: 'submit' })),
    h('div', { style: 'text-align:center' }, h('a', { href: '#/recuperar' }, 'Esqueci minha senha')),
    google,
    msg('info', 'As contas são criadas pelo responsável da instalação. A recuperação por e-mail depende de SMTP configurado; sem SMTP, peça ao responsável para definir a senha.'),
  ]) };
});

rota('/cadastro', () => ({ titulo: 'Criar conta', isolada: true, corpo: cartao('Criar conta', 'Instalação do piloto', [msg('info', 'Nesta instalação as contas são criadas pelo responsável com o comando create_account. Peça as credenciais a ele.')]) }));
rota('/confirmar/:id', () => ({ titulo: 'Confirmar conta', isolada: true, corpo: cartao('Confirmar conta', 'Instalação do piloto', [msg('info', 'A confirmação é feita pelo responsável da instalação.'), h('a', { href: '#/entrar' }, 'Voltar para entrar')]) }));

rota('/recuperar', () => {
  const email = campo({ id: 'recuperar-email', rotulo: 'E-mail cadastrado', tipo: 'email', placeholder: 'voce@exemplo.com', autocomplete: 'username' });
  const saida = h('div');
  const enviar = (e: Event): void => {
    e.preventDefault();
    void (async () => {
      const valor = email.input.value.trim().toLowerCase();
      if (!valor) { saida.replaceChildren(msg('err', 'Informe o e-mail da conta.')); email.input.focus(); return; }
      saida.replaceChildren(msg('info', 'Enviando a solicitação…'));
      try {
        // POST /session/recovery responde 202 mesmo para e-mail inexistente.
        await api('/session/recovery', { method: 'POST', body: JSON.stringify({ email: valor }) });
        saida.replaceChildren(msg('ok', 'Se existir uma conta com este e-mail, enviamos as instruções de redefinição. Confira a caixa de entrada e o spam.'));
      } catch (error) {
        saida.replaceChildren(msg('err', erroDaApi(error, 'Não foi possível enviar o e-mail agora. Sem SMTP configurado no piloto, peça ao responsável da instalação para redefinir a senha.')));
      }
    })();
  };
  return { titulo: 'Recuperar senha', isolada: true, corpo: cartao('Recuperar senha', 'Enviaremos um link de uso único', [
    h('form', { class: 'col', onsubmit: enviar, novalidate: true }, saida, email.raiz,
      btn('Enviar instruções', undefined, { tipo: 'primary', cls: 'lg block', type: 'submit' })),
    msg('warn', 'Pendência do piloto: o envio real de e-mail (SMTP) ainda não foi validado. Se a mensagem não chegar, o responsável da instalação redefine a senha pelo servidor.'),
    h('div', { style: 'text-align:center' }, h('a', { href: '#/entrar' }, 'Voltar para entrar')),
  ]) };
});

/** Lê uid/token do próprio hash: #/redefinir?uid=…&token=… */
function parametroDoHash(nome: string): string {
  const bruto = location.hash.replace(/^#/, '');
  const inicio = bruto.indexOf('?');
  if (inicio < 0) return '';
  return new URLSearchParams(bruto.slice(inicio + 1)).get(nome) ?? '';
}

rota('/redefinir', () => {
  const uid = parametroDoHash('uid');
  const token = parametroDoHash('token');
  if (!uid || !token) {
    return { titulo: 'Redefinir senha', isolada: true, corpo: cartao('Redefinir senha', 'Link incompleto', [
      msg('warn', 'Este endereço não traz o identificador e o token do link. Abra o link enviado por e-mail ou solicite uma nova recuperação.'),
      linkBtn('Solicitar novo link', '#/recuperar', { tipo: 'primary' }),
      h('div', { style: 'text-align:center' }, h('a', { href: '#/entrar' }, 'Voltar para entrar')),
    ]) };
  }
  const nova = campo({ id: 'redefinir-nova', rotulo: 'Nova senha', tipo: 'password', autocomplete: 'new-password', dica: 'Mínimo de 8 caracteres, sem ser só números.' });
  const confirma = campo({ id: 'redefinir-confirma', rotulo: 'Confirme a nova senha', tipo: 'password', autocomplete: 'new-password' });
  const saida = h('div');
  const enviar = (e: Event): void => {
    e.preventDefault();
    void (async () => {
      if (nova.input.value.length < 8) { saida.replaceChildren(msg('err', 'A nova senha precisa de pelo menos 8 caracteres.')); nova.input.focus(); return; }
      if (nova.input.value !== confirma.input.value) { saida.replaceChildren(msg('err', 'As duas senhas não coincidem.')); confirma.input.focus(); return; }
      saida.replaceChildren(msg('info', 'Alterando a senha…'));
      try {
        // O formulário HTML do e-mail usa o mesmo contrato; aqui a SPA envia JSON.
        await api('/session/reset', {
          method: 'POST',
          body: JSON.stringify({ uid, token, new_password1: nova.input.value, new_password2: confirma.input.value }),
        });
        nova.input.value = ''; confirma.input.value = '';
        saida.replaceChildren(msg('ok', 'Senha redefinida. Entre com a nova senha.'), linkBtn('Ir para entrar', '#/entrar', { tipo: 'primary' }));
      } catch (error) {
        saida.replaceChildren(msg('err', erroDaApi(error, 'O link é inválido ou expirou. Solicite uma nova recuperação.')));
      }
    })();
  };
  return { titulo: 'Redefinir senha', isolada: true, corpo: cartao('Redefinir senha', 'Link de uso único', [
    h('form', { class: 'col', onsubmit: enviar, novalidate: true }, saida, nova.raiz, confirma.raiz,
      btn('Alterar senha', undefined, { tipo: 'primary', cls: 'lg block', type: 'submit' })),
    msg('warn', 'O envio real do link por e-mail ainda não foi validado no piloto.'),
    h('div', { style: 'text-align:center' }, h('a', { href: '#/entrar' }, 'Voltar para entrar')),
  ]) };
});
