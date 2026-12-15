// Administração de e-mail (SMTP): configuração em tempo real e testes de conexão/envio.
import {
  obterConfigSmtp,
  resetarConfigSmtp,
  salvarConfigSmtp,
  testarConfigSmtp,
  type SmtpConfigAdmin,
} from '../admin-api';
import { rota } from '../router';
import { usuarioAtual } from '../store';
import { btn, campo, card, esqueleto, esqueletoTexto, h, msg, pill, toast } from '../ui';

const LATERAL = { tipo: 'admin' as const };

function erroSmtp(erro: unknown, padrao: string): string {
  const status = typeof erro === 'object' && erro !== null && 'status' in erro
    ? Number((erro as { status?: unknown }).status ?? 0) : 0;
  if (status === 401) return 'A sessão expirou. Entre novamente para continuar.';
  if (status === 403) return 'Sua conta não tem permissão de administração nesta instalação.';
  const texto = erro instanceof Error ? erro.message.trim() : '';
  return texto && texto !== 'Failed to fetch' ? texto : padrao;
}

function rotuloOrigem(cfg: SmtpConfigAdmin): { texto: string; tom: 'ok' | 'warn' | 'info' } {
  if (cfg.source === 'database') return { texto: 'Configurado pelo painel', tom: 'ok' };
  if (cfg.source === 'env') return { texto: 'Configurado via variáveis de ambiente', tom: 'ok' };
  return { texto: 'SMTP não configurado', tom: 'warn' };
}

function modoSeguranca(cfg: SmtpConfigAdmin): 'tls' | 'ssl' | 'none' {
  if (cfg.use_ssl) return 'ssl';
  if (cfg.use_tls) return 'tls';
  return 'none';
}

function telaSmtp(cfg: SmtpConfigAdmin, recarregar: () => void): HTMLElement {
  const origem = rotuloOrigem(cfg);
  const resumo = h('div', { class: 'row', style: 'flex-wrap:wrap;gap:8px;align-items:center' },
    pill(origem.texto, origem.tom),
    cfg.configured
      ? h('span', { class: 'small muted' }, `${cfg.host}:${cfg.port}`)
      : null,
    cfg.updated_by
      ? h('span', { class: 'small muted' }, `· atualizado por ${cfg.updated_by}`)
      : null,
  );

  const host = campo({
    id: 'smtp-host',
    rotulo: 'Servidor SMTP (host)',
    valor: cfg.host,
    placeholder: 'smtp.instituicao.br',
    obrigatorio: true,
  });
  const porta = campo({
    id: 'smtp-port',
    rotulo: 'Porta',
    tipo: 'number',
    valor: String(cfg.port || 587),
    obrigatorio: true,
  });
  const seguranca = h('select', { id: 'smtp-security', class: 'input' },
    h('option', { value: 'tls', selected: modoSeguranca(cfg) === 'tls' }, 'STARTTLS (recomendado · 587)'),
    h('option', { value: 'ssl', selected: modoSeguranca(cfg) === 'ssl' }, 'SSL/TLS implícito (465)'),
    h('option', { value: 'none', selected: modoSeguranca(cfg) === 'none' }, 'Sem criptografia (relay interno · 25)'),
  ) as HTMLSelectElement;
  seguranca.addEventListener('change', () => {
    const atual = porta.input.value.trim();
    if (!atual || atual === '587' || atual === '465' || atual === '25') {
      porta.input.value = seguranca.value === 'ssl' ? '465' : seguranca.value === 'none' ? '25' : '587';
    }
  });
  const campoSeguranca = h('div', { class: 'field' },
    h('label', { class: 'label', for: 'smtp-security' }, 'Segurança'),
    seguranca,
    h('span', { class: 'hint' }, 'STARTTLS usa porta 587; SSL/TLS implícito usa porta 465.'),
  );
  const usuario = campo({
    id: 'smtp-user',
    rotulo: 'Usuário SMTP',
    valor: cfg.username,
    placeholder: 'conta@instituicao.br',
    autocomplete: 'off',
  });
  const senha = campo({
    id: 'smtp-password',
    rotulo: 'Senha SMTP',
    tipo: 'password',
    autocomplete: 'new-password',
    placeholder: cfg.has_password ? 'Senha já configurada — deixe em branco para manter' : 'Digite a senha do SMTP',
    dica: 'Armazenada criptografada no banco; nunca é exibida novamente após salvar.',
  });
  const limparSenha = h('input', { type: 'checkbox', id: 'smtp-clear-password' }) as HTMLInputElement;
  const blocoLimpar = cfg.source === 'database' && cfg.has_password
    ? h('label', { class: 'row small', style: 'gap:6px;cursor:pointer' }, limparSenha, 'Remover senha salva')
    : null;
  const remetente = campo({
    id: 'smtp-from',
    rotulo: 'Remetente padrão (From)',
    valor: cfg.from_email,
    placeholder: 'mecha.run.codes <no-reply@instituicao.br>',
    dica: 'Use um endereço autorizado pelo seu servidor SMTP.',
  });
  const timeout = campo({
    id: 'smtp-timeout',
    rotulo: 'Timeout (segundos)',
    tipo: 'number',
    valor: String(cfg.timeout || 15),
  });

  const saidaSalvar = h('div');
  const salvar = (e: Event): void => {
    e.preventDefault();
    void (async () => {
      const hostVal = host.input.value.trim();
      const portVal = Number(porta.input.value);
      const timeoutVal = Number(timeout.input.value || 15);
      if (!hostVal) {
        saidaSalvar.replaceChildren(msg('err', 'Informe o servidor SMTP (host).'));
        host.input.focus();
        return;
      }
      if (!Number.isInteger(portVal) || portVal < 1 || portVal > 65535) {
        saidaSalvar.replaceChildren(msg('err', 'Informe uma porta válida entre 1 e 65535.'));
        porta.input.focus();
        return;
      }
      saidaSalvar.replaceChildren(msg('info', 'Salvando configuração SMTP…'));
      try {
        await salvarConfigSmtp({
          host: hostVal,
          port: portVal,
          username: usuario.input.value.trim(),
          ...(senha.input.value ? { password: senha.input.value } : {}),
          clear_password: limparSenha.checked,
          use_tls: seguranca.value === 'tls',
          use_ssl: seguranca.value === 'ssl',
          from_email: remetente.input.value.trim(),
          timeout: Number.isInteger(timeoutVal) && timeoutVal >= 1 ? timeoutVal : 15,
        });
        toast('Configuração SMTP salva');
        recarregar();
      } catch (erro) {
        saidaSalvar.replaceChildren(msg('err', erroSmtp(erro, 'Não foi possível salvar a configuração SMTP.')));
      }
    })();
  };

  const resetar = (): void => {
    void (async () => {
      saidaSalvar.replaceChildren(msg('info', 'Removendo configuração do painel…'));
      try {
        await resetarConfigSmtp();
        toast('Voltou para a configuração de ambiente');
        recarregar();
      } catch (erro) {
        saidaSalvar.replaceChildren(msg('err', erroSmtp(erro, 'Não foi possível restaurar as variáveis de ambiente.')));
      }
    })();
  };

  const destinoTeste = campo({
    id: 'smtp-test-recipient',
    rotulo: 'Destinatário do teste',
    tipo: 'email',
    valor: usuarioAtual()?.email ?? '',
    placeholder: 'seu-email@instituicao.br',
  });
  const saidaTeste = h('div');

  const testarConexao = (): void => {
    void (async () => {
      saidaTeste.replaceChildren(msg('info', 'Testando conexão e autenticação SMTP…'));
      try {
        const res = await testarConfigSmtp({ check_only: true });
        saidaTeste.replaceChildren(msg(res.ok ? 'ok' : 'err', res.detail));
      } catch (erro) {
        saidaTeste.replaceChildren(msg('err', erroSmtp(erro, 'Falha ao testar conexão SMTP.')));
      }
    })();
  };

  const enviarTeste = (e: Event): void => {
    e.preventDefault();
    void (async () => {
      const dest = destinoTeste.input.value.trim();
      if (!dest || !dest.includes('@')) {
        saidaTeste.replaceChildren(msg('err', 'Informe um e-mail de destino válido.'));
        destinoTeste.input.focus();
        return;
      }
      saidaTeste.replaceChildren(msg('info', `Enviando e-mail de teste para ${dest}…`));
      try {
        const res = await testarConfigSmtp({ check_only: false, recipient: dest });
        saidaTeste.replaceChildren(msg(res.ok ? 'ok' : 'err', res.detail));
        if (res.ok) toast('E-mail de teste enviado');
      } catch (erro) {
        saidaTeste.replaceChildren(msg('err', erroSmtp(erro, 'Falha ao enviar e-mail de teste.')));
      }
    })();
  };

  return h('div', { class: 'col' },
    card('Servidor de e-mail (SMTP)',
      h('div', { class: 'col' },
        resumo,
        h('form', { class: 'col', novalidate: true, onsubmit: salvar },
          saidaSalvar,
          h('div', { style: 'display:grid;grid-template-columns:minmax(220px,1fr) 120px;gap:12px;align-items:start' },
            host.raiz,
            porta.raiz,
          ),
          h('div', { style: 'display:grid;grid-template-columns:minmax(220px,1fr) 150px;gap:12px;align-items:start' },
            campoSeguranca,
            timeout.raiz,
          ),
          h('div', { style: 'display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:12px;align-items:start' },
            usuario.raiz,
            h('div', { class: 'col', style: 'gap:6px' }, senha.raiz, blocoLimpar),
          ),
          remetente.raiz,
          h('div', { class: 'row', style: 'gap:8px;flex-wrap:wrap' },
            btn('Salvar configurações', undefined, { tipo: 'primary', type: 'submit' }),
            cfg.source === 'database'
              ? btn('Usar variáveis de ambiente', resetar)
              : null,
          ),
        ),
      ),
    ),
    card('Testar conexão e envio',
      h('form', { class: 'col', novalidate: true, onsubmit: enviarTeste },
        saidaTeste,
        h('span', { class: 'hint' }, 'Os testes usam a configuração ativa acima (salve antes de testar alterações).'),
        destinoTeste.raiz,
        h('div', { class: 'row', style: 'gap:8px;flex-wrap:wrap' },
          btn('Testar conexão', testarConexao),
          btn('Enviar e-mail de teste', undefined, { tipo: 'primary', type: 'submit' }),
        ),
      ),
    ),
  );
}

async function carregar(area: HTMLElement): Promise<void> {
  if (usuarioAtual()?.tipo !== 'admin') {
    area.replaceChildren(msg('err', 'Esta área é restrita a administradores.'));
    return;
  }
  area.replaceChildren(esqueleto('Carregando configuração SMTP…',
    h('div', { class: 'col' },
      h('div', { class: 'card card-pad' }, esqueletoTexto(6)),
      h('div', { class: 'card card-pad' }, esqueletoTexto(3)),
    )));
  try {
    const cfg = await obterConfigSmtp();
    area.replaceChildren(telaSmtp(cfg, () => void carregar(area)));
  } catch (erro) {
    area.replaceChildren(h('div', { class: 'card empty' },
      h('span', { class: 'bold' }, 'Não foi possível carregar a configuração de SMTP'),
      h('span', { class: 'small' }, erroSmtp(erro, 'Tente novamente em instantes.')),
      btn('Tentar novamente', () => void carregar(area), { ico: 'refresh' })));
  }
}

rota('/admin/smtp', () => {
  const area = h('div', { class: 'col' });
  void carregar(area);
  return {
    titulo: 'E-mail (SMTP)',
    sub: 'Servidor de saída para convites, recuperação de senha, avisos de turma e alertas',
    lateral: LATERAL,
    estreita: true,
    corpo: area,
  };
});
