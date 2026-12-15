// Meu perfil: dados editáveis do cadastro acadêmico, troca de e-mail e senha.
//
// Contrato em backend/apps/core/profile.py:
//   GET/PATCH /api/v1/session/profile — nome e identificador editáveis;
//   POST /api/v1/session/email        — troca de e-mail exigindo senha atual;
//   POST /api/v1/session/password     — exige a senha atual e mantém a sessão.
// A instituição é somente leitura e o vínculo com a tabela legada é
// revalidado pela API.
import { atualizar, rota } from '../router';
import { usuarioAtual } from '../store';
import { btn, campo, card, esqueleto, esqueletoTexto, h, msg, toast } from '../ui';
import { api } from '../real-data';
import { cartaoTokensPessoais } from './stage10';

interface UniversidadeResumo {
  id: number;
  abbreviation: string;
  name: string;
  student_identifier_text: string | null;
}

/** Resposta de GET/PATCH /session/profile (apps/core/profile.py). */
interface Perfil {
  name: string;
  email: string;
  identifier: string;
  identifier_label: string;
  university: UniversidadeResumo | null;
  google_enabled: boolean;
}

function mensagemDeErro(erro: unknown, padrao: string): string {
  const status = typeof erro === 'object' && erro !== null && 'status' in erro
    ? Number((erro as { status?: unknown }).status ?? 0) : 0;
  if (status === 401) return 'A sessão expirou. Entre novamente para continuar.';
  if (status === 404) return 'O cadastro desta conta não está confirmado. Fale com a administração.';
  const texto = erro instanceof Error ? erro.message.trim() : '';
  return texto && texto !== 'Failed to fetch' ? texto : padrao;
}

/** Mantém o cache de renderização coerente com o que a API confirmou. */
function atualizarCache(perfil: Perfil): void {
  const usuario = usuarioAtual();
  if (!usuario) return;
  usuario.nome = perfil.name;
  usuario.email = perfil.email;
  usuario.nusp = perfil.identifier;
  usuario.universidade = perfil.university?.abbreviation ?? '';
}

function formDados(perfil: Perfil): HTMLElement {
  const nome = campo({ id: 'perfil-nome', rotulo: 'Nome', valor: perfil.name, autocomplete: 'name', obrigatorio: true });
  const email = campo({
    id: 'perfil-email',
    rotulo: 'E-mail',
    tipo: 'email',
    valor: perfil.email,
    autocomplete: 'email',
    obrigatorio: true,
    dica: 'Você pode alterar seu e-mail de acesso diretamente aqui; seu histórico é mantido.',
  });
  const senhaEmail = campo({
    id: 'perfil-email-senha',
    rotulo: 'Senha atual (para confirmar troca de e-mail)',
    tipo: 'password',
    autocomplete: 'current-password',
    dica: 'Por segurança, confirme sua senha atual ao alterar o e-mail.',
  });
  const blocoSenhaEmail = h('div', { class: 'col', style: 'display:none' }, senhaEmail.raiz);
  const emailMudou = (): boolean => email.input.value.trim().toLowerCase() !== perfil.email.toLowerCase();
  const sincronizarConfirmacao = (): void => {
    const mudou = emailMudou();
    blocoSenhaEmail.style.display = mudou ? '' : 'none';
    senhaEmail.input.required = mudou;
    if (!mudou) senhaEmail.input.value = '';
  };
  email.input.addEventListener('input', sincronizarConfirmacao);

  const identificador = campo({
    id: 'perfil-identificador',
    rotulo: perfil.identifier_label,
    valor: perfil.identifier,
    dica: 'Identificador acadêmico; deixe vazio se a instituição não usar.',
  });
  const saida = h('div');
  const instituicao = perfil.university
    ? `${perfil.university.abbreviation} · ${perfil.university.name}`
    : 'Não informada';
  const salvar = (e: Event): void => {
    e.preventDefault();
    void (async () => {
      const valorNome = nome.input.value.trim();
      const valorEmail = email.input.value.trim().toLowerCase();
      const valorIdentificador = identificador.input.value.trim();
      const trocouEmail = valorEmail !== perfil.email.toLowerCase();
      const trocouDados = valorNome !== perfil.name || valorIdentificador !== perfil.identifier;

      if (!valorNome) { saida.replaceChildren(msg('err', 'Informe o nome.')); nome.input.focus(); return; }
      if (!valorEmail || !valorEmail.includes('@')) {
        saida.replaceChildren(msg('err', 'Informe um endereço de e-mail válido.'));
        email.input.focus();
        return;
      }
      if (trocouEmail && !senhaEmail.input.value) {
        sincronizarConfirmacao();
        saida.replaceChildren(msg('err', 'Informe sua senha atual para confirmar a alteração do e-mail.'));
        senhaEmail.input.focus();
        return;
      }
      if (!trocouEmail && !trocouDados) {
        saida.replaceChildren(msg('info', 'Nenhuma alteração pendente.'));
        return;
      }

      saida.replaceChildren(msg('info', 'Salvando…'));
      try {
        let atualizado: Perfil = perfil;
        if (trocouEmail) {
          atualizado = await api('/session/email', {
            method: 'POST',
            body: JSON.stringify({
              current_password: senhaEmail.input.value,
              new_email: valorEmail,
            }),
          }) as Perfil;
        }
        if (trocouDados) {
          atualizado = await api('/session/profile', {
            method: 'PATCH',
            body: JSON.stringify({ name: valorNome, identifier: valorIdentificador }),
          }) as Perfil;
        }
        atualizarCache(atualizado);
        toast(trocouEmail ? 'E-mail e perfil atualizados' : 'Perfil atualizado');
        if (trocouEmail) {
          atualizar();
          return;
        }
        perfil.name = atualizado.name;
        perfil.identifier = atualizado.identifier;
        nome.input.value = atualizado.name;
        identificador.input.value = atualizado.identifier;
        saida.replaceChildren(msg('ok', 'Perfil atualizado.'));
      } catch (error) {
        saida.replaceChildren(msg('err', mensagemDeErro(error, 'Não foi possível salvar o perfil.')));
      }
    })();
  };
  return card('Dados pessoais', h('form', { class: 'col', novalidate: true, onsubmit: salvar },
    saida, nome.raiz, email.raiz, blocoSenhaEmail, identificador.raiz,
    h('div', { class: 'field' }, h('span', { class: 'label' }, 'Instituição'), h('span', null, instituicao),
      h('span', { class: 'hint' }, 'Definida pela administração acadêmica; fale com ela para corrigir.')),
    btn('Salvar alterações', undefined, { tipo: 'primary', type: 'submit' })));
}

function formSenha(perfil: Perfil): HTMLElement {
  const atual = campo({ id: 'senha-atual', rotulo: 'Senha atual', tipo: 'password', autocomplete: 'current-password', obrigatorio: true });
  const nova = campo({ id: 'senha-nova', rotulo: 'Nova senha', tipo: 'password', autocomplete: 'new-password', dica: 'Mínimo de 8 caracteres, sem ser só números.' });
  const confirma = campo({ id: 'senha-confirma', rotulo: 'Confirme a nova senha', tipo: 'password', autocomplete: 'new-password' });
  const saida = h('div');
  const trocar = (e: Event): void => {
    e.preventDefault();
    void (async () => {
      if (!atual.input.value) { saida.replaceChildren(msg('err', 'Informe a senha atual.')); atual.input.focus(); return; }
      if (nova.input.value.length < 8) { saida.replaceChildren(msg('err', 'A nova senha precisa de pelo menos 8 caracteres.')); nova.input.focus(); return; }
      if (nova.input.value !== confirma.input.value) { saida.replaceChildren(msg('err', 'As duas senhas não coincidem.')); confirma.input.focus(); return; }
      saida.replaceChildren(msg('info', 'Alterando a senha…'));
      try {
        // A API revalida a senha atual e aplica os validadores do Django.
        await api('/session/password', {
          method: 'POST',
          body: JSON.stringify({ current_password: atual.input.value, new_password: nova.input.value }),
        });
        atual.input.value = ''; nova.input.value = ''; confirma.input.value = '';
        saida.replaceChildren(msg('ok', 'Senha alterada. As outras sessões desta conta foram encerradas.'));
        toast('Senha alterada');
      } catch (error) {
        saida.replaceChildren(msg('err', mensagemDeErro(error, 'Não foi possível alterar a senha.')));
      }
    })();
  };
  return card('Alterar senha', h('form', { class: 'col', novalidate: true, onsubmit: trocar },
    saida, atual.raiz, nova.raiz, confirma.raiz,
    btn('Alterar senha', undefined, { tipo: 'primary', type: 'submit' }),
    h('span', { class: 'hint' }, perfil.google_enabled
      ? 'O login com Google está habilitado nesta instalação; o fluxo externo ainda não foi validado no piloto.'
      : 'O login com Google não está configurado nesta instalação.')));
}

function desenhar(perfil: Perfil): HTMLElement {
  return h('div', { class: 'col' },
    formDados(perfil),
    formSenha(perfil),
    cartaoTokensPessoais(),
    msg('info', 'A troca de senha vale para o login por e-mail e senha. Contas criadas só pelo Google precisam do link de recuperação para definir uma senha local.'));
}

async function carregar(area: HTMLElement): Promise<void> {
  area.replaceChildren(esqueleto('Carregando perfil…', h('div', { class: 'col' }, h('div', { class: 'card card-pad' }, esqueletoTexto(6)), h('div', { class: 'card card-pad' }, esqueletoTexto(4)))));
  try {
    const perfil = await api('/session/profile') as Perfil;
    area.replaceChildren(desenhar(perfil));
  } catch (error) {
    area.replaceChildren(h('div', { class: 'card empty' },
      h('span', { class: 'bold' }, 'Não foi possível carregar o perfil'),
      h('span', { class: 'small' }, mensagemDeErro(error, 'Tente novamente em instantes.')),
      btn('Tentar novamente', () => void carregar(area), { ico: 'refresh' })));
  }
}

rota('/perfil', () => {
  const area = h('div', { class: 'col' });
  void carregar(area);
  return { titulo: 'Meu perfil', sub: usuarioAtual()?.email, estreita: true, corpo: area };
});
