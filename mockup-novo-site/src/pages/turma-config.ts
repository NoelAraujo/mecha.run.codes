// Configurações da turma: exclusão segura e e-mail/outbox.
//
// A rota é registrada aqui para ser ligada no checkout principal com
// `import './pages/turma-config';` em `src/main.ts`. A exclusão exige o código
// digitado (T<id>) e nunca apaga entregas: o backend responde 409 e a tela
// mostra o motivo. O envio de e-mail só é considerado entregue quando o
// backend confirma; sem SMTP a mensagem fica pendente no outbox.
import { ir, rota } from '../router';
import { api, hydrateReal } from '../real-data';
import { exerciciosDaTurma, gerencia, participantes, turma } from '../store';
import { btn, campo, card, celula, check, esqueleto, esqueletoTabela, h, msg, pill, tabela, toast } from '../ui';
import { dataHora } from '../util';
import type { Pagina } from '../router';

interface ConfiguracaoTurma {
  id: number;
  classroom: string | null;
  year: number;
  term: number;
  end_date: string;
  visible_to_enroll: boolean | null;
  enrollment_code: string | null;
  can_delete: boolean;
  delete_confirmation: string;
  deliveries: number;
}

type EstadoMail = 'pending' | 'sent' | 'failed';

interface MensagemOutbox {
  id: number;
  requested_by: string;
  subject: string;
  message: string;
  recipients: string[];
  status: EstadoMail;
  delivery_backend: string;
  error: string;
  created_at: string;
  sent_at: string | null;
}

interface CaixaSaida {
  smtp_configured: boolean;
  delivery_backend: 'smtp' | 'locmem' | null;
  items: MensagemOutbox[];
}

interface ResultadoEnvio extends Omit<MensagemOutbox, 'delivery_backend'> {
  smtp_configured: boolean;
  delivery_backend: 'smtp' | 'locmem' | null;
  detail: string;
}

function semAcesso(): Pagina {
  return {
    titulo: 'Turma não encontrada',
    corpo: h('div', { class: 'card empty' },
      h('span', null, 'Esta turma não existe ou você não gerencia esta turma.'),
      h('a', { class: 'btn', href: '#/turmas' }, 'Ver minhas turmas')),
  };
}

function moldura(id: string, corpo: HTMLElement): Pagina {
  const t = turma(id)!;
  return {
    titulo: `${t.codigo} — ${t.nome}`,
    sub: `${t.periodo} · Configurações`,
    lateral: { tipo: 'turma', turmaId: id },
    corpo,
  };
}

function cartaoExclusao(id: string): HTMLElement {
  const codigo = `T${id}`;
  const resumo = h('div');
  const erro = h('div');
  const confirmacao = campo({
    id: `excluir-${id}`,
    rotulo: `Digite ${codigo} para confirmar`,
    placeholder: codigo,
    autocomplete: 'off',
  });
  const excluir = btn('Excluir turma definitivamente', () => executar(), {
    tipo: 'danger',
    ico: 'trash',
    disabled: true,
  });

  const sincronizar = (): void => {
    excluir.disabled = confirmacao.input.value.trim().toUpperCase() !== codigo.toUpperCase();
  };
  confirmacao.input.addEventListener('input', sincronizar);

  function executar(): void {
    erro.replaceChildren();
    excluir.disabled = true;
    void (async () => {
      try {
        await api(`/teaching/offerings/${id}`, {
          method: 'DELETE',
          body: JSON.stringify({ confirmation: confirmacao.input.value.trim() }),
        });
        await hydrateReal();
        toast(`Turma ${codigo} excluída`);
        ir('/turmas');
      } catch (error) {
        const status = (error as { status?: number }).status;
        const texto = error instanceof Error ? error.message : 'Não foi possível excluir a turma.';
        const detalhe = status === 409 && !/nada foi apagado/i.test(texto)
          ? `${texto} Nada foi apagado.`
          : texto;
        erro.replaceChildren(msg('err', detalhe));
        toast(status === 409 ? 'Exclusão bloqueada: existem entregas na turma' : 'Não foi possível excluir a turma');
        sincronizar();
      }
    })();
  }

  void (async () => {
    try {
      const dados = await api(`/teaching/offerings/${id}`) as ConfiguracaoTurma;
      const exercicios = exerciciosDaTurma(id).length;
      const matriculas = participantes(id).length;
      resumo.replaceChildren(
        h('p', null,
          `Serão apagados definitivamente: a turma ${dados.delete_confirmation}, ${matriculas} matrícula(s), `,
          `${exercicios} exercício(s), casos, anexos e vínculos.`),
        h('p', { class: 'small muted' },
          'Entregas nunca são apagadas por cascata. Se qualquer exercício tiver entrega, o servidor responde 409 e nada é alterado.'),
        dados.deliveries > 0
          ? msg('warn', `Esta turma tem ${dados.deliveries} entrega(s). A exclusão será recusada com erro 409 até que as entregas sejam removidas.`)
          : msg('info', 'A turma não tem entregas. A exclusão é definitiva e não pode ser desfeita.'),
        h('p', { class: 'small muted' },
          'Para limpar uma turma com histórico, arquive a turma ou remova as entregas antes; não há restauração automática.'),
      );
    } catch (error) {
      resumo.replaceChildren(msg('err', error instanceof Error ? error.message : 'Não foi possível carregar a turma.'));
    }
  })();

  return card('Excluir turma', h('form', {
    class: 'col',
    onsubmit: (event: Event) => { event.preventDefault(); if (!excluir.disabled) executar(); },
  }, resumo, confirmacao.raiz, erro, h('div', { class: 'row' }, excluir)));
}

function linhaOutbox(item: MensagemOutbox): HTMLElement {
  const rotulo: Record<EstadoMail, string> = {
    pending: 'Pendente',
    sent: 'Enviado',
    failed: 'Falhou',
  };
  const tom: Record<EstadoMail, '' | 'ok' | 'err' | 'warn'> = {
    pending: 'warn',
    sent: 'ok',
    failed: 'err',
  };
  return h('div', { class: 't-row' },
    celula('c stack', [
      h('span', { class: 'bold' }, item.subject),
      h('span', { class: 'small muted' }, `${item.recipients.length} destinatário(s) · ${dataHora(item.created_at)}`),
    ]),
    celula('c-sm', pill(rotulo[item.status], tom[item.status], item.status === 'pending')),
    celula('c-lg', h('span', { class: 'small' }, item.recipients.join(', '))),
    celula('c-md', h('span', { class: 'small muted' },
      item.error || (item.sent_at ? `Enviado ${dataHora(item.sent_at)}` : 'Sem confirmação de entrega'))),
  );
}

function cartaoEmail(id: string): HTMLElement {
  const aviso = h('div');
  const lista = h('div', { class: 'col' }, esqueleto('Carregando outbox…', esqueletoTabela(3, 4)));
  const resultado = h('div');
  const erro = h('div');
  const assunto = campo({
    id: `mail-assunto-${id}`,
    rotulo: 'Assunto',
    placeholder: 'Aviso sobre a próxima entrega',
    obrigatorio: true,
  });
  const corpo = h('textarea', {
    id: `mail-corpo-${id}`,
    class: 'input',
    rows: 6,
    placeholder: 'Mensagem que será enviada aos participantes da turma.',
    'aria-label': 'Mensagem para a turma',
  });
  const enviar = btn('Enviar para a turma', () => enviarMensagem(), { tipo: 'primary', ico: 'mail' });

  function desenhar(caixa: CaixaSaida): void {
    aviso.replaceChildren(caixa.smtp_configured
      ? msg('info', `SMTP configurado via ${caixa.delivery_backend}. A entrega externa ainda não foi validada.`)
      : msg('warn', 'SMTP não configurado / não validado: o envio fica registrado no outbox como pendente e não é entregue.'));
    lista.replaceChildren(caixa.items.length
      ? tabela(
        [
          { rotulo: 'Mensagem', cls: 'c' },
          { rotulo: 'Estado', cls: 'c-sm' },
          { rotulo: 'Destinatários', cls: 'c-lg' },
          { rotulo: 'Detalhe', cls: 'c-md' },
        ],
        caixa.items.map(linhaOutbox),
        'Nenhuma mensagem registrada.',
      )
      : h('div', { class: 'card empty' }, h('span', null, 'Nenhuma mensagem registrada nesta turma.')));
  }

  async function recarregar(): Promise<void> {
    try {
      desenhar(await api(`/offerings/${id}/teaching/mail`) as CaixaSaida);
    } catch (error) {
      lista.replaceChildren(msg('err', error instanceof Error ? error.message : 'Não foi possível ler o outbox.'));
    }
  }

  function enviarMensagem(): void {
    erro.replaceChildren();
    resultado.replaceChildren();
    const texto = assunto.input.value.trim();
    const mensagem = corpo.value;
    if (!texto || !mensagem.trim()) {
      erro.replaceChildren(msg('err', 'Informe o assunto e a mensagem antes de enviar.'));
      return;
    }
    enviar.disabled = true;
    void (async () => {
      try {
        const resposta = await api(`/offerings/${id}/teaching/mail`, {
          method: 'POST',
          body: JSON.stringify({ subject: texto, message: mensagem }),
        }) as ResultadoEnvio;
        if (resposta.status === 'sent') resultado.replaceChildren(msg('ok', resposta.detail));
        else if (resposta.status === 'failed') resultado.replaceChildren(msg('err', resposta.detail));
        else resultado.replaceChildren(msg('warn', resposta.detail));
        assunto.input.value = '';
        corpo.value = '';
        await recarregar();
      } catch (error) {
        erro.replaceChildren(msg('err', error instanceof Error ? error.message : 'Não foi possível registrar o envio.'));
      } finally {
        enviar.disabled = false;
      }
    })();
  }

  void recarregar();
  return card('E-mail para a turma', h('div', { class: 'col' },
    aviso,
    h('div', { class: 'field' },
      h('label', { for: `mail-corpo-${id}` }, 'Mensagem'),
      corpo),
    assunto.raiz,
    h('div', { class: 'row' }, enviar),
    erro,
    resultado,
    card('Outbox', lista),
  ));
}

function cartaoDadosTurma(id: string): HTMLElement {
  const sala = campo({ id: `cfg-sala-${id}`, rotulo: 'Identificação da turma', placeholder: 'Turma A' });
  const fim = campo({ id: `cfg-fim-${id}`, rotulo: 'Data de encerramento', tipo: 'date' });
  const aberta = check('Permitir matrícula por código', false, () => {});
  const codigoEl = h('code', { style: 'font-size:15px;font-weight:600' }, '—');
  const feedback = h('div');
  const salvar = btn('Salvar configurações', () => {
    feedback.replaceChildren();
    salvar.disabled = true;
    void (async () => {
      try {
        await api(`/teaching/offerings/${id}`, {
          method: 'PATCH',
          body: JSON.stringify({
            classroom: sala.input.value.trim(),
            ...(fim.input.value ? { end_date: fim.input.value } : {}),
            visible_to_enroll: aberta.input.checked,
          }),
        });
        await hydrateReal();
        feedback.replaceChildren(msg('ok', 'Configurações da turma salvas.'));
        toast('Configurações salvas');
      } catch (error) {
        feedback.replaceChildren(msg('err', error instanceof Error ? error.message : 'Não foi possível salvar.'));
      } finally {
        salvar.disabled = false;
      }
    })();
  }, { tipo: 'primary' });
  const rotacionar = btn('Gerar novo código', () => {
    feedback.replaceChildren();
    rotacionar.disabled = true;
    void (async () => {
      try {
        const res = await api(`/offerings/${id}/teaching/enrollment-code/rotate`, {
          method: 'POST',
          body: JSON.stringify({ open: aberta.input.checked }),
        }) as { enrollment_code: string; visible_to_enroll: boolean };
        codigoEl.textContent = res.enrollment_code;
        aberta.input.checked = res.visible_to_enroll;
        await hydrateReal();
        feedback.replaceChildren(msg('ok', `Novo código gerado: ${res.enrollment_code}`));
        toast('Novo código de matrícula gerado');
      } catch (error) {
        feedback.replaceChildren(msg('err', error instanceof Error ? error.message : 'Não foi possível gerar novo código.'));
      } finally {
        rotacionar.disabled = false;
      }
    })();
  }, { ico: 'refresh' });

  void (async () => {
    try {
      const dados = await api(`/teaching/offerings/${id}`) as ConfiguracaoTurma;
      sala.input.value = dados.classroom ?? '';
      fim.input.value = (dados.end_date ?? '').slice(0, 10);
      aberta.input.checked = Boolean(dados.visible_to_enroll);
      codigoEl.textContent = dados.enrollment_code || '—';
    } catch (error) {
      feedback.replaceChildren(msg('err', error instanceof Error ? error.message : 'Não foi possível carregar dados da turma.'));
    }
  })();

  return card('Dados e matrícula da turma', h('div', { class: 'col' },
    h('div', { class: 'row' }, sala.raiz, fim.raiz),
    aberta.raiz,
    h('div', { class: 'row', style: 'align-items:center' },
      h('span', { class: 'small muted' }, 'Código atual:'),
      codigoEl,
      btn('Copiar', () => { void navigator.clipboard?.writeText(codigoEl.textContent ?? ''); toast('Código copiado'); }, { ico: 'copy' }),
      rotacionar),
    h('div', { class: 'row' }, salvar),
    feedback));
}

rota('/turma/:id/config', (p) => {
  const id = p['id'] ?? '';
  return turma(id) && gerencia(id)
    ? moldura(id, h('div', { class: 'col', style: 'gap:18px' }, cartaoDadosTurma(id), cartaoEmail(id), cartaoExclusao(id)))
    : semAcesso();
});
