// Mini biblioteca de interface: criação de DOM tipada + componentes do tema Breeze.
export type Child = Node | string | number | null | undefined | false | Child[];
export type Props = Record<string, unknown>;

export function h<K extends keyof HTMLElementTagNameMap>(tag: K, props?: Props | null, ...children: Child[]): HTMLElementTagNameMap[K] {
  const el = document.createElement(tag);
  if (props) {
    for (const [k, v] of Object.entries(props)) {
      if (v == null || v === false) continue;
      if (k === 'class') el.className = String(v);
      else if (k === 'style') el.setAttribute('style', String(v));
      else if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2).toLowerCase(), v as EventListener);
      else if (v === true) el.setAttribute(k, '');
      else if (k === 'value' && 'value' in el) (el as unknown as HTMLInputElement).value = String(v);
      else el.setAttribute(k, String(v));
    }
  }
  append(el, children);
  return el;
}

export function append(el: Node, children: Child[]): void {
  for (const c of children) {
    if (c == null || c === false) continue;
    if (Array.isArray(c)) append(el, c);
    else el.appendChild(c instanceof Node ? c : document.createTextNode(String(c)));
  }
}

// ---------- ícones (traço simples, herdam a cor do texto) ----------
const ICONS: Record<string, string> = {
  check: '<path d="m5 12 5 5 9-10"/>',
  x: '<path d="M6 6l12 12M18 6 6 18"/>',
  upload: '<path d="M12 16V4m0 0-4 4m4-4 4 4M5 20h14"/>',
  download: '<path d="M12 4v12m0 0-4-4m4 4 4-4M5 20h14"/>',
  file: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  trash: '<path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/>',
  edit: '<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="m13.5 6.5 4 4"/>',
  menu: '<path d="M4 7h16M4 12h16M4 17h16"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.5"/>',
  alert: '<path d="M12 4 3 20h18z"/><path d="M12 10v5M12 17.5v.5"/>',
  search: '<circle cx="11" cy="11" r="6"/><path d="m20 20-4.5-4.5"/>',
  copy: '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/>',
  mail: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="M12 3v3M12 18v3M3 12h3M18 12h3M5.6 5.6l2.1 2.1M16.3 16.3l2.1 2.1M18.4 5.6l-2.1 2.1M7.7 16.3l-2.1 2.1"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21c1-4 4-6 8-6s7 2 8 6"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M19 5l-2 2M7 17l-2 2"/>',
  moon: '<path d="M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5z"/>',
  chevron: '<path d="m6 9 6 6 6-6"/>',
  back: '<path d="m15 6-6 6 6 6"/>',
  home: '<path d="M3 11 12 4l9 7v9H3z"/><path d="M9 20v-6h6v6"/>',
  book: '<path d="M5 4h10a4 4 0 0 1 4 4v12H9a4 4 0 0 1-4-4z"/><path d="M5 16a4 4 0 0 1 4-4h10"/>',
  users: '<circle cx="9" cy="8" r="3.5"/><path d="M2 20c.8-3.5 3.3-5 7-5s6.2 1.5 7 5"/><circle cx="17" cy="9" r="2.5"/><path d="M17 14c3 0 4.5 1.5 5 4"/>',
  chart: '<path d="M4 20V4M4 20h16M8 16v-5M12 16V8M16 16v-3"/>',
  help: '<circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.4-1 1-1 1.7M12 17v.5"/>',
  shield: '<path d="M12 3 5 6v6c0 4 3 7 7 9 4-2 7-5 7-9V6z"/>',
  logout: '<path d="M10 4H5v16h5M15 8l4 4-4 4M19 12H9"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  refresh: '<path d="M20 11a8 8 0 0 0-14-4M4 5v4h4M4 13a8 8 0 0 0 14 4M20 19v-4h-4"/>',
  play: '<path d="M8 5v14l11-7z"/>',
};

export function icon(name: string, size = 16): HTMLElement {
  const s = h('span', { class: 'ico', 'aria-hidden': 'true', style: `display:inline-flex;width:${size}px;height:${size}px;flex:0 0 ${size}px` });
  s.innerHTML = `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${ICONS[name] ?? ''}</svg>`;
  return s;
}

// ---------- componentes ----------
type Tipo = 'primary' | 'danger' | 'flat' | '';
export function btn(rotulo: Child, onclick?: (e: MouseEvent) => void, opts: { tipo?: Tipo; ico?: string; cls?: string; titulo?: string; disabled?: boolean; type?: string } = {}): HTMLButtonElement {
  return h('button', {
    type: opts.type ?? 'button',
    class: `btn ${opts.tipo ?? ''} ${opts.cls ?? ''}`.trim(),
    onclick,
    title: opts.titulo,
    'aria-label': typeof rotulo === 'string' ? undefined : opts.titulo,
    disabled: opts.disabled,
  }, opts.ico ? icon(opts.ico) : null, rotulo);
}

export function linkBtn(rotulo: Child, href: string, opts: { tipo?: Tipo; ico?: string; cls?: string } = {}): HTMLAnchorElement {
  return h('a', { href, class: `btn ${opts.tipo ?? ''} ${opts.cls ?? ''}`.trim() }, opts.ico ? icon(opts.ico) : null, rotulo);
}

export const pill = (texto: Child, tom: '' | 'ok' | 'err' | 'warn' | 'info' = '', comPonto = false): HTMLElement =>
  h('span', { class: `pill ${tom}`.trim() }, comPonto ? h('span', { class: 'dot', 'aria-hidden': 'true' }) : null, texto);

export function msg(tipo: 'info' | 'ok' | 'warn' | 'err', corpo: Child, onFechar?: () => void): HTMLElement {
  const ico = { info: 'info', ok: 'check', warn: 'alert', err: 'alert' }[tipo];
  const cor = { info: 'var(--info-text)', ok: 'var(--ok-text)', warn: 'var(--warn-text)', err: 'var(--err-text)' }[tipo];
  return h('div', { class: `msg ${tipo === 'info' ? '' : tipo}`.trim(), role: tipo === 'err' ? 'alert' : 'status' },
    h('span', { class: 'msg-ico', style: `color:${cor}` }, icon(ico, 18)),
    h('div', { class: 'msg-body' }, corpo),
    onFechar ? btn(icon('x', 14), onFechar, { tipo: 'flat', titulo: 'Dispensar aviso' }) : null);
}

export function card(titulo: Child | null, corpo: Child, acoes?: Child, pad = true): HTMLElement {
  return h('section', { class: 'card' },
    titulo != null ? h('div', { class: 'card-head' }, h('h2', null, titulo), acoes) : null,
    pad ? h('div', { class: 'card-pad' }, corpo) : corpo);
}

export interface CampoOpts { id: string; rotulo: string; tipo?: string; valor?: string; dica?: string; erro?: string; placeholder?: string; autocomplete?: string; obrigatorio?: boolean }
export function campo(o: CampoOpts): { raiz: HTMLElement; input: HTMLInputElement } {
  const input = h('input', {
    id: o.id, class: 'input', type: o.tipo ?? 'text', value: o.valor ?? '', placeholder: o.placeholder,
    autocomplete: o.autocomplete, required: o.obrigatorio, 'aria-invalid': o.erro ? 'true' : undefined,
    'aria-describedby': o.dica || o.erro ? `${o.id}-d` : undefined,
  });
  const raiz = h('div', { class: 'field' },
    h('label', { for: o.id }, o.rotulo), input,
    o.erro ? h('span', { id: `${o.id}-d`, class: 'error' }, o.erro) : o.dica ? h('span', { id: `${o.id}-d`, class: 'hint' }, o.dica) : null);
  return { raiz, input };
}

export function seletor(id: string, rotulo: string, opcoes: [string, string][], valor?: string): { raiz: HTMLElement; sel: HTMLSelectElement } {
  const sel = h('select', { id, class: 'input' }, opcoes.map(([v, t]) => h('option', { value: v, selected: v === valor }, t)));
  return { raiz: h('div', { class: 'field' }, h('label', { for: id }, rotulo), sel), sel };
}

export function check(rotulo: Child, marcado: boolean, onchange?: (v: boolean) => void): { raiz: HTMLElement; input: HTMLInputElement } {
  const input = h('input', { type: 'checkbox', checked: marcado, onchange: () => onchange?.(input.checked) });
  input.checked = marcado;
  return { raiz: h('label', { class: 'check' }, input, rotulo), input };
}

export interface Col { rotulo: string; cls: string; align?: 'right' | 'center'; titulo?: string }
/** Tabela de linhas. `linhas` já vêm como elementos (<a class="t-row"> ou <div class="t-row">). */
export function tabela(cols: Col[], linhas: HTMLElement[], vazio = 'Nada para mostrar.', rodape?: Child): HTMLElement {
  return h('div', { class: 'table' },
    h('div', { class: 't-head', role: 'row' }, cols.map((c) => h('span', { class: `${c.cls} ${c.align === 'right' ? 'right' : c.align === 'center' ? 'center' : ''}`.trim(), role: 'columnheader', title: c.titulo }, c.rotulo))),
    linhas.length ? linhas : h('div', { class: 'empty' }, vazio),
    rodape ? h('div', { class: 'table-foot' }, rodape) : null);
}

export const celula = (cls: string, conteudo: Child, align?: 'right' | 'center'): HTMLElement =>
  h('span', { class: `${cls} ${align === 'right' ? 'right' : align === 'center' ? 'center' : ''}`.trim(), role: 'cell' }, conteudo);

// ---------- diálogo e aviso temporário ----------
export function dialogo(titulo: string, corpo: Child, acoes: (fechar: () => void) => Child, opts: { onFechar?: () => void } = {}): void {
  const dlg = h('dialog', { 'aria-labelledby': 'dlg-t' });
  const fechar = (): void => { dlg.close(); dlg.remove(); opts.onFechar?.(); };
  dlg.addEventListener('cancel', () => setTimeout(() => dlg.remove(), 0));
  append(dlg, [h('div', { class: 'dlg-head', id: 'dlg-t' }, titulo), h('div', { class: 'dlg-body' }, corpo), h('div', { class: 'dlg-foot' }, acoes(fechar))]);
  document.body.appendChild(dlg);
  dlg.showModal();
}

export function confirmar(titulo: string, texto: string, rotuloOk: string, aoConfirmar: () => void, perigo = false): void {
  dialogo(titulo, h('p', null, texto), (fechar) => [
    btn('Cancelar', fechar),
    btn(rotuloOk, () => { fechar(); aoConfirmar(); }, { tipo: perigo ? 'danger' : 'primary' }),
  ]);
}

export function toast(texto: string): void {
  let caixa = document.getElementById('toasts');
  if (!caixa) { caixa = h('div', { id: 'toasts', class: 'toasts', role: 'status', 'aria-live': 'polite' }); document.body.appendChild(caixa); }
  const t = h('div', { class: 'toast' }, texto);
  caixa.appendChild(t);
  setTimeout(() => t.remove(), 3200);
}

/** Markdown mínimo: parágrafos, ## títulos, listas "- ", `código` e blocos ``` ```. Suficiente para o mockup. */
export function markdown(src: string): HTMLElement {
  const raiz = h('div', { class: 'desc' });
  const inline = (t: string): Child[] => t.split(/(`[^`]+`|\*\*[^*]+\*\*)/g).filter(Boolean).map((p) =>
    p.startsWith('`') ? h('code', { class: 'code', style: 'padding:1px 5px' }, p.slice(1, -1))
      : p.startsWith('**') ? h('strong', null, p.slice(2, -2)) : p);
  const linhas = src.split('\n');
  let i = 0;
  while (i < linhas.length) {
    const l = linhas[i] ?? '';
    if (l.startsWith('```')) {
      const bloco: string[] = []; i++;
      while (i < linhas.length && !(linhas[i] ?? '').startsWith('```')) { bloco.push(linhas[i] ?? ''); i++; }
      i++;
      raiz.appendChild(h('pre', { class: 'code' }, bloco.join('\n')));
    } else if (l.startsWith('## ')) { raiz.appendChild(h('h3', null, l.slice(3))); i++; }
    else if (l.startsWith('- ')) {
      const itens: HTMLElement[] = [];
      while (i < linhas.length && (linhas[i] ?? '').startsWith('- ')) { itens.push(h('li', null, inline((linhas[i] ?? '').slice(2)))); i++; }
      raiz.appendChild(h('ul', null, itens));
    } else if (l.trim() === '') i++;
    else {
      const par: string[] = [];
      while (i < linhas.length && (linhas[i] ?? '').trim() !== '' && !(linhas[i] ?? '').startsWith('```') && !(linhas[i] ?? '').startsWith('- ') && !(linhas[i] ?? '').startsWith('## ')) { par.push(linhas[i] ?? ''); i++; }
      raiz.appendChild(h('p', null, inline(par.join(' '))));
    }
  }
  return raiz;
}


// ---------- skeleton (carregamento sem salto de layout) ----------
export function esqueleto(rotulo: string, conteudo: Child): HTMLElement {
  return h('div', { class: 'skeleton-region', role: 'status', 'aria-live': 'polite', 'aria-busy': 'true' },
    h('span', { class: 'sr-only' }, rotulo), conteudo);
}

export const esqueletoLinha = (largura = '100%', classe = 'skeleton-line'): HTMLElement =>
  h('div', { class: `skeleton ${classe}`.trim(), 'aria-hidden': 'true', style: `width:${largura}` });

export function esqueletoTexto(linhas = 3): HTMLElement {
  return h('div', { class: 'skeleton-region' }, Array.from({ length: linhas }, (_, i) =>
    esqueletoLinha(i === linhas - 1 ? '62%' : i === 0 ? '92%' : '78%')));
}

export function esqueletoTabela(linhas = 5, colunas = 4): HTMLElement {
  const celulas = (): HTMLElement[] => Array.from({ length: colunas }, (_, i) =>
    esqueletoLinha(i === 0 ? '72%' : '48%'));
  return h('div', { class: 'skeleton-table', 'aria-hidden': 'true' },
    h('div', { class: 'skeleton-table-row head' }, celulas()),
    Array.from({ length: linhas }, () => h('div', { class: 'skeleton-table-row' }, celulas())));
}

export function esqueletoCards(quantidade = 3, classe = 'skeleton-card'): HTMLElement {
  return h('div', { class: 'skeleton-grid', 'aria-hidden': 'true' },
    Array.from({ length: quantidade }, () => esqueletoLinha('100%', classe)));
}
