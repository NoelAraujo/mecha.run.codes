"use strict";
(() => {
  // src/perf.ts
  var LIMIT = 300;
  var started = performance.now();
  var marks = [];
  var measures = [];
  var requests = [];
  var round = (value) => Math.round(value * 10) / 10;
  function mark(name) {
    const at = performance.now();
    marks.push({ name, at: round(at - started) });
    if (marks.length > LIMIT) marks = marks.slice(-LIMIT);
    try {
      performance.mark(name);
    } catch {
    }
  }
  function measure(name, startMark, endMark) {
    try {
      performance.measure(name, startMark, endMark);
      const entries = performance.getEntriesByName(name, "measure");
      const entry = entries[entries.length - 1];
      if (!entry) return;
      measures.push({ name, duration: round(entry.duration), start: round(entry.startTime - started) });
      if (measures.length > LIMIT) measures = measures.slice(-LIMIT);
    } catch {
    }
  }
  function record(url, method, status, startedAt) {
    if (!url.includes("/api/")) return;
    const entry = {
      url: url.replace(location.origin, ""),
      method,
      status,
      duration: round(performance.now() - startedAt),
      at: round(startedAt - started)
    };
    requests.push(entry);
    if (requests.length > LIMIT) requests = requests.slice(-LIMIT);
  }
  var nativeFetch = window.fetch.bind(window);
  window.fetch = async (input, init) => {
    const startedAt = performance.now();
    const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    const method = init?.method ?? (input instanceof Request ? input.method : "GET");
    try {
      const response = await nativeFetch(input, init);
      record(url, method, response.status, startedAt);
      return response;
    } catch (error) {
      record(url, method, 0, startedAt);
      throw error;
    }
  };
  function snapshot() {
    const slowest = [...requests].sort((a, b) => b.duration - a.duration).slice(0, 15);
    const apiTotalMs = round(requests.reduce((total, request) => total + request.duration, 0));
    const apiMaxMs = requests.reduce((max, request) => Math.max(max, request.duration), 0);
    return {
      marks,
      measures,
      requests,
      summary: { apiCount: requests.length, apiTotalMs, apiMaxMs: round(apiMaxMs), slowest }
    };
  }
  function report() {
    const data = snapshot();
    console.groupCollapsed(`[mecha.run.codes] ${data.summary.apiCount} chamadas de API \xB7 ${data.summary.apiTotalMs} ms somados`);
    console.table(data.measures);
    console.table(data.summary.slowest.map(({ method, status, duration, url }) => ({ method, status, duration, url })));
    console.groupEnd();
  }
  function clear() {
    marks = [];
    measures = [];
    requests = [];
    started = performance.now();
    performance.clearMarks();
    performance.clearMeasures();
  }
  window.__RC_PERF__ = { snapshot, report, clear };

  // src/router.ts
  var rotas = [];
  function rota(padrao, h2) {
    rotas.push([padrao.split("/").filter(Boolean), h2]);
  }
  function caminho() {
    return (location.hash.replace(/^#/, "") || "/").split("?")[0] || "/";
  }
  function resolver(path) {
    const partes = path.split("/").filter(Boolean);
    for (const [padrao, handler] of rotas) {
      if (padrao.length !== partes.length) continue;
      const params = {};
      const ok = padrao.every((seg, i) => {
        if (seg.startsWith(":")) {
          params[seg.slice(1)] = decodeURIComponent(partes[i]);
          return true;
        }
        return seg === partes[i];
      });
      if (ok) return { handler, params };
    }
    return null;
  }
  var ir = (path) => {
    if (caminho() === path) window.dispatchEvent(new HashChangeEvent("hashchange"));
    else location.hash = path;
  };
  var atualizar = () => {
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  };
  var ctrl = new AbortController();
  function novaSessao() {
    ctrl.abort();
    ctrl = new AbortController();
  }
  function sinalSessao() {
    return ctrl.signal;
  }
  function ouvir(alvo, tipo, fn) {
    alvo.addEventListener(tipo, fn, { signal: ctrl.signal });
  }

  // src/data.ts
  var VERSAO_DADOS = 3;
  var U = (id, nome, nusp, tipo = "aluno") => ({ id, nome, email: `${nome.toLowerCase().normalize("NFD").replace(/[^a-z ]/g, "").replace(/\s+/g, ".")}@exemplo.edu.br`, nusp, universidade: "Universidade Exemplo", tipo });
  var usuarios = [
    U("u1", "Aluno Exemplo", "1000000"),
    U("u2", "Ana Souza", "1000001"),
    U("u3", "Bruno Lima", "1000002"),
    U("u4", "Carla Mendes", "1000003"),
    U("u5", "Diego Rocha", "1000004"),
    U("u6", "Elisa Prado", "1000005"),
    U("u7", "Felipe Nunes", "1000006"),
    U("u8", "Gabriela Alves", "1000007"),
    U("u9", "Henrique Dias", "1000008"),
    U("u10", "Isabela Ramos", "1000009"),
    U("p1", "Profa. Helena Duarte", "0200001", "professor"),
    U("p2", "Prof. Rafael Monteiro", "0200002", "professor"),
    U("ad1", "Administra\xE7\xE3o", "0000001", "admin")
  ];
  var turmas = [
    { id: "t1", codigo: "SCC0201", nome: "Introdu\xE7\xE3o \xE0 Ci\xEAncia da Computa\xE7\xE3o II", periodo: "2026/2", professorId: "p1", codigoMatricula: "ICC2-26B", descricao: "Estruturas de dados, recurs\xE3o, ordena\xE7\xE3o e ponteiros em C." },
    { id: "t2", codigo: "SME0130", nome: "Redes complexas", periodo: "2026/2", professorId: "p2", codigoMatricula: "REDES-26B", descricao: "Grafos, m\xE9tricas de centralidade e modelos de rede." },
    { id: "t3", codigo: "SCC0230", nome: "Intelig\xEAncia artificial", periodo: "2026/2", professorId: "p1", codigoMatricula: "IA-26B", descricao: "Busca, aprendizado e agentes." },
    { id: "t4", codigo: "SCC0222", nome: "Laborat\xF3rio de Introdu\xE7\xE3o \xE0 Ci\xEAncia da Computa\xE7\xE3o", periodo: "2026/2", professorId: "p2", codigoMatricula: "LAB1-26B", descricao: "Primeiros programas em C." }
  ];
  var matriculas = [];
  var mat = (turmaId, usuarioId, papel2 = "aluno") => {
    matriculas.push({ turmaId, usuarioId, papel: papel2, banido: false });
  };
  ["u1", "u2", "u3", "u4", "u5", "u6", "u7", "u8", "u9", "u10"].forEach((u) => mat("t1", u));
  matriculas.find((m) => m.turmaId === "t1" && m.usuarioId === "u9").papel = "monitor";
  mat("t1", "p1", "professor");
  ["u1", "u2", "u3", "u5", "u6"].forEach((u) => mat("t3", u));
  mat("t3", "p1", "professor");
  ["u1", "u4", "u7", "u8"].forEach((u) => mat("t2", u));
  mat("t2", "p2", "professor");
  mat("t4", "p2", "professor");
  function casosDe(pref, defs, peso = []) {
    return defs.map(([entrada, saida, tempoS, visivel], i) => ({ id: `${pref}c${i + 1}`, entrada, saida, tempoS, peso: peso[i] ?? 1, visivel: visivel ?? i < 2 }));
  }
  var e1Casos = casosDe("e1", [
    ["5\n42 7 19 3 8", "3 7 8 19 42", 3],
    ["1\n9", "9", 3],
    ["10\n10 9 8 7 6 5 4 3 2 1", "1 2 3 4 5\n6 7 8 9 10", 3, false],
    ["100000\n(n\xFAmeros aleat\xF3rios)", "(100000 n\xFAmeros em ordem crescente)", 3, false],
    ["15\n3 1 2 6 5 4 9 8 7 12 11 10 15 14 13", "1 2 3 4 5\n6 7 8 9 10\n11 12 13 14 15", 3, true],
    ["100000\n(ordem decrescente)", "(100000 n\xFAmeros em ordem crescente)", 3, false]
  ], [1, 1, 2, 2, 1, 1]);
  var ex = (o) => ({
    descricao: "Leia a entrada, processe e imprima a sa\xEDda no formato do exemplo.\n\n## Entrada\n\nA primeira linha traz um inteiro `N`.\n\n## Sa\xEDda\n\nUma linha com o resultado.",
    linguagem: "C",
    tipos: [".c", ".h", "Makefile", ".zip"],
    multiplos: true,
    maxMB: 1,
    casosAbertos: true,
    casos: casosDe(`${o.id}`, [["3\n1 2 3", "6", 2], ["1\n5", "5", 2], ["4\n0 0 0 0", "0", 2]]),
    arquivosProfessor: [],
    ...o
  });
  var exercicios = [
    ex({
      id: "e1",
      turmaId: "t1",
      titulo: "Lista 3 \u2014 Ordena\xE7\xE3o de vetores",
      abre: "2026-11-28T08:00:00-03:00",
      prazo: "2026-12-12T23:59:00-03:00",
      descricao: "Leia um inteiro `N` e, em seguida, `N` n\xFAmeros inteiros. Imprima-os em ordem crescente, separados por espa\xE7o, **cinco por linha**.\n\nA solu\xE7\xE3o precisa terminar em at\xE9 3 segundos para `N = 100000`, ent\xE3o um algoritmo O(n\xB2) n\xE3o passa nos casos maiores.\n\n## Organiza\xE7\xE3o do c\xF3digo\n\nSepare o programa em pelo menos dois arquivos:\n\n- `ordenacao.c` e `ordenacao.h`: a fun\xE7\xE3o `void ordenar(int *v, int n)`.\n- `main.c`: leitura, chamada de `ordenar` e impress\xE3o.\n\nSem Makefile, os `.c` s\xE3o compilados juntos com `gcc -O2 -lm`.\n\n## Exemplo\n\n```\nentrada:\n5\n42 7 19 3 8\n\nsa\xEDda:\n3 7 8 19 42\n```",
      casos: e1Casos,
      arquivosProfessor: [{ nome: "ordenacao.h", tamanhoKB: 0.6 }, { nome: "casos-abertos.zip", tamanhoKB: 3.2 }]
    }),
    ex({ id: "e2", turmaId: "t1", titulo: "Lista 2 \u2014 Recurs\xE3o", abre: "2026-11-14T08:00:00-03:00", prazo: "2026-12-02T23:59:00-03:00" }),
    ex({ id: "e3", turmaId: "t1", titulo: "Lista 1 \u2014 Ponteiros", abre: "2026-11-03T08:00:00-03:00", prazo: "2026-11-21T23:59:00-03:00" }),
    ex({ id: "e4", turmaId: "t1", titulo: "Prova pr\xE1tica 1", abre: "2026-11-14T14:00:00-03:00", prazo: "2026-11-14T16:00:00-03:00", multiplos: false, tipos: [".c"] }),
    ex({ id: "e5", turmaId: "t1", titulo: "Lista 4 \u2014 Listas encadeadas", abre: "2027-01-05T08:00:00-03:00", prazo: "2027-01-19T23:59:00-03:00" }),
    ex({ id: "e6", turmaId: "t2", titulo: "Lista de exerc\xEDcios 5", abre: "2026-12-01T08:00:00-03:00", prazo: "2026-12-14T18:00:00-03:00", linguagem: "Python", tipos: [".py"] }),
    ex({ id: "e7", turmaId: "t3", titulo: "Projeto \u2014 \xC1rvores bin\xE1rias", abre: "2026-12-01T08:00:00-03:00", prazo: "2026-12-19T23:59:00-03:00" })
  ];
  function resultados(e, falhas) {
    return e.casos.map((c, i) => {
      const n = i + 1;
      const motivo2 = falhas[n];
      const r = { casoId: c.id, n, ok: !motivo2, tempoS: motivo2?.startsWith("Tempo") ? e.casos[i].tempoS : 0.02 + i * 0.07, memMB: 1.2 + i * 1.4 };
      if (motivo2) {
        r.motivo = motivo2;
        if (motivo2.startsWith("Sa\xEDda")) {
          r.esperado = c.saida;
          r.obtido = c.saida.replace(/(\d+) (\d+) (\d+)$/, "$1 $3 $2");
        }
      }
      return r;
    });
  }
  var notaDe = (e, rs) => {
    const total = e.casos.reduce((a, c) => a + c.peso, 0);
    const ok = rs.reduce((a, r) => a + (r.ok ? e.casos.find((c) => c.id === r.casoId)?.peso ?? 0 : 0), 0);
    return total ? Math.round(ok / total * 100) / 10 : 0;
  };
  function sub(id, exId, quando2, falhas, arquivos, erro2) {
    const e = exercicios.find((x) => x.id === exId);
    const rs = erro2 ? [] : resultados(e, falhas);
    return {
      id,
      exercicioId: exId,
      alunoId: "u1",
      quando: quando2,
      principal: arquivos[0] ?? "main.c",
      arquivos: arquivos.map((nome, i) => ({ nome, tamanhoKB: 0.8 + i * 1.3 })),
      etapa: "concluida",
      erroCompilacao: erro2,
      resultados: rs,
      nota: erro2 ? 0 : notaDe(e, rs),
      tempos: { fila: 0.4, compilacao: 1.2, execucao: erro2 ? 0 : 6.8 }
    };
  }
  var ERRO_H = 'main.c:3:10: fatal error: ordenacao.h: No such file or directory\n    3 | #include "ordenacao.h"\n      |          ^~~~~~~~~~~~~~\ncompilation terminated.';
  var submissoes = [
    sub(4821, "e1", "2026-12-09T13:54:00-03:00", { 5: "Sa\xEDda diferente na linha 3", 6: "Tempo excedido (limite de 3 s)" }, ["main.c", "ordenacao.c", "ordenacao.h"]),
    sub(4790, "e1", "2026-12-08T21:14:00-03:00", { 4: "Tempo excedido (limite de 3 s)", 5: "Sa\xEDda diferente na linha 3", 6: "Tempo excedido (limite de 3 s)" }, ["main.c", "ordenacao.c", "ordenacao.h"]),
    sub(4755, "e1", "2026-12-08T20:02:00-03:00", {}, ["main.c", "ordenacao.c"], ERRO_H),
    sub(4700, "e2", "2026-12-02T20:30:00-03:00", {}, ["main.c"]),
    sub(4600, "e3", "2026-11-21T19:10:00-03:00", { 2: "Sa\xEDda diferente na linha 1" }, ["main.c"]),
    sub(4500, "e4", "2026-11-14T15:40:00-03:00", { 3: "Tempo excedido (limite de 2 s)" }, ["main.c"])
  ];
  var NOTAS_BASE = {
    u2: { e1: 8.5, e2: 10, e3: 9, e4: 10 },
    u3: { e1: 7.5, e2: 10, e3: 8, e4: 8.5 },
    u4: { e1: null, e2: 6, e3: 7, e4: 10 },
    u5: { e1: 5, e2: 9, e3: 8, e4: 8 },
    u6: { e1: 3, e2: 5, e3: 4, e4: 10 },
    u7: { e1: null, e2: null, e3: 4, e4: 6 },
    u8: { e1: 10, e2: 10, e3: 10, e4: 10 },
    u9: { e1: null, e2: null, e3: 3, e4: 4 },
    u10: { e1: 7.5, e2: 8, e3: 8, e4: 9 }
  };
  function semente() {
    return {
      v: VERSAO_DADOS,
      usuarioId: null,
      tema: "auto",
      usuarios: structuredClone(usuarios),
      matriculas: structuredClone(matriculas),
      turmas: structuredClone(turmas),
      exercicios: structuredClone(exercicios),
      submissoes: structuredClone(submissoes),
      tickets: [
        { id: 31, assunto: "N\xE3o consigo enviar um arquivo .cpp", mensagem: "O envio recusa meu arquivo. O exerc\xEDcio aceita C++?", quando: "2026-12-05T10:20:00-03:00", estado: "resolvido", autorId: "u1" }
      ],
      avisos: [
        { id: 1, titulo: "Novidade", texto: "Agora \xE9 poss\xEDvel enviar v\xE1rios arquivos de uma vez. Escolha todos os .c e .h juntos na p\xE1gina do exerc\xEDcio.", nivel: "info", ativo: true },
        { id: 2, titulo: "Manuten\xE7\xE3o", texto: "O corretor ficar\xE1 fora do ar no s\xE1bado, das 02:00 \xE0s 04:00.", nivel: "warn", ativo: false }
      ],
      avisoFechado: false,
      proximaSub: 4900
    };
  }

  // src/util.ts
  var AGORA = /* @__PURE__ */ new Date();
  var fmtData = new Intl.DateTimeFormat("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
  var fmtDia = new Intl.DateTimeFormat("pt-BR", { day: "2-digit", month: "2-digit", year: "numeric" });
  var dataHora = (iso) => fmtData.format(new Date(iso)).replace(",", "");
  var dia = (iso) => fmtDia.format(new Date(iso));
  function relativo(iso, abre) {
    const ms = new Date(iso).getTime() - AGORA.getTime();
    const dias = Math.floor(Math.abs(ms) / 864e5);
    const horas = Math.floor(Math.abs(ms) % 864e5 / 36e5);
    if (abre && new Date(abre).getTime() > AGORA.getTime()) {
      const d = Math.ceil((new Date(abre).getTime() - AGORA.getTime()) / 864e5);
      return `abre em ${d} dia${d === 1 ? "" : "s"}`;
    }
    if (ms >= 0) return dias > 0 ? `faltam ${dias} dia${dias === 1 ? "" : "s"}` : `faltam ${horas} h`;
    return dias > 0 ? `encerrado h\xE1 ${dias} dia${dias === 1 ? "" : "s"}` : "encerrado hoje";
  }
  function ha(iso) {
    const min = Math.round((AGORA.getTime() - new Date(iso).getTime()) / 6e4);
    if (min < 1) return "agora";
    if (min < 60) return `h\xE1 ${min} min`;
    const h2 = Math.round(min / 60);
    if (h2 < 24) return `h\xE1 ${h2} h`;
    const d = Math.round(h2 / 24);
    return `h\xE1 ${d} dia${d === 1 ? "" : "s"}`;
  }
  var nota = (n) => n == null ? "\u2014" : n.toFixed(1).replace(".", ",");
  var kb = (n) => `${n.toFixed(1).replace(".", ",")} KB`;

  // src/store.ts
  var CHAVE = "runcodes-mockup-novo-site";
  var TEMA_CHAVE = `${CHAVE}:tema`;
  function comTema(e) {
    try {
      const tema = localStorage.getItem(TEMA_CHAVE);
      if (tema === "auto" || tema === "claro" || tema === "escuro") e.tema = tema;
    } catch {
    }
    return e;
  }
  function carregar() {
    try {
      const bruto = localStorage.getItem(CHAVE);
      if (bruto) {
        const e = JSON.parse(bruto);
        if (e.v === VERSAO_DADOS) return comTema(e);
      }
    } catch {
    }
    return comTema(semente());
  }
  var estado = carregar();
  function salvar() {
  }
  var usuario = (id) => estado.usuarios.find((u) => u.id === id);
  var turma = (id) => estado.turmas.find((t) => t.id === id);
  var exercicio = (id) => estado.exercicios.find((e) => e.id === id);
  var submissao = (id) => estado.submissoes.find((s) => s.id === id);
  var usuarioAtual = () => estado.usuarioId ? usuario(estado.usuarioId) : void 0;
  function papelEm(turmaId) {
    const u = usuarioAtual();
    if (!u) return null;
    if (u.tipo === "admin") return "professor";
    const m = estado.matriculas.find((x) => x.turmaId === turmaId && x.usuarioId === u.id && !x.banido);
    return m ? m.papel : null;
  }
  var gerencia = (turmaId) => {
    const p = papelEm(turmaId);
    return p === "professor";
  };
  var ajuda = (turmaId) => {
    const p = papelEm(turmaId);
    return p === "professor" || p === "monitor";
  };
  function turmasDoUsuario() {
    const u = usuarioAtual();
    if (!u) return [];
    if (u.tipo === "admin") return estado.turmas;
    return estado.turmas.filter((t) => papelEm(t.id) !== null);
  }
  var participantes = (turmaId) => estado.matriculas.filter((m) => m.turmaId === turmaId).flatMap((m) => {
    const u = usuario(m.usuarioId);
    return u ? [{ usuario: u, papel: m.papel, banido: m.banido }] : [];
  });
  var alunosDaTurma = (turmaId) => participantes(turmaId).filter((p) => p.papel !== "professor" && !p.banido).map((p) => p.usuario);
  var exerciciosDaTurma = (turmaId) => estado.exercicios.filter((e) => e.turmaId === turmaId);
  var submissoesDe = (exId, alunoId) => estado.submissoes.filter((s) => s.exercicioId === exId && s.alunoId === alunoId).sort((a, b) => b.id - a.id);
  function melhorNota(alunoId, exId) {
    const proprias = estado.submissoes.filter((s) => s.exercicioId === exId && s.alunoId === alunoId && s.etapa === "concluida");
    if (proprias.length) return Math.max(...proprias.map((s) => s.nota));
    return NOTAS_BASE[alunoId]?.[exId] ?? null;
  }
  function mediaDoAluno(alunoId, turmaId) {
    const notas = [];
    for (const e of exerciciosDaTurma(turmaId)) {
      if (new Date(e.abre) > AGORA) continue;
      const n = melhorNota(alunoId, e.id);
      if (n != null) notas.push(n);
      else if (new Date(e.prazo) < AGORA) notas.push(0);
    }
    return notas.length ? notas.reduce((a, b) => a + b, 0) / notas.length : null;
  }
  function definirTema(t) {
    estado.tema = t;
    try {
      localStorage.setItem(TEMA_CHAVE, t);
    } catch {
    }
    aplicarTema();
  }
  function aplicarTema() {
    const escuro = estado.tema === "escuro" || estado.tema === "auto" && window.matchMedia("(prefers-color-scheme: dark)").matches;
    document.documentElement.dataset.theme = escuro ? "dark" : "light";
  }

  // src/section-loader.ts
  var cache = /* @__PURE__ */ new Map();
  var TTL_PADRAO_MS = 45e3;
  var TIMEOUT_PADRAO_MS = 9e3;
  function invalidarSecao(chave) {
    cache.delete(chave);
  }
  function limparCacheSecoes() {
    cache.clear();
  }
  async function carregarSecao(opcoes) {
    const {
      chave,
      buscar,
      aoCarregar,
      desenhar: desenhar3,
      aoErro,
      ttlMs = TTL_PADRAO_MS,
      timeoutMs = TIMEOUT_PADRAO_MS,
      signal: sinalSessao2,
      erroPadrao = "N\xE3o foi poss\xEDvel carregar os dados desta se\xE7\xE3o."
    } = opcoes;
    if (sinalSessao2?.aborted) return;
    const agora = Date.now();
    const emCache = cache.get(chave);
    const temCacheValido = Boolean(emCache && emCache.expiraEm > agora);
    if (temCacheValido && emCache) {
      desenhar3(emCache.dados, true);
    } else {
      aoCarregar();
    }
    const ctrl2 = new AbortController();
    let expirou = false;
    const aoAbortarSessao = () => {
      ctrl2.abort(sinalSessao2?.reason);
    };
    sinalSessao2?.addEventListener("abort", aoAbortarSessao, { once: true });
    const timer = setTimeout(() => {
      expirou = true;
      ctrl2.abort(new Error("timeout"));
    }, timeoutMs);
    const tentarNovamente = () => {
      if (sinalSessao2?.aborted) return;
      void carregarSecao(opcoes);
    };
    try {
      const dados = await buscar(ctrl2.signal);
      if (sinalSessao2?.aborted || expirou) return;
      cache.set(chave, { dados, expiraEm: Date.now() + ttlMs });
      desenhar3(dados, false);
    } catch (error) {
      if (sinalSessao2?.aborted) return;
      const mensagem = expirou ? "O servidor demorou demais para responder. Tente novamente." : error instanceof Error && error.message ? error.message : erroPadrao;
      if (temCacheValido && emCache) {
        desenhar3(emCache.dados, false);
      } else {
        aoErro(mensagem, tentarNovamente);
      }
    } finally {
      clearTimeout(timer);
      sinalSessao2?.removeEventListener("abort", aoAbortarSessao);
    }
  }

  // src/ctest-suite.ts
  var MAX_CTEST_SUITE_BYTES = 1e7;
  function validarPacoteCtest(file) {
    if (!file.name.toLowerCase().endsWith(".zip")) return "Selecione um pacote ZIP do CTest.";
    if (file.size === 0) return "O pacote ZIP est\xE1 vazio.";
    if (file.size > MAX_CTEST_SUITE_BYTES) return "O pacote deve ter at\xE9 10 MB.";
    return null;
  }
  function validarMetadataCtest(value) {
    if (value === null) return null;
    if (!value || typeof value !== "object") throw new Error("A resposta do pacote CTest \xE9 inv\xE1lida.");
    const item2 = value;
    if (item2.filename === null && item2.size_bytes === 0) return null;
    if (item2.filename !== "ctest-suite.zip" || !Number.isSafeInteger(item2.size_bytes) || item2.size_bytes <= 0) {
      throw new Error("A resposta do pacote CTest \xE9 inv\xE1lida.");
    }
    return { filename: "ctest-suite.zip", size_bytes: item2.size_bytes };
  }
  var CTEST_RESULTS = [
    "passed",
    "runtime_signal",
    "no_tests_executed",
    "execution_failed",
    "assertion_failure",
    "failed"
  ];
  function isCtestResult(value) {
    return typeof value === "string" && CTEST_RESULTS.some((result) => result === value);
  }
  function parseCtestSummary(value) {
    if (!value) return null;
    try {
      const item2 = JSON.parse(value);
      if (!item2 || typeof item2 !== "object") return null;
      const summary = item2;
      if (summary.kind !== "ctest") return null;
      if (summary.report === "missing" || summary.report === "invalid" || summary.report === "incomplete") {
        if (summary.result !== "failed") return null;
        return { kind: "ctest", report: summary.report, result: "failed" };
      }
      if (summary.report !== void 0 || typeof summary.passed !== "number" || !Number.isSafeInteger(summary.passed) || summary.passed < 0 || typeof summary.failed !== "number" || !Number.isSafeInteger(summary.failed) || summary.failed < 0 || typeof summary.skipped !== "number" || !Number.isSafeInteger(summary.skipped) || summary.skipped < 0 || !Array.isArray(summary.failure_names) || summary.failure_names.some((name) => typeof name !== "string") || !isCtestResult(summary.result)) return null;
      return {
        kind: "ctest",
        passed: summary.passed,
        failed: summary.failed,
        skipped: summary.skipped,
        failure_names: summary.failure_names.slice(0, 20).map((name) => name.slice(0, 200)),
        result: summary.result
      };
    } catch {
      return null;
    }
  }

  // src/real-data.ts
  var API = "/api/v1";
  var token = "";
  var googleEnabled = false;
  var csrfInFlight = null;
  var profileCache = null;
  var PROFILE_TTL = 15e3;
  var hidratacaoCompleta = false;
  var deepInFlight = null;
  var isHydrationComplete = () => hidratacaoCompleta;
  function failure(status, message) {
    const error = new Error(message);
    error.status = status;
    return error;
  }
  function apiMessage(data) {
    if (typeof data === "string") return data;
    if (Array.isArray(data)) return data.map(apiMessage).filter(Boolean).join(" \xB7 ");
    if (data && typeof data === "object") {
      const detail = data.detail;
      if (detail != null) return apiMessage(detail);
      return Object.entries(data).map(([key, value]) => `${key}: ${apiMessage(value)}`).filter((item2) => !item2.endsWith(": ")).join(" \xB7 ");
    }
    return "";
  }
  async function parse(response, endpoint) {
    const body = await response.text();
    let data = null;
    if (body.trim()) {
      try {
        data = JSON.parse(body);
      } catch {
        throw failure(response.status, `${endpoint} respondeu com HTTP ${response.status} e conte\xFAdo fora do formato JSON. Confira se o site encaminha /api/v1 ao backend Django.`);
      }
    }
    if (!response.ok) {
      throw failure(response.status, apiMessage(data) || `Falha na API (${response.status}).`);
    }
    return data;
  }
  async function sessionConfig() {
    if (token) return { csrf_token: token, google_enabled: googleEnabled };
    if (csrfInFlight) return csrfInFlight;
    csrfInFlight = api("/session/csrf").then((data) => {
      token = data.csrf_token;
      googleEnabled = Boolean(data.google_enabled);
      return data;
    }).finally(() => {
      csrfInFlight = null;
    });
    return csrfInFlight;
  }
  async function csrf() {
    return (await sessionConfig()).csrf_token;
  }
  async function api(path, init = {}) {
    const headers = new Headers(init.headers);
    headers.set("Accept", "application/json");
    if (init.method && init.method !== "GET") headers.set("X-CSRFToken", await csrf());
    if (init.body && typeof init.body === "string") headers.set("Content-Type", "application/json");
    const endpoint = `${API}${path}`;
    return parse(await fetch(endpoint, { ...init, headers, credentials: "same-origin" }), endpoint);
  }
  async function apiDownload(path, fallback) {
    const response = await fetch(`${API}${path}`, { headers: { Accept: "*/*" }, credentials: "same-origin" });
    if (!response.ok) {
      const body = await response.text();
      let message = `Falha ao baixar (${response.status}).`;
      try {
        message = apiMessage(JSON.parse(body)) || message;
      } catch {
      }
      throw failure(response.status, message);
    }
    const disposition = response.headers.get("Content-Disposition") ?? "";
    const match = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(disposition);
    let name = fallback;
    if (match?.[1]) {
      try {
        name = decodeURIComponent(match[1]);
      } catch {
        name = match[1];
      }
    }
    const url = URL.createObjectURL(await response.blob());
    const link = document.createElement("a");
    link.href = url;
    link.download = name;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1e3);
  }
  async function loginReal(email, password) {
    profileCache = null;
    await csrf();
    const data = await api("/session/login", {
      method: "POST",
      body: JSON.stringify({ email, password })
    });
    token = data.csrf_token;
  }
  async function logoutReal() {
    try {
      await api("/session/logout", { method: "POST" });
    } finally {
      token = "";
      googleEnabled = false;
      profileCache = null;
      hidratacaoCompleta = false;
      limparCacheSecoes();
    }
  }
  var papel = (role) => role === 2 ? "professor" : role === 1 ? "monitor" : "aluno";
  var etapa = (status) => {
    if (status === 0 || status === 11) return "fila";
    if (status === 1) return "compilando";
    if (status === 2 || status === 3 || status === 10) return "executando";
    return "concluida";
  };
  var extensao = (extension) => extension === "zip" ? ".zip" : `.${extension}`;
  var linguagem = (extension) => ({
    c: "C",
    cpp: "C++",
    py: "Python",
    java: "Java",
    f90: "Fortran",
    jl: "Julia",
    cs: "C#",
    go: "Go",
    rs: "Rust"
  })[extension] ?? "C";
  var motivo = (diagnostic) => ({
    correct: "Aceito",
    malformed: "Sa\xEDda malformada",
    incorrect: "Sa\xEDda diferente",
    time_limit: "Tempo excedido",
    output_limit: "Limite de sa\xEDda excedido",
    runtime_error: "Erro de execu\xE7\xE3o",
    checker_error: "Erro interno do corretor",
    compilation_failed: "Falha de compila\xE7\xE3o"
  })[diagnostic ?? ""] ?? "Incorreto";
  function usuario2(email, tipo = "aluno") {
    return { id: email, nome: email, email, nusp: "", universidade: "", tipo };
  }
  async function mapLimit(items, limit, fn) {
    const results = new Array(items.length);
    let proximo = 0;
    async function trabalhador() {
      for (; ; ) {
        const indice = proximo++;
        if (indice >= items.length) return;
        results[indice] = await fn(items[indice]);
      }
    }
    await Promise.all(Array.from({ length: Math.min(limit, items.length) }, trabalhador));
    return results;
  }
  async function optional(path, signal) {
    try {
      return await api(path, signal ? { signal } : {});
    } catch (error) {
      if (error.status === 404 || error.status === 403) return null;
      throw error;
    }
  }
  function casoDe(id, entrada, saida, seconds, visible, apiId, files = {}) {
    const peso = typeof files.weight === "number" && Number.isFinite(files.weight) && files.weight >= 0 ? Math.round(files.weight) : 1;
    const mostrarEntrada = files.show_input ?? visible;
    const mostrarEsperado = files.show_expected_output ?? visible;
    const mostrarObtido = files.show_user_output ?? visible;
    return {
      id,
      entrada,
      saida,
      tempoS: seconds,
      peso,
      visivel: mostrarEntrada || mostrarEsperado || mostrarObtido,
      mostrarEntrada,
      mostrarEsperado,
      mostrarObtido,
      entradaTipo: files.input_type === 2 ? 2 : 1,
      saidaTipo: files.output_type === 2 || files.output_type === 3 || files.output_type === 4 ? files.output_type : 1,
      entradaNome: files.input_filename ?? void 0,
      saidaNome: files.output_filename ?? void 0,
      entradaBase64: files.input_base64 ?? void 0,
      saidaBase64: files.output_base64 ?? void 0,
      ...apiId ? { apiId } : {}
    };
  }
  function casoLiberado(value, liberado) {
    return liberado !== false && typeof value === "string" ? value : void 0;
  }
  function resultadoCaso(cases, result, index) {
    const found = cases.find((item2) => item2.apiId === result.exercise_case_id) ?? cases[index];
    const ok = result.status === 1;
    const entrada = casoLiberado(result.input, result.show_input);
    const esperado = casoLiberado(result.expected_output, result.show_expected_output);
    const obtido = casoLiberado(result.user_output, result.show_user_output);
    return {
      casoId: found?.id ?? `resultado-${result.exercise_case_id}`,
      n: index + 1,
      ok,
      motivo: ok ? void 0 : result.test_group ? "Testes falharam" : motivo(result.diagnostic),
      tempoS: Number(result.cputime) || 0,
      memMB: result.memused > 0 ? Math.round(result.memused / 1048576 * 10) / 10 : 0,
      entrada,
      esperado,
      obtido,
      mostrarEntrada: result.show_input !== false,
      mostrarEsperado: result.show_expected_output !== false,
      mostrarObtido: result.show_user_output !== false,
      saidaEstado: result.user_output_state,
      grupo: result.test_group ?? void 0,
      ctestSummary: parseCtestSummary(result.ctest_summary ? JSON.stringify(result.ctest_summary) : void 0) ?? void 0
    };
  }
  function erroDaEntrega(diagnostic, detail) {
    if (diagnostic === "forbidden_code") return detail ?? "Entrega recusada pelo corretor.";
    return diagnostic === "compilation_failed" ? "A compila\xE7\xE3o falhou. Consulte o professor para ver o diagn\xF3stico." : void 0;
  }
  function submissionFromBundle(exercise, bundle, student) {
    const casos = [...exercise.casos];
    const mapped = (bundle.cases ?? []).map((item2, index) => {
      if (!casos[index]) {
        const id = `resultado-${item2.exercise_case_id}`;
        casos.push(casoDe(id, "", "", 3, false, item2.exercise_case_id));
      }
      return resultadoCaso(casos, item2, index);
    });
    const diagnostic = bundle.diagnostic ?? void 0;
    return {
      casos,
      submissao: {
        id: bundle.id,
        exercicioId: exercise.id,
        alunoId: student,
        quando: bundle.commit_time,
        arquivos: [{ nome: `entrega-${bundle.id}`, tamanhoKB: 0 }],
        principal: `entrega-${bundle.id}`,
        etapa: etapa(bundle.status),
        erroCompilacao: erroDaEntrega(diagnostic, bundle.diagnostic_detail),
        resultados: mapped,
        nota: Number(bundle.score ?? 0) || 0,
        tempos: { fila: 0, compilacao: 0, execucao: mapped.reduce((sum, item2) => sum + item2.tempoS, 0) },
        comentarios: (bundle.comments ?? []).map((item2) => ({ autor: item2.author_email, texto: item2.text }))
      }
    };
  }
  async function readProfile() {
    const now = Date.now();
    if (profileCache && now - profileCache.at < PROFILE_TTL) return profileCache.data;
    const profile = await api("/teaching/profile");
    profileCache = { at: now, data: profile };
    return profile;
  }
  async function hydrateReal(options = {}) {
    if (options.profundidade !== "resumida") hidratacaoCompleta = false;
    let profile;
    try {
      profile = await readProfile();
    } catch (error) {
      if (error.status === 401 || error.status === 403) return false;
      throw error;
    }
    const offerings = await api("/offerings");
    const turmas2 = [];
    const exercicios2 = [];
    const matriculas2 = [];
    const usuarios2 = /* @__PURE__ */ new Map();
    const email = profile.email;
    usuarios2.set(email, usuario2(email, profile.is_admin ? "admin" : profile.can_create_offerings ? "professor" : "aluno"));
    const porTurma = await mapLimit(offerings, 4, async (offering) => {
      const [permissions, list] = await Promise.all([
        optional(`/teaching/offerings/${offering.id}`),
        api(`/offerings/${offering.id}/exercises`)
      ]);
      const canManage = Boolean(permissions?.can_view_enrollments);
      const role = permissions?.can_edit ? "professor" : canManage ? "monitor" : "aluno";
      const turma2 = {
        id: String(offering.id),
        codigo: `T${offering.id}`,
        nome: offering.classroom || `Turma ${offering.id}`,
        periodo: `${offering.year}/${offering.term}`,
        professorId: role === "professor" ? email : "",
        codigoMatricula: permissions?.enrollment_code || "",
        descricao: ""
      };
      const [members, exList] = await Promise.all([
        canManage ? optional(`/offerings/${offering.id}/enrollments`) : Promise.resolve(null),
        mapLimit(list, 4, async (summary) => {
          const view = await optional(`/exercises/${summary.id}/student-view`);
          const cases = (view?.examples ?? []).map(
            (example, index) => casoDe(`case-${index + 1}`, example.input ?? "", example.expected_output ?? "", 3, true)
          );
          const formats = view?.formats ?? [];
          const maxBytes = formats.reduce((max, item2) => Math.max(max, item2.max_bytes), 0);
          const exercise = {
            id: String(summary.id),
            turmaId: String(offering.id),
            titulo: summary.title,
            descricao: summary.description || "Enunciado n\xE3o dispon\xEDvel.",
            abre: summary.open_date ?? "1970-01-01T00:00:00Z",
            prazo: summary.deadline,
            linguagem: linguagem(formats[0]?.extension ?? "c"),
            tipos: formats.length ? formats.map((item2) => extensao(item2.extension)) : [".c"],
            multiplos: false,
            publico: false,
            maxMB: Math.max(1, Math.ceil(maxBytes / 1e6)),
            limiteSubmissoes: view?.max_submissions ?? summary.max_submissions ?? null,
            tentativasUsadas: typeof view?.submissions_used === "number" ? view.submissions_used : void 0,
            casosAbertos: cases.some((item2) => item2.visivel),
            casos: cases,
            arquivosProfessor: []
          };
          return exercise;
        })
      ]);
      return { turma: turma2, role, members: members ?? [], exList };
    });
    for (const { turma: turma2, role, members, exList } of porTurma) {
      turmas2.push(turma2);
      matriculas2.push({ turmaId: turma2.id, usuarioId: email, papel: role, banido: false });
      for (const member of members) {
        if (member.role === 2 && !turma2.professorId) turma2.professorId = member.email;
        if (member.email === email) continue;
        if (!usuarios2.has(member.email)) usuarios2.set(member.email, usuario2(member.email));
        matriculas2.push({ turmaId: turma2.id, usuarioId: member.email, papel: papel(member.role), banido: member.banned });
      }
      exercicios2.push(...exList);
    }
    Object.assign(estado, {
      v: 4,
      usuarioId: email,
      usuarios: [...usuarios2.values()],
      matriculas: matriculas2,
      turmas: turmas2,
      exercicios: exercicios2,
      submissoes: [],
      tickets: [],
      avisos: [],
      avisoFechado: false,
      proximaSub: 1
    });
    if (options.profundidade !== "resumida") {
      await hydrateDeepDetails();
    }
    return true;
  }
  async function loadExerciseTeachingCases(exerciseId, signal) {
    const exercise = estado.exercicios.find((item2) => item2.id === exerciseId);
    if (!exercise || !/^\d+$/.test(exerciseId)) return exercise?.casos ?? [];
    const id = Number(exerciseId);
    const rawCases = await optional(`/exercises/${id}/teaching/cases`, signal);
    if (!rawCases) return exercise.casos;
    const teachingCases = await mapLimit(rawCases, 4, async (item2) => {
      const detail = await optional(`/exercises/${id}/teaching/cases/${item2.id}`, signal);
      const showInput = Boolean(detail?.show_input ?? item2.show_input);
      const showExpected = Boolean(detail?.show_expected_output ?? item2.show_expected_output);
      const showUser = Boolean(detail?.show_user_output ?? item2.show_user_output);
      const caso2 = casoDe(
        `case-${item2.id}`,
        detail?.input ?? "",
        detail?.output ?? "",
        detail?.cputime ?? item2.cputime ?? 3,
        showInput || showExpected || showUser,
        item2.id,
        {
          ...detail ?? item2,
          weight: detail?.weight ?? item2.weight ?? 1,
          show_input: showInput,
          show_expected_output: showExpected,
          show_user_output: showUser
        }
      );
      return item2.test_group ? { ...caso2, grupo: item2.test_group } : caso2;
    });
    exercise.casos = teachingCases;
    exercise.casosAbertos = teachingCases.some((item2) => item2.visivel);
    return teachingCases;
  }
  async function loadOfferingSubmissions(offeringId, limit = 20, signal) {
    const alvos = estado.exercicios.filter((ex2) => ex2.turmaId === offeringId && /^\d+$/.test(ex2.id));
    await mapLimit(alvos, 4, (ex2) => refreshExerciseSubmissions(ex2.id, limit, signal));
  }
  async function loadSubmissionById(id, signal) {
    const bundle = await api(`/submissions/${id}/bundle`, signal ? { signal } : {});
    const exercise = estado.exercicios.find((item2) => item2.id === String(bundle.exercise_id));
    if (!exercise) return null;
    const student = bundle.user_email_id ?? estado.usuarioId ?? "";
    if (student && !estado.usuarios.some((u) => u.id === student)) {
      estado.usuarios.push(usuario2(student));
    }
    const { submissao: submissao2, casos } = submissionFromBundle(exercise, bundle, student);
    exercise.casos = casos;
    const idx = estado.submissoes.findIndex((s) => s.id === submissao2.id);
    if (idx >= 0) estado.submissoes[idx] = submissao2;
    else estado.submissoes.unshift(submissao2);
    return submissao2;
  }
  async function hydrateDeepDetails() {
    if (deepInFlight) return deepInFlight;
    const email = estado.usuarioId;
    if (!email) return;
    deepInFlight = (async () => {
      const usuarios2 = new Map(estado.usuarios.map((u) => [u.id, u]));
      const submissoes2 = [];
      const resultados2 = await mapLimit(estado.exercicios, 4, async (exercise) => {
        if (!/^\d+$/.test(exercise.id)) return { exercise, bundle: [] };
        const bundle = await submissionBundle(Number(exercise.id), 20, 0);
        return { exercise, bundle };
      });
      for (const { exercise, bundle } of resultados2) {
        for (const item2 of bundle) {
          const student = item2.user_email_id ?? email;
          if (!usuarios2.has(student)) usuarios2.set(student, usuario2(student));
          const { submissao: submissao2, casos } = submissionFromBundle(exercise, item2, student);
          submissoes2.push(submissao2);
          const conhecidos = new Set(exercise.casos.map((caso2) => caso2.apiId ?? caso2.id));
          for (const caso2 of casos) {
            const chave = caso2.apiId ?? caso2.id;
            if (!conhecidos.has(chave)) {
              exercise.casos.push(caso2);
              conhecidos.add(chave);
            }
          }
        }
      }
      const proximo = submissoes2.reduce((max, item2) => Math.max(max, item2.id), 0) + 1;
      estado.usuarios = [...usuarios2.values()];
      estado.submissoes = submissoes2;
      estado.proximaSub = proximo;
      hidratacaoCompleta = true;
      window.dispatchEvent(new CustomEvent("rc:hidratacao", { detail: "completa" }));
    })().finally(() => {
      deepInFlight = null;
    });
    return deepInFlight;
  }
  async function addEnrollment(offeringId, email, role, banned = false) {
    await api(`/offerings/${offeringId}/enrollments`, {
      method: "POST",
      body: JSON.stringify({ email, role, banned })
    });
  }
  async function uploadSubmission(exerciseId, file) {
    await csrf();
    const body = new FormData();
    body.append("file", file);
    body.append("attempt", crypto.randomUUID());
    return api(`/exercises/${exerciseId}/submissions`, { method: "POST", body });
  }
  async function submissionItemBundle(id) {
    return api(`/submissions/${id}/bundle`);
  }
  async function submissionBundle(exerciseId, limit = 100, offset = 0, signal) {
    return await api(
      `/exercises/${exerciseId}/submission-bundle?limit=${limit}&offset=${offset}`,
      signal ? { signal } : {}
    );
  }
  async function refreshExerciseSubmissions(exerciseId, limit = 100, signal) {
    const exercise = estado.exercicios.find((item2) => item2.id === exerciseId);
    if (!exercise || !/^\d+$/.test(exerciseId)) return;
    const bundle = await submissionBundle(Number(exerciseId), limit, 0, signal);
    const novas = [];
    for (const item2 of bundle) {
      const student = item2.user_email_id ?? estado.usuarioId ?? "";
      if (student && !estado.usuarios.some((u) => u.id === student)) {
        estado.usuarios.push({ id: student, nome: student, email: student, nusp: "", universidade: "", tipo: "aluno" });
      }
      const { submissao: submissao2, casos } = submissionFromBundle(exercise, item2, student);
      novas.push(submissao2);
      const conhecidos = new Set(exercise.casos.map((caso2) => caso2.apiId ?? caso2.id));
      for (const caso2 of casos) {
        const chave = caso2.apiId ?? caso2.id;
        if (!conhecidos.has(chave)) {
          exercise.casos.push(caso2);
          conhecidos.add(chave);
        }
      }
    }
    estado.submissoes = [
      ...novas,
      ...estado.submissoes.filter((s) => s.exercicioId !== exerciseId)
    ];
  }
  async function loadSubmissionPage(exerciseId, offset, limit = 20) {
    const exercise = estado.exercicios.find((item2) => item2.id === exerciseId);
    if (!exercise || !/^\d+$/.test(exerciseId)) return 0;
    const bundle = await submissionBundle(Number(exerciseId), limit, offset);
    for (const item2 of bundle) {
      const student = item2.user_email_id ?? estado.usuarioId ?? "";
      if (student && !estado.usuarios.some((u) => u.id === student)) {
        estado.usuarios.push({ id: student, nome: student, email: student, nusp: "", universidade: "", tipo: "aluno" });
      }
      if (estado.submissoes.some((s) => s.id === item2.id)) continue;
      const { submissao: submissao2, casos } = submissionFromBundle(exercise, item2, student);
      estado.submissoes.push(submissao2);
      exercise.casos = casos;
    }
    return bundle.length;
  }
  async function offeringFormats(offeringId) {
    return api(`/offerings/${offeringId}/teaching/formats`);
  }
  async function saveExercise(exerciseId, offeringId, payload) {
    const path = exerciseId === null ? `/offerings/${offeringId}/exercises` : `/exercises/${exerciseId}`;
    return api(path, {
      method: exerciseId === null ? "POST" : "PATCH",
      body: JSON.stringify({ type: 0, show_before_opening: false, public: false, ...payload })
    });
  }
  async function updateCase(exerciseId, caseId, payload) {
    await api(`/exercises/${exerciseId}/teaching/cases/${caseId}`, {
      method: "PATCH",
      body: JSON.stringify(payload)
    });
  }
  async function createCases(exerciseId, cases) {
    const data = await api(`/exercises/${exerciseId}/teaching/cases`, {
      method: "POST",
      body: JSON.stringify({ cases })
    });
    return data.ids;
  }
  async function deleteCase(exerciseId, caseId) {
    await api(`/exercises/${exerciseId}/teaching/cases/${caseId}`, { method: "DELETE" });
  }
  async function startReference(exerciseId, file) {
    await csrf();
    const body = new FormData();
    body.append("file", file);
    return api(`/exercises/${exerciseId}/teaching/reference-runs`, { method: "POST", body });
  }
  async function referenceRun(exerciseId, runId) {
    return api(`/exercises/${exerciseId}/teaching/reference-runs/${runId}`);
  }
  async function requeueSubmission(id) {
    await api(`/submissions/${id}/teaching/requeue`, { method: "POST" });
  }
  async function regradeExercise(id) {
    await api(`/exercises/${id}/teaching/jobs`, {
      method: "POST",
      body: JSON.stringify({ kind: "regrade" })
    });
  }
  async function addComment(id, text) {
    await api(`/submissions/${id}/comments`, {
      method: "POST",
      body: JSON.stringify({ text })
    });
  }
  async function catalog() {
    return api("/teaching/catalog");
  }
  async function createOffering(payload) {
    return api("/teaching/offerings", { method: "POST", body: JSON.stringify(payload) });
  }

  // src/ui.ts
  function h(tag, props, ...children) {
    const el = document.createElement(tag);
    if (props) {
      for (const [k, v] of Object.entries(props)) {
        if (v == null || v === false) continue;
        if (k === "class") el.className = String(v);
        else if (k === "style") el.setAttribute("style", String(v));
        else if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2).toLowerCase(), v);
        else if (v === true) el.setAttribute(k, "");
        else if (k === "value" && "value" in el) el.value = String(v);
        else el.setAttribute(k, String(v));
      }
    }
    append(el, children);
    return el;
  }
  function append(el, children) {
    for (const c of children) {
      if (c == null || c === false) continue;
      if (Array.isArray(c)) append(el, c);
      else el.appendChild(c instanceof Node ? c : document.createTextNode(String(c)));
    }
  }
  var ICONS = {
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
    play: '<path d="M8 5v14l11-7z"/>'
  };
  function icon(name, size = 16) {
    const s = h("span", { class: "ico", "aria-hidden": "true", style: `display:inline-flex;width:${size}px;height:${size}px;flex:0 0 ${size}px` });
    s.innerHTML = `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${ICONS[name] ?? ""}</svg>`;
    return s;
  }
  function btn(rotulo2, onclick, opts = {}) {
    return h("button", {
      type: opts.type ?? "button",
      class: `btn ${opts.tipo ?? ""} ${opts.cls ?? ""}`.trim(),
      onclick,
      title: opts.titulo,
      "aria-label": typeof rotulo2 === "string" ? void 0 : opts.titulo,
      disabled: opts.disabled
    }, opts.ico ? icon(opts.ico) : null, rotulo2);
  }
  function linkBtn(rotulo2, href, opts = {}) {
    return h("a", { href, class: `btn ${opts.tipo ?? ""} ${opts.cls ?? ""}`.trim() }, opts.ico ? icon(opts.ico) : null, rotulo2);
  }
  var pill = (texto2, tom = "", comPonto = false) => h("span", { class: `pill ${tom}`.trim() }, comPonto ? h("span", { class: "dot", "aria-hidden": "true" }) : null, texto2);
  function msg(tipo, corpo, onFechar) {
    const ico = { info: "info", ok: "check", warn: "alert", err: "alert" }[tipo];
    const cor = { info: "var(--info-text)", ok: "var(--ok-text)", warn: "var(--warn-text)", err: "var(--err-text)" }[tipo];
    return h(
      "div",
      { class: `msg ${tipo === "info" ? "" : tipo}`.trim(), role: tipo === "err" ? "alert" : "status" },
      h("span", { class: "msg-ico", style: `color:${cor}` }, icon(ico, 18)),
      h("div", { class: "msg-body" }, corpo),
      onFechar ? btn(icon("x", 14), onFechar, { tipo: "flat", titulo: "Dispensar aviso" }) : null
    );
  }
  function card(titulo, corpo, acoes, pad = true) {
    return h(
      "section",
      { class: "card" },
      titulo != null ? h("div", { class: "card-head" }, h("h2", null, titulo), acoes) : null,
      pad ? h("div", { class: "card-pad" }, corpo) : corpo
    );
  }
  function campo(o) {
    const input = h("input", {
      id: o.id,
      class: "input",
      type: o.tipo ?? "text",
      value: o.valor ?? "",
      placeholder: o.placeholder,
      autocomplete: o.autocomplete,
      required: o.obrigatorio,
      "aria-invalid": o.erro ? "true" : void 0,
      "aria-describedby": o.dica || o.erro ? `${o.id}-d` : void 0
    });
    const raiz = h(
      "div",
      { class: "field" },
      h("label", { for: o.id }, o.rotulo),
      input,
      o.erro ? h("span", { id: `${o.id}-d`, class: "error" }, o.erro) : o.dica ? h("span", { id: `${o.id}-d`, class: "hint" }, o.dica) : null
    );
    return { raiz, input };
  }
  function seletor(id, rotulo2, opcoes, valor) {
    const sel = h("select", { id, class: "input" }, opcoes.map(([v, t]) => h("option", { value: v, selected: v === valor }, t)));
    return { raiz: h("div", { class: "field" }, h("label", { for: id }, rotulo2), sel), sel };
  }
  function check(rotulo2, marcado, onchange) {
    const input = h("input", { type: "checkbox", checked: marcado, onchange: () => onchange?.(input.checked) });
    input.checked = marcado;
    return { raiz: h("label", { class: "check" }, input, rotulo2), input };
  }
  function tabela(cols, linhas, vazio = "Nada para mostrar.", rodape) {
    return h(
      "div",
      { class: "table" },
      h("div", { class: "t-head", role: "row" }, cols.map((c) => h("span", { class: `${c.cls} ${c.align === "right" ? "right" : c.align === "center" ? "center" : ""}`.trim(), role: "columnheader", title: c.titulo }, c.rotulo))),
      linhas.length ? linhas : h("div", { class: "empty" }, vazio),
      rodape ? h("div", { class: "table-foot" }, rodape) : null
    );
  }
  var celula = (cls, conteudo, align) => h("span", { class: `${cls} ${align === "right" ? "right" : align === "center" ? "center" : ""}`.trim(), role: "cell" }, conteudo);
  function dialogo(titulo, corpo, acoes, opts = {}) {
    const dlg = h("dialog", { "aria-labelledby": "dlg-t" });
    const fechar = () => {
      dlg.close();
      dlg.remove();
      opts.onFechar?.();
    };
    dlg.addEventListener("cancel", () => setTimeout(() => dlg.remove(), 0));
    append(dlg, [h("div", { class: "dlg-head", id: "dlg-t" }, titulo), h("div", { class: "dlg-body" }, corpo), h("div", { class: "dlg-foot" }, acoes(fechar))]);
    document.body.appendChild(dlg);
    dlg.showModal();
  }
  function confirmar(titulo, texto2, rotuloOk, aoConfirmar, perigo = false) {
    dialogo(titulo, h("p", null, texto2), (fechar) => [
      btn("Cancelar", fechar),
      btn(rotuloOk, () => {
        fechar();
        aoConfirmar();
      }, { tipo: perigo ? "danger" : "primary" })
    ]);
  }
  function toast(texto2) {
    let caixa = document.getElementById("toasts");
    if (!caixa) {
      caixa = h("div", { id: "toasts", class: "toasts", role: "status", "aria-live": "polite" });
      document.body.appendChild(caixa);
    }
    const t = h("div", { class: "toast" }, texto2);
    caixa.appendChild(t);
    setTimeout(() => t.remove(), 3200);
  }
  function markdown(src) {
    const raiz = h("div", { class: "desc" });
    const inline = (t) => t.split(/(`[^`]+`|\*\*[^*]+\*\*)/g).filter(Boolean).map((p) => p.startsWith("`") ? h("code", { class: "code", style: "padding:1px 5px" }, p.slice(1, -1)) : p.startsWith("**") ? h("strong", null, p.slice(2, -2)) : p);
    const linhas = src.split("\n");
    let i = 0;
    while (i < linhas.length) {
      const l = linhas[i] ?? "";
      if (l.startsWith("```")) {
        const bloco = [];
        i++;
        while (i < linhas.length && !(linhas[i] ?? "").startsWith("```")) {
          bloco.push(linhas[i] ?? "");
          i++;
        }
        i++;
        raiz.appendChild(h("pre", { class: "code" }, bloco.join("\n")));
      } else if (l.startsWith("## ")) {
        raiz.appendChild(h("h3", null, l.slice(3)));
        i++;
      } else if (l.startsWith("- ")) {
        const itens = [];
        while (i < linhas.length && (linhas[i] ?? "").startsWith("- ")) {
          itens.push(h("li", null, inline((linhas[i] ?? "").slice(2))));
          i++;
        }
        raiz.appendChild(h("ul", null, itens));
      } else if (l.trim() === "") i++;
      else {
        const par = [];
        while (i < linhas.length && (linhas[i] ?? "").trim() !== "" && !(linhas[i] ?? "").startsWith("```") && !(linhas[i] ?? "").startsWith("- ") && !(linhas[i] ?? "").startsWith("## ")) {
          par.push(linhas[i] ?? "");
          i++;
        }
        raiz.appendChild(h("p", null, inline(par.join(" "))));
      }
    }
    return raiz;
  }
  function esqueleto(rotulo2, conteudo) {
    return h(
      "div",
      { class: "skeleton-region", role: "status", "aria-live": "polite", "aria-busy": "true" },
      h("span", { class: "sr-only" }, rotulo2),
      conteudo
    );
  }
  var esqueletoLinha = (largura = "100%", classe = "skeleton-line") => h("div", { class: `skeleton ${classe}`.trim(), "aria-hidden": "true", style: `width:${largura}` });
  function esqueletoTexto(linhas = 3) {
    return h("div", { class: "skeleton-region" }, Array.from({ length: linhas }, (_, i) => esqueletoLinha(i === linhas - 1 ? "62%" : i === 0 ? "92%" : "78%")));
  }
  function esqueletoTabela(linhas = 5, colunas = 4) {
    const celulas = () => Array.from({ length: colunas }, (_, i) => esqueletoLinha(i === 0 ? "72%" : "48%"));
    return h(
      "div",
      { class: "skeleton-table", "aria-hidden": "true" },
      h("div", { class: "skeleton-table-row head" }, celulas()),
      Array.from({ length: linhas }, () => h("div", { class: "skeleton-table-row" }, celulas()))
    );
  }
  function esqueletoCards(quantidade = 3, classe = "skeleton-card") {
    return h(
      "div",
      { class: "skeleton-grid", "aria-hidden": "true" },
      Array.from({ length: quantidade }, () => esqueletoLinha("100%", classe))
    );
  }

  // src/pages/auth.ts
  function cartao(titulo, subtitulo, corpo) {
    return h("div", { class: "auth-wrap" }, h(
      "div",
      { class: "auth-card" },
      h(
        "div",
        { class: "titlebar" },
        h("img", { src: "assets/mecha-runcodes-icon.svg", alt: "", "aria-hidden": "true", class: "brand-logo", width: "16", height: "16", style: "border-radius:3px" }),
        `${titulo} \u2014 mecha.run.codes`
      ),
      h(
        "div",
        { class: "auth-body" },
        h(
          "div",
          { class: "col", style: "align-items:center;text-align:center;gap:6px" },
          h("img", { src: "assets/mecha-runcodes-icon.svg", alt: "mecha.run.codes", class: "brand-logo", width: "64", height: "64", style: "border-radius:14px" }),
          h("h1", { id: "titulo", tabindex: "-1" }, titulo),
          h("span", { class: "muted" }, subtitulo)
        ),
        ...corpo
      )
    ));
  }
  function erroDaApi(erro2, padrao) {
    const status = typeof erro2 === "object" && erro2 !== null && "status" in erro2 ? Number(erro2.status ?? 0) : 0;
    if (status === 401) return "A sess\xE3o expirou. Entre novamente para continuar.";
    const texto2 = erro2 instanceof Error ? erro2.message.trim() : "";
    return texto2 && texto2 !== "Failed to fetch" ? texto2 : padrao;
  }
  async function oferecerGoogle(destino) {
    try {
      const config = await sessionConfig();
      if (config.google_enabled !== true) return;
      destino.replaceChildren(
        h("a", { class: "btn lg block", href: "/api/v1/session/google" }, "Entrar com Google"),
        h("span", { class: "small muted" }, "Use a conta Google institucional cadastrada pela equipe.")
      );
    } catch {
    }
  }
  rota("/entrar", () => {
    const email = campo({ id: "email", rotulo: "E-mail", tipo: "email", placeholder: "voce@exemplo.com", autocomplete: "username" });
    const senha = campo({ id: "senha", rotulo: "Senha", tipo: "password", placeholder: "\u2022\u2022\u2022\u2022\u2022\u2022\u2022\u2022", autocomplete: "current-password" });
    const erro2 = h("div");
    const google = h("div", { class: "col", style: "gap:8px" });
    void oferecerGoogle(google);
    const enviar3 = (e) => {
      e.preventDefault();
      const overlay = h(
        "div",
        { class: "loading-overlay", role: "status", "aria-busy": "true" },
        h("span", { class: "sr-only" }, "Carregando sua turma\u2026"),
        h(
          "div",
          { class: "page" },
          h("div", { class: "skeleton skeleton-title", "aria-hidden": "true" }),
          h("div", { class: "skeleton skeleton-subtitle", "aria-hidden": "true" }),
          esqueletoCards(2),
          esqueletoTabela(4, 3)
        )
      );
      void (async () => {
        const m = email.input.value.trim().toLowerCase();
        if (!m) {
          erro2.replaceChildren(msg("err", "Informe o e-mail para entrar."));
          email.input.focus();
          return;
        }
        if (!senha.input.value) {
          erro2.replaceChildren(msg("err", "Informe a senha."));
          senha.input.focus();
          return;
        }
        erro2.replaceChildren(msg("info", "Entrando\u2026"));
        try {
          mark("login:start");
          mark("login:auth:start");
          await loginReal(m, senha.input.value);
          mark("login:auth:end");
          measure("login:authenticate", "login:auth:start", "login:auth:end");
          document.body.appendChild(overlay);
          mark("login:hydrate:start");
          if (!await hydrateReal({ profundidade: "resumida" })) throw new Error("A sess\xE3o n\xE3o foi reconhecida.");
          mark("login:hydrate:end");
          measure("login:hydrate", "login:hydrate:start", "login:hydrate:end");
          measure("login:total", "login:start", "login:hydrate:end");
          ir("/");
          window.setTimeout(() => {
            mark("login:deep:start");
            void hydrateDeepDetails().then(() => {
              mark("login:deep:end");
              measure("login:deep", "login:deep:start", "login:deep:end");
            }).catch(() => {
            });
          }, 0);
        } catch (error) {
          overlay.remove();
          erro2.replaceChildren(msg("err", erroDaApi(error, "N\xE3o foi poss\xEDvel entrar.")));
        } finally {
          overlay.remove();
        }
      })();
    };
    return { titulo: "Entrar", isolada: true, corpo: cartao("Entrar no mecha.run.codes", "Acesso \xE0 instala\xE7\xE3o do piloto", [
      h(
        "form",
        { class: "col", onsubmit: enviar3, novalidate: true },
        erro2,
        email.raiz,
        senha.raiz,
        btn("Entrar", void 0, { tipo: "primary", cls: "lg block", type: "submit" })
      ),
      h("div", { style: "text-align:center" }, h("a", { href: "#/recuperar" }, "Esqueci minha senha")),
      google,
      msg("info", "As contas s\xE3o criadas pelo respons\xE1vel da instala\xE7\xE3o. A recupera\xE7\xE3o por e-mail depende de SMTP configurado; sem SMTP, pe\xE7a ao respons\xE1vel para definir a senha.")
    ]) };
  });
  rota("/cadastro", () => ({ titulo: "Criar conta", isolada: true, corpo: cartao("Criar conta", "Instala\xE7\xE3o do piloto", [msg("info", "Nesta instala\xE7\xE3o as contas s\xE3o criadas pelo respons\xE1vel com o comando create_account. Pe\xE7a as credenciais a ele.")]) }));
  rota("/confirmar/:id", () => ({ titulo: "Confirmar conta", isolada: true, corpo: cartao("Confirmar conta", "Instala\xE7\xE3o do piloto", [msg("info", "A confirma\xE7\xE3o \xE9 feita pelo respons\xE1vel da instala\xE7\xE3o."), h("a", { href: "#/entrar" }, "Voltar para entrar")]) }));
  rota("/recuperar", () => {
    const email = campo({ id: "recuperar-email", rotulo: "E-mail cadastrado", tipo: "email", placeholder: "voce@exemplo.com", autocomplete: "username" });
    const saida = h("div");
    const enviar3 = (e) => {
      e.preventDefault();
      void (async () => {
        const valor = email.input.value.trim().toLowerCase();
        if (!valor) {
          saida.replaceChildren(msg("err", "Informe o e-mail da conta."));
          email.input.focus();
          return;
        }
        saida.replaceChildren(msg("info", "Enviando a solicita\xE7\xE3o\u2026"));
        try {
          await api("/session/recovery", { method: "POST", body: JSON.stringify({ email: valor }) });
          saida.replaceChildren(msg("ok", "Se existir uma conta com este e-mail, enviamos as instru\xE7\xF5es de redefini\xE7\xE3o. Confira a caixa de entrada e o spam."));
        } catch (error) {
          saida.replaceChildren(msg("err", erroDaApi(error, "N\xE3o foi poss\xEDvel enviar o e-mail agora. Sem SMTP configurado no piloto, pe\xE7a ao respons\xE1vel da instala\xE7\xE3o para redefinir a senha.")));
        }
      })();
    };
    return { titulo: "Recuperar senha", isolada: true, corpo: cartao("Recuperar senha", "Enviaremos um link de uso \xFAnico", [
      h(
        "form",
        { class: "col", onsubmit: enviar3, novalidate: true },
        saida,
        email.raiz,
        btn("Enviar instru\xE7\xF5es", void 0, { tipo: "primary", cls: "lg block", type: "submit" })
      ),
      msg("warn", "Pend\xEAncia do piloto: o envio real de e-mail (SMTP) ainda n\xE3o foi validado. Se a mensagem n\xE3o chegar, o respons\xE1vel da instala\xE7\xE3o redefine a senha pelo servidor."),
      h("div", { style: "text-align:center" }, h("a", { href: "#/entrar" }, "Voltar para entrar"))
    ]) };
  });
  function parametroDoHash(nome) {
    const bruto = location.hash.replace(/^#/, "");
    const inicio = bruto.indexOf("?");
    if (inicio < 0) return "";
    return new URLSearchParams(bruto.slice(inicio + 1)).get(nome) ?? "";
  }
  rota("/redefinir", () => {
    const uid = parametroDoHash("uid");
    const token2 = parametroDoHash("token");
    if (!uid || !token2) {
      return { titulo: "Redefinir senha", isolada: true, corpo: cartao("Redefinir senha", "Link incompleto", [
        msg("warn", "Este endere\xE7o n\xE3o traz o identificador e o token do link. Abra o link enviado por e-mail ou solicite uma nova recupera\xE7\xE3o."),
        linkBtn("Solicitar novo link", "#/recuperar", { tipo: "primary" }),
        h("div", { style: "text-align:center" }, h("a", { href: "#/entrar" }, "Voltar para entrar"))
      ]) };
    }
    const nova = campo({ id: "redefinir-nova", rotulo: "Nova senha", tipo: "password", autocomplete: "new-password", dica: "M\xEDnimo de 8 caracteres, sem ser s\xF3 n\xFAmeros." });
    const confirma = campo({ id: "redefinir-confirma", rotulo: "Confirme a nova senha", tipo: "password", autocomplete: "new-password" });
    const saida = h("div");
    const enviar3 = (e) => {
      e.preventDefault();
      void (async () => {
        if (nova.input.value.length < 8) {
          saida.replaceChildren(msg("err", "A nova senha precisa de pelo menos 8 caracteres."));
          nova.input.focus();
          return;
        }
        if (nova.input.value !== confirma.input.value) {
          saida.replaceChildren(msg("err", "As duas senhas n\xE3o coincidem."));
          confirma.input.focus();
          return;
        }
        saida.replaceChildren(msg("info", "Alterando a senha\u2026"));
        try {
          await api("/session/reset", {
            method: "POST",
            body: JSON.stringify({ uid, token: token2, new_password1: nova.input.value, new_password2: confirma.input.value })
          });
          nova.input.value = "";
          confirma.input.value = "";
          saida.replaceChildren(msg("ok", "Senha redefinida. Entre com a nova senha."), linkBtn("Ir para entrar", "#/entrar", { tipo: "primary" }));
        } catch (error) {
          saida.replaceChildren(msg("err", erroDaApi(error, "O link \xE9 inv\xE1lido ou expirou. Solicite uma nova recupera\xE7\xE3o.")));
        }
      })();
    };
    return { titulo: "Redefinir senha", isolada: true, corpo: cartao("Redefinir senha", "Link de uso \xFAnico", [
      h(
        "form",
        { class: "col", onsubmit: enviar3, novalidate: true },
        saida,
        nova.raiz,
        confirma.raiz,
        btn("Alterar senha", void 0, { tipo: "primary", cls: "lg block", type: "submit" })
      ),
      msg("warn", "O envio real do link por e-mail ainda n\xE3o foi validado no piloto."),
      h("div", { style: "text-align:center" }, h("a", { href: "#/entrar" }, "Voltar para entrar"))
    ]) };
  });

  // src/pages/stage10.ts
  var ESCOPOS = [
    ["read", "Leitura (read)"],
    ["drafts:write", "Criar e editar rascunhos (drafts:write)"],
    ["validate", "Validar solu\xE7\xE3o de refer\xEAncia (validate)"],
    ["publish", "Publicar listas e aprovar planos (publish)"]
  ];
  function hashParams() {
    const raw = location.hash.includes("?") ? location.hash.slice(location.hash.indexOf("?") + 1) : "";
    return new URLSearchParams(raw);
  }
  function cartaoTokensPessoais() {
    const lista = h("div", { class: "col" }, esqueleto("Carregando tokens\u2026", esqueletoTabela(2, 4)));
    const recemCriado = h("div");
    const erro2 = h("div");
    const nome = campo({ id: "token-nome", rotulo: "Nome do token", placeholder: "Ex.: Notebook CLI ou MCP local", obrigatorio: true });
    const selecionados = /* @__PURE__ */ new Set(["read", "drafts:write", "validate"]);
    const caixas = ESCOPOS.map(([escopo, rotulo2]) => check(rotulo2, selecionados.has(escopo), (marcado) => {
      if (marcado) selecionados.add(escopo);
      else selecionados.delete(escopo);
    }).raiz);
    const criarBtn = btn("Gerar token pessoal", () => criar(), { tipo: "primary", ico: "plus" });
    async function recarregar() {
      try {
        const tokens = await api("/auth/tokens");
        if (!tokens.length) {
          lista.replaceChildren(h("div", { class: "empty" }, h("span", null, "Nenhum token pessoal criado ainda.")));
          return;
        }
        lista.replaceChildren(tabela(
          [
            { rotulo: "Token", cls: "c" },
            { rotulo: "Escopos", cls: "c-lg" },
            { rotulo: "Estado", cls: "c-sm" },
            { rotulo: "", cls: "c-sm", align: "right" }
          ],
          tokens.map((t) => h(
            "div",
            { class: "t-row" },
            celula("c stack", [
              h("span", { class: "bold" }, t.name),
              h("span", { class: "small muted mono" }, `${t.prefix}\u2026 \xB7 criado ${dataHora(t.created_at)}${t.last_used_at ? ` \xB7 usado ${dataHora(t.last_used_at)}` : ""}`)
            ]),
            celula("c-lg", h("span", { class: "small mono" }, t.scopes.join(", "))),
            celula("c-sm", t.active ? pill("Ativo", "ok", true) : pill(t.revoked_at ? "Revogado" : "Expirado", "err")),
            celula("c-sm right", t.active ? btn("Revogar", () => confirmar("Revogar token pessoal", `O token \u201C${t.name}\u201D (${t.prefix}\u2026) perder\xE1 o acesso imediatamente.`, "Revogar", () => {
              void api(`/auth/tokens/${t.id}`, { method: "DELETE" }).then(() => {
                toast("Token revogado");
                return recarregar();
              }).catch((error) => toast(error instanceof Error ? error.message : "Falha ao revogar token."));
            }, true), { cls: "danger" }) : null)
          ))
        ));
      } catch (error) {
        lista.replaceChildren(msg("err", error instanceof Error ? error.message : "N\xE3o foi poss\xEDvel carregar os tokens pessoais."));
      }
    }
    function criar() {
      erro2.replaceChildren();
      const rotulo2 = nome.input.value.trim();
      if (!rotulo2) {
        erro2.replaceChildren(msg("err", "Informe um nome para identificar o token."));
        return;
      }
      if (!selecionados.size) {
        erro2.replaceChildren(msg("err", "Selecione ao menos um escopo."));
        return;
      }
      criarBtn.disabled = true;
      void (async () => {
        try {
          const criado = await api("/auth/tokens", {
            method: "POST",
            body: JSON.stringify({ name: rotulo2, scopes: [...selecionados] })
          });
          nome.input.value = "";
          recemCriado.replaceChildren(msg("ok", h(
            "div",
            { class: "col" },
            h("strong", null, "Token criado \u2014 copie agora, ele n\xE3o ser\xE1 exibido novamente:"),
            h(
              "div",
              { class: "row" },
              h("code", { class: "mono", style: "word-break:break-all" }, criado.token),
              btn("Copiar", () => {
                void navigator.clipboard?.writeText(criado.token);
                toast("Token copiado");
              }, { ico: "copy" })
            )
          )));
          toast("Token pessoal criado");
          await recarregar();
        } catch (error) {
          erro2.replaceChildren(msg("err", error instanceof Error ? error.message : "N\xE3o foi poss\xEDvel criar o token."));
        } finally {
          criarBtn.disabled = false;
        }
      })();
    }
    void recarregar();
    return card("Tokens pessoais (CLI e MCP)", h(
      "div",
      { class: "col" },
      h("p", { class: "small muted" }, "Use tokens pessoais revog\xE1veis na CLI (`RUNCODES_TOKEN`) ou no servidor MCP. Cada requisi\xE7\xE3o continua validando suas matr\xEDculas e permiss\xF5es atuais."),
      recemCriado,
      erro2,
      nome.raiz,
      h("div", { class: "col", style: "gap:6px" }, h("span", { class: "label" }, "Escopos"), ...caixas),
      h("div", { class: "row" }, criarBtn),
      lista
    ));
  }
  rota("/autorizar-cli", () => {
    const params = hashParams();
    const codeChallenge = params.get("code_challenge") ?? "";
    const redirectUri = params.get("redirect_uri") ?? "";
    const state = params.get("state") ?? "";
    const label = params.get("label") ?? "runcodes CLI";
    const scopes = (params.get("scopes") ?? "read,drafts:write,validate").split(",").map((s) => s.trim()).filter(Boolean);
    const saida = h("div");
    if (!codeChallenge || !redirectUri) {
      return {
        titulo: "Autorizar CLI",
        estreita: true,
        corpo: card("Pedido inv\xE1lido", h(
          "div",
          { class: "col" },
          msg("err", "Faltam par\xE2metros PKCE (`code_challenge` e `redirect_uri`) neste link."),
          linkBtn("Voltar ao in\xEDcio", "#/")
        ))
      };
    }
    const autorizar = btn("Autorizar e voltar para a CLI", () => {
      autorizar.disabled = true;
      saida.replaceChildren(msg("info", "Gerando c\xF3digo de uso \xFAnico\u2026"));
      void (async () => {
        try {
          const res = await api("/auth/cli/authorize", {
            method: "POST",
            body: JSON.stringify({
              code_challenge: codeChallenge,
              code_challenge_method: "S256",
              redirect_uri: redirectUri,
              label,
              scopes
            })
          });
          const destino = new URL(res.redirect_uri);
          destino.searchParams.set("code", res.code);
          if (state) destino.searchParams.set("state", state);
          saida.replaceChildren(msg("ok", "Autorizado! Redirecionando para a CLI local\u2026"));
          location.assign(destino.toString());
        } catch (error) {
          saida.replaceChildren(msg("err", error instanceof Error ? error.message : "N\xE3o foi poss\xEDvel autorizar a CLI."));
          autorizar.disabled = false;
        }
      })();
    }, { tipo: "primary" });
    return {
      titulo: "Autorizar acesso da CLI",
      sub: usuarioAtual()?.email,
      estreita: true,
      corpo: card(
        "Confirmar login da CLI",
        h(
          "div",
          { class: "col" },
          h("p", null, `O aplicativo \u201C${label}\u201D pediu acesso \xE0 sua conta (${usuarioAtual()?.email}) com os escopos abaixo:`),
          h("div", { class: "row" }, scopes.map((s) => pill(s, "info"))),
          h("p", { class: "small muted" }, `Retorno local: ${redirectUri}. Voc\xEA poder\xE1 revogar este token a qualquer momento em Meu perfil.`),
          saida,
          h("div", { class: "row" }, autorizar, linkBtn("Cancelar", "#/"))
        )
      )
    };
  });
  rota("/planos/:id", ({ id }) => {
    const planId = id ?? "";
    const area = h("div", { class: "col" }, esqueleto("Carregando plano\u2026", esqueletoTabela(3, 3)));
    async function carregar7() {
      try {
        const plano = await api(`/action-plans/${planId}`);
        const itens = plano.summary.items ?? [];
        const estadoPill = plano.status === "pending" ? pill("Pendente de aprova\xE7\xE3o", "warn") : plano.status === "executed" ? pill("Executado", "ok", true) : pill(plano.status === "expired" ? "Expirado" : "Invalidado", "err");
        const erro2 = h("div");
        let aprovar = null;
        if (plano.status === "pending") {
          const botaoAprovar = btn("Aprovar e publicar lista", () => {
            botaoAprovar.disabled = true;
            erro2.replaceChildren(msg("info", "Executando plano\u2026"));
            void (async () => {
              try {
                await api(`/action-plans/${planId}/approve`, { method: "POST", body: JSON.stringify({}) });
                await hydrateReal();
                toast("Plano aprovado e lista publicada");
                await carregar7();
              } catch (error) {
                erro2.replaceChildren(msg("err", error instanceof Error ? error.message : "N\xE3o foi poss\xEDvel aprovar o plano."));
                botaoAprovar.disabled = false;
              }
            })();
          }, { tipo: "primary" });
          aprovar = botaoAprovar;
        }
        area.replaceChildren(card(`Plano de publica\xE7\xE3o \xB7 ${plano.summary.title ?? `#${plano.target_id}`}`, h(
          "div",
          { class: "col" },
          h("div", { class: "row" }, estadoPill, h("span", { class: "small muted" }, `Preparado por ${plano.created_by} \xB7 expira em ${dataHora(plano.expires_at)}`)),
          plano.summary.open_date && plano.summary.deadline ? msg("info", `As datas ser\xE3o aplicadas a ${itens.length} exerc\xEDcio(s): abertura ${dataHora(plano.summary.open_date)} \xB7 prazo ${dataHora(plano.summary.deadline)}.`) : null,
          itens.length ? tabela(
            [{ rotulo: "#", cls: "c-sm" }, { rotulo: "Exerc\xEDcio", cls: "c" }],
            itens.map((it) => h("div", { class: "t-row" }, celula("c-sm mono", String(it.position)), celula("c bold", `${it.title} (#${it.exercise_id})`)))
          ) : null,
          plano.executed_at ? msg("ok", `Aprovado por ${plano.approved_by} em ${dataHora(plano.executed_at)}.`) : null,
          erro2,
          h("div", { class: "row" }, aprovar, btn("Abrir turma", () => ir(`/turma/${plano.offering_id}/listas`)))
        )));
      } catch (error) {
        area.replaceChildren(msg("err", error instanceof Error ? error.message : "Plano n\xE3o encontrado ou sem permiss\xE3o."));
      }
    }
    void carregar7();
    return { titulo: "Revis\xE3o e aprova\xE7\xE3o de plano", estreita: true, corpo: area };
  });

  // src/pages/perfil.ts
  function mensagemDeErro(erro2, padrao) {
    const status = typeof erro2 === "object" && erro2 !== null && "status" in erro2 ? Number(erro2.status ?? 0) : 0;
    if (status === 401) return "A sess\xE3o expirou. Entre novamente para continuar.";
    if (status === 404) return "O cadastro desta conta n\xE3o est\xE1 confirmado. Fale com a administra\xE7\xE3o.";
    const texto2 = erro2 instanceof Error ? erro2.message.trim() : "";
    return texto2 && texto2 !== "Failed to fetch" ? texto2 : padrao;
  }
  function atualizarCache(perfil) {
    const usuario3 = usuarioAtual();
    if (!usuario3) return;
    usuario3.nome = perfil.name;
    usuario3.email = perfil.email;
    usuario3.nusp = perfil.identifier;
    usuario3.universidade = perfil.university?.abbreviation ?? "";
  }
  function formDados(perfil) {
    const nome = campo({ id: "perfil-nome", rotulo: "Nome", valor: perfil.name, autocomplete: "name", obrigatorio: true });
    const email = campo({
      id: "perfil-email",
      rotulo: "E-mail",
      tipo: "email",
      valor: perfil.email,
      autocomplete: "email",
      obrigatorio: true,
      dica: "Voc\xEA pode alterar seu e-mail de acesso diretamente aqui; seu hist\xF3rico \xE9 mantido."
    });
    const senhaEmail = campo({
      id: "perfil-email-senha",
      rotulo: "Senha atual (para confirmar troca de e-mail)",
      tipo: "password",
      autocomplete: "current-password",
      dica: "Por seguran\xE7a, confirme sua senha atual ao alterar o e-mail."
    });
    const blocoSenhaEmail = h("div", { class: "col", style: "display:none" }, senhaEmail.raiz);
    const emailMudou = () => email.input.value.trim().toLowerCase() !== perfil.email.toLowerCase();
    const sincronizarConfirmacao = () => {
      const mudou = emailMudou();
      blocoSenhaEmail.style.display = mudou ? "" : "none";
      senhaEmail.input.required = mudou;
      if (!mudou) senhaEmail.input.value = "";
    };
    email.input.addEventListener("input", sincronizarConfirmacao);
    const identificador = campo({
      id: "perfil-identificador",
      rotulo: perfil.identifier_label,
      valor: perfil.identifier,
      dica: "Identificador acad\xEAmico; deixe vazio se a institui\xE7\xE3o n\xE3o usar."
    });
    const saida = h("div");
    const instituicao = perfil.university ? `${perfil.university.abbreviation} \xB7 ${perfil.university.name}` : "N\xE3o informada";
    const salvar2 = (e) => {
      e.preventDefault();
      void (async () => {
        const valorNome = nome.input.value.trim();
        const valorEmail = email.input.value.trim().toLowerCase();
        const valorIdentificador = identificador.input.value.trim();
        const trocouEmail = valorEmail !== perfil.email.toLowerCase();
        const trocouDados = valorNome !== perfil.name || valorIdentificador !== perfil.identifier;
        if (!valorNome) {
          saida.replaceChildren(msg("err", "Informe o nome."));
          nome.input.focus();
          return;
        }
        if (!valorEmail || !valorEmail.includes("@")) {
          saida.replaceChildren(msg("err", "Informe um endere\xE7o de e-mail v\xE1lido."));
          email.input.focus();
          return;
        }
        if (trocouEmail && !senhaEmail.input.value) {
          sincronizarConfirmacao();
          saida.replaceChildren(msg("err", "Informe sua senha atual para confirmar a altera\xE7\xE3o do e-mail."));
          senhaEmail.input.focus();
          return;
        }
        if (!trocouEmail && !trocouDados) {
          saida.replaceChildren(msg("info", "Nenhuma altera\xE7\xE3o pendente."));
          return;
        }
        saida.replaceChildren(msg("info", "Salvando\u2026"));
        try {
          let atualizado = perfil;
          if (trocouEmail) {
            atualizado = await api("/session/email", {
              method: "POST",
              body: JSON.stringify({
                current_password: senhaEmail.input.value,
                new_email: valorEmail
              })
            });
          }
          if (trocouDados) {
            atualizado = await api("/session/profile", {
              method: "PATCH",
              body: JSON.stringify({ name: valorNome, identifier: valorIdentificador })
            });
          }
          atualizarCache(atualizado);
          toast(trocouEmail ? "E-mail e perfil atualizados" : "Perfil atualizado");
          if (trocouEmail) {
            atualizar();
            return;
          }
          perfil.name = atualizado.name;
          perfil.identifier = atualizado.identifier;
          nome.input.value = atualizado.name;
          identificador.input.value = atualizado.identifier;
          saida.replaceChildren(msg("ok", "Perfil atualizado."));
        } catch (error) {
          saida.replaceChildren(msg("err", mensagemDeErro(error, "N\xE3o foi poss\xEDvel salvar o perfil.")));
        }
      })();
    };
    return card("Dados pessoais", h(
      "form",
      { class: "col", novalidate: true, onsubmit: salvar2 },
      saida,
      nome.raiz,
      email.raiz,
      blocoSenhaEmail,
      identificador.raiz,
      h(
        "div",
        { class: "field" },
        h("span", { class: "label" }, "Institui\xE7\xE3o"),
        h("span", null, instituicao),
        h("span", { class: "hint" }, "Definida pela administra\xE7\xE3o acad\xEAmica; fale com ela para corrigir.")
      ),
      btn("Salvar altera\xE7\xF5es", void 0, { tipo: "primary", type: "submit" })
    ));
  }
  function formSenha(perfil) {
    const atual2 = campo({ id: "senha-atual", rotulo: "Senha atual", tipo: "password", autocomplete: "current-password", obrigatorio: true });
    const nova = campo({ id: "senha-nova", rotulo: "Nova senha", tipo: "password", autocomplete: "new-password", dica: "M\xEDnimo de 8 caracteres, sem ser s\xF3 n\xFAmeros." });
    const confirma = campo({ id: "senha-confirma", rotulo: "Confirme a nova senha", tipo: "password", autocomplete: "new-password" });
    const saida = h("div");
    const trocar = (e) => {
      e.preventDefault();
      void (async () => {
        if (!atual2.input.value) {
          saida.replaceChildren(msg("err", "Informe a senha atual."));
          atual2.input.focus();
          return;
        }
        if (nova.input.value.length < 8) {
          saida.replaceChildren(msg("err", "A nova senha precisa de pelo menos 8 caracteres."));
          nova.input.focus();
          return;
        }
        if (nova.input.value !== confirma.input.value) {
          saida.replaceChildren(msg("err", "As duas senhas n\xE3o coincidem."));
          confirma.input.focus();
          return;
        }
        saida.replaceChildren(msg("info", "Alterando a senha\u2026"));
        try {
          await api("/session/password", {
            method: "POST",
            body: JSON.stringify({ current_password: atual2.input.value, new_password: nova.input.value })
          });
          atual2.input.value = "";
          nova.input.value = "";
          confirma.input.value = "";
          saida.replaceChildren(msg("ok", "Senha alterada. As outras sess\xF5es desta conta foram encerradas."));
          toast("Senha alterada");
        } catch (error) {
          saida.replaceChildren(msg("err", mensagemDeErro(error, "N\xE3o foi poss\xEDvel alterar a senha.")));
        }
      })();
    };
    return card("Alterar senha", h(
      "form",
      { class: "col", novalidate: true, onsubmit: trocar },
      saida,
      atual2.raiz,
      nova.raiz,
      confirma.raiz,
      btn("Alterar senha", void 0, { tipo: "primary", type: "submit" }),
      h("span", { class: "hint" }, perfil.google_enabled ? "O login com Google est\xE1 habilitado nesta instala\xE7\xE3o; o fluxo externo ainda n\xE3o foi validado no piloto." : "O login com Google n\xE3o est\xE1 configurado nesta instala\xE7\xE3o.")
    ));
  }
  function desenhar(perfil) {
    return h(
      "div",
      { class: "col" },
      formDados(perfil),
      formSenha(perfil),
      cartaoTokensPessoais(),
      msg("info", "A troca de senha vale para o login por e-mail e senha. Contas criadas s\xF3 pelo Google precisam do link de recupera\xE7\xE3o para definir uma senha local.")
    );
  }
  async function carregar2(area) {
    area.replaceChildren(esqueleto("Carregando perfil\u2026", h("div", { class: "col" }, h("div", { class: "card card-pad" }, esqueletoTexto(6)), h("div", { class: "card card-pad" }, esqueletoTexto(4)))));
    try {
      const perfil = await api("/session/profile");
      area.replaceChildren(desenhar(perfil));
    } catch (error) {
      area.replaceChildren(h(
        "div",
        { class: "card empty" },
        h("span", { class: "bold" }, "N\xE3o foi poss\xEDvel carregar o perfil"),
        h("span", { class: "small" }, mensagemDeErro(error, "Tente novamente em instantes.")),
        btn("Tentar novamente", () => void carregar2(area), { ico: "refresh" })
      ));
    }
  }
  rota("/perfil", () => {
    const area = h("div", { class: "col" });
    void carregar2(area);
    return { titulo: "Meu perfil", sub: usuarioAtual()?.email, estreita: true, corpo: area };
  });

  // src/pages/suporte.ts
  var ADMIN = { tipo: "admin" };
  var LIMITE_LISTA = 500;
  var TIPOS_TICKET = [
    ["0", "Bug"],
    ["1", "Problema"],
    ["2", "Sugest\xE3o"],
    ["3", "Pedido"]
  ];
  var PRIORIDADES = [
    ["0", "Muito alta"],
    ["1", "Alta"],
    ["2", "Normal"],
    ["3", "Baixa"],
    ["4", "Muito baixa"]
  ];
  var STATUS_TICKET = [["0", "Aberto"], ["1", "Fechado"]];
  var TIPOS_AVISO = [
    ["0", "Aviso (amarelo)"],
    ["1", "Perigo (vermelho)"],
    ["2", "Informa\xE7\xE3o (azul)"],
    ["3", "Sucesso (verde)"]
  ];
  var DESTINATARIOS = [
    ["0", "Alunos"],
    ["1", "Monitores"],
    ["2", "Professores"]
  ];
  var rotulo = (opcoes, valor) => opcoes.find(([chave]) => Number(chave) === valor)?.[1] ?? String(valor);
  var dataDaValidade = (iso) => {
    const [ano, mes, diaStr] = iso.split("-");
    return ano && mes && diaStr ? `${diaStr}/${mes}/${ano}` : iso;
  };
  var tomDoAviso = (tipo) => tipo === 0 ? "warn" : tipo === 1 ? "err" : tipo === 2 ? "info" : "ok";
  var tomDaPrioridade = (prioridade) => prioridade <= 1 ? "err" : prioridade === 2 ? "warn" : "info";
  function mensagemDeErro2(erro2, padrao) {
    const status = typeof erro2 === "object" && erro2 !== null ? Number(erro2.status ?? 0) : 0;
    if (status === 401) return "A sess\xE3o expirou. Entre novamente para continuar.";
    if (status === 403) return "Sua conta n\xE3o tem permiss\xE3o para esta opera\xE7\xE3o.";
    if (status === 404) return "O registro n\xE3o foi encontrado. Ele pode ter sido removido.";
    const texto2 = erro2 instanceof Error ? erro2.message.trim() : "";
    return texto2 && texto2 !== "Failed to fetch" ? texto2 : padrao;
  }
  var listarFaq = async (busca = "") => {
    const termo = busca.trim();
    const parametros2 = termo ? `?search=${encodeURIComponent(termo)}` : "";
    return await api(`/faq${parametros2}`);
  };
  var criarFaq = async (dados) => await api("/faq", { method: "POST", body: JSON.stringify(dados) });
  var atualizarFaq = async (id, dados) => await api(`/faq/${id}`, { method: "PATCH", body: JSON.stringify(dados) });
  var excluirFaq = async (id) => {
    await api(`/faq/${id}`, { method: "DELETE" });
  };
  var listarTickets = async () => await api("/tickets");
  var criarTicket = async (dados) => await api("/tickets", { method: "POST", body: JSON.stringify(dados) });
  var atualizarTicket = async (id, dados) => await api(`/tickets/${id}`, { method: "PATCH", body: JSON.stringify(dados) });
  var fecharTicket = async (id) => await api(`/tickets/${id}/close`, { method: "POST" });
  var resolverTicket = async (id) => await api(`/tickets/${id}/solve`, { method: "POST" });
  var listarAvisos = async () => await api("/alerts");
  var criarAviso = async (dados) => await api("/alerts", { method: "POST", body: JSON.stringify(dados) });
  var atualizarAviso = async (id, dados) => await api(`/alerts/${id}`, { method: "PATCH", body: JSON.stringify(dados) });
  var excluirAviso = async (id) => {
    await api(`/alerts/${id}`, { method: "DELETE" });
  };
  var listarOfertas = async () => await api("/offerings");
  var rotuloOferta = (oferta) => `#${oferta.id} \xB7 ${oferta.year}/${oferta.term}${oferta.classroom ? ` \xB7 ${oferta.classroom}` : ""}`;
  async function carregarArea(area, enquanto, padrao, buscar, desenhar3) {
    await carregarSecao({
      chave: `suporte:${enquanto}`,
      ttlMs: 15e3,
      signal: sinalSessao(),
      buscar: () => buscar(),
      aoCarregar: () => {
        area.replaceChildren(esqueleto(enquanto, h("div", { class: "card card-pad" }, esqueletoTabela(5, 3))));
      },
      desenhar: (dados, atualizando) => {
        area.replaceChildren(
          ...atualizando ? [h("span", { class: "small muted", role: "status" }, "Atualizando\u2026")] : [],
          desenhar3(dados)
        );
      },
      aoErro: (mensagem, repetir) => {
        area.replaceChildren(h(
          "div",
          { class: "card empty" },
          icon("alert", 28),
          h("span", { class: "bold" }, "N\xE3o foi poss\xEDvel carregar os dados"),
          h("span", { class: "small" }, mensagem),
          btn("Tentar novamente", repetir, { ico: "refresh" })
        ));
      },
      erroPadrao: padrao
    });
  }
  function semAcesso() {
    return {
      titulo: "\xC1rea de administra\xE7\xE3o",
      lateral: ADMIN,
      corpo: h(
        "div",
        { class: "card empty" },
        icon("shield", 28),
        h("strong", null, "\xC1rea restrita a administradores"),
        h("span", { class: "small" }, "Sua conta n\xE3o tem o papel de administrador nesta instala\xE7\xE3o."),
        linkBtn("Voltar ao in\xEDcio", "#/")
      )
    };
  }
  var soAdmin = (pagina) => () => usuarioAtual()?.tipo === "admin" ? pagina() : semAcesso();
  function areaTexto(id, textoRotulo, valor, dica) {
    const input = h("textarea", { id, class: "input", rows: "7" }, valor);
    const raiz = h(
      "div",
      { class: "field" },
      h("label", { for: id }, textoRotulo),
      input,
      dica ? h("span", { id: `${id}-d`, class: "hint" }, dica) : null
    );
    return { raiz, input };
  }
  function exibirErro(area, falha, padrao) {
    area.replaceChildren(msg("err", mensagemDeErro2(falha, padrao)));
  }
  function cartaoPergunta(item2, admin, recarregar) {
    const tags = item2.tags.split(",").map((tag) => tag.trim()).filter(Boolean);
    return card(
      item2.title,
      h(
        "div",
        { class: "col", style: "gap:10px" },
        tags.length ? h("div", { class: "row", style: "gap:6px;flex-wrap:wrap" }, tags.map((tag) => pill(tag, "info"))) : null,
        h("div", { class: "small", style: "white-space:pre-wrap" }, item2.text)
      ),
      admin ? h(
        "div",
        { class: "row" },
        btn("Editar", () => abrirFaq(item2, recarregar), { ico: "edit" }),
        btn("Excluir", () => confirmarExclusaoFaq(item2, recarregar), { ico: "trash", tipo: "danger" })
      ) : null
    );
  }
  rota("/faq", () => {
    const admin = usuarioAtual()?.tipo === "admin";
    const area = h("div");
    const busca = h("input", {
      id: "faq-busca",
      class: "input",
      type: "search",
      placeholder: "Buscar por t\xEDtulo, texto ou tag",
      "aria-label": "Buscar na FAQ",
      style: "flex:1 1 240px;max-width:420px"
    });
    busca.maxLength = 350;
    const abrir = () => {
      void carregarArea(
        area,
        "Carregando perguntas\u2026",
        "N\xE3o foi poss\xEDvel carregar a FAQ.",
        () => listarFaq(busca.value),
        (lista) => lista.length ? h("div", { class: "col", style: "gap:12px" }, lista.map((item2) => cartaoPergunta(item2, false, abrir))) : h("div", { class: "card empty" }, "Nenhuma pergunta encontrada.")
      );
    };
    busca.addEventListener("keydown", (evento) => {
      if (evento.key === "Enter") abrir();
    });
    abrir();
    return {
      titulo: "Perguntas frequentes",
      sub: "Respostas para as d\xFAvidas mais comuns sobre o mecha.run.codes",
      lateral: { tipo: "geral" },
      acoes: admin ? linkBtn("Gerenciar FAQ", "#/admin/faq", { ico: "edit" }) : null,
      corpo: h(
        "div",
        { class: "col", style: "gap:16px" },
        h("div", { class: "row" }, busca, btn("Buscar", abrir, { ico: "search" })),
        admin ? msg("info", h("span", null, "Voc\xEA \xE9 administrador. ", h("a", { href: "#/admin/faq" }, "Crie, edite ou exclua perguntas"))) : null,
        area
      )
    };
  });
  function abrirFaq(item2, recarregar) {
    const titulo = campo({ id: "faq-titulo", rotulo: "T\xEDtulo", valor: item2?.title ?? "", obrigatorio: true });
    titulo.input.maxLength = 350;
    const tags = campo({ id: "faq-tags", rotulo: "Tags", valor: item2?.tags ?? "", dica: "Separe por v\xEDrgulas. At\xE9 350 caracteres." });
    tags.input.maxLength = 350;
    const texto2 = areaTexto("faq-texto", "Texto", item2?.text ?? "", "Aceita par\xE1grafos e blocos de c\xF3digo.");
    const erro2 = h("div");
    const salvar2 = async (fechar) => {
      const dados = {
        title: titulo.input.value.trim(),
        text: texto2.input.value.trim(),
        tags: tags.input.value.trim()
      };
      if (!dados.title || !dados.text) {
        erro2.replaceChildren(msg("err", "Informe o t\xEDtulo e o texto da pergunta."));
        (dados.title ? texto2.input : titulo.input).focus();
        return;
      }
      try {
        if (item2) await atualizarFaq(item2.id, dados);
        else await criarFaq(dados);
        fechar();
        toast(item2 ? "Pergunta atualizada." : "Pergunta criada.");
        recarregar();
      } catch (falha) {
        exibirErro(erro2, falha, "N\xE3o foi poss\xEDvel salvar a pergunta.");
      }
    };
    dialogo(item2 ? "Editar pergunta" : "Nova pergunta", [
      erro2,
      titulo.raiz,
      tags.raiz,
      texto2.raiz
    ], (fechar) => [
      btn("Cancelar", fechar),
      btn(item2 ? "Salvar" : "Criar pergunta", () => {
        void salvar2(fechar);
      }, { tipo: "primary" })
    ]);
  }
  function confirmarExclusaoFaq(item2, recarregar) {
    confirmar("Excluir pergunta", `Excluir \u201C${item2.title}\u201D? Esta a\xE7\xE3o n\xE3o pode ser desfeita.`, "Excluir", () => {
      void excluirFaq(item2.id).then(() => {
        toast("Pergunta exclu\xEDda.");
        recarregar();
      }).catch((falha) => toast(mensagemDeErro2(falha, "N\xE3o foi poss\xEDvel excluir a pergunta.")));
    }, true);
  }
  function desenharFaqAdmin(lista, recarregar) {
    const colunas = [
      { rotulo: "Pergunta", cls: "c-xl" },
      { rotulo: "Tags", cls: "c-lg" },
      { rotulo: "Texto", cls: "c-md" },
      { rotulo: "", cls: "c-md", align: "right" }
    ];
    const linhas = lista.map((item2) => h(
      "div",
      { class: "t-row" },
      celula("c-xl stack", [
        h("span", { class: "bold" }, item2.title),
        h("span", { class: "small muted" }, `#${item2.id}`)
      ]),
      celula("c-lg small", item2.tags || "\u2014"),
      celula("c-md small", item2.text.length > 90 ? `${item2.text.slice(0, 90)}\u2026` : item2.text),
      celula("c-md right", h(
        "div",
        { class: "row", style: "justify-content:flex-end" },
        btn("Editar", () => abrirFaq(item2, recarregar), { ico: "edit", titulo: `Editar ${item2.title}` }),
        btn("Excluir", () => confirmarExclusaoFaq(item2, recarregar), { ico: "trash", tipo: "danger", titulo: `Excluir ${item2.title}` })
      ))
    ));
    return card(null, tabela(
      colunas,
      linhas,
      "Nenhuma pergunta cadastrada.",
      h("span", null, `${linhas.length} pergunta(s) \xB7 limite de ${LIMITE_LISTA} por consulta`)
    ), null, false);
  }
  rota("/admin/faq", soAdmin(() => {
    const area = h("div");
    const abrir = () => {
      void carregarArea(
        area,
        "Carregando perguntas\u2026",
        "N\xE3o foi poss\xEDvel carregar a FAQ.",
        () => listarFaq(),
        (lista) => desenharFaqAdmin(lista, abrir)
      );
    };
    abrir();
    return {
      titulo: "FAQ",
      sub: "Perguntas frequentes publicadas na instala\xE7\xE3o",
      lateral: ADMIN,
      acoes: h(
        "div",
        { class: "row" },
        linkBtn("Ver FAQ p\xFAblica", "#/faq", { ico: "help" }),
        btn("Nova pergunta", () => abrirFaq(null, abrir), { tipo: "primary", ico: "plus" })
      ),
      corpo: h(
        "div",
        { class: "col", style: "gap:14px" },
        msg("info", "FAQ \xE9 p\xFAblica para leitura. Apenas administradores criam, editam e excluem perguntas."),
        h(
          "div",
          { class: "row" },
          linkBtn("Tickets", "#/admin/tickets", { ico: "mail" }),
          linkBtn("Avisos", "#/admin/avisos", { ico: "alert" })
        ),
        area
      )
    };
  }));
  function verTicket(ticket) {
    dialogo(
      `Ticket #${ticket.id}`,
      h(
        "div",
        { class: "col" },
        h(
          "div",
          { class: "row" },
          pill(ticket.type_name, "info"),
          pill(ticket.priority_name, tomDaPrioridade(ticket.priority)),
          ticket.status === 0 ? pill("Aberto", "warn", true) : pill("Fechado", "ok", true),
          ticket.solved ? pill("Resolvido", "ok", true) : pill("Pendente", "warn", true)
        ),
        h("span", { class: "small muted" }, `Aberto em ${dataHora(ticket.datetime)}`),
        h("div", { class: "desc", style: "white-space:pre-wrap" }, ticket.message)
      ),
      (fechar) => [btn("Fechar", fechar)]
    );
  }
  function linhaTicketAluno(ticket) {
    const previa = ticket.message.length > 120 ? `${ticket.message.slice(0, 120)}\u2026` : ticket.message;
    return h(
      "div",
      { class: "t-row" },
      celula("c-sm bold", `#${ticket.id}`),
      celula("c stack", [
        h("span", null, ticket.type_name),
        h("span", { class: "small muted" }, ticket.priority_name)
      ]),
      celula("c-md small", dataHora(ticket.datetime)),
      celula("c-md", ticket.status === 0 ? pill("Aberto", "warn", true) : pill("Fechado", "ok", true)),
      celula("c-sm", ticket.solved ? pill("Resolvido", "ok", true) : pill("Pendente", "warn", true)),
      celula("c-lg small", [h("span", { title: ticket.message }, previa)]),
      celula("c-sm right", btn("Ver", () => verTicket(ticket), { ico: "mail", titulo: `Ver ticket #${ticket.id}` }))
    );
  }
  rota("/suporte", () => {
    const usuario3 = usuarioAtual();
    const admin = usuario3?.tipo === "admin";
    const area = h("div");
    const tipo = seletor("ticket-tipo", "Tipo", TIPOS_TICKET, "0");
    const prioridade = seletor("ticket-prioridade", "Prioridade", PRIORIDADES, "2");
    const mensagem = areaTexto("ticket-mensagem", "Mensagem", "", "Descreva o problema, o exerc\xEDcio e o que voc\xEA j\xE1 tentou.");
    const erro2 = h("div");
    const botao = btn("Abrir ticket", () => {
      void enviar3();
    }, { tipo: "primary", ico: "mail" });
    const abrir = () => {
      void carregarArea(
        area,
        "Carregando tickets\u2026",
        "N\xE3o foi poss\xEDvel carregar seus tickets.",
        listarTickets,
        (lista) => card(
          null,
          tabela(
            [
              { rotulo: "Ticket", cls: "c-sm" },
              { rotulo: "Tipo", cls: "c" },
              { rotulo: "Data", cls: "c-md" },
              { rotulo: "Status", cls: "c-md" },
              { rotulo: "Resolvido", cls: "c-sm" },
              { rotulo: "Mensagem", cls: "c-lg" },
              { rotulo: "", cls: "c-sm", align: "right" }
            ],
            lista.map(linhaTicketAluno),
            "Voc\xEA ainda n\xE3o abriu nenhum ticket.",
            h("span", null, `${lista.length} ticket(s) \xB7 at\xE9 ${LIMITE_LISTA} por consulta`)
          ),
          null,
          false
        )
      );
    };
    const enviar3 = async () => {
      const texto2 = mensagem.input.value.trim();
      if (!texto2) {
        erro2.replaceChildren(msg("err", "Descreva o problema antes de abrir o ticket."));
        mensagem.input.focus();
        return;
      }
      botao.disabled = true;
      erro2.replaceChildren();
      try {
        await criarTicket({
          type: Number(tipo.sel.value),
          priority: Number(prioridade.sel.value),
          message: texto2
        });
        mensagem.input.value = "";
        toast("Ticket enviado. A equipe responder\xE1 por aqui.");
        abrir();
      } catch (falha) {
        exibirErro(erro2, falha, "N\xE3o foi poss\xEDvel abrir o ticket.");
      } finally {
        botao.disabled = false;
      }
    };
    abrir();
    return {
      titulo: "Suporte",
      sub: admin ? "Vis\xE3o do administrador: todos os tickets da instala\xE7\xE3o" : "Abra um ticket e acompanhe as respostas",
      lateral: { tipo: "geral" },
      acoes: admin ? linkBtn("Administrar tickets", "#/admin/tickets", { ico: "edit" }) : null,
      corpo: h(
        "div",
        { class: "col", style: "gap:18px" },
        admin ? msg("info", h("span", null, "Como administrador, voc\xEA v\xEA todos os tickets. ", h("a", { href: "#/admin/tickets" }, "Abra a administra\xE7\xE3o de tickets"), " para responder, fechar ou resolver.")) : msg("info", "O ticket fica vinculado \xE0 sua conta. A resposta da equipe aparece no mesmo registro."),
        card("Abrir novo ticket", h(
          "div",
          { class: "col" },
          erro2,
          h("div", { class: "row" }, tipo.raiz, prioridade.raiz),
          mensagem.raiz,
          h("div", { class: "row" }, botao)
        )),
        admin ? h(
          "div",
          { class: "row" },
          linkBtn("FAQ", "#/admin/faq", { ico: "help" }),
          linkBtn("Avisos", "#/admin/avisos", { ico: "alert" })
        ) : null,
        h("h2", null, admin ? "Todos os tickets" : "Meus tickets"),
        area
      )
    };
  });
  function editarTicket(ticket, recarregar) {
    const tipo = seletor("ticket-admin-tipo", "Tipo", TIPOS_TICKET, String(ticket.type));
    const prioridade = seletor("ticket-admin-prioridade", "Prioridade", PRIORIDADES, String(ticket.priority));
    const status = seletor("ticket-admin-status", "Status", STATUS_TICKET, String(ticket.status));
    const resolvido = check("Ticket resolvido", ticket.solved === true);
    const mensagem = areaTexto(
      "ticket-admin-mensagem",
      "Mensagem / resposta",
      ticket.message,
      "A tabela legada tem um \xFAnico campo de texto: a resposta substitui a mensagem atual."
    );
    const erro2 = h("div");
    const salvar2 = async (fechar) => {
      const texto2 = mensagem.input.value.trim();
      if (!texto2) {
        erro2.replaceChildren(msg("err", "A mensagem n\xE3o pode ficar vazia."));
        mensagem.input.focus();
        return;
      }
      try {
        await atualizarTicket(ticket.id, {
          type: Number(tipo.sel.value),
          priority: Number(prioridade.sel.value),
          status: Number(status.sel.value),
          solved: resolvido.input.checked,
          message: texto2
        });
        fechar();
        toast("Ticket atualizado.");
        recarregar();
      } catch (falha) {
        exibirErro(erro2, falha, "N\xE3o foi poss\xEDvel salvar o ticket.");
      }
    };
    dialogo(`Ticket #${ticket.id} \xB7 ${ticket.users_email}`, [
      erro2,
      msg("info", `Aberto em ${dataHora(ticket.datetime)}. O texto abaixo \xE9 o registro que o aluno v\xEA.`),
      h("div", { class: "row" }, tipo.raiz, prioridade.raiz),
      h("div", { class: "row" }, status.raiz, resolvido.raiz),
      mensagem.raiz
    ], (fechar) => [
      btn("Cancelar", fechar),
      btn("Salvar ticket", () => {
        void salvar2(fechar);
      }, { tipo: "primary" })
    ]);
  }
  function acaoTicket(ticket, acao, recarregar) {
    const executar = acao === "close" ? fecharTicket : resolverTicket;
    void executar(ticket.id).then(() => {
      toast(acao === "close" ? "Ticket fechado." : "Ticket marcado como resolvido.");
      recarregar();
    }).catch((falha) => toast(mensagemDeErro2(falha, "N\xE3o foi poss\xEDvel atualizar o ticket.")));
  }
  function linhaTicketAdmin(ticket, recarregar) {
    return h(
      "div",
      { class: "t-row" },
      celula("c-sm bold", `#${ticket.id}`),
      celula("c stack", [
        h("span", { style: "overflow-wrap:anywhere" }, ticket.users_email),
        h("span", { class: "small muted" }, dataHora(ticket.datetime))
      ]),
      celula("c", ticket.type_name),
      celula("c-md", ticket.status === 0 ? pill("Aberto", "warn", true) : pill("Fechado", "ok", true)),
      celula("c-sm", ticket.solved ? pill("Resolvido", "ok", true) : pill("Pendente", "warn", true)),
      celula("c-md", pill(ticket.priority_name, tomDaPrioridade(ticket.priority))),
      celula("c-lg", h(
        "div",
        { class: "row", style: "flex-wrap:wrap" },
        btn("Abrir", () => editarTicket(ticket, recarregar), { ico: "edit" }),
        ticket.status === 0 ? btn("Fechar", () => acaoTicket(ticket, "close", recarregar), { ico: "x", tipo: "danger" }) : null,
        ticket.solved ? null : btn("Resolver", () => acaoTicket(ticket, "solve", recarregar), { ico: "check" })
      ))
    );
  }
  function desenharTicketsAdmin(lista, recarregar) {
    const colunas = [
      { rotulo: "Ticket", cls: "c-sm" },
      { rotulo: "Aluno", cls: "c" },
      { rotulo: "Tipo", cls: "c-sm" },
      { rotulo: "Status", cls: "c-sm" },
      { rotulo: "Resolvido", cls: "c-sm" },
      { rotulo: "Prioridade", cls: "c-md" },
      { rotulo: "A\xE7\xF5es", cls: "c-lg" }
    ];
    return card(null, tabela(
      colunas,
      lista.map((ticket) => linhaTicketAdmin(ticket, recarregar)),
      "Nenhum ticket aberto.",
      h("span", null, `${lista.length} ticket(s) \xB7 abertos primeiro, por prioridade`)
    ), null, false);
  }
  rota("/admin/tickets", soAdmin(() => {
    const area = h("div");
    const abrir = () => {
      void carregarArea(
        area,
        "Carregando tickets\u2026",
        "N\xE3o foi poss\xEDvel carregar os tickets.",
        listarTickets,
        (lista) => desenharTicketsAdmin(lista, abrir)
      );
    };
    abrir();
    return {
      titulo: "Tickets",
      sub: "Todos os tickets da instala\xE7\xE3o, abertos primeiro",
      lateral: ADMIN,
      acoes: btn("Atualizar", abrir, { ico: "refresh" }),
      corpo: h(
        "div",
        { class: "col", style: "gap:14px" },
        msg("info", "Abrir permite responder e alterar tipo, prioridade, status e resolvido. A tabela legada n\xE3o tem uma coluna de resposta separada; a resposta \xE9 gravada no campo de mensagem do ticket."),
        h(
          "div",
          { class: "row" },
          linkBtn("FAQ", "#/admin/faq", { ico: "help" }),
          linkBtn("Avisos", "#/admin/avisos", { ico: "alert" })
        ),
        area
      )
    };
  }));
  function abrirAviso(item2, ofertas, recarregar) {
    const tipo = seletor("aviso-tipo", "Tipo", TIPOS_AVISO, String(item2?.type ?? 2));
    const destinatarios = seletor("aviso-destinatarios", "Destinat\xE1rios", DESTINATARIOS, String(item2?.recipients ?? 0));
    const opcoesOferta = [
      ["", "Todas as turmas"],
      ...ofertas.map((oferta2) => [String(oferta2.id), rotuloOferta(oferta2)])
    ];
    if (item2?.offering_id != null && !ofertas.some((oferta2) => oferta2.id === item2.offering_id)) {
      opcoesOferta.push([String(item2.offering_id), `Turma #${item2.offering_id} (n\xE3o encontrada)`]);
    }
    const oferta = seletor("aviso-oferta", "Turma", opcoesOferta, item2?.offering_id == null ? "" : String(item2.offering_id));
    const validade = campo({ id: "aviso-validade", rotulo: "V\xE1lido at\xE9", tipo: "date", valor: item2?.valid ?? "", obrigatorio: true });
    const titulo = campo({ id: "aviso-titulo", rotulo: "T\xEDtulo", valor: item2?.title ?? "", obrigatorio: true });
    titulo.input.maxLength = 100;
    const mensagem = campo({ id: "aviso-mensagem", rotulo: "Mensagem", valor: item2?.message ?? "", obrigatorio: true, dica: "At\xE9 255 caracteres." });
    mensagem.input.maxLength = 255;
    const erro2 = h("div");
    const salvar2 = async (fechar) => {
      const dados = {
        type: Number(tipo.sel.value),
        recipients: Number(destinatarios.sel.value),
        offering_id: oferta.sel.value === "" ? null : Number(oferta.sel.value),
        valid: validade.input.value,
        title: titulo.input.value.trim(),
        message: mensagem.input.value.trim()
      };
      if (!dados.title || !dados.message || !dados.valid) {
        erro2.replaceChildren(msg("err", "Informe t\xEDtulo, mensagem e validade."));
        return;
      }
      try {
        if (item2) await atualizarAviso(item2.id, dados);
        else await criarAviso(dados);
        fechar();
        toast(item2 ? "Aviso atualizado." : "Aviso publicado.");
        recarregar();
      } catch (falha) {
        exibirErro(erro2, falha, "N\xE3o foi poss\xEDvel salvar o aviso.");
      }
    };
    dialogo(item2 ? "Editar aviso" : "Novo aviso", [
      erro2,
      h("div", { class: "row" }, tipo.raiz, destinatarios.raiz),
      oferta.raiz,
      validade.raiz,
      titulo.raiz,
      mensagem.raiz
    ], (fechar) => [
      btn("Cancelar", fechar),
      btn(item2 ? "Salvar" : "Publicar aviso", () => {
        void salvar2(fechar);
      }, { tipo: "primary" })
    ]);
  }
  function confirmarExclusaoAviso(item2, recarregar) {
    confirmar("Excluir aviso", `Excluir \u201C${item2.title}\u201D? Esta a\xE7\xE3o n\xE3o pode ser desfeita.`, "Excluir", () => {
      void excluirAviso(item2.id).then(() => {
        toast("Aviso exclu\xEDdo.");
        recarregar();
      }).catch((falha) => toast(mensagemDeErro2(falha, "N\xE3o foi poss\xEDvel excluir o aviso.")));
    }, true);
  }
  function linhaAviso(item2, ofertas, recarregar) {
    const oferta = item2.offering_id == null ? null : ofertas.get(item2.offering_id) ?? null;
    return h(
      "div",
      { class: "t-row" },
      celula("c-xl stack", [
        h("span", { class: "bold" }, item2.title),
        h("span", { class: "small muted", style: "overflow-wrap:anywhere" }, item2.message)
      ]),
      celula("c", pill(rotulo(TIPOS_AVISO, item2.type), tomDoAviso(item2.type))),
      celula("c-md small", dataDaValidade(item2.valid)),
      celula("c-md", rotulo(DESTINATARIOS, item2.recipients)),
      celula("c-lg small", oferta ? rotuloOferta(oferta) : "Todas as turmas"),
      celula("c-md small", item2.user_email),
      celula("c-md right", h(
        "div",
        { class: "row", style: "justify-content:flex-end" },
        btn("Editar", () => abrirAviso(item2, [...ofertas.values()], recarregar), { ico: "edit", titulo: `Editar ${item2.title}` }),
        btn("Excluir", () => confirmarExclusaoAviso(item2, recarregar), { ico: "trash", tipo: "danger", titulo: `Excluir ${item2.title}` })
      ))
    );
  }
  function desenharAvisos(lista, ofertas, recarregar) {
    const porId = new Map(ofertas.map((oferta) => [oferta.id, oferta]));
    const colunas = [
      { rotulo: "Aviso", cls: "c-xl" },
      { rotulo: "Tipo", cls: "c" },
      { rotulo: "Validade", cls: "c-md" },
      { rotulo: "Destinat\xE1rios", cls: "c-md" },
      { rotulo: "Turma", cls: "c-lg" },
      { rotulo: "Autor", cls: "c-md" },
      { rotulo: "", cls: "c-md", align: "right" }
    ];
    return card(null, tabela(
      colunas,
      lista.map((item2) => linhaAviso(item2, porId, recarregar)),
      "Nenhum aviso cadastrado.",
      h("span", null, `${lista.length} aviso(s) \xB7 inclui avisos vencidos`)
    ), null, false);
  }
  rota("/admin/avisos", soAdmin(() => {
    const area = h("div");
    const abrir = () => {
      void carregarArea(
        area,
        "Carregando avisos\u2026",
        "N\xE3o foi poss\xEDvel carregar os avisos.",
        async () => {
          const [avisos, ofertas] = await Promise.all([listarAvisos(), listarOfertas()]);
          return { avisos, ofertas };
        },
        (dados) => desenharAvisos(dados.avisos, dados.ofertas, abrir)
      );
    };
    const publicar = () => {
      void listarOfertas().then((ofertas) => abrirAviso(null, ofertas, abrir)).catch((falha) => toast(mensagemDeErro2(falha, "N\xE3o foi poss\xEDvel carregar as turmas.")));
    };
    abrir();
    return {
      titulo: "Avisos",
      sub: "Comunicados por tipo, destinat\xE1rios, turma e validade",
      lateral: ADMIN,
      acoes: h(
        "div",
        { class: "row" },
        btn("Atualizar", abrir, { ico: "refresh" }),
        btn("Novo aviso", publicar, { tipo: "primary", ico: "plus" })
      ),
      corpo: h(
        "div",
        { class: "col", style: "gap:14px" },
        msg("info", "Avisos vencidos continuam vis\xEDveis para administradores; usu\xE1rios autenticados leem apenas os avisos v\xE1lidos."),
        h(
          "div",
          { class: "row" },
          linkBtn("FAQ", "#/admin/faq", { ico: "help" }),
          linkBtn("Tickets", "#/admin/tickets", { ico: "mail" })
        ),
        area
      )
    };
  }));

  // src/pages/biblioteca.ts
  var resumo = (texto2) => {
    const limpo = (texto2 ?? "").replace(/\s+/g, " ").trim();
    return limpo.length > 220 ? `${limpo.slice(0, 217)}\u2026` : limpo;
  };
  var turmaFiltro = (t) => `${t.codigo} \xB7 ${t.periodo}${t.nome ? ` \xB7 ${t.nome}` : ""}`;
  var origem = (o) => `T${o.id} \xB7 ${o.year}/${o.term}${o.classroom ? ` \xB7 ${o.classroom}` : ""}${o.course ? ` \xB7 ${o.course}` : ""}`;
  var local = (data) => {
    const p = (n) => String(n).padStart(2, "0");
    return `${data.getFullYear()}-${p(data.getMonth() + 1)}-${p(data.getDate())}T${p(data.getHours())}:${p(data.getMinutes())}`;
  };
  var erro = (falha, padrao) => msg("err", falha instanceof Error ? falha.message : padrao);
  async function destinosDeCopia() {
    return api("/library/offerings");
  }
  function abrirCopia(exercicio3) {
    const status = h("div", { class: "col" });
    const destino = h(
      "select",
      { id: "biblioteca-destino", class: "input", "aria-label": "Turma de destino" },
      h("option", { value: "" }, "Carregando turmas\u2026")
    );
    const abre = h("input", {
      id: "biblioteca-abre",
      class: "input",
      type: "datetime-local",
      value: local(/* @__PURE__ */ new Date()),
      style: "width:auto",
      "aria-label": "Abertura"
    });
    const prazo = h("input", {
      id: "biblioteca-prazo",
      class: "input",
      type: "datetime-local",
      value: local(new Date(Date.now() + 14 * 864e5)),
      style: "width:auto",
      "aria-label": "Prazo"
    });
    const form = h(
      "div",
      { class: "col" },
      msg("info", "A c\xF3pia cria um exerc\xEDcio novo na turma escolhida. A abertura e o prazo abaixo s\xE3o s\xF3 da c\xF3pia."),
      status,
      h("div", { class: "field" }, h("label", { for: "biblioteca-destino" }, "Turma de destino"), destino),
      h(
        "div",
        { class: "row" },
        h("div", { class: "field" }, h("label", { for: "biblioteca-abre" }, "Abertura"), abre),
        h("div", { class: "field" }, h("label", { for: "biblioteca-prazo" }, "Prazo"), prazo)
      )
    );
    let destinos = [];
    let fecharDialogo = () => {
    };
    const copiar = btn("Copiar exerc\xEDcio", () => {
      const escolhida = Number(destino.value);
      if (!destinos.some((t) => t.id === escolhida)) {
        status.replaceChildren(msg("err", "Selecione uma turma de destino."));
        return;
      }
      if (!abre.value || !prazo.value || new Date(prazo.value) <= new Date(abre.value)) {
        status.replaceChildren(msg("err", "O prazo precisa ser depois da abertura."));
        return;
      }
      copiar.disabled = true;
      status.replaceChildren(msg("info", "Copiando exerc\xEDcio\u2026"));
      void (async () => {
        try {
          const criado = await api(`/library/exercises/${exercicio3.id}/copy`, {
            method: "POST",
            body: JSON.stringify({
              offering_id: escolhida,
              open_date: new Date(abre.value).toISOString(),
              deadline: new Date(prazo.value).toISOString(),
              show_before_opening: false
            })
          });
          try {
            await hydrateReal();
          } catch {
          }
          fecharDialogo();
          toast("Exerc\xEDcio copiado para a turma escolhida.");
          ir(`/exercicio/${criado.id}`);
        } catch (falha) {
          copiar.disabled = false;
          status.replaceChildren(erro(falha, "N\xE3o foi poss\xEDvel copiar o exerc\xEDcio."));
        }
      })();
    }, { tipo: "primary", ico: "copy", disabled: true });
    dialogo("Copiar para uma turma", form, (fechar) => {
      fecharDialogo = fechar;
      return [btn("Cancelar", fechar), copiar];
    });
    void (async () => {
      try {
        destinos = await destinosDeCopia();
        destino.replaceChildren(...destinos.length ? destinos.map((t) => h("option", { value: String(t.id) }, origem(t))) : [h("option", { value: "" }, "Voc\xEA n\xE3o leciona nenhuma turma")]);
        status.replaceChildren(destinos.length ? msg("ok", `${destinos.length} turma(s) dispon\xEDvel(is) como professor.`) : msg("warn", "A c\xF3pia \xE9 exclusiva para professores; voc\xEA ainda n\xE3o leciona nenhuma turma."));
        copiar.disabled = !destinos.length;
      } catch (falha) {
        status.replaceChildren(erro(falha, "N\xE3o foi poss\xEDvel carregar suas turmas."));
      }
    })();
  }
  function cartao2(e) {
    return card(
      h("a", { href: `#/biblioteca/${e.id}` }, e.title),
      h(
        "div",
        { class: "col" },
        h("p", { class: "muted" }, resumo(e.description) || "Enunciado n\xE3o dispon\xEDvel."),
        h("div", { class: "row" }, e.formats.map((f) => pill(f.name, "info"))),
        h("span", { class: "small muted" }, `Origem: ${origem(e.source_offering)} \xB7 ${e.case_count} caso(s)`),
        h(
          "div",
          { class: "row" },
          linkBtn("Ver enunciado", `#/biblioteca/${e.id}`, { ico: "book" }),
          e.can_copy ? btn("Copiar para uma turma", () => abrirCopia(e), { tipo: "primary", ico: "copy" }) : null
        )
      )
    );
  }
  rota("/biblioteca", () => {
    const busca = campo({
      id: "biblioteca-busca",
      rotulo: "Buscar",
      tipo: "search",
      placeholder: "T\xEDtulo ou descri\xE7\xE3o",
      dica: "A busca consulta t\xEDtulo e descri\xE7\xE3o dos exerc\xEDcios p\xFAblicos."
    });
    const formato = seletor("biblioteca-formato", "Formato", [["", "Todos os formatos"]]);
    const turma2 = seletor("biblioteca-turma", "Turma de origem", [
      ["", "Todas as turmas"],
      ...turmasDoUsuario().map((t) => [t.id, turmaFiltro(t)])
    ]);
    const resultados2 = h("div", { class: "grid", role: "status", "aria-live": "polite" });
    const contagem = h("span", { class: "small muted" }, "");
    let geracao = 0;
    let debounce = 0;
    const desenhar3 = () => {
      const atual2 = ++geracao;
      const termo = busca.input.value.trim();
      const parametros2 = new URLSearchParams();
      if (termo) parametros2.set("search", termo);
      if (formato.sel.value) parametros2.append("extension", formato.sel.value);
      if (turma2.sel.value) parametros2.set("offering", turma2.sel.value);
      const query = parametros2.toString();
      void carregarSecao({
        chave: `biblioteca:lista:${query}`,
        signal: sinalSessao(),
        buscar: (signal) => api(`/library/exercises?${query}`, { signal }),
        aoCarregar: () => {
          if (atual2 !== geracao) return;
          resultados2.replaceChildren(esqueleto("Carregando exerc\xEDcios p\xFAblicos\u2026", esqueletoCards(6)));
        },
        desenhar: (encontrados) => {
          if (atual2 !== geracao) return;
          contagem.textContent = encontrados.length ? `${encontrados.length} exerc\xEDcio(s) encontrado(s).` : "Nenhum exerc\xEDcio encontrado.";
          resultados2.replaceChildren(...encontrados.length ? encontrados.map(cartao2) : [card(null, h("div", { class: "empty" }, icon("book", 28), h("span", null, "Nenhum exerc\xEDcio p\xFAblico corresponde aos filtros.")))]);
        },
        aoErro: (mensagem, tentarNovamente) => {
          if (atual2 !== geracao) return;
          contagem.textContent = "";
          resultados2.replaceChildren(msg("err", h("div", { class: "col" }, mensagem, btn("Tentar novamente", tentarNovamente))));
        },
        erroPadrao: "N\xE3o foi poss\xEDvel carregar a biblioteca."
      });
    };
    busca.input.addEventListener("input", () => {
      window.clearTimeout(debounce);
      debounce = window.setTimeout(desenhar3, 250);
    });
    formato.sel.addEventListener("change", desenhar3);
    turma2.sel.addEventListener("change", desenhar3);
    void (async () => {
      try {
        const disponiveis = await api("/library/formats");
        formato.sel.replaceChildren(
          h("option", { value: "" }, "Todos os formatos"),
          ...disponiveis.map((f) => h("option", { value: f.extension }, `${f.name} (${f.extension})`))
        );
      } catch {
      }
    })();
    desenhar3();
    return {
      titulo: "Biblioteca de exerc\xEDcios",
      sub: "Exerc\xEDcios p\xFAblicos para consultar e copiar para as suas turmas.",
      acoes: linkBtn("Ir para minhas turmas", "#/turmas", { ico: "book" }),
      corpo: h(
        "div",
        { class: "col" },
        msg("info", "Listas com prazo comum, duplica\xE7\xE3o de listas e publica\xE7\xE3o em lote ainda n\xE3o est\xE3o nesta entrega. Por enquanto, a biblioteca mostra exerc\xEDcios p\xFAblicos e copia um exerc\xEDcio por vez."),
        card(null, h(
          "div",
          { class: "col" },
          h("div", { class: "row" }, busca.raiz, formato.raiz, turma2.raiz),
          contagem
        )),
        resultados2
      )
    };
  });
  rota("/biblioteca/:id", ({ id = "" }) => {
    const area = h("div");
    void carregarSecao({
      chave: `biblioteca:item:${id}`,
      signal: sinalSessao(),
      buscar: (signal) => api(`/library/exercises/${encodeURIComponent(id)}`, { signal }),
      aoCarregar: () => {
        area.replaceChildren(esqueleto("Carregando exerc\xEDcio\u2026", h("div", { class: "card card-pad" }, esqueletoTexto(5))));
      },
      desenhar: (exercicio3) => {
        const corpo = h(
          "div",
          { class: "col" },
          h(
            "div",
            { class: "row" },
            exercicio3.formats.map((f) => pill(f.name, "info")),
            pill(`${exercicio3.case_count} caso(s)`, "", true)
          ),
          h("p", { class: "small muted" }, `Turma de origem: ${origem(exercicio3.source_offering)}`),
          exercicio3.description ? markdown(exercicio3.description) : msg("info", "Este exerc\xEDcio ainda n\xE3o tem enunciado."),
          msg("info", "O enunciado p\xFAblico n\xE3o inclui os casos de teste. Ao copiar, voc\xEA define a abertura e o prazo da nova vers\xE3o."),
          exercicio3.can_copy ? btn("Copiar para uma turma", () => abrirCopia(exercicio3), { tipo: "primary", ico: "copy" }) : null
        );
        area.replaceChildren(card(exercicio3.title, corpo, linkBtn("Voltar \xE0 biblioteca", "#/biblioteca", { ico: "back" })));
      },
      aoErro: (mensagem, tentarNovamente) => {
        area.replaceChildren(card(
          "Exerc\xEDcio indispon\xEDvel",
          h(
            "div",
            { class: "col" },
            msg("err", mensagem),
            h("div", { class: "row" }, btn("Tentar novamente", tentarNovamente), linkBtn("Voltar \xE0 biblioteca", "#/biblioteca", { ico: "back" }))
          )
        ));
      },
      erroPadrao: "Este exerc\xEDcio n\xE3o existe ou n\xE3o est\xE1 p\xFAblico."
    });
    return {
      titulo: "Exerc\xEDcio da biblioteca",
      sub: "Enunciado p\xFAblico",
      acoes: linkBtn("Voltar \xE0 biblioteca", "#/biblioteca", { ico: "back" }),
      corpo: area
    };
  });

  // src/admin-api.ts
  var PAPEIS = [
    [0, "Aluno"],
    [1, "Assistente global (sem uso)"],
    [2, "Professor"],
    [3, "Administrador"],
    [4, "Desenvolvedor"]
  ];
  var rotuloPapel = (type) => PAPEIS.find(([valor]) => valor === type)?.[1] ?? `Papel ${type}`;
  function etapaDaEntrega(status) {
    if (status === 0 || status === 11) return { texto: "Na fila", tom: "warn" };
    if (status === 1) return { texto: "Compilando", tom: "info" };
    if (status === 2 || status === 3 || status === 10) return { texto: "Executando", tom: "info" };
    return { texto: "Finalizada", tom: "ok" };
  }
  function mensagemDaApi(erro2, padrao) {
    const status = typeof erro2 === "object" && erro2 !== null && "status" in erro2 ? Number(erro2.status ?? 0) : 0;
    if (status === 401) return "A sess\xE3o expirou. Entre novamente para continuar.";
    if (status === 403) return "Sua conta n\xE3o tem permiss\xE3o de administra\xE7\xE3o nesta instala\xE7\xE3o.";
    if (status === 404) return "O registro n\xE3o foi encontrado. Ele pode ter sido removido.";
    const texto2 = erro2 instanceof Error ? erro2.message.trim() : "";
    return texto2 && texto2 !== "Failed to fetch" ? texto2 : padrao;
  }
  async function listarContas(busca = "") {
    const termo = busca.trim();
    const parametros2 = termo ? `?search=${encodeURIComponent(termo)}` : "";
    return await api(`/administration/accounts${parametros2}`);
  }
  async function atualizarConta(email, dados) {
    return await api(`/administration/accounts/${encodeURIComponent(email)}`, {
      method: "PATCH",
      body: JSON.stringify(dados)
    });
  }
  async function listarAtividade() {
    return await api("/administration/activity");
  }
  async function listarInstituicoes() {
    return await api("/administration/universities");
  }
  async function criarInstituicao(dados) {
    return await api("/administration/universities", {
      method: "POST",
      body: JSON.stringify(dados)
    });
  }
  async function atualizarInstituicao(id, dados) {
    return await api(`/administration/universities/${id}`, {
      method: "PATCH",
      body: JSON.stringify(dados)
    });
  }
  async function listarDisciplinas() {
    return await api("/administration/courses");
  }
  async function criarDisciplina(dados) {
    return await api("/administration/courses", {
      method: "POST",
      body: JSON.stringify(dados)
    });
  }
  async function atualizarDisciplina(id, dados) {
    return await api(`/administration/courses/${id}`, {
      method: "PATCH",
      body: JSON.stringify(dados)
    });
  }
  async function obterConfigSmtp() {
    return await api("/administration/smtp");
  }
  async function salvarConfigSmtp(dados) {
    return await api("/administration/smtp", {
      method: "PUT",
      body: JSON.stringify(dados)
    });
  }
  async function resetarConfigSmtp() {
    return await api("/administration/smtp", { method: "DELETE" });
  }
  async function testarConfigSmtp(dados) {
    return await api("/administration/smtp/test", {
      method: "POST",
      body: JSON.stringify(dados)
    });
  }
  async function listarLinguagensAdmin() {
    return await api("/administration/languages");
  }
  async function atualizarLinguagemAdmin(id, available) {
    return await api(`/administration/languages/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ available })
    });
  }
  async function compilarLinguagemAdmin(id, version) {
    return await api(`/administration/languages/${id}/build`, {
      method: "POST",
      body: JSON.stringify(version ? { version } : {})
    });
  }
  async function atualizarLinguagensEmLote(ids, available) {
    return await api("/administration/languages/bulk", {
      method: "POST",
      body: JSON.stringify({ ids, available })
    });
  }
  async function atualizarVersoesLinguagens() {
    return await api("/administration/languages/refresh-versions", {
      method: "POST"
    });
  }

  // src/pages/operacao.ts
  var ADMIN2 = { tipo: "admin" };
  var TAMANHO_PAGINA = 25;
  var listarEstatisticas = async () => await api("/administration/statistics");
  var parametros = (pagina, campos) => {
    const q = new URLSearchParams({ page: String(pagina), page_size: String(TAMANHO_PAGINA) });
    for (const [chave, valor] of Object.entries(campos)) {
      if (valor.trim()) q.set(chave, valor.trim());
    }
    return q.toString();
  };
  var listarLogs = async (usuario3, acao, pagina) => await api(`/administration/logs?${parametros(pagina, { user_email: usuario3, action: acao })}`);
  var listarEmails = async (destinatario, aberto3, pagina) => await api(`/administration/mail-logs?${parametros(pagina, { sent_to: destinatario, opened: aberto3 })}`);
  var numero = (n) => n.toLocaleString("pt-BR");
  var quando = (iso) => iso ? dataHora(iso) : "\u2014";
  var notaDaEntrega = (score) => {
    if (score == null || score.trim() === "") return "\u2014";
    const valor = Number(score);
    return Number.isFinite(valor) ? valor.toFixed(1).replace(".", ",") : "\u2014";
  };
  function semAcesso2() {
    return {
      titulo: "Opera\xE7\xE3o",
      lateral: ADMIN2,
      corpo: h(
        "div",
        { class: "card empty" },
        icon("shield", 28),
        h("strong", null, "\xC1rea restrita a administradores"),
        h("span", { class: "small" }, "Sua conta n\xE3o tem o papel de administrador nesta instala\xE7\xE3o."),
        linkBtn("Voltar ao in\xEDcio", "#/")
      )
    };
  }
  var soAdmin2 = (pagina) => () => usuarioAtual()?.tipo === "admin" ? pagina() : semAcesso2();
  async function carregar3(area, enquanto, padrao, buscar, desenhar3, continua = () => true) {
    await carregarSecao({
      chave: `operacao:${enquanto}`,
      ttlMs: 15e3,
      signal: sinalSessao(),
      buscar: () => buscar(),
      aoCarregar: () => {
        if (!continua()) return;
        area.replaceChildren(esqueleto(enquanto, h("div", { class: "col" }, esqueletoCards(3), esqueletoTabela(5, 4))));
      },
      desenhar: (dados, atualizando) => {
        if (!continua()) return;
        area.replaceChildren(
          ...atualizando ? [h("span", { class: "small muted", role: "status" }, "Atualizando\u2026")] : [],
          desenhar3(dados)
        );
      },
      aoErro: (mensagem, repetir) => {
        if (!continua()) return;
        area.replaceChildren(h(
          "div",
          { class: "card empty" },
          icon("alert", 28),
          h("span", { class: "bold" }, "N\xE3o foi poss\xEDvel carregar os dados"),
          h("span", { class: "small" }, mensagem),
          btn("Tentar novamente", repetir, { ico: "refresh" })
        ));
      },
      erroPadrao: padrao
    });
  }
  var cartaoNumero = (rotulo2, valor, detalhe) => h(
    "div",
    { class: "card stat" },
    h("span", { class: "small muted" }, rotulo2),
    h("span", { class: "v" }, valor),
    h("span", { class: "small muted" }, detalhe)
  );
  function paginacao(total, pagina, irPara) {
    const paginas = Math.max(1, Math.ceil(total / TAMANHO_PAGINA));
    return h(
      "div",
      { class: "row", style: "justify-content:space-between;align-items:center" },
      h(
        "span",
        { class: "small muted" },
        `${numero(total)} registro(s) \xB7 p\xE1gina ${numero(pagina)} de ${numero(paginas)}`
      ),
      h(
        "div",
        { class: "row" },
        btn("Anterior", () => irPara(pagina - 1), { ico: "back", disabled: pagina <= 1 }),
        btn("Pr\xF3xima", () => irPara(pagina + 1), { ico: "chevron", disabled: pagina >= paginas })
      )
    );
  }
  var COLUNAS_STATUS = [
    { rotulo: "Etapa", cls: "c" },
    { rotulo: "Status legado", cls: "c-sm" },
    { rotulo: "Entregas", cls: "c-sm", align: "right" }
  ];
  var COLUNAS_RECENTES = [
    { rotulo: "Envio", cls: "c-sm" },
    { rotulo: "Autor", cls: "c" },
    { rotulo: "Exerc\xEDcio", cls: "c-lg" },
    { rotulo: "Turma", cls: "c-sm" },
    { rotulo: "Quando", cls: "c-md" },
    { rotulo: "Etapa", cls: "c-md" },
    { rotulo: "Nota", cls: "c-sm", align: "right" }
  ];
  var COLUNAS_PAPEIS = [
    { rotulo: "Papel global", cls: "c" },
    { rotulo: "Contas", cls: "c-sm", align: "right" }
  ];
  function desenharEstatisticas(dados) {
    const status = [...dados.submissions.by_status].sort((a, b) => b.count - a.count);
    const papeis = [...dados.users.by_type].sort((a, b) => a.type - b.type);
    const linhasRecentes = dados.submissions.recent.map((item2) => {
      const etapa2 = etapaDaEntrega(item2.status);
      return h(
        "a",
        { class: "t-row", href: `#/submissao/${item2.id}` },
        celula("c-sm bold", `#${item2.id}`),
        celula("c stack", h("span", { style: "overflow-wrap:anywhere" }, item2.user_email_id)),
        celula("c-lg stack", [
          h("span", null, item2.exercise_title),
          h("span", { class: "small muted" }, `Exerc\xEDcio #${item2.exercise_id}`)
        ]),
        celula("c-sm", `#${item2.offering_id}`),
        celula("c-md small", [dataHora(item2.commit_time), h("br"), h("span", { class: "muted" }, ha(item2.commit_time))]),
        celula("c-md", pill(etapa2.texto, etapa2.tom, true)),
        celula("c-sm bold", notaDaEntrega(item2.score), "right")
      );
    });
    return h(
      "div",
      { class: "col", style: "gap:18px" },
      h(
        "div",
        { class: "stats" },
        cartaoNumero("Contas", numero(dados.users.total), `${numero(dados.users.confirmed)} confirmada(s)`),
        cartaoNumero("Administradores", numero(dados.users.administrators), "pap\xE9is 3 e 4 confirmados"),
        cartaoNumero("Turmas", numero(dados.offerings.total), `${numero(dados.offerings.active)} ativa(s) hoje`),
        cartaoNumero("Exerc\xEDcios", numero(dados.exercises.total), `${numero(dados.exercises.open)} aberto(s)`),
        cartaoNumero("Entregas", numero(dados.submissions.total), `${numero(dados.submissions.last_24h)} nas \xFAltimas 24 h`),
        cartaoNumero("Entregas em 7 dias", numero(dados.submissions.last_7d), "inclui as das \xFAltimas 24 h"),
        cartaoNumero("Logs de auditoria", numero(dados.logs.total), `${numero(dados.logs.last_24h)} nas \xFAltimas 24 h`),
        cartaoNumero("E-mails registrados", numero(dados.mail.total), `${numero(dados.mail.opened)} aberto(s)`)
      ),
      h(
        "div",
        { class: "grid" },
        card(
          "Entregas por etapa",
          tabela(COLUNAS_STATUS, status.map((item2) => {
            const etapa2 = etapaDaEntrega(item2.status);
            return h(
              "div",
              { class: "t-row" },
              celula("c", pill(etapa2.texto, etapa2.tom, true)),
              celula("c-sm", `#${item2.status}`),
              celula("c-sm bold", numero(item2.count), "right")
            );
          }), "Nenhuma entrega registrada nesta instala\xE7\xE3o.")
        ),
        card(
          "Contas por papel",
          tabela(
            COLUNAS_PAPEIS,
            papeis.map((item2) => h(
              "div",
              { class: "t-row" },
              celula("c", rotuloPapel(item2.type)),
              celula("c-sm bold", numero(item2.count), "right")
            )),
            "Nenhuma conta cadastrada."
          )
        )
      ),
      card(
        "Entregas recentes",
        tabela(
          COLUNAS_RECENTES,
          linhasRecentes,
          "Nenhuma entrega registrada nesta instala\xE7\xE3o.",
          h("span", { class: "small muted" }, "As 20 mais recentes por hor\xE1rio de envio.")
        )
      )
    );
  }
  var secaoEstatisticas = () => {
    const area = h("div");
    const abrir = () => {
      void carregar3(
        area,
        "Carregando estat\xEDsticas\u2026",
        "N\xE3o foi poss\xEDvel carregar as estat\xEDsticas.",
        listarEstatisticas,
        desenharEstatisticas
      );
    };
    abrir();
    return h(
      "div",
      { class: "col", style: "gap:18px" },
      h(
        "div",
        { class: "row", style: "justify-content:space-between;align-items:center" },
        h("h2", { class: "bold" }, "Estat\xEDsticas da instala\xE7\xE3o"),
        btn("Atualizar", abrir, { ico: "refresh" })
      ),
      area
    );
  };
  var COLUNAS_LOGS = [
    { rotulo: "Quando", cls: "c-md" },
    { rotulo: "Usu\xE1rio", cls: "c" },
    { rotulo: "IP", cls: "c-sm" },
    { rotulo: "A\xE7\xE3o", cls: "c-lg" }
  ];
  var secaoLogs = () => {
    const area = h("div");
    const usuario3 = campo({ id: "op-logs-usuario", rotulo: "Usu\xE1rio", placeholder: "Trecho do e-mail" });
    const acao = campo({ id: "op-logs-acao", rotulo: "A\xE7\xE3o", placeholder: "Trecho da a\xE7\xE3o" });
    usuario3.input.maxLength = 255;
    acao.input.maxLength = 255;
    let pagina = 1;
    let versao = 0;
    const abrir = () => {
      const minha = ++versao;
      void carregar3(
        area,
        "Carregando logs\u2026",
        "N\xE3o foi poss\xEDvel carregar os logs de auditoria.",
        () => listarLogs(usuario3.input.value, acao.input.value, pagina),
        (dados) => desenharLogs(dados, pagina, (destino) => {
          pagina = destino;
          abrir();
        }),
        () => minha === versao
      );
    };
    const aplicar = () => {
      pagina = 1;
      abrir();
    };
    const limpar = () => {
      usuario3.input.value = "";
      acao.input.value = "";
      aplicar();
    };
    for (const entrada of [usuario3.input, acao.input]) {
      entrada.addEventListener("keydown", (evento) => {
        if (evento.key === "Enter") aplicar();
      });
    }
    abrir();
    return card(
      "Logs de auditoria",
      h(
        "div",
        { class: "col" },
        h(
          "div",
          { class: "row", style: "align-items:end;flex-wrap:wrap" },
          usuario3.raiz,
          acao.raiz,
          h(
            "div",
            { class: "row" },
            btn("Filtrar", aplicar, { tipo: "primary", ico: "search" }),
            btn("Limpar", limpar, { ico: "x" })
          )
        ),
        area
      )
    );
  };
  function desenharLogs(dados, pagina, irPara) {
    const linhas = dados.results.map((item2) => h(
      "div",
      { class: "t-row" },
      celula("c-md small", [dataHora(item2.datetime), h("br"), h("span", { class: "muted" }, ha(item2.datetime))]),
      celula("c stack", h("span", { style: "overflow-wrap:anywhere" }, item2.user_email)),
      celula("c-sm", item2.ip || "\u2014"),
      celula("c-lg", item2.action)
    ));
    return h(
      "div",
      { class: "col" },
      tabela(
        COLUNAS_LOGS,
        linhas,
        "Nenhum log corresponde aos filtros. A auditoria \xE9 gravada pelo sistema legado.",
        h(
          "span",
          { class: "small muted" },
          "Filtros por trecho de e-mail e de a\xE7\xE3o. Mais recentes primeiro."
        )
      ),
      paginacao(dados.count, pagina, irPara)
    );
  }
  var COLUNAS_EMAILS = [
    { rotulo: "Destinat\xE1rio", cls: "c" },
    { rotulo: "Assunto", cls: "c-lg" },
    { rotulo: "Enviado", cls: "c-md" },
    { rotulo: "Abertura", cls: "c-md" }
  ];
  var secaoEmails = () => {
    const area = h("div");
    const destinatario = campo({ id: "op-mail-destinatario", rotulo: "Destinat\xE1rio", placeholder: "Trecho do e-mail" });
    destinatario.input.maxLength = 255;
    const aberto3 = seletor("op-mail-aberto", "Abertura", [
      ["", "Todos"],
      ["1", "Abertos"],
      ["0", "N\xE3o abertos"]
    ]);
    let pagina = 1;
    let versao = 0;
    const abrir = () => {
      const minha = ++versao;
      void carregar3(
        area,
        "Carregando e-mails\u2026",
        "N\xE3o foi poss\xEDvel carregar o hist\xF3rico de e-mails.",
        () => listarEmails(destinatario.input.value, aberto3.sel.value, pagina),
        (dados) => desenharEmails(dados, pagina, (destino) => {
          pagina = destino;
          abrir();
        }),
        () => minha === versao
      );
    };
    const aplicar = () => {
      pagina = 1;
      abrir();
    };
    const limpar = () => {
      destinatario.input.value = "";
      aberto3.sel.value = "";
      aplicar();
    };
    destinatario.input.addEventListener("keydown", (evento) => {
      if (evento.key === "Enter") aplicar();
    });
    aberto3.sel.addEventListener("change", aplicar);
    abrir();
    return card(
      "Hist\xF3rico de e-mails",
      h(
        "div",
        { class: "col" },
        msg("info", "Hist\xF3rico somente leitura. Esta tela n\xE3o envia e-mail nem altera registros. O corpo da mensagem e o hash de abertura n\xE3o s\xE3o expostos pela API; destinat\xE1rio, assunto e aberturas v\xEAm da tabela legada mail_logs."),
        h(
          "div",
          { class: "row", style: "align-items:end;flex-wrap:wrap" },
          destinatario.raiz,
          aberto3.raiz,
          h(
            "div",
            { class: "row" },
            btn("Filtrar", aplicar, { tipo: "primary", ico: "search" }),
            btn("Limpar", limpar, { ico: "x" })
          )
        ),
        area
      )
    );
  };
  function desenharEmails(dados, pagina, irPara) {
    const linhas = dados.results.map((item2) => {
      const aberturas = item2.opened ?? 0;
      return h(
        "div",
        { class: "t-row" },
        celula("c stack", h("span", { style: "overflow-wrap:anywhere" }, item2.sent_to || "\u2014")),
        celula("c-lg", item2.subject || "\u2014"),
        celula("c-md small", [
          quando(item2.sent_date),
          item2.sent_date ? h("br") : null,
          item2.sent_date ? h("span", { class: "muted" }, ha(item2.sent_date)) : null
        ]),
        celula("c-md stack", [
          aberturas > 0 ? pill(`Aberto ${numero(aberturas)}\xD7`, "ok", true) : pill("N\xE3o aberto", "warn", true),
          item2.first_opened_time ? h("span", { class: "small muted" }, `1\xAA abertura ${dataHora(item2.first_opened_time)}`) : null
        ])
      );
    });
    return h(
      "div",
      { class: "col" },
      tabela(
        COLUNAS_EMAILS,
        linhas,
        "Nenhum e-mail registrado para os filtros escolhidos.",
        h(
          "span",
          { class: "small muted" },
          "Mais recentes primeiro. O corpo da mensagem n\xE3o \xE9 exibido."
        )
      ),
      paginacao(dados.count, pagina, irPara)
    );
  }
  rota("/admin/operacao", soAdmin2(() => ({
    titulo: "Opera\xE7\xE3o",
    sub: "Estat\xEDsticas, auditoria e hist\xF3rico de e-mails (somente leitura)",
    lateral: ADMIN2,
    acoes: linkBtn("Administra\xE7\xE3o", "#/admin", { tipo: "flat", ico: "back" }),
    corpo: h(
      "div",
      { class: "col", style: "gap:18px" },
      msg("info", "N\xFAmeros agregados e consultas paginadas da instala\xE7\xE3o. Logs e e-mails s\xE3o hist\xF3rico somente leitura; esta \xE1rea n\xE3o envia mensagens, n\xE3o altera registros e n\xE3o exp\xF5e credenciais."),
      secaoEstatisticas(),
      secaoLogs(),
      secaoEmails()
    )
  })));

  // src/pages/estatisticas-historicas.ts
  var STATUS = {
    0: "Na fila",
    1: "Compilando",
    2: "Executando",
    3: "Executando",
    4: "Corrigida",
    5: "Conclu\xEDda",
    6: "Erro de execu\xE7\xE3o",
    7: "Aguardando nota",
    9: "Erro do corretor",
    10: "Executando",
    11: "Na fila"
  };
  var DIAS_PADRAO = 90;
  var MAX_DIAS = 366;
  var numero2 = (n) => n == null ? "\u2014" : n.toLocaleString("pt-BR");
  var percentual = (n) => n == null ? "\u2014" : `${(n * 100).toFixed(0)}%`;
  var segundos = (n) => {
    if (n == null) return "\u2014";
    return n < 60 ? `${n.toFixed(1).replace(".", ",")} s` : `${(n / 60).toFixed(1).replace(".", ",")} min`;
  };
  var rotuloCurto = (iso) => {
    const [, mes, diaMes] = iso.split("-");
    return `${diaMes}/${mes}`;
  };
  var delta = (n, unidade = "") => {
    if (n == null) return "\u2014";
    const sinal = n > 0 ? "+" : "";
    return `${sinal}${n.toLocaleString("pt-BR", { maximumFractionDigits: 2 })}${unidade}`;
  };
  var isoHoje = () => {
    const d = /* @__PURE__ */ new Date();
    const p = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
  };
  var isoDiasAtras = (dias) => {
    const d = /* @__PURE__ */ new Date();
    d.setDate(d.getDate() - dias);
    const p = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
  };
  function grafico(pontos, aria, vazio) {
    if (!pontos.some((p) => p.valor > 0)) {
      return h("div", { class: "empty" }, icon("chart", 28), h("span", null, vazio));
    }
    const max = Math.max(...pontos.map((p) => p.valor), 1);
    const mostrarValor = pontos.length <= 16;
    const passo = Math.max(1, Math.ceil(pontos.length / 6));
    const mostrarRotulo = (i) => pontos.length <= 12 || i === 0 || i === pontos.length - 1 || i % passo === 0;
    const espaco = pontos.length > 60 ? 1 : pontos.length > 30 ? 3 : 8;
    return h(
      "div",
      null,
      h(
        "div",
        { class: "bars", role: "img", "aria-label": aria, style: `gap:${espaco}px` },
        pontos.map((p) => h(
          "div",
          { class: "bar", title: p.titulo },
          mostrarValor ? h("span", { class: "small muted", style: "font-size:10px;white-space:nowrap" }, numero2(p.valor)) : null,
          h("i", { style: `height:${p.valor / max * 100}%` })
        ))
      ),
      h(
        "div",
        { class: "bars-labels", style: `gap:${espaco}px` },
        pontos.map((p, i) => h("span", {
          style: "flex:1 1 0;min-width:0;text-align:center;overflow:hidden;white-space:nowrap"
        }, mostrarRotulo(i) ? p.rotulo : ""))
      )
    );
  }
  var cartaoNumero2 = (rotulo2, valor, detalhe) => h(
    "div",
    { class: "card stat" },
    h("span", { class: "small muted" }, rotulo2),
    h("span", { class: "v" }, valor),
    detalhe ? h("span", { class: "small muted" }, detalhe) : null
  );
  var colunasExercicios = [
    { rotulo: "Exerc\xEDcio", cls: "c-xl" },
    { rotulo: "Entregas", cls: "c-sm", align: "right" },
    { rotulo: "Alunos", cls: "c-sm", align: "right" },
    { rotulo: "Notas", cls: "c-sm", align: "right" },
    { rotulo: "M\xE9dia", cls: "c-sm", align: "right" },
    { rotulo: "Mediana", cls: "c-sm", align: "right" },
    { rotulo: "Conclus\xE3o", cls: "c-md", align: "right" },
    { rotulo: "M\xE9dia antes", cls: "c-md", align: "right" }
  ];
  var linhasExercicios = (exercicios2) => exercicios2.map((e) => h(
    "a",
    { class: "t-row", href: `#/exercicio/${e.id}`, title: `Abrir ${e.title}` },
    celula("c-xl", h(
      "span",
      { class: "stack" },
      h("span", { class: "bold" }, e.title),
      h("span", { class: "small muted" }, `prazo ${dia(e.deadline)}`)
    )),
    celula("c-sm", numero2(e.submissions), "right"),
    celula("c-sm", numero2(e.students), "right"),
    celula("c-sm", numero2(e.graded), "right"),
    celula("c-sm", nota(e.mean), "right"),
    celula("c-sm", nota(e.median), "right"),
    celula("c-md", percentual(e.completion_rate), "right"),
    celula("c-md", nota(e.previous.mean), "right")
  ));
  var linhasOfertas = (ofertas) => ofertas.map((o) => h(
    "a",
    { class: "t-row", href: `#/turma/${o.id}/historico`, title: `Abrir hist\xF3rico de ${o.course_code}` },
    celula("c-xl", h(
      "span",
      { class: "stack" },
      h("span", { class: "bold" }, `${o.course_code} \xB7 ${o.course_title}`),
      h("span", { class: "small muted" }, `#${o.id} \xB7 ${o.year}/${o.term}${o.classroom ? ` \xB7 ${o.classroom}` : ""}`)
    )),
    celula("c-sm", numero2(o.submissions), "right"),
    celula("c-sm", numero2(o.students), "right"),
    celula("c-sm", numero2(o.graded), "right"),
    celula("c-sm", nota(o.mean), "right"),
    celula("c-md", percentual(o.completion_rate), "right")
  ));
  var linhasPeriodos = (periodos) => periodos.map((p) => h(
    "div",
    { class: "t-row" },
    celula("c-lg", h("span", { class: "bold" }, p.period)),
    celula("c-sm", numero2(p.offerings), "right"),
    celula("c-sm", numero2(p.submissions), "right"),
    celula("c-sm", numero2(p.students), "right"),
    celula("c-sm", nota(p.mean), "right"),
    celula("c-sm", nota(p.median), "right")
  ));
  function tabelaComparacao(dados) {
    const chaves = [
      "submissions",
      "students",
      "graded",
      "mean",
      "median",
      "completion_rate"
    ];
    const rotulos = {
      submissions: "Entregas",
      students: "Alunos ativos",
      graded: "Corrigidas",
      mean: "M\xE9dia",
      median: "Mediana",
      completion_rate: "Conclus\xE3o"
    };
    const formatar = (chave, valor) => chave === "mean" || chave === "median" ? nota(valor) : chave === "completion_rate" ? percentual(valor) : numero2(valor);
    const linhas = chaves.map((chave) => {
      const item2 = dados.comparison[chave];
      const variacao = chave === "completion_rate" && item2.delta != null ? `${item2.delta > 0 ? "+" : ""}${(item2.delta * 100).toFixed(1).replace(".", ",")} p.p.` : delta(item2.delta);
      return h(
        "div",
        { class: "t-row" },
        celula("c-lg", rotulos[chave] ?? chave),
        celula("c-sm", formatar(chave, item2.current), "right"),
        celula("c-sm", formatar(chave, item2.previous), "right"),
        celula("c-md", variacao, "right")
      );
    });
    return tabela(
      [
        { rotulo: "M\xE9trica", cls: "c-lg" },
        { rotulo: "Per\xEDodo atual", cls: "c-sm", align: "right" },
        { rotulo: "Per\xEDodo anterior", cls: "c-sm", align: "right" },
        { rotulo: "Varia\xE7\xE3o", cls: "c-md", align: "right" }
      ],
      linhas,
      "Sem dados para comparar.",
      h("span", null, `Anterior: ${dia(dados.previous_period.start)} a ${dia(dados.previous_period.end)}`)
    );
  }
  var opcoesExercicio = (dados) => dados.by_exercise.map((e) => [String(e.id), `${e.title}${e.submissions ? ` (${e.submissions})` : ""}`]);
  function telaHistorico(buscar, opcoes) {
    const hoje = isoHoje();
    const inicio = campo({
      id: "hist-inicio",
      rotulo: "De",
      tipo: "date",
      valor: isoDiasAtras(DIAS_PADRAO - 1)
    });
    const fim = campo({ id: "hist-fim", rotulo: "At\xE9", tipo: "date", valor: hoje });
    const bucket = seletor("hist-bucket", "Agrupamento", [["day", "Di\xE1rio"], ["week", "Semanal"]], "day");
    const exercicio3 = seletor("hist-exercicio", "Exerc\xEDcio", [["", "Todos os exerc\xEDcios"]]);
    const oferta = opcoes.escopo ? seletor("hist-oferta", "Turma", [["", "Todas as turmas"]]) : null;
    const area = h("div");
    const status = h("span", { class: "small muted" }, "");
    let geracao = 0;
    const lerFiltros = () => ({
      offering: oferta?.sel.value ?? "",
      exercise: exercicio3.sel.value,
      start: inicio.input.value,
      end: fim.input.value,
      bucket: bucket.sel.value === "week" ? "week" : "day"
    });
    const intervaloInvalido = (filtros) => {
      if (!filtros.start || !filtros.end) return "Informe a data inicial e a final.";
      const dias = (Date.parse(filtros.end) - Date.parse(filtros.start)) / 864e5 + 1;
      if (!Number.isFinite(dias) || dias < 1) return "A data inicial deve ser anterior ou igual \xE0 final.";
      if (dias > MAX_DIAS) return `O intervalo deve ter no m\xE1ximo ${MAX_DIAS} dias.`;
      return null;
    };
    const atualizarExercicios = (dados) => {
      const atual2 = exercicio3.sel.value;
      const itens = opcoesExercicio(dados);
      exercicio3.sel.replaceChildren(
        h("option", { value: "" }, "Todos os exerc\xEDcios"),
        ...itens.map(([valor, rotulo2]) => h("option", { value: valor }, rotulo2))
      );
      exercicio3.sel.value = itens.some(([valor]) => valor === atual2) ? atual2 : "";
    };
    const controles = h(
      "div",
      { class: "col", style: "gap:12px" },
      h(
        "div",
        { class: "row", style: "align-items:flex-end;flex-wrap:wrap;gap:12px" },
        oferta?.raiz,
        exercicio3.raiz,
        inicio.raiz,
        fim.raiz,
        bucket.raiz,
        btn("Aplicar filtros", () => carregar7(), { tipo: "primary", ico: "search" })
      ),
      h(
        "div",
        { class: "row", style: "flex-wrap:wrap;gap:8px;align-items:center" },
        h("span", { class: "small muted" }, "Atalhos:"),
        [30, 90, 180, 365].map((dias) => btn(`${dias} dias`, () => {
          inicio.input.value = isoDiasAtras(dias - 1);
          fim.input.value = hoje;
          carregar7();
        }, { cls: "flat" })),
        h("span", { class: "small muted" }, "Per\xEDodo anterior \xE9 calculado com a mesma dura\xE7\xE3o."),
        status
      )
    );
    const desenhar3 = (dados) => {
      const total = dados.totals;
      const vazio = total.submissions === 0 ? msg("info", "Nenhuma entrega no per\xEDodo selecionado. Ajuste as datas, o exerc\xEDcio ou a turma.") : null;
      const statusResumo = dados.by_status.length ? h(
        "div",
        { class: "row", style: "flex-wrap:wrap;gap:6px;align-items:center" },
        h("span", { class: "small muted" }, "Status:"),
        dados.by_status.map((s) => pill(
          `${s.label}: ${numero2(s.count)}`,
          s.status === 5 ? "ok" : s.status === 4 || s.status === 6 || s.status === 9 ? "err" : "warn"
        ))
      ) : null;
      const serie = grafico(
        dados.by_day.map((item2) => {
          const detalhe = Object.entries(item2.by_status).map(([chave, valor]) => `${STATUS[Number(chave)] ?? `Status ${chave}`}: ${valor}`).join(" \xB7 ");
          return {
            rotulo: rotuloCurto(item2.date),
            valor: item2.total,
            titulo: `${dia(item2.date)} \xB7 ${item2.total} entrega(s)${detalhe ? ` \xB7 ${detalhe}` : ""}`
          };
        }),
        "Entregas por per\xEDodo",
        "Sem entregas no per\xEDodo."
      );
      const distribuicao = grafico(
        dados.grades.distribution.map((faixa) => ({
          rotulo: faixa.label,
          valor: faixa.count,
          titulo: `${faixa.label}: ${faixa.count} nota(s) (${percentual(faixa.share)})`
        })),
        "Distribui\xE7\xE3o das notas",
        "Sem notas publicadas no per\xEDodo."
      );
      const tabelaExercicios = tabela(
        colunasExercicios,
        linhasExercicios(dados.by_exercise),
        "Nenhum exerc\xEDcio encontrado para os filtros.",
        h("span", null, `${dados.by_exercise.length} exerc\xEDcio(s)`)
      );
      const cards = h(
        "div",
        { class: "stats" },
        cartaoNumero2("Entregas", numero2(total.submissions), `${numero2(total.students)} aluno(s) ativo(s)`),
        cartaoNumero2("M\xE9dia", nota(total.mean), `mediana ${nota(total.median)}`),
        cartaoNumero2("Conclus\xE3o", percentual(total.completion_rate), `${numero2(total.completed_students)} de ${numero2(total.enrolled_students)} aluno(s)`),
        cartaoNumero2("Pendentes", numero2(total.pending), `${numero2(total.graded)} corrigida(s)`),
        cartaoNumero2("Fila (m\xE9dia)", segundos(total.timings.queue.mean_seconds), `mediana ${segundos(total.timings.queue.median_seconds)} \xB7 ${numero2(total.timings.queue.samples)} amostra(s)`),
        cartaoNumero2("Corre\xE7\xE3o (m\xE9dia)", segundos(total.timings.grading.mean_seconds), `mediana ${segundos(total.timings.grading.median_seconds)} \xB7 ${numero2(total.timings.grading.samples)} amostra(s)`)
      );
      const notas = card(
        "Notas",
        h(
          "div",
          { class: "col", style: "gap:12px" },
          h(
            "div",
            { class: "row", style: "gap:18px;flex-wrap:wrap" },
            h("span", null, `Amostras: ${numero2(dados.grades.samples)}`),
            h("span", null, `M\xE9dia: ${nota(dados.grades.mean)}`),
            h("span", null, `Mediana: ${nota(dados.grades.median)}`),
            h("span", null, `M\xEDnima: ${nota(dados.grades.min)}`),
            h("span", null, `M\xE1xima: ${nota(dados.grades.max)}`)
          ),
          distribuicao
        )
      );
      const avisos = [];
      if (dados.limits.truncated.exercises) {
        avisos.push(msg("warn", `A lista foi limitada aos ${dados.limits.max_exercises} exerc\xEDcios com mais entregas. Refine os filtros para ver os demais.`));
      }
      if (dados.scope.offering == null && dados.limits.truncated.offerings) {
        avisos.push(msg("warn", `A vis\xE3o global foi limitada \xE0s ${dados.limits.max_offerings} turmas com mais entregas. Selecione uma turma para ver o detalhe.`));
      }
      const blocos = [
        cards,
        statusResumo,
        avisos,
        vazio,
        card("Entregas por per\xEDodo", serie),
        h(
          "div",
          { class: "two-col" },
          h("div", { class: "main" }, notas),
          h("div", { class: "side" }, card("Per\xEDodo anterior", tabelaComparacao(dados)))
        ),
        card("Exerc\xEDcios", tabelaExercicios)
      ];
      if (dados.by_period.length > 1 || dados.scope.offering == null) {
        blocos.push(card("Per\xEDodos", tabela(
          [
            { rotulo: "Per\xEDodo", cls: "c-lg" },
            { rotulo: "Turmas", cls: "c-sm", align: "right" },
            { rotulo: "Entregas", cls: "c-sm", align: "right" },
            { rotulo: "Alunos", cls: "c-sm", align: "right" },
            { rotulo: "M\xE9dia", cls: "c-sm", align: "right" },
            { rotulo: "Mediana", cls: "c-sm", align: "right" }
          ],
          linhasPeriodos(dados.by_period),
          "Nenhum per\xEDodo com entregas."
        )));
      }
      if (dados.scope.offering == null) {
        blocos.push(card("Turmas", tabela(
          [
            { rotulo: "Turma", cls: "c-xl" },
            { rotulo: "Entregas", cls: "c-sm", align: "right" },
            { rotulo: "Alunos", cls: "c-sm", align: "right" },
            { rotulo: "Corrigidas", cls: "c-sm", align: "right" },
            { rotulo: "M\xE9dia", cls: "c-sm", align: "right" },
            { rotulo: "Conclus\xE3o", cls: "c-md", align: "right" }
          ],
          linhasOfertas(dados.by_offering),
          "Nenhuma turma com entregas no per\xEDodo."
        )));
      }
      return h("div", { class: "col", style: "gap:18px" }, blocos);
    };
    const carregar7 = () => {
      const filtros = lerFiltros();
      const erro2 = intervaloInvalido(filtros);
      if (erro2) {
        area.replaceChildren(msg("warn", erro2));
        return;
      }
      const atual2 = ++geracao;
      status.textContent = "Carregando\u2026";
      area.replaceChildren(esqueleto("Carregando hist\xF3rico\u2026", h("div", { class: "col" }, esqueletoCards(2, "skeleton-chart"), esqueletoTabela(5, 4))));
      void (async () => {
        try {
          const dados = await buscar(filtros);
          if (atual2 !== geracao) return;
          atualizarExercicios(dados);
          status.textContent = `Per\xEDodo: ${dia(dados.scope.start)} a ${dia(dados.scope.end)}.`;
          area.replaceChildren(desenhar3(dados));
        } catch (falha) {
          if (atual2 !== geracao) return;
          status.textContent = "";
          area.replaceChildren(h(
            "div",
            { class: "card empty" },
            icon("alert", 28),
            h("span", { class: "bold" }, "N\xE3o foi poss\xEDvel carregar o hist\xF3rico"),
            h("span", { class: "small" }, mensagemDaApi(falha, "Tente novamente em instantes.")),
            btn("Tentar novamente", () => carregar7(), { ico: "refresh" })
          ));
        }
      })();
    };
    const raiz = h(
      "div",
      { class: "col", style: "gap:18px" },
      card("Filtros", controles),
      area
    );
    carregar7();
    return { raiz, carregar: carregar7, oferta: oferta?.sel ?? null };
  }
  var consulta = (filtros, global) => {
    const q = new URLSearchParams({ start: filtros.start, end: filtros.end, bucket: filtros.bucket });
    if (filtros.exercise) q.set("exercise", filtros.exercise);
    if (global && filtros.offering) q.set("offering", filtros.offering);
    return q.toString();
  };
  var buscarTurma = (id) => async (filtros) => await api(`/offerings/${id}/teaching/statistics/history?${consulta(filtros, false)}`);
  var buscarAdmin = async (filtros) => await api(`/administration/statistics/history?${consulta(filtros, true)}`);
  function semAcesso3(mensagem) {
    return {
      titulo: "Hist\xF3rico",
      lateral: { tipo: "geral" },
      corpo: h(
        "div",
        { class: "card empty" },
        icon("shield", 28),
        h("strong", null, "\xC1rea restrita"),
        h("span", { class: "small" }, mensagem),
        linkBtn("Voltar ao in\xEDcio", "#/")
      )
    };
  }
  function paginaTurma(id) {
    const t = turma(id);
    if (!t || !papelEm(id)) {
      return semAcesso3("Esta turma n\xE3o existe ou voc\xEA n\xE3o participa dela.");
    }
    if (!gerencia(id)) {
      return semAcesso3("O hist\xF3rico completo \xE9 restrito a professores e administradores.");
    }
    const tela = telaHistorico(buscarTurma(id), { escopo: false });
    return {
      titulo: `${t.codigo} \u2014 ${t.nome}`,
      sub: `${t.periodo} \xB7 Hist\xF3rico de entregas e notas`,
      lateral: { tipo: "turma", turmaId: id },
      corpo: tela.raiz
    };
  }
  function carregarOfertas(sel) {
    void (async () => {
      try {
        const ofertas = await api("/offerings");
        const atual2 = sel.value;
        sel.replaceChildren(
          h("option", { value: "" }, "Todas as turmas"),
          ...ofertas.map((o) => h(
            "option",
            { value: String(o.id) },
            `#${o.id} \xB7 ${o.year}/${o.term}${o.classroom ? ` \xB7 ${o.classroom}` : ""}`
          ))
        );
        sel.value = ofertas.some((o) => String(o.id) === atual2) ? atual2 : "";
      } catch {
      }
    })();
  }
  function paginaAdmin() {
    if (usuarioAtual()?.tipo !== "admin") {
      return semAcesso3("A vis\xE3o consolidada \xE9 restrita a administradores.");
    }
    const tela = telaHistorico(buscarAdmin, { escopo: true });
    if (tela.oferta) carregarOfertas(tela.oferta);
    return {
      titulo: "Estat\xEDsticas hist\xF3ricas",
      sub: "Entregas, notas e conclus\xE3o por turma, exerc\xEDcio e per\xEDodo",
      lateral: { tipo: "admin" },
      corpo: tela.raiz
    };
  }
  rota("/turma/:id/historico", (p) => paginaTurma(p["id"] ?? ""));
  rota("/admin/estatisticas", () => paginaAdmin());

  // src/pages/turma-config.ts
  function semAcesso4() {
    return {
      titulo: "Turma n\xE3o encontrada",
      corpo: h(
        "div",
        { class: "card empty" },
        h("span", null, "Esta turma n\xE3o existe ou voc\xEA n\xE3o gerencia esta turma."),
        h("a", { class: "btn", href: "#/turmas" }, "Ver minhas turmas")
      )
    };
  }
  function moldura(id, corpo) {
    const t = turma(id);
    return {
      titulo: `${t.codigo} \u2014 ${t.nome}`,
      sub: `${t.periodo} \xB7 Configura\xE7\xF5es`,
      lateral: { tipo: "turma", turmaId: id },
      corpo
    };
  }
  function cartaoExclusao(id) {
    const codigo = `T${id}`;
    const resumo2 = h("div");
    const erro2 = h("div");
    const confirmacao = campo({
      id: `excluir-${id}`,
      rotulo: `Digite ${codigo} para confirmar`,
      placeholder: codigo,
      autocomplete: "off"
    });
    const excluir = btn("Excluir turma definitivamente", () => executar(), {
      tipo: "danger",
      ico: "trash",
      disabled: true
    });
    const sincronizar = () => {
      excluir.disabled = confirmacao.input.value.trim().toUpperCase() !== codigo.toUpperCase();
    };
    confirmacao.input.addEventListener("input", sincronizar);
    function executar() {
      erro2.replaceChildren();
      excluir.disabled = true;
      void (async () => {
        try {
          await api(`/teaching/offerings/${id}`, {
            method: "DELETE",
            body: JSON.stringify({ confirmation: confirmacao.input.value.trim() })
          });
          await hydrateReal();
          toast(`Turma ${codigo} exclu\xEDda`);
          ir("/turmas");
        } catch (error) {
          const status = error.status;
          const texto2 = error instanceof Error ? error.message : "N\xE3o foi poss\xEDvel excluir a turma.";
          const detalhe = status === 409 && !/nada foi apagado/i.test(texto2) ? `${texto2} Nada foi apagado.` : texto2;
          erro2.replaceChildren(msg("err", detalhe));
          toast(status === 409 ? "Exclus\xE3o bloqueada: existem entregas na turma" : "N\xE3o foi poss\xEDvel excluir a turma");
          sincronizar();
        }
      })();
    }
    void (async () => {
      try {
        const dados = await api(`/teaching/offerings/${id}`);
        const exercicios2 = exerciciosDaTurma(id).length;
        const matriculas2 = participantes(id).length;
        resumo2.replaceChildren(
          h(
            "p",
            null,
            `Ser\xE3o apagados definitivamente: a turma ${dados.delete_confirmation}, ${matriculas2} matr\xEDcula(s), `,
            `${exercicios2} exerc\xEDcio(s), casos, anexos e v\xEDnculos.`
          ),
          h(
            "p",
            { class: "small muted" },
            "Entregas nunca s\xE3o apagadas por cascata. Se qualquer exerc\xEDcio tiver entrega, o servidor responde 409 e nada \xE9 alterado."
          ),
          dados.deliveries > 0 ? msg("warn", `Esta turma tem ${dados.deliveries} entrega(s). A exclus\xE3o ser\xE1 recusada com erro 409 at\xE9 que as entregas sejam removidas.`) : msg("info", "A turma n\xE3o tem entregas. A exclus\xE3o \xE9 definitiva e n\xE3o pode ser desfeita."),
          h(
            "p",
            { class: "small muted" },
            "Para limpar uma turma com hist\xF3rico, arquive a turma ou remova as entregas antes; n\xE3o h\xE1 restaura\xE7\xE3o autom\xE1tica."
          )
        );
      } catch (error) {
        resumo2.replaceChildren(msg("err", error instanceof Error ? error.message : "N\xE3o foi poss\xEDvel carregar a turma."));
      }
    })();
    return card("Excluir turma", h("form", {
      class: "col",
      onsubmit: (event) => {
        event.preventDefault();
        if (!excluir.disabled) executar();
      }
    }, resumo2, confirmacao.raiz, erro2, h("div", { class: "row" }, excluir)));
  }
  function linhaOutbox(item2) {
    const rotulo2 = {
      pending: "Pendente",
      sent: "Enviado",
      failed: "Falhou"
    };
    const tom = {
      pending: "warn",
      sent: "ok",
      failed: "err"
    };
    return h(
      "div",
      { class: "t-row" },
      celula("c stack", [
        h("span", { class: "bold" }, item2.subject),
        h("span", { class: "small muted" }, `${item2.recipients.length} destinat\xE1rio(s) \xB7 ${dataHora(item2.created_at)}`)
      ]),
      celula("c-sm", pill(rotulo2[item2.status], tom[item2.status], item2.status === "pending")),
      celula("c-lg", h("span", { class: "small" }, item2.recipients.join(", "))),
      celula("c-md", h(
        "span",
        { class: "small muted" },
        item2.error || (item2.sent_at ? `Enviado ${dataHora(item2.sent_at)}` : "Sem confirma\xE7\xE3o de entrega")
      ))
    );
  }
  function cartaoEmail(id) {
    const aviso = h("div");
    const lista = h("div", { class: "col" }, esqueleto("Carregando outbox\u2026", esqueletoTabela(3, 4)));
    const resultado = h("div");
    const erro2 = h("div");
    const assunto = campo({
      id: `mail-assunto-${id}`,
      rotulo: "Assunto",
      placeholder: "Aviso sobre a pr\xF3xima entrega",
      obrigatorio: true
    });
    const corpo = h("textarea", {
      id: `mail-corpo-${id}`,
      class: "input",
      rows: 6,
      placeholder: "Mensagem que ser\xE1 enviada aos participantes da turma.",
      "aria-label": "Mensagem para a turma"
    });
    const enviar3 = btn("Enviar para a turma", () => enviarMensagem(), { tipo: "primary", ico: "mail" });
    function desenhar3(caixa) {
      aviso.replaceChildren(caixa.smtp_configured ? msg("info", `SMTP configurado via ${caixa.delivery_backend}. A entrega externa ainda n\xE3o foi validada.`) : msg("warn", "SMTP n\xE3o configurado / n\xE3o validado: o envio fica registrado no outbox como pendente e n\xE3o \xE9 entregue."));
      lista.replaceChildren(caixa.items.length ? tabela(
        [
          { rotulo: "Mensagem", cls: "c" },
          { rotulo: "Estado", cls: "c-sm" },
          { rotulo: "Destinat\xE1rios", cls: "c-lg" },
          { rotulo: "Detalhe", cls: "c-md" }
        ],
        caixa.items.map(linhaOutbox),
        "Nenhuma mensagem registrada."
      ) : h("div", { class: "card empty" }, h("span", null, "Nenhuma mensagem registrada nesta turma.")));
    }
    async function recarregar() {
      try {
        desenhar3(await api(`/offerings/${id}/teaching/mail`));
      } catch (error) {
        lista.replaceChildren(msg("err", error instanceof Error ? error.message : "N\xE3o foi poss\xEDvel ler o outbox."));
      }
    }
    function enviarMensagem() {
      erro2.replaceChildren();
      resultado.replaceChildren();
      const texto2 = assunto.input.value.trim();
      const mensagem = corpo.value;
      if (!texto2 || !mensagem.trim()) {
        erro2.replaceChildren(msg("err", "Informe o assunto e a mensagem antes de enviar."));
        return;
      }
      enviar3.disabled = true;
      void (async () => {
        try {
          const resposta = await api(`/offerings/${id}/teaching/mail`, {
            method: "POST",
            body: JSON.stringify({ subject: texto2, message: mensagem })
          });
          if (resposta.status === "sent") resultado.replaceChildren(msg("ok", resposta.detail));
          else if (resposta.status === "failed") resultado.replaceChildren(msg("err", resposta.detail));
          else resultado.replaceChildren(msg("warn", resposta.detail));
          assunto.input.value = "";
          corpo.value = "";
          await recarregar();
        } catch (error) {
          erro2.replaceChildren(msg("err", error instanceof Error ? error.message : "N\xE3o foi poss\xEDvel registrar o envio."));
        } finally {
          enviar3.disabled = false;
        }
      })();
    }
    void recarregar();
    return card("E-mail para a turma", h(
      "div",
      { class: "col" },
      aviso,
      h(
        "div",
        { class: "field" },
        h("label", { for: `mail-corpo-${id}` }, "Mensagem"),
        corpo
      ),
      assunto.raiz,
      h("div", { class: "row" }, enviar3),
      erro2,
      resultado,
      card("Outbox", lista)
    ));
  }
  function cartaoDadosTurma(id) {
    const sala = campo({ id: `cfg-sala-${id}`, rotulo: "Identifica\xE7\xE3o da turma", placeholder: "Turma A" });
    const fim = campo({ id: `cfg-fim-${id}`, rotulo: "Data de encerramento", tipo: "date" });
    const aberta = check("Permitir matr\xEDcula por c\xF3digo", false, () => {
    });
    const codigoEl = h("code", { style: "font-size:15px;font-weight:600" }, "\u2014");
    const feedback = h("div");
    const salvar2 = btn("Salvar configura\xE7\xF5es", () => {
      feedback.replaceChildren();
      salvar2.disabled = true;
      void (async () => {
        try {
          await api(`/teaching/offerings/${id}`, {
            method: "PATCH",
            body: JSON.stringify({
              classroom: sala.input.value.trim(),
              ...fim.input.value ? { end_date: fim.input.value } : {},
              visible_to_enroll: aberta.input.checked
            })
          });
          await hydrateReal();
          feedback.replaceChildren(msg("ok", "Configura\xE7\xF5es da turma salvas."));
          toast("Configura\xE7\xF5es salvas");
        } catch (error) {
          feedback.replaceChildren(msg("err", error instanceof Error ? error.message : "N\xE3o foi poss\xEDvel salvar."));
        } finally {
          salvar2.disabled = false;
        }
      })();
    }, { tipo: "primary" });
    const rotacionar = btn("Gerar novo c\xF3digo", () => {
      feedback.replaceChildren();
      rotacionar.disabled = true;
      void (async () => {
        try {
          const res = await api(`/offerings/${id}/teaching/enrollment-code/rotate`, {
            method: "POST",
            body: JSON.stringify({ open: aberta.input.checked })
          });
          codigoEl.textContent = res.enrollment_code;
          aberta.input.checked = res.visible_to_enroll;
          await hydrateReal();
          feedback.replaceChildren(msg("ok", `Novo c\xF3digo gerado: ${res.enrollment_code}`));
          toast("Novo c\xF3digo de matr\xEDcula gerado");
        } catch (error) {
          feedback.replaceChildren(msg("err", error instanceof Error ? error.message : "N\xE3o foi poss\xEDvel gerar novo c\xF3digo."));
        } finally {
          rotacionar.disabled = false;
        }
      })();
    }, { ico: "refresh" });
    void (async () => {
      try {
        const dados = await api(`/teaching/offerings/${id}`);
        sala.input.value = dados.classroom ?? "";
        fim.input.value = (dados.end_date ?? "").slice(0, 10);
        aberta.input.checked = Boolean(dados.visible_to_enroll);
        codigoEl.textContent = dados.enrollment_code || "\u2014";
      } catch (error) {
        feedback.replaceChildren(msg("err", error instanceof Error ? error.message : "N\xE3o foi poss\xEDvel carregar dados da turma."));
      }
    })();
    return card("Dados e matr\xEDcula da turma", h(
      "div",
      { class: "col" },
      h("div", { class: "row" }, sala.raiz, fim.raiz),
      aberta.raiz,
      h(
        "div",
        { class: "row", style: "align-items:center" },
        h("span", { class: "small muted" }, "C\xF3digo atual:"),
        codigoEl,
        btn("Copiar", () => {
          void navigator.clipboard?.writeText(codigoEl.textContent ?? "");
          toast("C\xF3digo copiado");
        }, { ico: "copy" }),
        rotacionar
      ),
      h("div", { class: "row" }, salvar2),
      feedback
    ));
  }
  rota("/turma/:id/config", (p) => {
    const id = p["id"] ?? "";
    return turma(id) && gerencia(id) ? moldura(id, h("div", { class: "col", style: "gap:18px" }, cartaoDadosTurma(id), cartaoEmail(id), cartaoExclusao(id))) : semAcesso4();
  });

  // src/pages/administracao.ts
  var ADMIN3 = { tipo: "admin" };
  var NOTA_CONTAS = "As contas s\xE3o criadas pelo operador da instala\xE7\xE3o com o comando create_account. Sem SMTP n\xE3o h\xE1 convite por e-mail, por isso esta tela n\xE3o cria contas.";
  var NOTA_SEM_EXCLUSAO = "A API de administra\xE7\xE3o oferece cria\xE7\xE3o e edi\xE7\xE3o; a exclus\xE3o de institui\xE7\xF5es e disciplinas n\xE3o est\xE1 dispon\xEDvel nesta vers\xE3o.";
  function semAcesso5() {
    return {
      titulo: "\xC1rea de administra\xE7\xE3o",
      lateral: ADMIN3,
      corpo: h(
        "div",
        { class: "card empty" },
        icon("shield", 28),
        h("strong", null, "\xC1rea restrita a administradores"),
        h("span", { class: "small" }, "Sua conta n\xE3o tem o papel de administrador nesta instala\xE7\xE3o."),
        linkBtn("Voltar ao in\xEDcio", "#/")
      )
    };
  }
  var soAdmin3 = (pagina) => () => usuarioAtual()?.tipo === "admin" ? pagina() : semAcesso5();
  async function carregar4(area, enquanto, padrao, buscar, desenhar3, continua = () => true) {
    await carregarSecao({
      chave: `admin:${enquanto}`,
      ttlMs: 15e3,
      signal: sinalSessao(),
      buscar: () => buscar(),
      aoCarregar: () => {
        if (!continua()) return;
        area.replaceChildren(esqueleto(enquanto, h("div", { class: "col" }, esqueletoCards(4), esqueletoTabela(4, 4))));
      },
      desenhar: (dados, atualizando) => {
        if (!continua()) return;
        area.replaceChildren(
          ...atualizando ? [h("span", { class: "small muted", role: "status" }, "Atualizando\u2026")] : [],
          desenhar3(dados)
        );
      },
      aoErro: (mensagem, repetir) => {
        if (!continua()) return;
        area.replaceChildren(h(
          "div",
          { class: "card empty" },
          icon("alert", 28),
          h("span", { class: "bold" }, "N\xE3o foi poss\xEDvel carregar os dados"),
          h("span", { class: "small" }, mensagem),
          btn("Tentar novamente", repetir, { ico: "refresh" })
        ));
      },
      erroPadrao: padrao
    });
  }
  var numero3 = (n) => n.toLocaleString("pt-BR");
  var COLUNAS_ATIVIDADE = [
    { rotulo: "Envio", cls: "c-sm" },
    { rotulo: "Autor", cls: "c" },
    { rotulo: "Exerc\xEDcio", cls: "c-lg" },
    { rotulo: "Quando", cls: "c-md" },
    { rotulo: "Etapa", cls: "c-md" },
    { rotulo: "Nota", cls: "c-sm", align: "right" }
  ];
  var notaDaEntrega2 = (score) => {
    if (score == null || score.trim() === "") return "\u2014";
    const valor = Number(score);
    return Number.isFinite(valor) ? valor.toFixed(1).replace(".", ",") : "\u2014";
  };
  function exercicioDaAtividade(id) {
    const exercicio3 = estado.exercicios.find((e) => e.id === String(id));
    if (!exercicio3) return null;
    const turma2 = estado.turmas.find((t) => t.id === exercicio3.turmaId);
    return { titulo: exercicio3.titulo, turma: turma2 ? `${turma2.codigo} \xB7 ${turma2.periodo}` : "" };
  }
  function linhaAtividade(item2) {
    const etapa2 = etapaDaEntrega(item2.status);
    const exercicio3 = exercicioDaAtividade(item2.exercise_id);
    return h(
      "a",
      { class: "t-row", href: `#/submissao/${item2.id}` },
      celula("c-sm bold", `#${item2.id}`),
      celula("c stack", [h("span", { style: "overflow-wrap:anywhere" }, item2.user_email_id)]),
      celula("c-lg stack", [
        h("span", null, exercicio3?.titulo ?? `Exerc\xEDcio #${item2.exercise_id}`),
        exercicio3?.turma ? h("span", { class: "small muted" }, exercicio3.turma) : null
      ]),
      celula("c-md small", [dataHora(item2.commit_time), h("br"), h("span", { class: "muted" }, ha(item2.commit_time))]),
      celula("c-md", pill(etapa2.texto, etapa2.tom, etapa2.tom === "ok")),
      celula("c-sm bold", notaDaEntrega2(item2.score), "right")
    );
  }
  var buscarResumo = async () => {
    const [contas, atividade, instituicoes, disciplinas] = await Promise.all([
      listarContas(),
      listarAtividade(),
      listarInstituicoes(),
      listarDisciplinas()
    ]);
    return { contas, atividade, instituicoes, disciplinas };
  };
  var cartaoNumero3 = (rotulo2, valor, detalhe) => h(
    "div",
    { class: "card stat" },
    h("span", { class: "small muted" }, rotulo2),
    h("span", { class: "v" }, valor),
    h("span", { class: "small muted" }, detalhe)
  );
  function desenharResumo(dados) {
    const comAcesso = dados.contas.filter((c) => c.type >= 3).length;
    const pendentes = dados.contas.filter((c) => !c.confirmed).length;
    const atalhos = [
      { href: "#/admin/usuarios", icone: "users", titulo: "Contas", detalhe: `${numero3(dados.contas.length)} na listagem \xB7 pap\xE9is, acesso e institui\xE7\xE3o` },
      { href: "#/admin/atividade", icone: "clock", titulo: "Atividade", detalhe: `${numero3(dados.atividade.length)} entrega(s) recente(s)` },
      { href: "#/admin/instituicoes", icone: "shield", titulo: "Institui\xE7\xF5es", detalhe: `${numero3(dados.instituicoes.length)} cadastrada(s)` },
      { href: "#/admin/disciplinas", icone: "book", titulo: "Disciplinas", detalhe: `${numero3(dados.disciplinas.length)} cadastrada(s)` },
      { href: "#/admin/smtp", icone: "settings", titulo: "E-mail (SMTP)", detalhe: "Servidor de sa\xEDda, credenciais e teste de envio" },
      { href: "#/admin/linguagens", icone: "file", titulo: "Linguagens", detalhe: "Ativar ou desativar linguagens e formatos permitidos" },
      { href: "#/admin/operacao", icone: "chart", titulo: "Opera\xE7\xE3o", detalhe: "Logs de auditoria, e-mails enviados e m\xE9tricas" }
    ];
    return h(
      "div",
      { class: "col", style: "gap:18px" },
      h(
        "div",
        { class: "stats" },
        cartaoNumero3("Contas na listagem", numero3(dados.contas.length), "a API devolve at\xE9 100 por busca"),
        cartaoNumero3("Com acesso administrativo", numero3(comAcesso), "pap\xE9is 3 e 4"),
        cartaoNumero3("Contas n\xE3o confirmadas", numero3(pendentes), "n\xE3o entram no sistema"),
        cartaoNumero3("Institui\xE7\xF5es", numero3(dados.instituicoes.length), "cadastro acad\xEAmico"),
        cartaoNumero3("Disciplinas", numero3(dados.disciplinas.length), "cursos vinculados"),
        cartaoNumero3("Entregas recentes", numero3(dados.atividade.length), "at\xE9 100 por consulta")
      ),
      card("Atalhos", h("div", { class: "grid" }, atalhos.map((a) => h(
        "a",
        { class: "card link-card", href: a.href },
        h("span", { class: "row", style: "gap:8px" }, icon(a.icone), h("span", { class: "bold" }, a.titulo)),
        h("span", { class: "small muted" }, a.detalhe)
      )))),
      card(
        "Entregas recentes",
        tabela(COLUNAS_ATIVIDADE, dados.atividade.slice(0, 6).map(linhaAtividade), "Nenhuma entrega registrada na instala\xE7\xE3o."),
        linkBtn("Ver toda a atividade", "#/admin/atividade"),
        false
      )
    );
  }
  rota("/admin", soAdmin3(() => {
    const area = h("div");
    const abrir = () => {
      void carregar4(area, "Carregando resumo\u2026", "N\xE3o foi poss\xEDvel carregar o resumo da administra\xE7\xE3o.", buscarResumo, desenharResumo);
    };
    abrir();
    return {
      titulo: "Administra\xE7\xE3o",
      sub: "Vis\xE3o geral da instala\xE7\xE3o",
      lateral: ADMIN3,
      acoes: btn("Atualizar", abrir, { ico: "refresh" }),
      corpo: h(
        "div",
        { class: "col" },
        msg("info", "\xC1rea restrita a administradores. Os n\xFAmeros v\xEAm da API de administra\xE7\xE3o e respeitam os limites de cada consulta."),
        area
      )
    };
  }));
  function linhaConta(conta, eu, instituicoes, recarregar) {
    const instituicao = conta.university_id == null ? null : instituicoes.get(conta.university_id) ?? null;
    return h(
      "div",
      { class: "t-row" },
      celula("c stack", [
        h("span", { class: "bold" }, `${conta.name}${eu ? " (voc\xEA)" : ""}`),
        h("span", { class: "small muted", style: "overflow-wrap:anywhere" }, conta.email)
      ]),
      celula("c-md", pill(rotuloPapel(conta.type), conta.type >= 2 ? "info" : conta.type === 1 ? "warn" : "")),
      celula("c-lg stack", [
        h("span", null, instituicao ? `${instituicao.abbreviation} \u2014 ${instituicao.name}` : conta.university_id == null ? "Sem institui\xE7\xE3o" : `Institui\xE7\xE3o #${conta.university_id} (n\xE3o encontrada)`),
        instituicao?.student_identifier_text ? h("span", { class: "small muted" }, instituicao.student_identifier_text) : null
      ]),
      celula("c-md", conta.confirmed ? pill("Confirmada", "ok", true) : pill("N\xE3o confirmada", "warn", true)),
      celula("c-md right", btn("Editar", () => editarConta(conta, [...instituicoes.values()], recarregar), { ico: "edit", titulo: `Editar ${conta.email}` }))
    );
  }
  function desenharContas(contas, instituicoes, recarregar) {
    const porId = new Map(instituicoes.map((u) => [u.id, u]));
    const meuEmail = usuarioAtual()?.email.toLowerCase();
    const linhas = contas.map((conta) => linhaConta(conta, conta.email.toLowerCase() === meuEmail, porId, recarregar));
    const limite = contas.length >= 100;
    return card(
      null,
      tabela(
        [
          { rotulo: "Conta", cls: "c" },
          { rotulo: "Papel global", cls: "c-md" },
          { rotulo: "Institui\xE7\xE3o", cls: "c-lg" },
          { rotulo: "Acesso", cls: "c-md" },
          { rotulo: "", cls: "c-md" }
        ],
        linhas,
        "Nenhuma conta corresponde \xE0 busca.",
        [
          h("span", null, `${numero3(contas.length)} conta(s)`),
          h("span", null, limite ? "Limite de 100 contas por busca; refine o termo." : "Ordenadas por nome.")
        ]
      ),
      null,
      false
    );
  }
  function editarConta(conta, instituicoes, recarregar) {
    const eu = usuarioAtual()?.email.toLowerCase() === conta.email.toLowerCase();
    const nome = campo({ id: "conta-nome", rotulo: "Nome", valor: conta.name, obrigatorio: true, dica: "At\xE9 255 caracteres." });
    nome.input.maxLength = 255;
    const opcoesPapel = PAPEIS.map(([valor, rotulo2]) => [String(valor), rotulo2]);
    const papel2 = seletor("conta-papel", "Papel global", opcoesPapel, String(conta.type));
    const acesso = check("Conta confirmada (pode entrar no sistema)", conta.confirmed);
    const opcoesInstituicao = [
      ["", "Sem institui\xE7\xE3o"],
      ...instituicoes.map((u) => [String(u.id), `${u.abbreviation} \u2014 ${u.name}`])
    ];
    if (conta.university_id != null && !instituicoes.some((u) => u.id === conta.university_id)) {
      opcoesInstituicao.push([String(conta.university_id), `Institui\xE7\xE3o #${conta.university_id} (n\xE3o encontrada)`]);
    }
    const original = conta.university_id == null ? "" : String(conta.university_id);
    const instituicao = seletor("conta-instituicao", "Institui\xE7\xE3o", opcoesInstituicao, original);
    if (eu) {
      papel2.sel.disabled = true;
      acesso.input.disabled = true;
    }
    const erro2 = h("div");
    const salvar2 = async (fechar) => {
      const name = nome.input.value.trim();
      if (!name) {
        erro2.replaceChildren(msg("err", "Informe o nome da conta."));
        nome.input.focus();
        return;
      }
      const dados = { name };
      if (instituicao.sel.value !== original) {
        dados.university_id = instituicao.sel.value === "" ? null : Number(instituicao.sel.value);
      }
      if (!eu) {
        dados.type = Number(papel2.sel.value);
        dados.confirmed = acesso.input.checked;
      }
      try {
        await atualizarConta(conta.email, dados);
        fechar();
        toast("Conta atualizada");
        recarregar();
      } catch (falha) {
        erro2.replaceChildren(msg("err", mensagemDaApi(falha, "N\xE3o foi poss\xEDvel salvar a conta.")));
      }
    };
    dialogo(`Editar ${conta.email}`, [
      eu ? msg("info", "Esta \xE9 a sua conta. O papel e o acesso n\xE3o podem ser alterados por voc\xEA; pe\xE7a a outro administrador.") : null,
      erro2,
      nome.raiz,
      papel2.raiz,
      instituicao.raiz,
      acesso.raiz
    ], (fechar) => [
      btn("Cancelar", fechar),
      btn("Salvar conta", () => {
        void salvar2(fechar);
      }, { tipo: "primary" })
    ]);
  }
  rota("/admin/usuarios", soAdmin3(() => {
    const busca = h("input", {
      id: "busca-contas",
      class: "input",
      type: "search",
      placeholder: "Nome ou e-mail",
      "aria-label": "Buscar conta",
      style: "flex:1 1 240px;max-width:360px"
    });
    busca.maxLength = 255;
    const area = h("div");
    let versao = 0;
    let temporizador = 0;
    const buscar = async () => {
      const [contas, instituicoes] = await Promise.all([listarContas(busca.value), listarInstituicoes()]);
      return { contas, instituicoes };
    };
    const abrir = () => {
      const minha = ++versao;
      void carregar4(
        area,
        "Carregando contas\u2026",
        "N\xE3o foi poss\xEDvel carregar as contas.",
        buscar,
        (dados) => desenharContas(dados.contas, dados.instituicoes, abrir),
        () => minha === versao
      );
    };
    busca.addEventListener("input", () => {
      window.clearTimeout(temporizador);
      temporizador = window.setTimeout(abrir, 300);
    });
    abrir();
    return {
      titulo: "Contas",
      sub: "Pap\xE9is globais, confirma\xE7\xE3o de acesso e institui\xE7\xE3o",
      lateral: ADMIN3,
      acoes: btn("Atualizar", abrir, { ico: "refresh" }),
      corpo: h(
        "div",
        { class: "col" },
        msg("info", NOTA_CONTAS),
        h("div", { class: "row" }, h("label", { class: "bold", for: "busca-contas" }, "Buscar:"), busca),
        area
      )
    };
  }));
  function desenharAtividade(lista) {
    if (!lista.length) {
      return card(null, tabela(COLUNAS_ATIVIDADE, [], "Nenhuma entrega registrada na instala\xE7\xE3o."), null, false);
    }
    const filtro = h(
      "select",
      { id: "filtro-atividade", class: "input", "aria-label": "Filtrar por etapa", style: "width:auto" },
      h("option", { value: "" }, "Todas as etapas"),
      h("option", { value: "fila" }, "Na fila"),
      h("option", { value: "andamento" }, "Em corre\xE7\xE3o"),
      h("option", { value: "finalizada" }, "Finalizadas")
    );
    const corpo = h("div");
    const desenharLinhas = () => {
      const escolha = filtro.value;
      const filtradas = lista.filter((item2) => {
        const etapa2 = etapaDaEntrega(item2.status).texto;
        if (escolha === "fila") return etapa2 === "Na fila";
        if (escolha === "andamento") return etapa2 === "Compilando" || etapa2 === "Executando";
        if (escolha === "finalizada") return etapa2 === "Finalizada";
        return true;
      });
      corpo.replaceChildren(tabela(
        COLUNAS_ATIVIDADE,
        filtradas.map(linhaAtividade),
        "Nenhuma entrega nesta etapa.",
        [
          h("span", null, `${numero3(filtradas.length)} de ${numero3(lista.length)} entrega(s)`),
          h("span", null, "Mais recentes primeiro.")
        ]
      ));
    };
    filtro.addEventListener("change", desenharLinhas);
    desenharLinhas();
    return h(
      "div",
      { class: "col" },
      h("div", { class: "row" }, h("label", { class: "bold", for: "filtro-atividade" }, "Etapa:"), filtro),
      card(null, corpo, null, false)
    );
  }
  rota("/admin/atividade", soAdmin3(() => {
    const area = h("div");
    const abrir = () => {
      void carregar4(area, "Carregando atividade\u2026", "N\xE3o foi poss\xEDvel carregar a atividade.", listarAtividade, desenharAtividade);
    };
    abrir();
    return {
      titulo: "Atividade",
      sub: "\xDAltimas entregas registradas na instala\xE7\xE3o",
      lateral: ADMIN3,
      acoes: btn("Atualizar", abrir, { ico: "refresh" }),
      corpo: h(
        "div",
        { class: "col" },
        msg("info", "A consulta devolve no m\xE1ximo 100 entregas, das mais recentes para as mais antigas. A etapa vem do status legado da entrega."),
        area
      )
    };
  }));
  var COLUNAS_INSTITUICOES = [
    { rotulo: "Sigla", cls: "c-sm" },
    { rotulo: "Institui\xE7\xE3o", cls: "c" },
    { rotulo: "UF", cls: "c-sm" },
    { rotulo: "Tipo", cls: "c-sm" },
    { rotulo: "", cls: "c-md" }
  ];
  function desenharInstituicoes(lista, recarregar) {
    const linhas = lista.map((instituicao) => h(
      "div",
      { class: "t-row" },
      celula("c-sm bold", instituicao.abbreviation),
      celula("c stack", [
        h("span", null, instituicao.name),
        instituicao.student_identifier_text ? h("span", { class: "small muted" }, `Identificador do aluno: ${instituicao.student_identifier_text}`) : null
      ]),
      celula("c-sm", instituicao.state ?? "\u2014"),
      celula("c-sm", instituicao.type == null ? "\u2014" : String(instituicao.type)),
      celula("c-md right", btn("Editar", () => editarInstituicao(instituicao, recarregar), { ico: "edit", titulo: `Editar ${instituicao.name}` }))
    ));
    return card(null, tabela(
      COLUNAS_INSTITUICOES,
      linhas,
      "Nenhuma institui\xE7\xE3o cadastrada. Crie a primeira em \u201CNova institui\xE7\xE3o\u201D.",
      h("span", null, `${numero3(lista.length)} institui\xE7\xE3o(\xF5es)`)
    ), null, false);
  }
  function editarInstituicao(atual2, recarregar) {
    const sigla = campo({ id: "inst-sigla", rotulo: "Sigla", valor: atual2?.abbreviation ?? "", obrigatorio: true, dica: "At\xE9 20 caracteres." });
    sigla.input.maxLength = 20;
    const nome = campo({ id: "inst-nome", rotulo: "Nome", valor: atual2?.name ?? "", obrigatorio: true, dica: "At\xE9 210 caracteres." });
    nome.input.maxLength = 210;
    const identificador = campo({
      id: "inst-identificador",
      rotulo: "Texto do identificador do aluno",
      valor: atual2?.student_identifier_text ?? "",
      dica: "Opcional, at\xE9 40 caracteres. Ex.: N\xFAmero USP."
    });
    identificador.input.maxLength = 40;
    const uf = campo({ id: "inst-uf", rotulo: "UF", valor: atual2?.state ?? "", dica: "Opcional, at\xE9 5 caracteres." });
    uf.input.maxLength = 5;
    const tipo = campo({
      id: "inst-tipo",
      rotulo: "Tipo",
      tipo: "number",
      valor: atual2?.type == null ? "" : String(atual2.type),
      dica: "Opcional. Campo legado num\xE9rico."
    });
    const erro2 = h("div");
    const salvar2 = async (fechar) => {
      const abbreviation = sigla.input.value.trim();
      const name = nome.input.value.trim();
      const texto2 = tipo.input.value.trim();
      if (!abbreviation || !name) {
        erro2.replaceChildren(msg("err", "Informe a sigla e o nome da institui\xE7\xE3o."));
        if (!abbreviation) sigla.input.focus();
        else nome.input.focus();
        return;
      }
      if (texto2 && !/^\d+$/.test(texto2)) {
        erro2.replaceChildren(msg("err", "O tipo deve ser um n\xFAmero inteiro."));
        tipo.input.focus();
        return;
      }
      const dados = {
        abbreviation,
        name,
        student_identifier_text: identificador.input.value.trim() || null,
        state: uf.input.value.trim() || null,
        type: texto2 ? Number(texto2) : null
      };
      try {
        if (atual2) await atualizarInstituicao(atual2.id, dados);
        else await criarInstituicao(dados);
        fechar();
        toast(atual2 ? "Institui\xE7\xE3o atualizada" : "Institui\xE7\xE3o criada");
        recarregar();
      } catch (falha) {
        erro2.replaceChildren(msg("err", mensagemDaApi(falha, "N\xE3o foi poss\xEDvel salvar a institui\xE7\xE3o.")));
      }
    };
    dialogo(atual2 ? `Editar ${atual2.abbreviation}` : "Nova institui\xE7\xE3o", [
      erro2,
      sigla.raiz,
      nome.raiz,
      h("div", { class: "row" }, uf.raiz, tipo.raiz),
      identificador.raiz
    ], (fechar) => [
      btn("Cancelar", fechar),
      btn(atual2 ? "Salvar" : "Criar institui\xE7\xE3o", () => {
        void salvar2(fechar);
      }, { tipo: "primary" })
    ]);
  }
  rota("/admin/instituicoes", soAdmin3(() => {
    const area = h("div");
    const abrir = () => {
      void carregar4(
        area,
        "Carregando institui\xE7\xF5es\u2026",
        "N\xE3o foi poss\xEDvel carregar as institui\xE7\xF5es.",
        listarInstituicoes,
        (lista) => desenharInstituicoes(lista, abrir)
      );
    };
    abrir();
    return {
      titulo: "Institui\xE7\xF5es",
      sub: "Cadastro acad\xEAmico usado por disciplinas e contas",
      lateral: ADMIN3,
      acoes: btn("Nova institui\xE7\xE3o", () => editarInstituicao(null, abrir), { tipo: "primary", ico: "plus" }),
      corpo: h(
        "div",
        { class: "col" },
        msg("info", NOTA_SEM_EXCLUSAO),
        area
      )
    };
  }));
  var COLUNAS_DISCIPLINAS = [
    { rotulo: "C\xF3digo", cls: "c-sm" },
    { rotulo: "T\xEDtulo", cls: "c" },
    { rotulo: "Institui\xE7\xE3o", cls: "c-lg" },
    { rotulo: "", cls: "c-md" }
  ];
  function desenharDisciplinas(lista, instituicoes, recarregar) {
    const porId = new Map(instituicoes.map((u) => [u.id, u]));
    const linhas = lista.map((disciplina) => {
      const instituicao = porId.get(disciplina.university_id);
      return h(
        "div",
        { class: "t-row" },
        celula("c-sm bold", disciplina.code),
        celula("c", disciplina.title),
        celula("c-lg stack", [
          h("span", null, instituicao ? instituicao.abbreviation : `Institui\xE7\xE3o #${disciplina.university_id}`),
          instituicao ? h("span", { class: "small muted" }, instituicao.name) : null
        ]),
        celula("c-md right", btn("Editar", () => editarDisciplina(disciplina, instituicoes, recarregar), { ico: "edit", titulo: `Editar ${disciplina.code}` }))
      );
    });
    return card(
      "Disciplinas cadastradas",
      h(
        "div",
        { class: "col" },
        instituicoes.length ? null : msg("warn", h(
          "div",
          { class: "col" },
          "Cadastre uma institui\xE7\xE3o antes de criar disciplinas.",
          linkBtn("Ir para institui\xE7\xF5es", "#/admin/instituicoes")
        )),
        tabela(
          COLUNAS_DISCIPLINAS,
          linhas,
          "Nenhuma disciplina cadastrada.",
          h("span", null, `${numero3(lista.length)} disciplina(s)`)
        )
      ),
      btn("Nova disciplina", () => editarDisciplina(null, instituicoes, recarregar), {
        tipo: "primary",
        ico: "plus",
        disabled: instituicoes.length === 0,
        titulo: instituicoes.length ? "Criar disciplina" : "Cadastre uma institui\xE7\xE3o primeiro"
      })
    );
  }
  function editarDisciplina(atual2, instituicoes, recarregar) {
    if (!instituicoes.length) {
      toast("Cadastre uma institui\xE7\xE3o antes de criar disciplinas.");
      return;
    }
    const codigo = campo({ id: "disc-codigo", rotulo: "C\xF3digo", valor: atual2?.code ?? "", obrigatorio: true, dica: "At\xE9 16 caracteres." });
    codigo.input.maxLength = 16;
    const titulo = campo({ id: "disc-titulo", rotulo: "T\xEDtulo", valor: atual2?.title ?? "", obrigatorio: true, dica: "At\xE9 255 caracteres." });
    titulo.input.maxLength = 255;
    const opcoes = instituicoes.map((u) => [String(u.id), `${u.abbreviation} \u2014 ${u.name}`]);
    const orfa = atual2 != null && !instituicoes.some((u) => u.id === atual2.university_id);
    if (orfa) opcoes.unshift(["", "Selecione uma institui\xE7\xE3o"]);
    const selecionada = orfa ? "" : atual2 ? String(atual2.university_id) : String(instituicoes[0].id);
    const instituicao = seletor("disc-instituicao", "Institui\xE7\xE3o", opcoes, selecionada);
    const erro2 = h("div");
    const salvar2 = async (fechar) => {
      const code = codigo.input.value.trim();
      const title = titulo.input.value.trim();
      if (!code || !title) {
        erro2.replaceChildren(msg("err", "Informe o c\xF3digo e o t\xEDtulo da disciplina."));
        if (!code) codigo.input.focus();
        else titulo.input.focus();
        return;
      }
      if (!instituicao.sel.value) {
        erro2.replaceChildren(msg("err", "Selecione a institui\xE7\xE3o da disciplina."));
        instituicao.sel.focus();
        return;
      }
      const dados = { code, title, university_id: Number(instituicao.sel.value) };
      try {
        if (atual2) await atualizarDisciplina(atual2.id, dados);
        else await criarDisciplina(dados);
        fechar();
        toast(atual2 ? "Disciplina atualizada" : "Disciplina criada");
        recarregar();
      } catch (falha) {
        erro2.replaceChildren(msg("err", mensagemDaApi(falha, "N\xE3o foi poss\xEDvel salvar a disciplina.")));
      }
    };
    dialogo(atual2 ? `Editar ${atual2.code}` : "Nova disciplina", [
      orfa ? msg("warn", "A institui\xE7\xE3o atual desta disciplina n\xE3o existe mais. Selecione outra para salvar.") : null,
      erro2,
      codigo.raiz,
      titulo.raiz,
      instituicao.raiz
    ], (fechar) => [
      btn("Cancelar", fechar),
      btn(atual2 ? "Salvar" : "Criar disciplina", () => {
        void salvar2(fechar);
      }, { tipo: "primary" })
    ]);
  }
  rota("/admin/disciplinas", soAdmin3(() => {
    const area = h("div");
    const buscar = async () => {
      const [disciplinas, instituicoes] = await Promise.all([listarDisciplinas(), listarInstituicoes()]);
      return { disciplinas, instituicoes };
    };
    const abrir = () => {
      void carregar4(
        area,
        "Carregando disciplinas\u2026",
        "N\xE3o foi poss\xEDvel carregar as disciplinas.",
        buscar,
        (dados) => desenharDisciplinas(dados.disciplinas, dados.instituicoes, abrir)
      );
    };
    abrir();
    return {
      titulo: "Disciplinas",
      sub: "Cursos vinculados a uma institui\xE7\xE3o",
      lateral: ADMIN3,
      acoes: btn("Atualizar", abrir, { ico: "refresh" }),
      corpo: h(
        "div",
        { class: "col" },
        msg("info", NOTA_SEM_EXCLUSAO),
        area
      )
    };
  }));

  // src/pages/admin-smtp.ts
  var LATERAL = { tipo: "admin" };
  function erroSmtp(erro2, padrao) {
    const status = typeof erro2 === "object" && erro2 !== null && "status" in erro2 ? Number(erro2.status ?? 0) : 0;
    if (status === 401) return "A sess\xE3o expirou. Entre novamente para continuar.";
    if (status === 403) return "Sua conta n\xE3o tem permiss\xE3o de administra\xE7\xE3o nesta instala\xE7\xE3o.";
    const texto2 = erro2 instanceof Error ? erro2.message.trim() : "";
    return texto2 && texto2 !== "Failed to fetch" ? texto2 : padrao;
  }
  function rotuloOrigem(cfg) {
    if (cfg.source === "database") return { texto: "Configurado pelo painel", tom: "ok" };
    if (cfg.source === "env") return { texto: "Configurado via vari\xE1veis de ambiente", tom: "ok" };
    return { texto: "SMTP n\xE3o configurado", tom: "warn" };
  }
  function modoSeguranca(cfg) {
    if (cfg.use_ssl) return "ssl";
    if (cfg.use_tls) return "tls";
    return "none";
  }
  function telaSmtp(cfg, recarregar) {
    const origem2 = rotuloOrigem(cfg);
    const resumo2 = h(
      "div",
      { class: "row", style: "flex-wrap:wrap;gap:8px;align-items:center" },
      pill(origem2.texto, origem2.tom),
      cfg.configured ? h("span", { class: "small muted" }, `${cfg.host}:${cfg.port}`) : null,
      cfg.updated_by ? h("span", { class: "small muted" }, `\xB7 atualizado por ${cfg.updated_by}`) : null
    );
    const host = campo({
      id: "smtp-host",
      rotulo: "Servidor SMTP (host)",
      valor: cfg.host,
      placeholder: "smtp.instituicao.br",
      obrigatorio: true
    });
    const porta = campo({
      id: "smtp-port",
      rotulo: "Porta",
      tipo: "number",
      valor: String(cfg.port || 587),
      obrigatorio: true
    });
    const seguranca = h(
      "select",
      { id: "smtp-security", class: "input" },
      h("option", { value: "tls", selected: modoSeguranca(cfg) === "tls" }, "STARTTLS (recomendado \xB7 587)"),
      h("option", { value: "ssl", selected: modoSeguranca(cfg) === "ssl" }, "SSL/TLS impl\xEDcito (465)"),
      h("option", { value: "none", selected: modoSeguranca(cfg) === "none" }, "Sem criptografia (relay interno \xB7 25)")
    );
    seguranca.addEventListener("change", () => {
      const atual2 = porta.input.value.trim();
      if (!atual2 || atual2 === "587" || atual2 === "465" || atual2 === "25") {
        porta.input.value = seguranca.value === "ssl" ? "465" : seguranca.value === "none" ? "25" : "587";
      }
    });
    const campoSeguranca = h(
      "div",
      { class: "field" },
      h("label", { class: "label", for: "smtp-security" }, "Seguran\xE7a"),
      seguranca,
      h("span", { class: "hint" }, "STARTTLS usa porta 587; SSL/TLS impl\xEDcito usa porta 465.")
    );
    const usuario3 = campo({
      id: "smtp-user",
      rotulo: "Usu\xE1rio SMTP",
      valor: cfg.username,
      placeholder: "conta@instituicao.br",
      autocomplete: "off"
    });
    const senha = campo({
      id: "smtp-password",
      rotulo: "Senha SMTP",
      tipo: "password",
      autocomplete: "new-password",
      placeholder: cfg.has_password ? "Senha j\xE1 configurada \u2014 deixe em branco para manter" : "Digite a senha do SMTP",
      dica: "Armazenada criptografada no banco; nunca \xE9 exibida novamente ap\xF3s salvar."
    });
    const limparSenha = h("input", { type: "checkbox", id: "smtp-clear-password" });
    const blocoLimpar = cfg.source === "database" && cfg.has_password ? h("label", { class: "row small", style: "gap:6px;cursor:pointer" }, limparSenha, "Remover senha salva") : null;
    const remetente = campo({
      id: "smtp-from",
      rotulo: "Remetente padr\xE3o (From)",
      valor: cfg.from_email,
      placeholder: "mecha.run.codes <no-reply@instituicao.br>",
      dica: "Use um endere\xE7o autorizado pelo seu servidor SMTP."
    });
    const timeout = campo({
      id: "smtp-timeout",
      rotulo: "Timeout (segundos)",
      tipo: "number",
      valor: String(cfg.timeout || 15)
    });
    const saidaSalvar = h("div");
    const salvar2 = (e) => {
      e.preventDefault();
      void (async () => {
        const hostVal = host.input.value.trim();
        const portVal = Number(porta.input.value);
        const timeoutVal = Number(timeout.input.value || 15);
        if (!hostVal) {
          saidaSalvar.replaceChildren(msg("err", "Informe o servidor SMTP (host)."));
          host.input.focus();
          return;
        }
        if (!Number.isInteger(portVal) || portVal < 1 || portVal > 65535) {
          saidaSalvar.replaceChildren(msg("err", "Informe uma porta v\xE1lida entre 1 e 65535."));
          porta.input.focus();
          return;
        }
        saidaSalvar.replaceChildren(msg("info", "Salvando configura\xE7\xE3o SMTP\u2026"));
        try {
          await salvarConfigSmtp({
            host: hostVal,
            port: portVal,
            username: usuario3.input.value.trim(),
            ...senha.input.value ? { password: senha.input.value } : {},
            clear_password: limparSenha.checked,
            use_tls: seguranca.value === "tls",
            use_ssl: seguranca.value === "ssl",
            from_email: remetente.input.value.trim(),
            timeout: Number.isInteger(timeoutVal) && timeoutVal >= 1 ? timeoutVal : 15
          });
          toast("Configura\xE7\xE3o SMTP salva");
          recarregar();
        } catch (erro2) {
          saidaSalvar.replaceChildren(msg("err", erroSmtp(erro2, "N\xE3o foi poss\xEDvel salvar a configura\xE7\xE3o SMTP.")));
        }
      })();
    };
    const resetar = () => {
      void (async () => {
        saidaSalvar.replaceChildren(msg("info", "Removendo configura\xE7\xE3o do painel\u2026"));
        try {
          await resetarConfigSmtp();
          toast("Voltou para a configura\xE7\xE3o de ambiente");
          recarregar();
        } catch (erro2) {
          saidaSalvar.replaceChildren(msg("err", erroSmtp(erro2, "N\xE3o foi poss\xEDvel restaurar as vari\xE1veis de ambiente.")));
        }
      })();
    };
    const destinoTeste = campo({
      id: "smtp-test-recipient",
      rotulo: "Destinat\xE1rio do teste",
      tipo: "email",
      valor: usuarioAtual()?.email ?? "",
      placeholder: "seu-email@instituicao.br"
    });
    const saidaTeste = h("div");
    const testarConexao = () => {
      void (async () => {
        saidaTeste.replaceChildren(msg("info", "Testando conex\xE3o e autentica\xE7\xE3o SMTP\u2026"));
        try {
          const res = await testarConfigSmtp({ check_only: true });
          saidaTeste.replaceChildren(msg(res.ok ? "ok" : "err", res.detail));
        } catch (erro2) {
          saidaTeste.replaceChildren(msg("err", erroSmtp(erro2, "Falha ao testar conex\xE3o SMTP.")));
        }
      })();
    };
    const enviarTeste = (e) => {
      e.preventDefault();
      void (async () => {
        const dest = destinoTeste.input.value.trim();
        if (!dest || !dest.includes("@")) {
          saidaTeste.replaceChildren(msg("err", "Informe um e-mail de destino v\xE1lido."));
          destinoTeste.input.focus();
          return;
        }
        saidaTeste.replaceChildren(msg("info", `Enviando e-mail de teste para ${dest}\u2026`));
        try {
          const res = await testarConfigSmtp({ check_only: false, recipient: dest });
          saidaTeste.replaceChildren(msg(res.ok ? "ok" : "err", res.detail));
          if (res.ok) toast("E-mail de teste enviado");
        } catch (erro2) {
          saidaTeste.replaceChildren(msg("err", erroSmtp(erro2, "Falha ao enviar e-mail de teste.")));
        }
      })();
    };
    return h(
      "div",
      { class: "col" },
      card(
        "Servidor de e-mail (SMTP)",
        h(
          "div",
          { class: "col" },
          resumo2,
          h(
            "form",
            { class: "col", novalidate: true, onsubmit: salvar2 },
            saidaSalvar,
            h(
              "div",
              { style: "display:grid;grid-template-columns:minmax(220px,1fr) 120px;gap:12px;align-items:start" },
              host.raiz,
              porta.raiz
            ),
            h(
              "div",
              { style: "display:grid;grid-template-columns:minmax(220px,1fr) 150px;gap:12px;align-items:start" },
              campoSeguranca,
              timeout.raiz
            ),
            h(
              "div",
              { style: "display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:12px;align-items:start" },
              usuario3.raiz,
              h("div", { class: "col", style: "gap:6px" }, senha.raiz, blocoLimpar)
            ),
            remetente.raiz,
            h(
              "div",
              { class: "row", style: "gap:8px;flex-wrap:wrap" },
              btn("Salvar configura\xE7\xF5es", void 0, { tipo: "primary", type: "submit" }),
              cfg.source === "database" ? btn("Usar vari\xE1veis de ambiente", resetar) : null
            )
          )
        )
      ),
      card(
        "Testar conex\xE3o e envio",
        h(
          "form",
          { class: "col", novalidate: true, onsubmit: enviarTeste },
          saidaTeste,
          h("span", { class: "hint" }, "Os testes usam a configura\xE7\xE3o ativa acima (salve antes de testar altera\xE7\xF5es)."),
          destinoTeste.raiz,
          h(
            "div",
            { class: "row", style: "gap:8px;flex-wrap:wrap" },
            btn("Testar conex\xE3o", testarConexao),
            btn("Enviar e-mail de teste", void 0, { tipo: "primary", type: "submit" })
          )
        )
      )
    );
  }
  async function carregar5(area) {
    if (usuarioAtual()?.tipo !== "admin") {
      area.replaceChildren(msg("err", "Esta \xE1rea \xE9 restrita a administradores."));
      return;
    }
    area.replaceChildren(esqueleto(
      "Carregando configura\xE7\xE3o SMTP\u2026",
      h(
        "div",
        { class: "col" },
        h("div", { class: "card card-pad" }, esqueletoTexto(6)),
        h("div", { class: "card card-pad" }, esqueletoTexto(3))
      )
    ));
    try {
      const cfg = await obterConfigSmtp();
      area.replaceChildren(telaSmtp(cfg, () => void carregar5(area)));
    } catch (erro2) {
      area.replaceChildren(h(
        "div",
        { class: "card empty" },
        h("span", { class: "bold" }, "N\xE3o foi poss\xEDvel carregar a configura\xE7\xE3o de SMTP"),
        h("span", { class: "small" }, erroSmtp(erro2, "Tente novamente em instantes.")),
        btn("Tentar novamente", () => void carregar5(area), { ico: "refresh" })
      ));
    }
  }
  rota("/admin/smtp", () => {
    const area = h("div", { class: "col" });
    void carregar5(area);
    return {
      titulo: "E-mail (SMTP)",
      sub: "Servidor de sa\xEDda para convites, recupera\xE7\xE3o de senha, avisos de turma e alertas",
      lateral: LATERAL,
      estreita: true,
      corpo: area
    };
  });

  // src/pages/admin-linguagens.ts
  var LATERAL2 = { tipo: "admin" };
  function seloImagem(item2) {
    if (item2.image_status === "ready") return pill("Pronta", "ok", true);
    if (item2.image_status === "building" || item2.image_status === "queued") return pill("Instalando", "info");
    if (item2.image_status === "failed") return pill("Erro", "err");
    if (item2.image_status === "not_required") return pill("Arquivo", "");
    return pill("N\xE3o instalada", "warn");
  }
  function corpoProgresso(item2, onRecompilar) {
    if (item2.image_status === "not_required") {
      return h("span", { class: "small muted" }, "Formato de arquivo \xB7 n\xE3o requer imagem do motor.");
    }
    const pct = Math.max(0, Math.min(100, item2.build_progress));
    const cor = item2.image_status === "ready" ? "var(--ok)" : item2.image_status === "failed" ? "var(--err)" : item2.image_status === "building" || item2.image_status === "queued" ? "var(--accent)" : "var(--border)";
    const rotulo2 = item2.image_status === "building" || item2.image_status === "queued" ? `${item2.build_stage || "Compilando\u2026"} (${pct}%)` : item2.image_status === "ready" ? item2.installed_version ? `Pronta \xB7 v${item2.installed_version} \xB7 100%` : "Imagem local pronta \xB7 100%" : item2.image_status === "failed" ? `${item2.build_stage || "Falha na compila\xE7\xE3o"} (${pct}%)` : item2.build_stage && item2.build_stage !== "N\xE3o instalada" ? `${item2.build_stage} \xB7 0%` : "Imagem n\xE3o instalada \xB7 0%";
    return h(
      "div",
      { class: "col", style: "gap:6px" },
      h(
        "div",
        {
          role: "progressbar",
          "aria-valuenow": String(pct),
          "aria-valuemin": "0",
          "aria-valuemax": "100",
          "aria-label": `Progresso de ${item2.name}: ${rotulo2}`,
          style: "height:6px;width:100%;background:var(--bg-alt);border:1px solid var(--border-soft);border-radius:999px;overflow:hidden"
        },
        h("div", {
          style: `height:100%;width:${pct}%;background:${cor};transition:width 240ms ease`
        })
      ),
      h(
        "div",
        { class: "row", style: "justify-content:space-between;align-items:center;gap:6px" },
        h("span", {
          class: `small ${item2.image_status === "failed" ? "err" : "muted"}`,
          title: item2.build_error || rotulo2,
          style: "white-space:nowrap;overflow:hidden;text-overflow:ellipsis"
        }, rotulo2),
        item2.image_status === "ready" && onRecompilar ? btn("", onRecompilar, { ico: "refresh", cls: "flat lang-rebuild-btn", titulo: `Recompilar imagem de ${item2.name}` }) : null
      )
    );
  }
  function prioridadeOrdenacao(item2) {
    if (item2.image_status === "building" || item2.image_status === "queued") return 0;
    if (item2.image_status === "ready") return 1;
    if (item2.image_status === "not_required") return 2;
    if (item2.image_status === "failed") return 3;
    return 4;
  }
  function telaLinguagens(itensIniciais, recarregar) {
    let itens = [...itensIniciais];
    let busca = "";
    let filtro = "todas";
    const versoesSelecionadas = /* @__PURE__ */ new Map();
    let timer = null;
    const sinal = sinalSessao();
    const feedback = h("div");
    const barraFiltros = h("div", { class: "segmented", role: "tablist", "aria-label": "Filtrar linguagens" });
    const areaGrade = h("div");
    const pararPolling = () => {
      if (timer !== null) {
        window.clearTimeout(timer);
        timer = null;
      }
    };
    sinal.addEventListener("abort", pararPolling);
    const agendarPollingSeNecessario = () => {
      pararPolling();
      if (sinal.aborted) return;
      const emAndamento = itens.some((i) => i.image_status === "building" || i.image_status === "queued");
      if (!emAndamento) return;
      timer = window.setTimeout(() => {
        void (async () => {
          if (sinal.aborted) return;
          try {
            itens = await listarLinguagensAdmin();
            if (!sinal.aborted) desenhar3();
          } catch {
          }
          agendarPollingSeNecessario();
        })();
      }, 1500);
    };
    const ehInstalada = (i) => i.image_status === "ready" || i.image_status === "not_required";
    const desenhar3 = () => {
      const instaladasTotal = itens.filter(ehInstalada).length;
      const disponiveisTotal = itens.length - instaladasTotal;
      const botaoFiltro = (id, rotulo2) => btn(
        rotulo2,
        () => {
          filtro = id;
          desenhar3();
        },
        { tipo: filtro === id ? "primary" : void 0 }
      );
      barraFiltros.replaceChildren(
        botaoFiltro("todas", `Todas (${itens.length})`),
        botaoFiltro("instaladas", `Instaladas (${instaladasTotal})`),
        botaoFiltro("disponiveis", `Cat\xE1logo (${disponiveisTotal})`)
      );
      const termo = busca.trim().toLowerCase();
      const filtrados = itens.filter((i) => {
        if (filtro === "instaladas" && !ehInstalada(i)) return false;
        if (filtro === "disponiveis" && ehInstalada(i)) return false;
        if (!termo) return true;
        return i.name.toLowerCase().includes(termo) || i.extension.toLowerCase().includes(termo) || i.build_stage.toLowerCase().includes(termo);
      }).sort((a, b) => prioridadeOrdenacao(a) - prioridadeOrdenacao(b) || a.name.localeCompare(b.name, "pt-BR"));
      if (!filtrados.length) {
        areaGrade.replaceChildren(h("div", { class: "card empty" }, "Nenhuma linguagem encontrada para o filtro informado."));
        return;
      }
      const cartoes = filtrados.map((item2) => {
        const alternar = (chkEl) => {
          void (async () => {
            if (chkEl) chkEl.disabled = true;
            feedback.replaceChildren();
            try {
              const atualizado = await atualizarLinguagemAdmin(item2.id, !item2.available);
              itens = itens.map((x) => x.id === item2.id ? atualizado : x);
              toast(`${atualizado.name}: ${atualizado.available ? "ativada" : "desativada"}`);
              desenhar3();
            } catch (erro2) {
              if (chkEl) {
                chkEl.checked = item2.available;
                chkEl.disabled = false;
              }
              feedback.replaceChildren(msg("err", mensagemDaApi(erro2, "N\xE3o foi poss\xEDvel atualizar a linguagem.")));
            }
          })();
        };
        const versaoAtual = versoesSelecionadas.get(item2.id) ?? (item2.installed_version || item2.available_versions[0] || "");
        const outraVersaoSelecionada = Boolean(
          item2.available_versions.length > 1 && versaoAtual && item2.image_status === "ready" && item2.installed_version && versaoAtual !== item2.installed_version
        );
        const itemExibido = outraVersaoSelecionada ? {
          ...item2,
          image_status: "missing",
          build_progress: 0,
          build_stage: `v${versaoAtual} n\xE3o instalada (atual: v${item2.installed_version})`,
          build_error: "",
          available: false
        } : item2;
        const compilar = () => {
          void (async () => {
            feedback.replaceChildren();
            const versao = versoesSelecionadas.get(item2.id) ?? versaoAtual;
            try {
              const atualizado = await compilarLinguagemAdmin(item2.id, versao || void 0);
              itens = itens.map((x) => x.id === item2.id ? atualizado : x);
              toast(`Instalando ${item2.name}${versao ? ` (${versao})` : ""}\u2026`);
              desenhar3();
              agendarPollingSeNecessario();
            } catch (erro2) {
              feedback.replaceChildren(msg("err", mensagemDaApi(erro2, `N\xE3o foi poss\xEDvel iniciar o build de ${item2.name}.`)));
            }
          })();
        };
        const emBuild = itemExibido.image_status === "building" || itemExibido.image_status === "queued";
        const podeAlternar = ehInstalada(itemExibido);
        const seletorVersao = item2.available_versions.length > 1 ? h(
          "div",
          { class: "row", style: "align-items:center;justify-content:space-between;gap:8px" },
          h("label", { class: "small muted", for: `lang-ver-${item2.id}` }, "Compilador / Vers\xE3o"),
          h("select", {
            id: `lang-ver-${item2.id}`,
            class: "input",
            disabled: emBuild,
            style: "width:auto;min-width:118px;padding:3px 8px;height:28px;font-size:12px",
            onchange: (e) => {
              versoesSelecionadas.set(item2.id, e.target.value);
              desenhar3();
            }
          }, item2.available_versions.map((v) => h("option", { value: v, selected: v === versaoAtual }, v)))
        ) : item2.available_versions.length === 1 ? h(
          "div",
          { class: "row", style: "align-items:center;justify-content:space-between;gap:8px" },
          h("span", { class: "small muted" }, "Compilador / Vers\xE3o"),
          h("code", { class: "small" }, item2.available_versions[0])
        ) : null;
        let rodape;
        if (emBuild) {
          rodape = h(
            "div",
            { class: "lang-card-foot" },
            btn(`Instalando\u2026 (${itemExibido.build_progress}%)`, () => {
            }, { disabled: true })
          );
        } else if (!podeAlternar) {
          const rotuloBotao = itemExibido.image_status === "failed" ? "Tentar novamente" : outraVersaoSelecionada ? `Instalar ${versaoAtual}` : "Instalar";
          rodape = h(
            "div",
            { class: "lang-card-foot" },
            btn(rotuloBotao, compilar, { tipo: "primary" })
          );
        } else {
          const chk = h("input", {
            type: "checkbox",
            checked: item2.available,
            "aria-label": `${item2.available ? "Desativar" : "Ativar"} ${item2.name}`,
            onchange: (e) => alternar(e.target)
          });
          rodape = h(
            "div",
            { class: "lang-card-foot" },
            h(
              "label",
              { class: "toggle-control" },
              chk,
              h("span", { class: "toggle-track", "aria-hidden": "true" }),
              h("span", { class: item2.available ? "bold" : "muted" }, item2.available ? "Ativado" : "Desativado")
            ),
            h("span", { class: "small muted" }, item2.available ? "Vis\xEDvel para docentes" : "Oculto em novos exerc\xEDcios")
          );
        }
        return h(
          "div",
          { class: "lang-card" },
          h(
            "div",
            { class: "lang-card-head" },
            h(
              "div",
              { class: "col", style: "gap:2px;min-width:0" },
              h("span", { class: "bold", style: "overflow:hidden;text-overflow:ellipsis;white-space:nowrap", title: item2.name }, item2.name),
              h("code", { class: "small muted" }, `.${item2.extension}`)
            ),
            seloImagem(itemExibido)
          ),
          seletorVersao,
          corpoProgresso(itemExibido, itemExibido.image_status === "ready" && item2.image_slug ? compilar : void 0),
          rodape
        );
      });
      areaGrade.replaceChildren(h("div", { class: "lang-grid" }, cartoes));
    };
    const aplicarLote = (ids, available, rotulo2) => {
      if (!ids.length) return;
      void (async () => {
        feedback.replaceChildren(msg("info", `${rotulo2}\u2026`));
        try {
          await atualizarLinguagensEmLote(ids, available);
          toast(rotulo2);
          recarregar();
        } catch (erro2) {
          feedback.replaceChildren(msg("err", mensagemDaApi(erro2, "N\xE3o foi poss\xEDvel atualizar em lote.")));
        }
      })();
    };
    const campoBusca = h("input", {
      type: "search",
      class: "input",
      placeholder: "Buscar linguagem ou extens\xE3o (.py, .cpp, .omp.c)\u2026",
      oninput: (e) => {
        busca = e.target.value;
        desenhar3();
      }
    });
    const barraTopo = h(
      "div",
      { class: "col", style: "gap:10px" },
      h(
        "div",
        { class: "lang-toolbar" },
        barraFiltros,
        h(
          "div",
          { class: "row", style: "gap:4px;flex-wrap:wrap" },
          btn("Ativar instaladas", () => aplicarLote(itens.filter(ehInstalada).map((i) => i.id), true, "Linguagens instaladas ativadas"), { cls: "flat" }),
          btn("Desativar todas", () => aplicarLote(itens.map((i) => i.id), false, "Todas as linguagens desativadas"), { cls: "flat" })
        )
      ),
      campoBusca
    );
    desenhar3();
    agendarPollingSeNecessario();
    return h(
      "div",
      { class: "col", style: "gap:12px" },
      feedback,
      barraTopo,
      areaGrade
    );
  }
  async function carregar6(area) {
    if (usuarioAtual()?.tipo !== "admin") {
      area.replaceChildren(msg("err", "Esta \xE1rea \xE9 restrita a administradores."));
      return;
    }
    area.replaceChildren(esqueleto("Carregando linguagens\u2026", esqueletoCards(6)));
    try {
      const itens = await listarLinguagensAdmin();
      area.replaceChildren(telaLinguagens(itens, () => void carregar6(area)));
    } catch (erro2) {
      area.replaceChildren(h(
        "div",
        { class: "card empty" },
        h("span", { class: "bold" }, "N\xE3o foi poss\xEDvel carregar as linguagens"),
        h("span", { class: "small" }, mensagemDaApi(erro2, "Tente novamente em instantes.")),
        btn("Tentar novamente", () => void carregar6(area), { ico: "refresh" })
      ));
    }
  }
  rota("/admin/linguagens", () => {
    const area = h("div", { class: "col" });
    const botaoAtualizar = btn("Atualizar vers\xF5es", () => {
      void (async () => {
        const el = botaoAtualizar;
        el.disabled = true;
        el.textContent = "Consultando\u2026";
        try {
          const res = await atualizarVersoesLinguagens();
          const qtd = res.updated_slugs.length;
          toast(qtd > 0 ? `Vers\xF5es atualizadas (${qtd} linguagens)` : "Tudo j\xE1 est\xE1 na vers\xE3o mais recente");
          area.replaceChildren(telaLinguagens(res.languages, () => void carregar6(area)));
        } catch (erro2) {
          toast(mensagemDaApi(erro2, "N\xE3o foi poss\xEDvel consultar as vers\xF5es mais recentes."));
        } finally {
          el.disabled = false;
          el.textContent = "Atualizar vers\xF5es";
        }
      })();
    }, { ico: "refresh" });
    void carregar6(area);
    return {
      titulo: "Linguagens e formatos",
      sub: "Instale imagens locais e controle quais linguagens podem ser usadas nos exerc\xEDcios",
      acoes: botaoAtualizar,
      lateral: LATERAL2,
      corpo: area
    };
  });

  // src/pages/inicio.ts
  function situacao(exId, alunoId) {
    const e = estado.exercicios.find((x) => x.id === exId);
    const n = melhorNota(alunoId, exId);
    const aberto3 = new Date(e.abre) <= AGORA && new Date(e.prazo) >= AGORA;
    if (new Date(e.abre) > AGORA) return { texto: "Ainda n\xE3o abriu", tom: "warn" };
    if (n != null) return { texto: aberto3 ? `Enviado \xB7 nota ${nota(n)}` : `Encerrado \xB7 nota ${nota(n)}`, tom: n >= 7 ? "ok" : n >= 5 ? "warn" : "err" };
    return aberto3 ? { texto: "Sem envio", tom: "err" } : { texto: "Encerrado \xB7 sem envio", tom: "" };
  }
  rota("/", () => {
    ouvir(window, "rc:hidratacao", () => {
      atualizar();
    });
    const u = usuarioAtual();
    const professor = turmasDoUsuario().some((t) => gerencia(t.id));
    const aviso = estado.avisos.find((a) => a.ativo);
    const partes = [
      aviso && !estado.avisoFechado ? msg(aviso.nivel === "warn" ? "warn" : "info", h("span", null, h("strong", null, `${aviso.titulo}: `), aviso.texto), () => {
        estado.avisoFechado = true;
        salvar();
        atualizar();
      }) : null
    ];
    if (professor || u.tipo === "admin") {
      const turmas2 = turmasDoUsuario().filter((t) => gerencia(t.id));
      const recentes = estado.submissoes.filter((s) => turmas2.some((t) => exerciciosDaTurma(t.id).some((e) => e.id === s.exercicioId))).slice(0, 6);
      const hoje = /* @__PURE__ */ new Date();
      const enviosHoje = estado.submissoes.filter((s) => new Date(s.quando).toDateString() === hoje.toDateString());
      const alunosHoje = new Set(enviosHoje.map((s) => s.alunoId)).size;
      partes.push(
        h(
          "div",
          { class: "stats" },
          h("div", { class: "card stat" }, h("span", { class: "small muted" }, "Turmas que leciono"), h("span", { class: "v" }, String(turmas2.length))),
          h("div", { class: "card stat" }, h("span", { class: "small muted" }, "Exerc\xEDcios abertos"), h("span", { class: "v" }, String(turmas2.flatMap((t) => exerciciosDaTurma(t.id)).filter((e) => new Date(e.abre) <= AGORA && new Date(e.prazo) >= AGORA).length))),
          h("div", { class: "card stat" }, h("span", { class: "small muted" }, "Envios hoje"), h("span", { class: "v" }, String(enviosHoje.length)), h("span", { class: "small muted" }, `${alunosHoje} aluno(s) diferente(s)`))
        ),
        card("Minhas turmas", h("div", { class: "grid" }, turmas2.map((t) => h(
          "a",
          { class: "card link-card", href: `#/turma/${t.id}` },
          h("span", { class: "col", style: "gap:0" }, h("span", { class: "bold", style: "font-size:15px" }, t.codigo), h("span", null, t.nome)),
          h("span", { class: "small muted" }, `${alunosDaTurma(t.id).length} alunos \xB7 ${exerciciosDaTurma(t.id).length} exerc\xEDcios`),
          h("span", { class: "small" }, `C\xF3digo de matr\xEDcula: `, h("code", null, t.codigoMatricula))
        )))),
        card("Envios recentes", !isHydrationComplete() && !recentes.length ? esqueleto("Carregando envios recentes\u2026", esqueletoTabela(4, 4)) : tabela(
          [{ rotulo: "Aluno", cls: "c" }, { rotulo: "Exerc\xEDcio", cls: "c" }, { rotulo: "Quando", cls: "c-md" }, { rotulo: "Nota", cls: "c-sm", align: "right" }],
          recentes.map((s) => h("a", { class: "t-row", href: `#/submissao/${s.id}` }, celula("c", estado.usuarios.find((x) => x.id === s.alunoId)?.nome ?? "?"), celula("c", estado.exercicios.find((e) => e.id === s.exercicioId)?.titulo ?? ""), celula("c-md muted", ha(s.quando)), celula("c-sm bold", s.erroCompilacao ? "erro" : nota(s.nota), "right"))),
          "Nenhum envio ainda."
        ), null, false)
      );
    } else {
      const turmas2 = turmasDoUsuario();
      const prazos = turmas2.flatMap((t) => exerciciosDaTurma(t.id).map((e) => ({ e, t }))).filter(({ e }) => new Date(e.abre) <= AGORA && new Date(e.prazo) >= AGORA).sort((a, b) => a.e.prazo.localeCompare(b.e.prazo));
      partes.push(
        card("Pr\xF3ximos prazos", tabela(
          [{ rotulo: "Exerc\xEDcio", cls: "c-xl" }, { rotulo: "Prazo", cls: "c-md" }, { rotulo: "Situa\xE7\xE3o", cls: "c" }],
          prazos.map(({ e, t }) => {
            const s = situacao(e.id, u.id);
            return h(
              "a",
              { class: "t-row", href: `#/exercicio/${e.id}` },
              h("span", { class: "c-xl stack", style: "gap:0" }, h("span", { class: "bold" }, e.titulo), h("span", { class: "small muted" }, `${t.codigo} \xB7 ${t.periodo}`)),
              celula("c-md small", [dataHora(e.prazo), h("br"), h("span", { class: "muted" }, relativo(e.prazo))]),
              celula("c", pill(s.texto, s.tom))
            );
          }),
          "Nenhum exerc\xEDcio aberto agora."
        ), null, false),
        h(
          "div",
          { class: "col", style: "gap:8px" },
          h("h2", null, "Minhas turmas"),
          h("div", { class: "grid" }, turmas2.map((t) => {
            const m = mediaDoAluno(u.id, t.id);
            return h(
              "a",
              { class: "card link-card", href: `#/turma/${t.id}` },
              h("span", { class: "col", style: "gap:0" }, h("span", { class: "bold", style: "font-size:15px" }, t.codigo), h("span", null, t.nome)),
              h("span", { class: "small muted" }, (() => {
                const prof = t.professorId ? estado.usuarios.find((x) => x.id === t.professorId) : void 0;
                return prof ? `Prof. ${prof.nome.replace(/^Profa?\.\s*/, "")}` : "";
              })()),
              h("span", { class: "row small", style: "justify-content:space-between" }, h("span", null, ((n) => n === 0 ? "Nenhum exerc\xEDcio aberto" : n === 1 ? "1 exerc\xEDcio aberto" : `${n} exerc\xEDcios abertos`)(exerciciosDaTurma(t.id).filter((e) => new Date(e.abre) <= AGORA && new Date(e.prazo) >= AGORA).length)), h("span", { class: "bold" }, m == null ? "Sem notas" : `M\xE9dia ${nota(m)}`))
            );
          }))
        ),
        h("div", { class: "row" }, linkBtn("Entrar em outra turma", "#/turmas", { ico: "plus" }))
      );
    }
    return { titulo: `Ol\xE1, ${u.nome.split(" ")[0]}`, sub: professor ? "Vis\xE3o do professor" : "O que precisa da sua aten\xE7\xE3o", corpo: h("div", { class: "col", style: "gap:18px" }, partes) };
  });

  // src/pages/turmas.ts
  function cardMatricula() {
    const codigo = campo({ id: "m-codigo", rotulo: "C\xF3digo de matr\xEDcula", placeholder: "Ex.: TABC123", obrigatorio: true });
    const erro2 = h("div");
    const entrar = btn("Entrar na turma", () => {
      void (async () => {
        const code = codigo.input.value.trim();
        if (!code) {
          erro2.replaceChildren(msg("err", "Informe o c\xF3digo de matr\xEDcula."));
          codigo.input.focus();
          return;
        }
        entrar.disabled = true;
        erro2.replaceChildren();
        try {
          const offering = await api("/enrollments", { method: "POST", body: JSON.stringify({ code }) });
          await hydrateReal();
          toast("Matr\xEDcula realizada");
          ir(`/turma/${offering.id}`);
        } catch (error) {
          erro2.replaceChildren(msg("err", error instanceof Error ? error.message : "N\xE3o foi poss\xEDvel entrar na turma."));
        } finally {
          entrar.disabled = false;
        }
      })();
    }, { tipo: "primary" });
    return card("Matr\xEDcula", h(
      "form",
      { class: "col", onsubmit: (ev) => {
        ev.preventDefault();
        entrar.click();
      } },
      codigo.raiz,
      h("span", { class: "small muted" }, "Pe\xE7a o c\xF3digo ao professor da turma."),
      erro2,
      entrar
    ));
  }
  function novaTurma() {
    void (async () => {
      try {
        const data = await catalog();
        if (!data.courses.length) throw new Error("N\xE3o h\xE1 disciplina dispon\xEDvel para criar a turma.");
        const curso = h("select", { class: "input", "aria-label": "Disciplina" }, data.courses.map((c) => h("option", { value: String(c.id) }, `${c.code} \u2014 ${c.title}`)));
        const nome = campo({ id: "n-nome", rotulo: "Nome da turma", valor: "" });
        const ano = h("input", { class: "input", type: "number", value: String((/* @__PURE__ */ new Date()).getFullYear()), "aria-label": "Ano" });
        const periodo = h("select", { class: "input", "aria-label": "Per\xEDodo" }, h("option", { value: "1" }, "1\xBA per\xEDodo"), h("option", { value: "2", selected: true }, "2\xBA per\xEDodo"));
        const fim = h("input", { class: "input", type: "date", value: `${(/* @__PURE__ */ new Date()).getFullYear()}-12-31`, "aria-label": "Fim da turma" });
        const erro2 = h("div");
        dialogo("Nova turma", [
          erro2,
          h("div", { class: "field" }, h("label", null, "Disciplina"), curso),
          nome.raiz,
          h("div", { class: "row" }, h("div", { class: "field" }, h("label", null, "Ano"), ano), h("div", { class: "field" }, h("label", null, "Per\xEDodo"), periodo), h("div", { class: "field" }, h("label", null, "Fim"), fim))
        ], (fechar) => [
          btn("Cancelar", fechar),
          btn("Criar turma", () => {
            void (async () => {
              try {
                const offering = await createOffering({ course: Number(curso.value), year: Number(ano.value), term: Number(periodo.value), classroom: nome.input.value.trim() || "Turma", end_date: fim.value, visible_to_enroll: true, enrollment_code: `T${Date.now().toString(36).toUpperCase().slice(-6)}` });
                await hydrateReal();
                fechar();
                toast("Turma criada");
                ir(`/turma/${offering.id}`);
              } catch (error) {
                erro2.replaceChildren(msg("err", error instanceof Error ? error.message : "Falha ao criar a turma."));
              }
            })();
          }, { tipo: "primary" })
        ]);
      } catch (error) {
        toast(error instanceof Error ? error.message : "Falha ao carregar o cat\xE1logo.");
      }
    })();
  }
  rota("/turmas", () => {
    const turmas2 = turmasDoUsuario();
    const professor = turmas2.some((t) => gerencia(t.id));
    return {
      titulo: "Turmas",
      sub: `${turmas2.length} turma(s)`,
      acoes: professor ? btn("Nova turma", novaTurma, { tipo: "primary", ico: "plus" }) : null,
      corpo: h(
        "div",
        { class: "two-col" },
        h("div", { class: "main" }, turmas2.length ? h("div", { class: "grid" }, turmas2.map((t) => h(
          "a",
          { class: "card link-card", href: `#/turma/${t.id}` },
          h("span", { class: "col", style: "gap:0" }, h("span", { class: "bold", style: "font-size:15px" }, `${t.codigo} \xB7 ${t.periodo}`), h("span", null, t.nome)),
          h("span", { class: "small muted" }, t.descricao || "Sem descri\xE7\xE3o"),
          h("span", { class: "row small", style: "justify-content:space-between" }, h("span", null, `${exerciciosDaTurma(t.id).length} exerc\xEDcios`), h("span", null, gerencia(t.id) ? `${alunosDaTurma(t.id).length} alunos` : papelEm(t.id) === "monitor" ? "Monitor" : "Aluno"))
        ))) : h("div", { class: "card empty" }, icon("book", 28), h("span", null, "Voc\xEA ainda n\xE3o est\xE1 em nenhuma turma."), h("span", { class: "small" }, "Pe\xE7a o c\xF3digo de matr\xEDcula ao professor e use o cart\xE3o ao lado."))),
        h("div", { class: "side" }, cardMatricula())
      )
    };
  });

  // src/progresso.ts
  var STATUS_PROGRESSO = [
    { id: "sem-envio", rotulo: "Sem envio", tom: "" },
    { id: "aguardando", rotulo: "Aguardando corre\xE7\xE3o", tom: "warn" },
    { id: "sem-acerto", rotulo: "Tentativa sem acerto", tom: "err" },
    { id: "concluido", rotulo: "Conclu\xEDdo", tom: "ok" }
  ];
  function situacaoProgresso(alunoId, exId) {
    const ultima = submissoesDe(exId, alunoId)[0] ?? null;
    if (!ultima) return { status: "sem-envio", nota: null, ultima: null };
    const nota2 = melhorNota(alunoId, exId);
    if (ultima.etapa !== "concluida") return { status: "aguardando", nota: nota2, ultima };
    return { status: nota2 != null && nota2 >= 5 ? "concluido" : "sem-acerto", nota: nota2, ultima };
  }

  // src/pages/turma.ts
  var aberto = (e) => new Date(e.abre) <= AGORA && new Date(e.prazo) >= AGORA;
  var local2 = (iso) => {
    const d = new Date(iso);
    const p = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
  };
  function moldura2(id, titulo, corpo, extra = {}) {
    const t = turma(id);
    return { titulo: `${t.codigo} \u2014 ${t.nome}`, sub: `${t.periodo} \xB7 ${titulo}`, lateral: { tipo: "turma", turmaId: id }, corpo, ...extra };
  }
  function semAcesso6() {
    return { titulo: "Turma n\xE3o encontrada", corpo: h("div", { class: "card empty" }, icon("alert", 28), h("span", null, "Esta turma n\xE3o existe ou voc\xEA n\xE3o participa dela."), linkBtn("Ver minhas turmas", "#/turmas")) };
  }
  function semPermissao(id) {
    const t = turma(id);
    return {
      titulo: "Acesso restrito",
      sub: t ? `${t.codigo} \xB7 ${t.nome}` : "",
      lateral: { tipo: "turma", turmaId: id },
      corpo: h("div", { class: "card empty" }, icon("shield", 28), h("span", null, "O progresso da turma \xE9 uma vis\xE3o de professores e monitores."), h("span", { class: "small" }, "Para acompanhar suas pr\xF3prias entregas, use Minhas notas."), linkBtn("Minhas notas", `#/turma/${id}/notas`))
    };
  }
  var protegida = (fn) => (p) => {
    const id = p["id"] ?? "";
    return turma(id) && papelEm(id) ? fn(id) : semAcesso6();
  };
  function arquivarExercicio(e) {
    confirmar("Arquivar exerc\xEDcio", `\u201C${e.titulo}\u201D sai da lista da turma. As entregas continuam guardadas e o exerc\xEDcio pode ser restaurado depois.`, "Arquivar", () => {
      void (async () => {
        try {
          await api(`/exercises/${e.id}/teaching/archive`, { method: "POST", body: JSON.stringify({ archived: true }) });
          await hydrateReal();
          toast("Exerc\xEDcio arquivado");
          atualizar();
        } catch (error) {
          toast(error instanceof Error ? error.message : "N\xE3o foi poss\xEDvel arquivar o exerc\xEDcio.");
        }
      })();
    }, true);
  }
  function restaurarExercicio(e, recarregar) {
    confirmar("Restaurar exerc\xEDcio", `\u201C${e.title}\u201D volta para a lista de exerc\xEDcios da turma.`, "Restaurar", () => {
      void (async () => {
        try {
          await api(`/exercises/${e.id}/teaching/archive`, { method: "POST", body: JSON.stringify({ archived: false }) });
          await hydrateReal();
          toast("Exerc\xEDcio restaurado");
          recarregar();
        } catch (error) {
          toast(error instanceof Error ? error.message : "N\xE3o foi poss\xEDvel restaurar o exerc\xEDcio.");
        }
      })();
    });
  }
  function copiarExercicio(offeringId) {
    const busca = h("input", { id: "copia-busca", class: "input", type: "search", placeholder: "T\xEDtulo do exerc\xEDcio", "aria-label": "Buscar exerc\xEDcio de origem" });
    const lista = h("select", { id: "copia-lista", class: "input", "aria-label": "Exerc\xEDcio de origem" });
    const abre = h("input", { id: "copia-abre", class: "input", type: "datetime-local", value: local2((/* @__PURE__ */ new Date()).toISOString()), style: "width:auto" });
    const prazo = h("input", { id: "copia-prazo", class: "input", type: "datetime-local", value: local2(new Date(Date.now() + 14 * 864e5).toISOString()), style: "width:auto" });
    const status = h("span", { class: "small muted" }, "Carregando exerc\xEDcios\u2026");
    const erro2 = h("div");
    let fontes = [];
    let geracao = 0;
    let debounce = 0;
    const carregar7 = () => {
      const atual2 = ++geracao;
      status.textContent = "Carregando exerc\xEDcios\u2026";
      void (async () => {
        try {
          const dados = await api(`/offerings/${offeringId}/teaching/sources?search=${encodeURIComponent(busca.value.trim())}`);
          if (atual2 !== geracao) return;
          fontes = dados;
          lista.replaceChildren(...dados.length ? dados.map((e) => h("option", { value: String(e.id) }, `#${e.offering_id} \xB7 ${e.title}`)) : [h("option", { value: "" }, "Nenhum exerc\xEDcio encontrado")]);
          status.textContent = dados.length ? `${dados.length} exerc\xEDcio(s) dispon\xEDvel(is).` : "Nenhum exerc\xEDcio encontrado.";
        } catch (error) {
          if (atual2 !== geracao) return;
          status.textContent = "";
          erro2.replaceChildren(msg("err", error instanceof Error ? error.message : "Falha ao buscar exerc\xEDcios."));
        }
      })();
    };
    busca.addEventListener("input", () => {
      window.clearTimeout(debounce);
      debounce = window.setTimeout(carregar7, 250);
    });
    carregar7();
    dialogo("Copiar de outra turma", [
      erro2,
      h("div", { class: "field" }, h("label", { for: "copia-busca" }, "Buscar exerc\xEDcio"), busca, status),
      h("div", { class: "field" }, h("label", { for: "copia-lista" }, "Exerc\xEDcio de origem"), lista),
      h("div", { class: "row" }, h("div", { class: "field" }, h("label", { for: "copia-abre" }, "Abertura"), abre), h("div", { class: "field" }, h("label", { for: "copia-prazo" }, "Prazo"), prazo))
    ], (fechar) => {
      const copiar = btn("Copiar exerc\xEDcio", () => {
        const source = Number(lista.value);
        if (!fontes.some((e) => e.id === source)) {
          erro2.replaceChildren(msg("err", "Selecione um exerc\xEDcio de origem."));
          return;
        }
        if (!abre.value || !prazo.value || new Date(prazo.value) <= new Date(abre.value)) {
          erro2.replaceChildren(msg("err", "O prazo precisa ser depois da abertura."));
          return;
        }
        copiar.disabled = true;
        erro2.replaceChildren();
        void (async () => {
          try {
            const criado = await api(`/offerings/${offeringId}/teaching/sources`, {
              method: "POST",
              body: JSON.stringify({ source_id: source, open_date: new Date(abre.value).toISOString(), deadline: new Date(prazo.value).toISOString() })
            });
            await hydrateReal();
            fechar();
            toast("Exerc\xEDcio copiado");
            ir(`/exercicio/${criado.id}`);
          } catch (error) {
            erro2.replaceChildren(msg("err", error instanceof Error ? error.message : "N\xE3o foi poss\xEDvel copiar o exerc\xEDcio."));
          } finally {
            copiar.disabled = false;
          }
        })();
      }, { tipo: "primary" });
      return [btn("Cancelar", fechar), copiar];
    });
  }
  rota("/turma/:id", protegida((id) => {
    const u = usuarioAtual();
    const prof = gerencia(id);
    const busca = h("input", { class: "input", type: "search", placeholder: "T\xEDtulo do exerc\xEDcio", "aria-label": "Buscar exerc\xEDcio", style: "flex:1 1 220px;max-width:360px" });
    const filtro = h("select", { class: "input", "aria-label": "Mostrar", style: "width:auto" }, h("option", { value: "" }, "Todos"), h("option", { value: "a" }, "Abertos"), h("option", { value: "s" }, prof ? "Encerrados" : "Sem envio"));
    const area = h("div");
    const alunos = alunosDaTurma(id);
    const desenhar3 = () => {
      const q = busca.value.trim().toLowerCase();
      const lista = exerciciosDaTurma(id).filter((e) => e.titulo.toLowerCase().includes(q)).filter((e) => filtro.value === "" || (filtro.value === "a" ? aberto(e) : prof ? new Date(e.prazo) < AGORA : melhorNota(u.id, e.id) == null && new Date(e.abre) <= AGORA));
      const cols = prof ? [{ rotulo: "Exerc\xEDcio", cls: "c" }, { rotulo: "Abre", cls: "c-md" }, { rotulo: "Prazo", cls: "c-md" }, { rotulo: "Envios", cls: "c-sm", align: "right" }, { rotulo: "A\xE7\xF5es", cls: "c-lg", align: "right" }] : [{ rotulo: "Exerc\xEDcio", cls: "c" }, { rotulo: "Prazo", cls: "c-md" }, { rotulo: "Situa\xE7\xE3o", cls: "c-lg" }, { rotulo: "Nota", cls: "c-sm", align: "right" }];
      const linhas = lista.map((e) => {
        if (prof) {
          const enviaram = alunos.filter((a) => melhorNota(a.id, e.id) != null).length;
          return h(
            "a",
            { class: "t-row", href: `#/exercicio/${e.id}` },
            celula("c bold", [e.titulo, " ", aberto(e) ? pill("Aberto", "ok") : null]),
            celula("c-md small", dia(e.abre)),
            celula("c-md small", dataHora(e.prazo)),
            celula("c-sm", `${enviaram}/${alunos.length}`, "right"),
            celula("c-lg", h(
              "span",
              { class: "row", style: "justify-content:flex-end;gap:10px" },
              h("span", { class: "link", onclick: (ev) => {
                ev.preventDefault();
                ev.stopPropagation();
                ir(`/exercicio/${e.id}/editar`);
              } }, "Editar"),
              h("span", { class: "link txt-err", onclick: (ev) => {
                ev.preventDefault();
                ev.stopPropagation();
                arquivarExercicio(e);
              } }, "Arquivar")
            ))
          );
        }
        const s = situacao(e.id, u.id);
        const usadas = Math.max(e.tentativasUsadas ?? 0, submissoesDe(e.id, u.id).filter((x) => x.id > 0).length);
        const limiteInfo = e.limiteSubmissoes != null ? h("div", { class: "small muted" }, `${usadas}/${e.limiteSubmissoes} tentativas`) : null;
        return h("a", { class: "t-row", href: `#/exercicio/${e.id}` }, celula("c bold", e.titulo), celula("c-md small", [dataHora(e.prazo), h("br"), h("span", { class: "muted" }, relativo(e.prazo, e.abre))]), celula("c-lg", [pill(s.texto, s.tom), limiteInfo]), celula("c-sm bold", nota(melhorNota(u.id, e.id)), "right"));
      });
      area.replaceChildren(card(null, tabela(cols, linhas, "Nenhum exerc\xEDcio corresponde \xE0 busca."), null, false));
    };
    busca.addEventListener("input", desenhar3);
    filtro.addEventListener("change", desenhar3);
    ouvir(window, "rc:hidratacao", desenhar3);
    void carregarSecao({
      chave: `turma:${id}:entregas`,
      signal: sinalSessao(),
      buscar: async (signal) => {
        await loadOfferingSubmissions(id, 20, signal);
        return true;
      },
      aoCarregar: () => {
        if (isHydrationComplete()) desenhar3();
        else area.replaceChildren(card(null, esqueleto("Carregando exerc\xEDcios\u2026", esqueletoTabela(4, 4))));
      },
      desenhar: () => {
        desenhar3();
      },
      aoErro: () => {
        desenhar3();
      }
    });
    return moldura2(
      id,
      "Exerc\xEDcios",
      h("div", { class: "col" }, h("div", { class: "row" }, h("label", { class: "bold", for: "x" }, "Buscar:"), busca, filtro), area),
      { acoes: prof ? [
        linkBtn("Novo exerc\xEDcio", `#/turma/${id}/exercicio/novo`, { tipo: "primary", ico: "plus" }),
        btn("Copiar de outra turma", () => copiarExercicio(id), { ico: "copy" }),
        linkBtn("Arquivados", `#/turma/${id}/arquivados`, { ico: "book" })
      ] : null }
    );
  }));
  rota("/turma/:id/arquivados", protegida((id) => {
    if (!gerencia(id)) return semAcesso6();
    const area = h("div");
    const carregar7 = () => {
      invalidarSecao(`turma:${id}:arquivados`);
      void carregarSecao({
        chave: `turma:${id}:arquivados`,
        signal: sinalSessao(),
        buscar: (signal) => api(`/offerings/${id}/teaching/archived`, { signal }),
        aoCarregar: () => {
          area.replaceChildren(esqueleto("Carregando exerc\xEDcios arquivados\u2026", esqueletoTabela(5, 3)));
        },
        desenhar: (lista) => {
          area.replaceChildren(lista.length ? card(null, tabela(
            [{ rotulo: "Exerc\xEDcio", cls: "c" }, { rotulo: "Abre", cls: "c-md" }, { rotulo: "Prazo", cls: "c-md" }, { rotulo: "", cls: "c-lg" }],
            lista.map((e) => h(
              "div",
              { class: "t-row" },
              celula("c bold", e.title),
              celula("c-md small", e.open_date ? dia(e.open_date) : "\u2014"),
              celula("c-md small", dataHora(e.deadline)),
              celula("c-lg right", btn("Restaurar", () => restaurarExercicio(e, carregar7), { ico: "refresh" }))
            )),
            "Nenhum exerc\xEDcio arquivado."
          ), null, false) : card(null, h("div", { class: "empty" }, icon("book", 28), h("span", null, "Nenhum exerc\xEDcio arquivado nesta turma."), h("span", { class: "small" }, "Arquive um exerc\xEDcio na lista da turma para v\xEA-lo aqui."))));
        },
        aoErro: (mensagem, tentarNovamente) => {
          area.replaceChildren(msg("err", h("div", { class: "col" }, mensagem, btn("Tentar novamente", tentarNovamente))));
        },
        erroPadrao: "N\xE3o foi poss\xEDvel carregar os exerc\xEDcios arquivados."
      });
    };
    carregar7();
    return moldura2(id, "Arquivados", area, { acoes: linkBtn("Voltar aos exerc\xEDcios", `#/turma/${id}`) });
  }));
  function estadoDaLista(lista) {
    if (lista.state === "draft") return { rotulo: "Rascunho", tom: "warn" };
    if (new Date(lista.open_date) > AGORA) return { rotulo: "Publicada \xB7 abre em breve", tom: "info" };
    if (new Date(lista.deadline) < AGORA) return { rotulo: "Publicada \xB7 encerrada", tom: "" };
    return { rotulo: "Publicada \xB7 aberta", tom: "ok" };
  }
  function cartaoLista(lista, prof, recarregar) {
    const estado2 = estadoDaLista(lista);
    const itens = lista.items.filter((item2) => prof || !item2.archived);
    const arquivados = lista.items.filter((item2) => item2.archived);
    const corpo = h(
      "div",
      { class: "col", style: "gap:10px" },
      lista.description ? h("p", { class: "small muted", style: "margin:0" }, lista.description) : null,
      h(
        "div",
        { class: "row", style: "gap:18px" },
        h("span", { class: "small" }, h("strong", null, "Abertura: "), dataHora(lista.open_date)),
        h("span", { class: "small" }, h("strong", null, "Prazo: "), dataHora(lista.deadline)),
        h("span", { class: "small muted" }, `${lista.item_count} exerc\xEDcio(s)`)
      ),
      itens.length ? h("ol", { style: "margin:0;padding-left:22px" }, itens.map((item2) => h(
        "li",
        null,
        h("a", { class: "link", href: `#/exercicio/${item2.exercise_id}` }, item2.title),
        item2.archived ? pill("Arquivado", "warn") : null
      ))) : h("span", { class: "small muted" }, "Nenhum exerc\xEDcio nesta lista."),
      prof && arquivados.length ? msg("warn", `${arquivados.length} exerc\xEDcio(s) arquivado(s) precisam ser removidos antes de publicar.`) : null,
      prof ? h(
        "div",
        { class: "row" },
        lista.state === "draft" ? btn("Editar", () => editarLista(String(lista.offering_id), lista, recarregar), { ico: "edit" }) : null,
        lista.state === "draft" ? btn("Publicar", () => publicarLista(lista, recarregar), {
          tipo: "primary",
          ico: "check",
          disabled: lista.item_count === 0,
          titulo: lista.item_count === 0 ? "Adicione exerc\xEDcios antes de publicar" : "Aplicar abertura e prazo aos exerc\xEDcios da lista"
        }) : null,
        btn("Excluir", () => excluirLista(lista, recarregar), { ico: "trash", cls: "danger" })
      ) : null
    );
    return card(h("span", { class: "row" }, lista.title, pill(estado2.rotulo, estado2.tom)), corpo);
  }
  function publicarLista(lista, recarregar) {
    confirmar("Publicar lista", `A abertura e o prazo desta lista ser\xE3o aplicados a ${lista.item_count} exerc\xEDcio(s). Os demais exerc\xEDcios da turma n\xE3o mudam.`, "Publicar", () => {
      void (async () => {
        try {
          const publicada = await api(`/exercise-lists/${lista.id}/publish`, {
            method: "POST",
            body: JSON.stringify({ expected_revision: lista.revision })
          });
          try {
            await hydrateReal();
          } catch {
          }
          dialogo(
            "Publica\xE7\xE3o conclu\xEDda",
            h(
              "div",
              { class: "col" },
              msg("ok", `${publicada.item_count} exerc\xEDcio(s) receberam a abertura e o prazo da lista.`),
              h("p", { class: "small muted" }, `Abertura ${dataHora(publicada.open_date)} \xB7 Prazo ${dataHora(publicada.deadline)}.`),
              h("p", { class: "small muted" }, "Abra os exerc\xEDcios para conferir os novos prazos.")
            ),
            (fechar) => [btn("Fechar", fechar, { tipo: "primary" })]
          );
          recarregar();
        } catch (error) {
          toast(error instanceof Error ? error.message : "N\xE3o foi poss\xEDvel publicar a lista.");
          recarregar();
        }
      })();
    });
  }
  function excluirLista(lista, recarregar) {
    confirmar("Excluir lista", `\u201C${lista.title}\u201D ser\xE1 removida. Os exerc\xEDcios continuam na turma, com os prazos atuais.`, "Excluir", () => {
      void (async () => {
        try {
          await api(`/exercise-lists/${lista.id}?expected_revision=${lista.revision}`, { method: "DELETE" });
          toast("Lista exclu\xEDda");
          recarregar();
        } catch (error) {
          toast(error instanceof Error ? error.message : "N\xE3o foi poss\xEDvel excluir a lista.");
          recarregar();
        }
      })();
    }, true);
  }
  function editarLista(offeringId, lista, recarregar) {
    const titulo = campo({ id: "lista-titulo", rotulo: "T\xEDtulo da lista", valor: lista?.title ?? "", obrigatorio: true });
    const descricao = h("textarea", { id: "lista-descricao", class: "input", rows: 3, placeholder: "Descri\xE7\xE3o e crit\xE9rios de corre\xE7\xE3o (opcional)" }, lista?.description ?? "");
    const abre = campo({ id: "lista-abre", rotulo: "Abertura comum", tipo: "datetime-local", valor: local2(lista?.open_date ?? (/* @__PURE__ */ new Date()).toISOString()) });
    const prazo = campo({ id: "lista-prazo", rotulo: "Prazo comum", tipo: "datetime-local", valor: local2(lista?.deadline ?? new Date(Date.now() + 7 * 864e5).toISOString()) });
    const erro2 = h("div");
    const disponiveis = exerciciosDaTurma(offeringId).slice().sort((a, b) => a.titulo.localeCompare(b.titulo));
    const selecionados = (lista?.items ?? []).filter((item2) => !item2.archived && disponiveis.some((e) => e.id === String(item2.exercise_id))).map((item2) => item2.exercise_id);
    const areaDisponiveis = h("div", { class: "col", style: "gap:6px;max-height:230px;overflow:auto;padding-right:4px" });
    const areaSelecionados = h("div", { class: "col", style: "gap:6px;max-height:230px;overflow:auto;padding-right:4px" });
    const desenharSelecao = () => {
      areaDisponiveis.replaceChildren(...disponiveis.length ? disponiveis.map((exercicio3) => {
        const id = Number(exercicio3.id);
        return check(h("span", { class: "small" }, exercicio3.titulo), selecionados.includes(id), (marcado) => {
          const posicao = selecionados.indexOf(id);
          if (marcado && posicao === -1) selecionados.push(id);
          if (!marcado && posicao !== -1) selecionados.splice(posicao, 1);
          desenharSelecao();
        }).raiz;
      }) : [h("span", { class: "small muted" }, "Nenhum exerc\xEDcio dispon\xEDvel nesta turma.")]);
      areaSelecionados.replaceChildren(...selecionados.length ? selecionados.map((id, indice) => {
        const exercicio3 = disponiveis.find((e) => Number(e.id) === id);
        return h(
          "div",
          { class: "row", style: "justify-content:space-between;gap:8px" },
          h("span", { class: "small bold" }, `${indice + 1}. ${exercicio3?.titulo ?? `Exerc\xEDcio ${id}`}`),
          h(
            "span",
            { class: "row", style: "gap:2px" },
            btn("\u2191", () => {
              const movido = selecionados.splice(indice, 1)[0];
              if (movido != null) selecionados.splice(indice - 1, 0, movido);
              desenharSelecao();
            }, { tipo: "flat", titulo: "Subir", disabled: indice === 0 }),
            btn("\u2193", () => {
              const movido = selecionados.splice(indice, 1)[0];
              if (movido != null) selecionados.splice(indice + 1, 0, movido);
              desenharSelecao();
            }, { tipo: "flat", titulo: "Descer", disabled: indice === selecionados.length - 1 }),
            btn("Remover", () => {
              selecionados.splice(indice, 1);
              desenharSelecao();
            }, { tipo: "flat", cls: "txt-err" })
          )
        );
      }) : [h("span", { class: "small muted" }, "Marque exerc\xEDcios ao lado. A ordem abaixo \xE9 a ordem da lista.")]);
    };
    desenharSelecao();
    dialogo(lista ? "Editar lista" : "Nova lista", [
      erro2,
      titulo.raiz,
      h("div", { class: "field" }, h("label", { for: "lista-descricao" }, "Descri\xE7\xE3o"), descricao),
      h("div", { class: "row" }, abre.raiz, prazo.raiz),
      h(
        "div",
        { class: "two-col" },
        h("div", { class: "main" }, h("div", { class: "field" }, h("label", null, "Exerc\xEDcios da turma"), areaDisponiveis)),
        h("div", { class: "side" }, h("div", { class: "field" }, h("label", null, "Selecionados e ordem"), areaSelecionados))
      )
    ], (fechar) => {
      let salva = lista;
      const salvar2 = btn("Salvar lista", () => {
        erro2.replaceChildren();
        const nome = titulo.input.value.trim();
        const abertura = new Date(abre.input.value);
        const limite = new Date(prazo.input.value);
        if (!nome) {
          erro2.replaceChildren(msg("err", "Informe o t\xEDtulo da lista."));
          return;
        }
        if (!abre.input.value || !prazo.input.value || !(abertura < limite)) {
          erro2.replaceChildren(msg("err", "O prazo precisa ser depois da abertura."));
          return;
        }
        salvar2.disabled = true;
        void (async () => {
          try {
            const dados = {
              title: nome,
              description: descricao.value,
              open_date: abertura.toISOString(),
              deadline: limite.toISOString()
            };
            let atual2;
            if (salva) {
              atual2 = await api(`/exercise-lists/${salva.id}`, {
                method: "PATCH",
                body: JSON.stringify({ ...dados, expected_revision: salva.revision })
              });
            } else {
              atual2 = await api(`/offerings/${offeringId}/exercise-lists`, {
                method: "POST",
                body: JSON.stringify(dados)
              });
            }
            salva = atual2;
            await api(`/exercise-lists/${atual2.id}/items`, {
              method: "PUT",
              body: JSON.stringify({ exercise_ids: selecionados, expected_revision: atual2.revision })
            });
            fechar();
            toast(lista ? "Lista atualizada" : "Lista criada");
            recarregar();
          } catch (error) {
            erro2.replaceChildren(msg("err", error instanceof Error ? error.message : "N\xE3o foi poss\xEDvel salvar a lista."));
            salvar2.disabled = false;
          }
        })();
      }, { tipo: "primary" });
      return [btn("Cancelar", fechar), salvar2];
    });
  }
  rota("/turma/:id/listas", protegida((id) => {
    const prof = gerencia(id);
    const area = h("div");
    const recarregar = () => {
      invalidarSecao(`turma:${id}:listas`);
      void carregarSecao({
        chave: `turma:${id}:listas`,
        signal: sinalSessao(),
        buscar: (signal) => api(`/offerings/${id}/exercise-lists`, { signal }),
        aoCarregar: () => {
          area.replaceChildren(esqueleto("Carregando listas\u2026", esqueletoCards(2)));
        },
        desenhar: (listas) => {
          if (!listas.length) {
            area.replaceChildren(card(null, h(
              "div",
              { class: "empty" },
              icon("book", 28),
              h("span", null, prof ? "Nenhuma lista nesta turma." : "Nenhuma lista publicada nesta turma."),
              h("span", { class: "small" }, prof ? "Crie uma lista para agrupar exerc\xEDcios com abertura e prazo comuns." : "Quando o professor publicar uma lista, ela aparece aqui."),
              prof ? btn("Nova lista", () => editarLista(id, null, recarregar), { tipo: "primary", ico: "plus" }) : linkBtn("Ver exerc\xEDcios", `#/turma/${id}`)
            )));
            return;
          }
          area.replaceChildren(h("div", { class: "col" }, listas.map((lista) => cartaoLista(lista, prof, recarregar))));
        },
        aoErro: (mensagem, tentarNovamente) => {
          area.replaceChildren(msg("err", h("div", { class: "col" }, mensagem, btn("Tentar novamente", tentarNovamente))));
        },
        erroPadrao: "N\xE3o foi poss\xEDvel carregar as listas."
      });
    };
    recarregar();
    return moldura2(
      id,
      "Listas",
      h(
        "div",
        { class: "col", style: "gap:14px" },
        prof ? msg("info", "A lista define a abertura e o prazo comuns. Publicar aplica essas datas somente aos exerc\xEDcios dela; os demais n\xE3o mudam.") : null,
        area
      ),
      { acoes: prof ? btn("Nova lista", () => editarLista(id, null, recarregar), { tipo: "primary", ico: "plus" }) : linkBtn("Ver exerc\xEDcios", `#/turma/${id}`) }
    );
  }));
  rota("/turma/:id/notas", protegida((id) => {
    ouvir(window, "rc:hidratacao", () => {
      atualizar();
    });
    if (!isHydrationComplete()) {
      return moldura2(
        id,
        ajuda(id) ? "Notas" : "Minhas notas",
        card(null, esqueleto("Carregando notas\u2026", esqueletoTabela(5, 4)))
      );
    }
    const u = usuarioAtual();
    const exs = exerciciosDaTurma(id).filter((e) => new Date(e.abre) <= AGORA);
    if (!ajuda(id)) {
      const m = mediaDoAluno(u.id, id);
      return moldura2(id, "Minhas notas", h(
        "div",
        { class: "col" },
        h("div", { class: "stats" }, h("div", { class: "card stat" }, h("span", { class: "small muted" }, "Minha m\xE9dia"), h("span", { class: "v" }, nota(m)), h("span", { class: "small muted" }, `sobre ${exs.length} exerc\xEDcio(s) j\xE1 abertos`))),
        card(null, tabela(
          [{ rotulo: "Exerc\xEDcio", cls: "c" }, { rotulo: "Envios", cls: "c-sm", align: "right" }, { rotulo: "Nota", cls: "c-sm", align: "right" }],
          exs.map((e) => h("a", { class: "t-row", href: `#/exercicio/${e.id}` }, celula("c bold", e.titulo), celula("c-sm", String(submissoesDe(e.id, u.id).length), "right"), celula("c-sm bold", nota(melhorNota(u.id, e.id)), "right")))
        ), null, false)
      ));
    }
    const alunos = alunosDaTurma(id);
    const q = h("input", { class: "input", type: "search", placeholder: "Nome ou n\xFAmero USP", "aria-label": "Buscar aluno", style: "flex:1 1 220px;max-width:360px" });
    const area = h("div");
    const dados = () => alunos.map((a) => ({ nome: a.nome, nusp: a.nusp, notas: exs.map((e) => melhorNota(a.id, e.id)), media: mediaDoAluno(a.id, id) }));
    const desenhar3 = () => {
      const f = q.value.trim().toLowerCase();
      const lista = dados().filter((d) => d.nome.toLowerCase().includes(f) || d.nusp.includes(f));
      area.replaceChildren(card(null, h(
        "div",
        { class: "table" },
        h("div", { class: "t-head", style: `min-width:${300 + exs.length * 80}px` }, h("span", { class: "c" }, "Aluno"), exs.map((e) => h("span", { class: "c-sm right", title: e.titulo }, e.titulo.split(" \u2014 ")[0])), h("span", { class: "c-sm right" }, "M\xE9dia")),
        lista.map((d) => h(
          "div",
          { class: "t-row", style: `min-width:${300 + exs.length * 80}px` },
          h("span", { class: "c stack", style: "gap:0" }, h("span", { class: "bold" }, d.nome), h("span", { class: "small muted" }, d.nusp)),
          d.notas.map((n) => h("span", { class: `c-sm right ${n != null && n < 5 ? "txt-err" : ""}` }, nota(n))),
          h("span", { class: "c-sm right bold" }, nota(d.media))
        )),
        h("div", { class: "table-foot" }, h("span", null, `Mostrando ${lista.length} de ${alunos.length} alunos`), h("span", null, "\u201C\u2014\u201D = sem envio"))
      ), null, false));
    };
    q.addEventListener("input", desenhar3);
    desenhar3();
    const medias = dados().map((d) => d.media).filter((m) => m != null);
    const media = medias.length ? medias.reduce((a, b) => a + b, 0) / medias.length : null;
    return moldura2(
      id,
      "Notas",
      h(
        "div",
        { class: "col" },
        h(
          "div",
          { class: "stats" },
          h("div", { class: "card stat" }, h("span", { class: "small muted" }, "M\xE9dia da turma"), h("span", { class: "v" }, nota(media))),
          h("div", { class: "card stat" }, h("span", { class: "small muted" }, "M\xE9dia abaixo de 5"), h("span", { class: "v" }, String(medias.filter((m) => m < 5).length)), h("span", { class: "small muted" }, "alunos para acompanhar")),
          h("div", { class: "card stat" }, h("span", { class: "small muted" }, "Sem envio no exerc\xEDcio aberto"), h("span", { class: "v" }, String(exs.filter(aberto).slice(0, 1).reduce((a, e) => a + alunos.filter((x) => melhorNota(x.id, e.id) == null).length, 0))))
        ),
        h("div", { class: "row" }, h("label", { class: "bold" }, "Buscar aluno:"), q),
        area
      ),
      { acoes: gerencia(id) ? btn("Exportar CSV\u2026", () => {
        void apiDownload(`/offerings/${id}/teaching/results.csv`, `turma-${id}-notas.csv`).then(() => toast("CSV baixado")).catch((error) => toast(error instanceof Error ? error.message : "Falha ao exportar CSV."));
      }, { ico: "download" }) : null }
    );
  }));
  function celulaProgresso(aluno, ex2, s) {
    const meta = STATUS_PROGRESSO.find((x) => x.id === s.status);
    const resumo2 = `${meta.rotulo}${s.nota != null ? ` \xB7 nota ${nota(s.nota)}` : ""}`;
    const conteudo = [pill(meta.rotulo, meta.tom), s.nota != null ? h("span", { class: "small bold" }, `Nota ${nota(s.nota)}`) : null];
    const descricao = `${aluno.nome} \xB7 ${ex2.titulo} \xB7 ${resumo2}`;
    if (!s.ultima) return celula("c-lg", h("span", { class: "stack", style: "align-items:center", title: descricao }, conteudo), "center");
    return celula("c-lg", h("a", {
      class: "stack",
      href: `#/submissao/${s.ultima.id}`,
      style: "align-items:center;gap:2px;text-decoration:none",
      title: `${descricao} \xB7 envio #${s.ultima.id} \xB7 ${dataHora(s.ultima.quando)}`,
      "aria-label": `${descricao}. Abrir envio #${s.ultima.id}.`
    }, conteudo), "center");
  }
  rota("/turma/:id/progresso", protegida((id) => {
    if (!ajuda(id)) return semPermissao(id);
    ouvir(window, "rc:hidratacao", () => {
      atualizar();
    });
    if (!isHydrationComplete()) {
      return moldura2(
        id,
        "Progresso da turma",
        card(null, esqueleto("Carregando progresso da turma\u2026", esqueletoTabela(5, 4)))
      );
    }
    const exs = exerciciosDaTurma(id);
    const alunos = participantes(id).filter((p) => p.papel === "aluno" && !p.banido).map((p) => p.usuario).sort((a, b) => a.nome.localeCompare(b.nome));
    const linhas = alunos.map((aluno) => ({ aluno, celulas: exs.map((e) => situacaoProgresso(aluno.id, e.id)) }));
    const busca = h("input", { id: "progresso-busca", class: "input", type: "search", placeholder: "Nome ou n\xFAmero USP", "aria-label": "Buscar aluno", style: "flex:1 1 220px;max-width:360px" });
    const filtroStatus = h(
      "select",
      { id: "progresso-status", class: "input", "aria-label": "Filtrar por status", style: "width:auto" },
      h("option", { value: "" }, "Todos os status"),
      STATUS_PROGRESSO.map((s) => h("option", { value: s.id }, s.rotulo))
    );
    const contadores = h("div", { class: "stats" });
    const area = h("div");
    const limpar = () => {
      busca.value = "";
      filtroStatus.value = "";
      desenhar3();
    };
    const vazio = (icone, texto2, acao) => card(null, h("div", { class: "empty" }, icon(icone, 28), h("span", null, texto2), acao));
    const desenhar3 = () => {
      const termo = busca.value.trim().toLowerCase();
      const filtro = filtroStatus.value;
      const visiveis = linhas.filter((l) => (!termo || l.aluno.nome.toLowerCase().includes(termo) || l.aluno.nusp.includes(termo)) && (!filtro || l.celulas.some((c) => c.status === filtro)));
      const contagem = { "sem-envio": 0, aguardando: 0, "sem-acerto": 0, concluido: 0 };
      for (const l of visiveis) for (const c of l.celulas) contagem[c.status]++;
      contadores.replaceChildren(...STATUS_PROGRESSO.map((s) => h(
        "div",
        { class: "card stat" },
        h("span", { class: "small muted" }, s.rotulo),
        h("span", { class: ["v", s.tom === "ok" ? "txt-ok" : s.tom === "err" ? "txt-err" : s.tom === "warn" ? "txt-warn" : ""].filter(Boolean).join(" ") }, String(contagem[s.id]))
      )));
      if (!exs.length) {
        area.replaceChildren(vazio("file", "Esta turma ainda n\xE3o tem exerc\xEDcios.", linkBtn("Ver exerc\xEDcios", `#/turma/${id}`)));
        return;
      }
      if (!alunos.length) {
        area.replaceChildren(vazio("users", "Nenhum aluno matriculado nesta turma.", linkBtn("Ver participantes", `#/turma/${id}/participantes`)));
        return;
      }
      if (!visiveis.length) {
        area.replaceChildren(vazio("search", "Nenhum aluno corresponde aos filtros.", btn("Limpar filtros", limpar)));
        return;
      }
      const cols = [{ rotulo: "Aluno", cls: "c-xl" }, ...exs.map((e) => ({ rotulo: e.titulo.split(" \u2014 ")[0], cls: "c-lg", align: "center", titulo: e.titulo }))];
      const linhasTabela = visiveis.map((l) => h(
        "div",
        { class: "t-row" },
        celula("c-xl stack", [h("span", { class: "bold" }, l.aluno.nome), h("span", { class: "small muted" }, l.aluno.nusp)]),
        l.celulas.map((c, i) => celulaProgresso(l.aluno, exs[i], c))
      ));
      const rodape = [h("span", null, `Mostrando ${visiveis.length} de ${linhas.length} aluno(s)`), h("span", null, "Nota m\xEDnima para concluir: 5 \xB7 clique na c\xE9lula para abrir a entrega")];
      area.replaceChildren(h("div", { class: "progress-table" }, card(null, tabela(cols, linhasTabela, "", rodape), null, false)));
    };
    busca.addEventListener("input", desenhar3);
    filtroStatus.addEventListener("change", desenhar3);
    desenhar3();
    const filtros = h(
      "div",
      { class: "row" },
      h("label", { class: "bold", for: "progresso-busca" }, "Buscar aluno:"),
      busca,
      h("label", { class: "bold", for: "progresso-status" }, "Status:"),
      filtroStatus,
      h("span", { class: "small muted" }, "O filtro de status mostra alunos com pelo menos uma c\xE9lula nesse estado.")
    );
    const legenda = h(
      "div",
      { class: "row" },
      h("span", { class: "bold small" }, "Legenda:"),
      STATUS_PROGRESSO.map((s) => pill(s.rotulo, s.tom)),
      h("span", { class: "small muted" }, "A nota exibida \xE9 a melhor nota do aluno no exerc\xEDcio.")
    );
    return moldura2(id, "Progresso", h("div", { class: "col", style: "gap:18px" }, contadores, filtros, legenda, area));
  }));
  function gerenciarEmLote(id) {
    const emails = h("textarea", {
      id: "bulk-emails",
      class: "input mono",
      rows: "6",
      placeholder: "aluno1@usp.br\naluno2@usp.br",
      "aria-label": "Lista de e-mails"
    });
    const acao = seletor("bulk-acao", "A\xE7\xE3o para todos os e-mails", [
      ["enroll:0", "Matricular como aluno"],
      ["enroll:1", "Matricular como monitor"],
      ["ban", "Bloquear acesso"],
      ["unban", "Reativar acesso"],
      ["remove", "Remover matr\xEDcula da turma"]
    ]);
    const retorno = h("div");
    dialogo("Matr\xEDcula e remo\xE7\xE3o em lote", [
      h("p", { class: "small muted" }, "Informe um e-mail por linha (ou separados por v\xEDrgula). Entregas existentes nunca s\xE3o apagadas."),
      h("div", { class: "field" }, h("label", { for: "bulk-emails" }, "E-mails"), emails),
      acao.raiz,
      retorno
    ], (fechar) => {
      const executar = btn("Aplicar em lote", () => {
        const lista = emails.value.split(/[\s,;]+/).map((item2) => item2.trim().toLowerCase()).filter(Boolean);
        const unicos = [...new Set(lista)];
        if (!unicos.length) {
          retorno.replaceChildren(msg("err", "Informe ao menos um e-mail."));
          return;
        }
        const valor = acao.sel.value;
        const [action, roleStr] = valor.includes(":") ? valor.split(":") : [valor, "0"];
        const role = Number(roleStr) || 0;
        executar.disabled = true;
        retorno.replaceChildren(msg("info", `Aplicando em ${unicos.length} e-mail(s)\u2026`));
        void (async () => {
          try {
            const res = await api(`/offerings/${id}/enrollments/bulk`, {
              method: "POST",
              body: JSON.stringify({ items: unicos.map((email) => ({ email, action, role })) })
            });
            await hydrateReal();
            if (!res.errors.length) {
              fechar();
              toast(`${res.applied.length} participante(s) atualizado(s)`);
              atualizar();
              return;
            }
            retorno.replaceChildren(
              ...res.applied.length ? [msg("ok", `${res.applied.length} opera\xE7\xE3o(\xF5es) aplicada(s).`)] : [],
              msg("warn", h(
                "div",
                { class: "col" },
                h("strong", null, `${res.errors.length} erro(s):`),
                ...res.errors.slice(0, 10).map((e) => h("span", { class: "small" }, `${e.email}: ${e.detail}`))
              ))
            );
            atualizar();
          } catch (error) {
            retorno.replaceChildren(msg("err", error instanceof Error ? error.message : "Falha na opera\xE7\xE3o em lote."));
          } finally {
            executar.disabled = false;
          }
        })();
      }, { tipo: "primary" });
      return [btn("Fechar", fechar), executar];
    });
  }
  function adicionar(id) {
    const email = campo({ id: "p-email", rotulo: "E-mail do usu\xE1rio", tipo: "email" });
    const papel2 = seletor("p-papel", "Papel na turma", [["aluno", "Aluno"], ["monitor", "Monitor"], ["professor", "Professor"]]);
    const erro2 = h("div");
    dialogo("Adicionar participante", [erro2, email.raiz, papel2.raiz], (fechar) => [btn("Cancelar", fechar), btn("Adicionar", () => {
      const endereco = email.input.value.trim().toLowerCase();
      const role = papel2.sel.value === "professor" ? 2 : papel2.sel.value === "monitor" ? 1 : 0;
      void (async () => {
        try {
          await addEnrollment(Number(id), endereco, role);
          await hydrateReal();
          fechar();
          toast("Participante adicionado");
          atualizar();
        } catch (error) {
          erro2.replaceChildren(msg("err", error instanceof Error ? error.message : "N\xE3o foi poss\xEDvel adicionar."));
        }
      })();
    }, { tipo: "primary" })]);
  }
  function controleMatricula(id) {
    const status = h("span", { class: "small muted" }, "Verificando matr\xEDcula\u2026");
    const rotulo2 = h("span", null, "Matr\xEDcula por c\xF3digo");
    let aberta = false;
    let codigo = null;
    let consultado = false;
    const novoCodigo = () => `T${Math.random().toString(36).slice(2, 8).toUpperCase()}`;
    const alternar = btn(rotulo2, () => {
      if (!consultado) return;
      alternar.disabled = true;
      void (async () => {
        try {
          const abrir = !aberta;
          const code = abrir ? codigo ?? novoCodigo() : void 0;
          await api(`/teaching/offerings/${id}`, {
            method: "PATCH",
            body: JSON.stringify({ visible_to_enroll: abrir, ...code ? { enrollment_code: code } : {} })
          });
          await hydrateReal();
          toast(abrir ? "Matr\xEDcula por c\xF3digo aberta" : "Matr\xEDcula por c\xF3digo fechada");
          atualizar();
        } catch (error) {
          toast(error instanceof Error ? error.message : "N\xE3o foi poss\xEDvel alterar a matr\xEDcula.");
          alternar.disabled = false;
        }
      })();
    }, { ico: "settings", disabled: true });
    const desenhar3 = () => {
      status.textContent = !consultado ? "Verificando matr\xEDcula\u2026" : aberta ? "Aberta para novos alunos." : codigo ? "Fechada para novos alunos." : "C\xF3digo ainda n\xE3o gerado.";
      rotulo2.textContent = aberta ? "Fechar matr\xEDcula por c\xF3digo" : codigo ? "Abrir matr\xEDcula por c\xF3digo" : "Gerar c\xF3digo e abrir";
      alternar.disabled = !consultado;
    };
    void (async () => {
      try {
        const dados = await api(`/teaching/offerings/${id}`);
        codigo = dados.enrollment_code?.trim() || null;
        aberta = Boolean(dados.visible_to_enroll) && codigo !== null;
      } catch {
        codigo = null;
        aberta = false;
      } finally {
        consultado = true;
        desenhar3();
      }
    })();
    return h("div", { class: "row", style: "justify-content:space-between;gap:8px" }, status, alternar);
  }
  rota("/turma/:id/participantes", protegida((id) => {
    if (!ajuda(id)) return semAcesso6();
    const t = turma(id);
    const pode = gerencia(id);
    const persistir = (email, role, banned) => {
      void (async () => {
        try {
          await addEnrollment(Number(id), email, role, banned);
          await hydrateReal();
          atualizar();
        } catch (error) {
          toast(error instanceof Error ? error.message : "N\xE3o foi poss\xEDvel atualizar.");
        }
      })();
    };
    const linhas = participantes(id).sort((a, b) => a.usuario.nome.localeCompare(b.usuario.nome)).map(({ usuario: u, papel: papel2, banido }) => {
      const sel = h(
        "select",
        { class: "input", "aria-label": `Papel de ${u.nome}`, disabled: !pode || u.id === t.professorId, onchange: () => {
          persistir(u.email, sel.value === "professor" ? 2 : sel.value === "monitor" ? 1 : 0, banido);
        } },
        ["aluno", "monitor", "professor"].map((p) => h("option", { value: p, selected: p === papel2 }, { aluno: "Aluno", monitor: "Monitor", professor: "Professor" }[p]))
      );
      return h(
        "div",
        { class: "t-row" },
        celula("c stack", [h("span", { class: "bold" }, u.nome), h("span", { class: "small muted" }, `${u.email} \xB7 ${u.nusp}`)]),
        celula("c-lg", sel),
        celula("c-md", banido ? pill("Bloqueado", "err") : pill("Ativo", "ok", true)),
        celula("c-md right", pode && u.id !== t.professorId ? btn(banido ? "Reativar" : "Bloquear", () => confirmar(banido ? "Reativar participante" : "Bloquear participante", banido ? `${u.nome} volta a ter acesso \xE0 turma.` : `${u.nome} perde o acesso \xE0 turma, mas os envios ficam guardados.`, banido ? "Reativar" : "Bloquear", () => {
          const role = papel2 === "professor" ? 2 : papel2 === "monitor" ? 1 : 0;
          persistir(u.email, role, !banido);
        }, !banido), { cls: banido ? "" : "danger" }) : null)
      );
    });
    const codigo = h("code", { style: "font-size:15px;font-weight:600" }, t.codigoMatricula || "\u2014");
    const matricula = pode ? controleMatricula(id) : null;
    const rotacionarCodigo = pode ? btn("Gerar novo c\xF3digo", () => confirmar("Gerar novo c\xF3digo de matr\xEDcula", "O c\xF3digo anterior deixar\xE1 de funcionar imediatamente para novos alunos.", "Gerar novo c\xF3digo", () => {
      void (async () => {
        try {
          const res = await api(`/offerings/${id}/teaching/enrollment-code/rotate`, {
            method: "POST",
            body: JSON.stringify({})
          });
          await hydrateReal();
          toast(`Novo c\xF3digo gerado: ${res.enrollment_code}`);
          atualizar();
        } catch (error) {
          toast(error instanceof Error ? error.message : "N\xE3o foi poss\xEDvel gerar novo c\xF3digo.");
        }
      })();
    }), { ico: "refresh" }) : null;
    return moldura2(id, "Participantes", h(
      "div",
      { class: "two-col" },
      h("div", { class: "main" }, card(null, tabela([{ rotulo: "Pessoa", cls: "c" }, { rotulo: "Papel", cls: "c-lg" }, { rotulo: "Situa\xE7\xE3o", cls: "c-md" }, { rotulo: "", cls: "c-md" }], linhas), null, false)),
      h(
        "div",
        { class: "side" },
        card("C\xF3digo de matr\xEDcula", h(
          "div",
          { class: "col" },
          h("div", { class: "row" }, codigo, btn("Copiar", () => {
            void navigator.clipboard?.writeText(t.codigoMatricula);
            toast("C\xF3digo copiado");
          }, { ico: "copy" }), rotacionarCodigo),
          h("p", { class: "small muted" }, "Alunos usam este c\xF3digo no cart\xE3o Matr\xEDcula da tela Turmas."),
          matricula
        )),
        pode ? card("A\xE7\xF5es", h("div", { class: "col" }, btn("Adicionar participante\u2026", () => adicionar(id), { ico: "plus" }), btn("Matr\xEDcula/remo\xE7\xE3o em lote\u2026", () => gerenciarEmLote(id), { ico: "users" }))) : null
      )
    ));
  }));
  rota("/turma/:id/estatisticas", protegida((id) => {
    if (!gerencia(id)) return semAcesso6();
    const alunos = alunosDaTurma(id);
    const faixas = [0, 0, 0, 0, 0];
    for (const a of alunos) {
      const m = mediaDoAluno(a.id, id);
      if (m != null) faixas[Math.min(4, Math.floor(m / 2))]++;
    }
    const max = Math.max(1, ...faixas);
    const exs = exerciciosDaTurma(id).filter((e) => new Date(e.abre) <= AGORA);
    return moldura2(id, "Estat\xEDsticas", h(
      "div",
      { class: "col" },
      card("Distribui\xE7\xE3o das m\xE9dias", h(
        "div",
        null,
        h("div", { class: "bars", role: "img", "aria-label": `Alunos por faixa de m\xE9dia: ${faixas.map((f, i) => `${i * 2} a ${i * 2 + 2}: ${f}`).join("; ")}` }, faixas.map((f) => h("div", { class: "bar" }, h("span", { class: "small bold" }, String(f)), h("i", { style: `height:${f / max * 100}%` })))),
        h("div", { class: "bars-labels" }, ["0\u20132", "2\u20134", "4\u20136", "6\u20138", "8\u201310"].map((l) => h("span", null, l)))
      )),
      card(null, tabela(
        [{ rotulo: "Exerc\xEDcio", cls: "c" }, { rotulo: "Enviaram", cls: "c-md", align: "right" }, { rotulo: "M\xE9dia", cls: "c-sm", align: "right" }, { rotulo: "Maior", cls: "c-sm", align: "right" }],
        exs.map((e) => {
          const ns = alunos.map((a) => melhorNota(a.id, e.id)).filter((n) => n != null);
          return h("a", { class: "t-row", href: `#/exercicio/${e.id}` }, celula("c bold", e.titulo), celula("c-md", `${ns.length}/${alunos.length}`, "right"), celula("c-sm", nota(ns.length ? ns.reduce((a, b) => a + b, 0) / ns.length : null), "right"), celula("c-sm", nota(ns.length ? Math.max(...ns) : null), "right"));
        })
      ), null, false)
    ));
  }));

  // src/zip.ts
  async function lerZip(file, limite) {
    if (file.size > limite) throw new Error("O ZIP ultrapassa o limite do exerc\xEDcio.");
    const data = new DataView(await file.arrayBuffer());
    const u16 = (i) => data.getUint16(i, true);
    const u32 = (i) => data.getUint32(i, true);
    let fim = data.byteLength - 22;
    while (fim >= Math.max(0, data.byteLength - 65557)) {
      if (u32(fim) === 101010256 && fim + 22 + u16(fim + 20) === data.byteLength) break;
      fim--;
    }
    if (fim < Math.max(0, data.byteLength - 65557)) throw new Error("ZIP inv\xE1lido ou incompleto.");
    const quantidade = u16(fim + 10);
    if (quantidade > 200 || u16(fim + 4) || u16(fim + 6)) throw new Error("Use um ZIP de at\xE9 200 entradas e de um \xFAnico volume.");
    let pos = u32(fim + 16);
    let total = 0;
    const entradas = [];
    const nomes = /* @__PURE__ */ new Set();
    for (let i = 0; i < quantidade; i++) {
      if (pos + 46 > fim || u32(pos) !== 33639248) throw new Error("\xCDndice do ZIP inv\xE1lido.");
      const flags = u16(pos + 8), modo = u16(pos + 10), comp = u32(pos + 20), tamanho = u32(pos + 24);
      const crc = u32(pos + 16), n = u16(pos + 28), local4 = u32(pos + 42);
      if (pos + 46 + n > fim) throw new Error("Nome de arquivo inv\xE1lido.");
      const nome = new TextDecoder().decode(new Uint8Array(data.buffer, pos + 46, n));
      const tipo = u32(pos + 38) >>> 16 & 61440;
      pos += 46 + n + u16(pos + 30) + u16(pos + 32);
      const partes = nome.replace(/\/$/, "").split("/");
      if (/[\\:\x00-\x1f]/.test(nome) || partes.length > 12 || partes.some((p) => !p || p === "." || p === "..") || ![0, 16384, 32768].includes(tipo)) throw new Error("O ZIP cont\xE9m um caminho ou tipo de arquivo inv\xE1lido.");
      if (nome.endsWith("/")) continue;
      const chave = nome.normalize("NFC").toLowerCase();
      if (nomes.has(chave)) throw new Error("O ZIP cont\xE9m arquivos com nomes duplicados.");
      nomes.add(chave);
      total += tamanho;
      if (total > limite) throw new Error("Os arquivos descompactados ultrapassam o limite.");
      if (flags & 1 || ![0, 8].includes(modo) || local4 + 30 > fim || u32(local4) !== 67324752) throw new Error("Formato ZIP incompat\xEDvel ou protegido por senha.");
      const inicio = local4 + 30 + u16(local4 + 26) + u16(local4 + 28);
      if (inicio + comp > fim || modo === 0 && comp !== tamanho) throw new Error("Arquivo ZIP incompleto.");
      const bloco = new Uint8Array(data.buffer, inicio, comp);
      const bytes = new Uint8Array(tamanho);
      if (modo === 0) bytes.set(bloco);
      else {
        const leitor = new Blob([bloco]).stream().pipeThrough(new DecompressionStream("deflate-raw")).getReader();
        let deslocamento = 0;
        try {
          while (true) {
            const { value, done } = await leitor.read();
            if (done) break;
            if (deslocamento + value.length > tamanho) throw new Error("Tamanho descompactado inv\xE1lido.");
            bytes.set(value, deslocamento);
            deslocamento += value.length;
          }
        } finally {
          await leitor.cancel();
        }
        if (deslocamento !== tamanho) throw new Error("Conte\xFAdo do ZIP incompleto.");
      }
      if (crc32(bytes) !== crc) throw new Error("Um arquivo do ZIP est\xE1 corrompido.");
      entradas.push({ nome, bytes });
    }
    if (!entradas.length) throw new Error("O ZIP n\xE3o cont\xE9m arquivos.");
    return entradas;
  }
  function crc32(bytes) {
    let crc = 4294967295;
    for (const b of bytes) {
      crc ^= b;
      for (let i = 0; i < 8; i++) crc = crc >>> 1 ^ (crc & 1 ? 3988292384 : 0);
    }
    return (crc ^ 4294967295) >>> 0;
  }
  function baixarZip(nome, arquivos) {
    const partes = [];
    const indice = [];
    let pos = 0;
    let tamanhoIndice = 0;
    const encoder = new TextEncoder();
    for (const arquivo of arquivos) {
      const caminho3 = encoder.encode(arquivo.nome);
      const bytes = encoder.encode(arquivo.conteudo);
      const crc = crc32(bytes);
      const local4 = new DataView(new ArrayBuffer(30));
      local4.setUint32(0, 67324752, true);
      local4.setUint16(4, 20, true);
      local4.setUint16(6, 2048, true);
      local4.setUint32(14, crc, true);
      local4.setUint32(18, bytes.length, true);
      local4.setUint32(22, bytes.length, true);
      local4.setUint16(26, caminho3.length, true);
      const central = new DataView(new ArrayBuffer(46));
      central.setUint32(0, 33639248, true);
      central.setUint16(4, 20, true);
      new Uint8Array(central.buffer, 6, 24).set(new Uint8Array(local4.buffer, 4, 24));
      central.setUint32(42, pos, true);
      partes.push(local4.buffer, caminho3, bytes);
      indice.push(central.buffer, caminho3);
      pos += 30 + caminho3.length + bytes.length;
      tamanhoIndice += 46 + caminho3.length;
    }
    const fim = new DataView(new ArrayBuffer(22));
    fim.setUint32(0, 101010256, true);
    fim.setUint16(8, arquivos.length, true);
    fim.setUint16(10, arquivos.length, true);
    fim.setUint32(12, tamanhoIndice, true);
    fim.setUint32(16, pos, true);
    const url = URL.createObjectURL(new Blob([...partes, ...indice, fim.buffer], { type: "application/zip" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = nome;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1e3);
  }

  // src/case-files.ts
  function bytesFromBase64(encoded) {
    const binary = atob(encoded);
    return Uint8Array.from(binary, (character) => character.charCodeAt(0));
  }
  function downloadCaseFile(filename, encoded) {
    const bytes = bytesFromBase64(encoded);
    const exactBytes = new ArrayBuffer(bytes.byteLength);
    new Uint8Array(exactBytes).set(bytes);
    const url = URL.createObjectURL(new Blob([exactBytes], { type: "application/octet-stream" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1e3);
  }
  function caseFieldContent(text, base64, filename, isFile) {
    if (!isFile) return { kind: "text", text };
    const name = filename || "arquivo sem nome";
    if (base64 === void 0) return { kind: "file-unavailable", filename: name };
    try {
      const content = new TextDecoder("utf-8", { fatal: true }).decode(bytesFromBase64(base64));
      return { kind: "file", filename: name, text: content, base64 };
    } catch {
      return { kind: "file-invalid", filename: name };
    }
  }

  // src/case-visibility.ts
  function visibilidadeDoCaso(caso2) {
    return {
      mostrarEntrada: caso2.mostrarEntrada ?? caso2.visivel,
      mostrarEsperado: caso2.mostrarEsperado ?? caso2.visivel,
      mostrarObtido: caso2.mostrarObtido ?? caso2.visivel
    };
  }
  function aplicarVisibilidadeNoCaso(caso2, patch) {
    const atual2 = visibilidadeDoCaso(caso2);
    const proximo = {
      mostrarEntrada: patch.mostrarEntrada ?? atual2.mostrarEntrada,
      mostrarEsperado: patch.mostrarEsperado ?? atual2.mostrarEsperado,
      mostrarObtido: patch.mostrarObtido ?? atual2.mostrarObtido
    };
    caso2.mostrarEntrada = proximo.mostrarEntrada;
    caso2.mostrarEsperado = proximo.mostrarEsperado;
    caso2.mostrarObtido = proximo.mostrarObtido;
    caso2.visivel = proximo.mostrarEntrada || proximo.mostrarEsperado || proximo.mostrarObtido;
    return proximo;
  }
  function resumoVisibilidadeCaso(v) {
    const itens = [];
    if (v.mostrarEntrada) itens.push("Entrada");
    if (v.mostrarEsperado) itens.push("Sa\xEDda esperada");
    if (v.mostrarObtido) itens.push("Sa\xEDda do aluno");
    if (itens.length === 0) {
      return { rotulo: "Fechado", tom: "", detalhe: "Oculto para alunos" };
    }
    if (itens.length === 3) {
      return {
        rotulo: "Vis\xEDvel",
        tom: "info",
        detalhe: "Entrada, sa\xEDda esperada e sa\xEDda do aluno vis\xEDveis"
      };
    }
    return {
      rotulo: "Parcial",
      tom: "info",
      detalhe: `Mostra ao aluno: ${itens.join(", ")}`
    };
  }

  // src/grading.ts
  var aceita = (ex2, nome) => ex2.tipos.some((t) => t.startsWith(".") ? nome.toLowerCase().endsWith(t) : nome === t);
  function procurarMain(arquivos) {
    const comMain = arquivos.find((a) => a.conteudo && /\bmain\s*\(/.test(a.conteudo));
    return (comMain ?? arquivos.find((a) => a.nome.endsWith(".c") || a.nome.endsWith(".py")))?.nome;
  }
  var espera = (ms) => new Promise((r) => setTimeout(r, ms));
  function enviar(ex2, alunoId, arquivos, principal, origem2) {
    const s = {
      id: -Date.now(),
      exercicioId: ex2.id,
      alunoId,
      quando: AGORA.toISOString(),
      arquivos,
      principal,
      etapa: "fila",
      resultados: [],
      nota: 0,
      tempos: { fila: 0, compilacao: 0, execucao: 0 }
    };
    estado.submissoes.unshift(s);
    void enviarReal(ex2, s, origem2);
    return s;
  }
  var etapaReal = (status) => {
    if (status === 0 || status === 11) return "fila";
    if (status === 1) return "compilando";
    if (status === 2 || status === 3 || status === 10) return "executando";
    return "concluida";
  };
  var POLL_INTERVALS_MS = [120, 150, 200, 300, 500, 800, 1e3];
  async function enviarReal(ex2, s, origem2) {
    const avisar = () => {
      window.dispatchEvent(new CustomEvent("rc:submissao", { detail: s.id }));
    };
    try {
      if (!origem2) throw new Error("Envie um arquivo permitido por vez.");
      if (!/^\d+$/.test(ex2.id)) throw new Error("Exerc\xEDcio sem identificador da API.");
      const receipt = await uploadSubmission(Number(ex2.id), origem2);
      const jaRegistrada = estado.submissoes.some((item2) => item2.id === receipt.id);
      s.id = receipt.id;
      s.quando = receipt.commit_time;
      s.etapa = etapaReal(receipt.status);
      if (!jaRegistrada) {
        ex2.tentativasUsadas = Math.max(
          (ex2.tentativasUsadas ?? 0) + 1,
          estado.submissoes.filter((item2) => item2.exercicioId === ex2.id && item2.alunoId === s.alunoId && item2.id > 0).length
        );
      }
      avisar();
      for (let tentativa = 0; ; tentativa += 1) {
        const esperaMs = POLL_INTERVALS_MS[Math.min(tentativa, POLL_INTERVALS_MS.length - 1)];
        await espera(esperaMs);
        const bundle = await submissionItemBundle(receipt.id);
        s.etapa = etapaReal(bundle.status);
        if (s.etapa === "concluida") {
          const { submissao: mapped, casos } = submissionFromBundle(ex2, bundle, s.alunoId);
          ex2.casos = casos;
          s.resultados = mapped.resultados;
          s.nota = mapped.nota;
          s.erroCompilacao = mapped.erroCompilacao;
          s.tempos = mapped.tempos;
          s.quando = mapped.quando;
          s.comentarios = mapped.comentarios;
          avisar();
          return;
        }
        avisar();
      }
    } catch (error) {
      s.etapa = "concluida";
      s.erroEnvio = error instanceof Error ? error.message : String(error);
      s.erroCompilacao = void 0;
      s.nota = 0;
      avisar();
    }
  }

  // src/anexos.ts
  var MAX_ANEXO_BYTES = 1e6;
  var NOME_VALIDO = /^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$/;
  var API2 = "/api/v1";
  var exercicio2 = (exerciseId) => `/exercises/${exerciseId}/teaching/auxiliary`;
  var caso = (exerciseId, caseId) => `/exercises/${exerciseId}/teaching/cases/${caseId}/files`;
  var ctestSuite = (exerciseId, caseId) => `/exercises/${exerciseId}/teaching/cases/${caseId}/ctest-suite`;
  var leitura = (exerciseId) => `/exercises/${exerciseId}/auxiliary`;
  function validarArquivo(arquivo) {
    if (!NOME_VALIDO.test(arquivo.name)) {
      return "Use um nome simples, com letras, n\xFAmeros, ponto, h\xEDfen ou sublinhado (at\xE9 100 caracteres).";
    }
    if (arquivo.size > MAX_ANEXO_BYTES) return "O arquivo deve ter at\xE9 1 MB.";
    return null;
  }
  function formatarTamanho(bytes) {
    if (bytes < 1024) return `${bytes} B`;
    const kb2 = bytes / 1024;
    if (kb2 < 1024) return `${kb2.toFixed(1).replace(".", ",")} KB`;
    return `${(kb2 / 1024).toFixed(1).replace(".", ",")} MB`;
  }
  async function listarAnexos(exerciseId) {
    return api(exercicio2(exerciseId));
  }
  async function enviarAnexo(exerciseId, arquivo) {
    const corpo = new FormData();
    corpo.append("file", arquivo);
    return api(exercicio2(exerciseId), { method: "POST", body: corpo });
  }
  async function baixarAnexo(exerciseId, fileId, nome) {
    await apiDownload(`${exercicio2(exerciseId)}/${fileId}`, nome);
  }
  async function excluirAnexo(exerciseId, fileId) {
    await api(`${exercicio2(exerciseId)}/${fileId}`, { method: "DELETE" });
  }
  async function materialDoAluno(exerciseId) {
    const view = await api(`/exercises/${exerciseId}/student-view`);
    return view.auxiliary ?? [];
  }
  async function baixarAnexoDoAluno(exerciseId, fileId, nome) {
    await apiDownload(`${leitura(exerciseId)}/${fileId}`, nome);
  }
  async function listarArquivosCaso(exerciseId, caseId) {
    return api(caso(exerciseId, caseId));
  }
  async function enviarArquivoCaso(exerciseId, caseId, arquivo) {
    const corpo = new FormData();
    corpo.append("file", arquivo);
    return api(caso(exerciseId, caseId), { method: "POST", body: corpo });
  }
  async function baixarArquivoCaso(exerciseId, caseId, fileId, nome) {
    await apiDownload(`${caso(exerciseId, caseId)}/${fileId}`, nome);
  }
  async function excluirArquivoCaso(exerciseId, caseId, fileId) {
    await api(`${caso(exerciseId, caseId)}/${fileId}`, { method: "DELETE" });
  }
  async function obterPacoteCtest(exerciseId, caseId) {
    return validarMetadataCtest(await api(ctestSuite(exerciseId, caseId)));
  }
  async function enviarPacoteCtest(exerciseId, caseId, arquivo) {
    const problema = validarPacoteCtest(arquivo);
    if (problema) throw new Error(problema);
    const corpo = new FormData();
    corpo.append("file", arquivo);
    const metadata = validarMetadataCtest(await api(ctestSuite(exerciseId, caseId), { method: "PUT", body: corpo }));
    if (!metadata) throw new Error("A API n\xE3o confirmou o pacote CTest enviado.");
    return metadata;
  }
  async function excluirPacoteCtest(exerciseId, caseId) {
    await api(ctestSuite(exerciseId, caseId), { method: "DELETE" });
  }
  async function tamanhoArquivo(caminho3) {
    try {
      const resposta = await fetch(`${API2}${caminho3}`, {
        method: "HEAD",
        headers: { Accept: "*/*" },
        credentials: "same-origin"
      });
      const bruto = resposta.headers.get("Content-Length");
      if (!resposta.ok || bruto === null) return null;
      const bytes = Number(bruto);
      return Number.isFinite(bytes) && bytes >= 0 ? bytes : null;
    } catch {
      return null;
    }
  }
  function tamanhoAnexo(exerciseId, fileId) {
    return tamanhoArquivo(`${exercicio2(exerciseId)}/${fileId}`);
  }
  function tamanhoArquivoCaso(exerciseId, caseId, fileId) {
    return tamanhoArquivo(`${caso(exerciseId, caseId)}/${fileId}`);
  }
  function tamanhoAnexoDoAluno(exerciseId, fileId) {
    return tamanhoArquivo(`${leitura(exerciseId)}/${fileId}`);
  }

  // src/output-diff.ts
  var LIMITE_LCS_LINHAS = 4e4;
  var LIMITE_LCS_CHARS = 6e4;
  function dividirLinhas(conteudo) {
    if (conteudo === "") return [];
    const partes = conteudo.split("\n");
    const terminaComLf = conteudo.endsWith("\n");
    const total = terminaComLf ? partes.length - 1 : partes.length;
    const linhas = [];
    for (let i = 0; i < total; i += 1) {
      const parte = partes[i] ?? "";
      const temLf = i < total - 1 || terminaComLf;
      if (temLf && parte.endsWith("\r")) {
        linhas.push({ numero: i + 1, texto: parte.slice(0, -1), eol: "\r\n" });
      } else if (temLf) {
        linhas.push({ numero: i + 1, texto: parte, eol: "\n" });
      } else if (parte.endsWith("\r")) {
        linhas.push({ numero: i + 1, texto: parte.slice(0, -1), eol: "\r" });
      } else {
        linhas.push({ numero: i + 1, texto: parte, eol: "" });
      }
    }
    return linhas;
  }
  function agruparSegmentos(bruto) {
    const saida = [];
    for (const item2 of bruto) {
      if (!item2.texto) continue;
      const ultimo = saida[saida.length - 1];
      if (ultimo && ultimo.difere === item2.difere) {
        ultimo.texto += item2.texto;
      } else {
        saida.push({ texto: item2.texto, difere: item2.difere });
      }
    }
    return saida;
  }
  function diffCaracteres(esperado, obtido) {
    if (esperado === obtido) {
      const seg = esperado ? [{ texto: esperado, difere: false }] : [];
      return { esp: seg, obt: seg.map((s) => ({ ...s })) };
    }
    const a = [...esperado];
    const b = [...obtido];
    let inicio = 0;
    while (inicio < a.length && inicio < b.length && a[inicio] === b[inicio]) inicio += 1;
    let fimA = a.length;
    let fimB = b.length;
    while (fimA > inicio && fimB > inicio && a[fimA - 1] === b[fimB - 1]) {
      fimA -= 1;
      fimB -= 1;
    }
    const pref = a.slice(0, inicio).join("");
    const suf = a.slice(fimA).join("");
    const meioA = a.slice(inicio, fimA);
    const meioB = b.slice(inicio, fimB);
    const espBruto = pref ? [{ texto: pref, difere: false }] : [];
    const obtBruto = pref ? [{ texto: pref, difere: false }] : [];
    if (meioA.length === 0 || meioB.length === 0) {
      if (meioA.length) espBruto.push({ texto: meioA.join(""), difere: true });
      if (meioB.length) obtBruto.push({ texto: meioB.join(""), difere: true });
    } else if (meioA.length * meioB.length <= LIMITE_LCS_CHARS) {
      const m = meioA.length;
      const n = meioB.length;
      const dp = new Int32Array((m + 1) * (n + 1));
      const largura = n + 1;
      for (let i2 = m - 1; i2 >= 0; i2 -= 1) {
        for (let j2 = n - 1; j2 >= 0; j2 -= 1) {
          dp[i2 * largura + j2] = meioA[i2] === meioB[j2] ? dp[(i2 + 1) * largura + (j2 + 1)] + 1 : Math.max(dp[(i2 + 1) * largura + j2], dp[i2 * largura + (j2 + 1)]);
        }
      }
      let i = 0;
      let j = 0;
      while (i < m && j < n) {
        if (meioA[i] === meioB[j]) {
          espBruto.push({ texto: meioA[i], difere: false });
          obtBruto.push({ texto: meioB[j], difere: false });
          i += 1;
          j += 1;
        } else if (dp[(i + 1) * largura + j] >= dp[i * largura + (j + 1)]) {
          espBruto.push({ texto: meioA[i], difere: true });
          i += 1;
        } else {
          obtBruto.push({ texto: meioB[j], difere: true });
          j += 1;
        }
      }
      while (i < m) {
        espBruto.push({ texto: meioA[i], difere: true });
        i += 1;
      }
      while (j < n) {
        obtBruto.push({ texto: meioB[j], difere: true });
        j += 1;
      }
    } else {
      espBruto.push({ texto: meioA.join(""), difere: true });
      obtBruto.push({ texto: meioB.join(""), difere: true });
    }
    if (suf) {
      espBruto.push({ texto: suf, difere: false });
      obtBruto.push({ texto: suf, difere: false });
    }
    return { esp: agruparSegmentos(espBruto), obt: agruparSegmentos(obtBruto) };
  }
  function montarLinha(esp, obt) {
    if (esp && obt) {
      const eolDifere = esp.eol !== obt.eol;
      if (esp.texto === obt.texto && !eolDifere) {
        const segs2 = esp.texto ? [{ texto: esp.texto, difere: false }] : [];
        return {
          tipo: "igual",
          esperado: esp,
          obtido: obt,
          esperadoSegs: segs2,
          obtidoSegs: segs2.map((s) => ({ ...s })),
          eolDifere: false
        };
      }
      const segs = diffCaracteres(esp.texto, obt.texto);
      return {
        tipo: "alterada",
        esperado: esp,
        obtido: obt,
        esperadoSegs: segs.esp,
        obtidoSegs: segs.obt,
        eolDifere
      };
    }
    if (esp) {
      return {
        tipo: "so-esperado",
        esperado: esp,
        obtido: null,
        esperadoSegs: esp.texto ? [{ texto: esp.texto, difere: true }] : [],
        obtidoSegs: [],
        eolDifere: esp.eol !== ""
      };
    }
    return {
      tipo: "so-obtido",
      esperado: null,
      obtido: obt,
      esperadoSegs: [],
      obtidoSegs: obt && obt.texto ? [{ texto: obt.texto, difere: true }] : [],
      eolDifere: Boolean(obt && obt.eol !== "")
    };
  }
  function alinharLinhas(a, b) {
    const m = a.length;
    const n = b.length;
    if (m === 0 && n === 0) return [];
    if (m * n > LIMITE_LCS_LINHAS) {
      const total = Math.max(m, n);
      const saida = [];
      for (let i2 = 0; i2 < total; i2 += 1) {
        saida.push(montarLinha(a[i2] ?? null, b[i2] ?? null));
      }
      return saida;
    }
    const iguais = (x, y) => x.texto === y.texto && x.eol === y.eol;
    const largura = n + 1;
    const dp = new Int32Array((m + 1) * largura);
    for (let i2 = m - 1; i2 >= 0; i2 -= 1) {
      for (let j2 = n - 1; j2 >= 0; j2 -= 1) {
        dp[i2 * largura + j2] = iguais(a[i2], b[j2]) ? dp[(i2 + 1) * largura + (j2 + 1)] + 1 : Math.max(dp[(i2 + 1) * largura + j2], dp[i2 * largura + (j2 + 1)]);
      }
    }
    const linhas = [];
    let i = 0;
    let j = 0;
    const removidas = [];
    const inseridas = [];
    const despejarPendentes = () => {
      const pares = Math.max(removidas.length, inseridas.length);
      for (let k = 0; k < pares; k += 1) {
        linhas.push(montarLinha(removidas[k] ?? null, inseridas[k] ?? null));
      }
      removidas.length = 0;
      inseridas.length = 0;
    };
    while (i < m && j < n) {
      if (iguais(a[i], b[j])) {
        despejarPendentes();
        linhas.push(montarLinha(a[i], b[j]));
        i += 1;
        j += 1;
      } else if (dp[(i + 1) * largura + j] >= dp[i * largura + (j + 1)]) {
        removidas.push(a[i]);
        i += 1;
      } else {
        inseridas.push(b[j]);
        j += 1;
      }
    }
    while (i < m) {
      removidas.push(a[i]);
      i += 1;
    }
    while (j < n) {
      inseridas.push(b[j]);
      j += 1;
    }
    despejarPendentes();
    return linhas;
  }
  var TEM_ESPACO_HORIZONTAL = /[ \t\u00a0\v\f]/;
  function compararSaidas(esperado = "", obtido = "") {
    const igual = esperado === obtido;
    const linhas = alinharLinhas(dividirLinhas(esperado), dividirLinhas(obtido));
    let temDiferencaEspaco = false;
    let temDiferencaQuebra = false;
    for (const linha of linhas) {
      if (linha.tipo === "igual") continue;
      if (linha.eolDifere) temDiferencaQuebra = true;
      if ((linha.tipo === "so-esperado" || linha.tipo === "so-obtido") && ((linha.esperado?.texto ?? "") === "" && (linha.obtido?.texto ?? "") === "")) {
        temDiferencaQuebra = true;
      }
      for (const seg of [...linha.esperadoSegs, ...linha.obtidoSegs]) {
        if (seg.difere && TEM_ESPACO_HORIZONTAL.test(seg.texto)) {
          temDiferencaEspaco = true;
        }
      }
    }
    const apenasEspacosOuQuebras = !igual && esperado.replace(/\s+/g, "") === obtido.replace(/\s+/g, "");
    const apenasMaiusculas = !igual && !apenasEspacosOuQuebras && esperado.toLocaleLowerCase("pt-BR") === obtido.toLocaleLowerCase("pt-BR");
    return {
      igual,
      linhas,
      temDiferencaEspaco,
      temDiferencaQuebra,
      apenasEspacosOuQuebras,
      apenasMaiusculas
    };
  }
  function descreverDiferencas(diff) {
    if (diff.igual) return [];
    const avisos = [];
    if (diff.apenasEspacosOuQuebras) {
      if (diff.temDiferencaEspaco && diff.temDiferencaQuebra) {
        avisos.push("O texto vis\xEDvel coincide: a diferen\xE7a est\xE1 apenas em espa\xE7os em branco e quebras de linha.");
      } else if (diff.temDiferencaEspaco) {
        avisos.push("O texto vis\xEDvel coincide: a diferen\xE7a est\xE1 apenas em espa\xE7os em branco ou tabula\xE7\xF5es.");
      } else {
        avisos.push("O texto vis\xEDvel coincide: a diferen\xE7a est\xE1 apenas em quebras de linha (ex.: linha vazia extra ou falta de quebra no final).");
      }
      return avisos;
    }
    if (diff.apenasMaiusculas) {
      avisos.push("Os textos diferem apenas entre mai\xFAsculas e min\xFAsculas.");
    }
    if (diff.temDiferencaEspaco) {
      avisos.push("H\xE1 diferen\xE7a em espa\xE7os em branco ou tabula\xE7\xF5es (destacados com \xB7 e \u2192).");
    }
    if (diff.temDiferencaQuebra) {
      avisos.push("H\xE1 diferen\xE7a em quebras de linha (destacadas com \u21B5).");
    }
    return avisos;
  }
  function tokenizarVisivel(texto2) {
    const tokens = [];
    let acumulado = "";
    const despejar = () => {
      if (acumulado) {
        tokens.push({ kind: "text", raw: acumulado });
        acumulado = "";
      }
    };
    for (const ch of texto2) {
      if (ch === " ") {
        despejar();
        tokens.push({ kind: "space", raw: " " });
      } else if (ch === "	") {
        despejar();
        tokens.push({ kind: "tab", raw: "	" });
      } else if (ch === "\r") {
        despejar();
        tokens.push({ kind: "cr", raw: "\r" });
      } else if (ch === "\xA0") {
        despejar();
        tokens.push({ kind: "nbsp", raw: "\xA0" });
      } else {
        acumulado += ch;
      }
    }
    despejar();
    return tokens;
  }

  // src/submission-limits.ts
  var MAX_LIMITE_SUBMISSOES = 1e3;
  function interpretarLimiteSubmissoes(bruto) {
    const limpo = bruto.trim();
    if (limpo === "") return { ok: true, valor: null };
    if (!/^\d+$/.test(limpo)) {
      return { ok: false, erro: `Informe um n\xFAmero inteiro entre 1 e ${MAX_LIMITE_SUBMISSOES}, ou deixe vazio para sem limite.` };
    }
    const valor = Number(limpo);
    if (!Number.isSafeInteger(valor) || valor < 1 || valor > MAX_LIMITE_SUBMISSOES) {
      return { ok: false, erro: `O limite de submiss\xF5es deve ficar entre 1 e ${MAX_LIMITE_SUBMISSOES}.` };
    }
    return { ok: true, valor };
  }
  function cotaSubmissoes(limite, usadas) {
    const seguras = Math.max(0, Math.floor(usadas));
    if (limite == null) {
      return { estado: "ilimitado", usadas: seguras };
    }
    const restantes = Math.max(0, limite - seguras);
    if (restantes === 0) {
      return { estado: "esgotado", limite, usadas: seguras, restantes: 0 };
    }
    if (restantes === 1) {
      return { estado: "ultima", limite, usadas: seguras, restantes: 1 };
    }
    return { estado: "disponivel", limite, usadas: seguras, restantes };
  }
  function textoTentativas(cota) {
    switch (cota.estado) {
      case "ilimitado": {
        const resumo2 = cota.usadas === 0 ? "Nenhuma tentativa enviada" : cota.usadas === 1 ? "1 tentativa enviada" : `${cota.usadas} tentativas enviadas`;
        return { resumo: resumo2, detalhe: "Sem limite de tentativas.", tom: "info" };
      }
      case "disponivel":
        return {
          resumo: `Tentativas: ${cota.usadas} de ${cota.limite}`,
          detalhe: `Restam ${cota.restantes} tentativas.`,
          tom: "info"
        };
      case "ultima":
        return {
          resumo: `Tentativas: ${cota.usadas} de ${cota.limite}`,
          detalhe: "Resta apenas 1 tentativa.",
          tom: "warn"
        };
      case "esgotado": {
        const palavra = cota.limite === 1 ? "tentativa" : "tentativas";
        return {
          resumo: `Tentativas: ${cota.usadas} de ${cota.limite}`,
          detalhe: `Voc\xEA atingiu o limite de ${cota.limite} ${palavra} para este exerc\xEDcio.`,
          tom: "err"
        };
      }
    }
  }

  // src/zip-profile.ts
  var ZIP_LANGUAGES = [
    { value: "c", label: "C" },
    { value: "cpp", label: "C++" },
    { value: "py", label: "Python" }
  ];
  var caminho2 = (exerciseId) => `/teaching/exercises/${exerciseId}/zip-profile`;
  async function getZipProfile(exerciseId) {
    return api(caminho2(exerciseId));
  }
  async function saveZipProfile(exerciseId, profile) {
    return api(caminho2(exerciseId), {
      method: "PUT",
      body: JSON.stringify(profile)
    });
  }
  async function deleteZipProfile(exerciseId) {
    await api(caminho2(exerciseId), { method: "DELETE" });
  }
  var CARACTERES_VALIDOS = /^[\p{L}\p{N}_\u0300-\u036f.+\-/]+$/u;
  function zipEntryPointError(entry) {
    const valor = entry.trim();
    if (!valor) return "Informe o ponto de entrada do projeto Python (por exemplo, main.py).";
    if (valor.startsWith("/") || /^[A-Za-z]:/.test(valor)) return "Use um caminho relativo dentro do ZIP, sem come\xE7ar com \u201C/\u201D.";
    if (valor.includes("\\")) return "Use barras (/) como separador de pastas.";
    const partes = valor.split("/");
    if (partes.length > 8) return "O ponto de entrada pode ter no m\xE1ximo 8 n\xEDveis de pastas.";
    if (partes.some((parte) => !parte || parte === "." || parte === "..")) return "O ponto de entrada n\xE3o pode conter \u201C.\u201D, \u201C..\u201D nem barras repetidas.";
    if (!CARACTERES_VALIDOS.test(valor)) return "Use apenas letras, n\xFAmeros, ponto, h\xEDfen, mais, sublinhado e barra.";
    return null;
  }
  function httpStatus(error) {
    if (typeof error !== "object" || error === null || !("status" in error)) return void 0;
    const status = error.status;
    return typeof status === "number" ? status : void 0;
  }

  // src/pages/exercicio.ts
  var aberto2 = (e) => new Date(e.abre) <= AGORA && new Date(e.prazo) >= AGORA;
  var tentativasDoAluno = (ex2, alunoId) => Math.max(
    ex2.tentativasUsadas ?? 0,
    submissoesDe(ex2.id, alunoId).filter((s) => s.id > 0).length
  );
  function renderSegmentos(segs, lado) {
    const nos = [];
    for (const seg of segs) {
      const tokens = tokenizarVisivel(seg.texto).map((tok) => {
        if (tok.kind === "text") return tok.raw;
        if (tok.kind === "space") return h("span", { class: "diff-ws diff-ws-space", title: "Espa\xE7o" }, " ");
        if (tok.kind === "tab") return h("span", { class: "diff-ws diff-ws-tab", title: "Tabula\xE7\xE3o (\\t)" }, "	");
        if (tok.kind === "nbsp") return h("span", { class: "diff-ws diff-ws-nbsp", title: "Espa\xE7o n\xE3o separ\xE1vel (NBSP)" }, "\xA0");
        return h("span", { class: "diff-ws diff-ws-cr", title: "Retorno de carro (\\r)" }, "\u240D");
      });
      if (seg.difere) {
        const rotulo2 = lado === "esperado" ? "Trecho esperado" : "Trecho diferente no seu programa";
        nos.push(h("mark", { class: "diff-mark", "aria-label": rotulo2 }, tokens));
      } else {
        nos.push(...tokens);
      }
    }
    return nos;
  }
  function renderEol(linha, difere) {
    const cls = difere ? "diff-eol diff-eol-diff" : "diff-eol";
    if (linha.eol === "\r\n") return h("span", { class: cls, title: "Quebra de linha Windows (\\r\\n)", "aria-hidden": difere ? void 0 : "true" }, "\u240D\u21B5");
    if (linha.eol === "\n") return h("span", { class: cls, title: "Quebra de linha (\\n)", "aria-hidden": difere ? void 0 : "true" }, "\u21B5");
    if (linha.eol === "\r") return h("span", { class: cls, title: "Retorno de carro (\\r)", "aria-hidden": difere ? void 0 : "true" }, "\u240D");
    if (difere) return h("span", { class: "diff-eol diff-eol-diff diff-eol-missing", title: "Sem quebra de linha no final" }, "sem \u21B5");
    return null;
  }
  function renderColunaDiff(linhas, lado, vazio, rotuloAria) {
    const clsDif = lado === "esperado" ? "add" : "del";
    if (vazio && !linhas.length) {
      return h(
        "pre",
        { class: "code diff-code", tabindex: "0", "aria-label": rotuloAria },
        h("span", { class: "diff-empty-note" }, "(sa\xEDda vazia)")
      );
    }
    const corpo = linhas.map((row) => {
      const info = lado === "esperado" ? row.esperado : row.obtido;
      const segs = lado === "esperado" ? row.esperadoSegs : row.obtidoSegs;
      if (!info) {
        return h(
          "span",
          { class: "diff-line diff-empty", "aria-label": "Linha ausente" },
          h("span", { class: "diff-ln", "aria-hidden": "true" }, ""),
          h("span", { class: "diff-text" }, " ")
        );
      }
      const linhaDifere = row.tipo !== "igual";
      const textoNos = renderSegmentos(segs, lado);
      const eolNo = renderEol(info, row.eolDifere);
      return h(
        "span",
        { class: `diff-line ${linhaDifere ? clsDif : ""}` },
        h("span", { class: "diff-ln", "aria-hidden": "true" }, String(info.numero)),
        h("span", { class: "diff-text" }, textoNos, eolNo)
      );
    });
    return h(
      "pre",
      { class: "code diff-code", tabindex: "0", "aria-label": rotuloAria },
      vazio ? [h("span", { class: "diff-empty-note" }, "(sa\xEDda vazia)"), ...corpo] : corpo
    );
  }
  function painelDiff(esperado = "", obtido = "", rotulos = {}) {
    const diff = compararSaidas(esperado, obtido);
    const avisos = descreverDiferencas(diff);
    const mostrarTodosInicial = diff.apenasEspacosOuQuebras;
    const espRotulo = rotulos.esperado ?? "Esperado";
    const obtRotulo = rotulos.obtido ?? "Obtido";
    const wrap = h("div", { class: `diff-wrap${mostrarTodosInicial ? " diff-show-all-ws" : ""}` });
    const alternar = check("Mostrar todos os espa\xE7os e quebras", mostrarTodosInicial, (ativo) => {
      wrap.classList.toggle("diff-show-all-ws", ativo);
    });
    const legenda = h(
      "span",
      { class: "diff-legend", "aria-label": "Legenda de caracteres invis\xEDveis" },
      h("span", null, h("code", null, "\xB7"), " espa\xE7o"),
      h("span", null, h("code", null, "\u2192"), " tab"),
      h("span", null, h("code", null, "\u21B5"), " quebra")
    );
    wrap.append(
      h("div", { class: "diff-toolbar" }, alternar.raiz, legenda),
      ...avisos.length ? [msg("warn", h("span", null, avisos.join(" ")))] : [],
      h(
        "div",
        { class: "diff" },
        h("div", null, h("div", { class: "small muted" }, espRotulo), renderColunaDiff(diff.linhas, "esperado", esperado === "", espRotulo)),
        h("div", null, h("div", { class: "small muted" }, obtRotulo), renderColunaDiff(diff.linhas, "obtido", obtido === "", obtRotulo))
      )
    );
    return wrap;
  }
  function detalheCaso(c, ex2, s) {
    const r = s.resultados.find((x) => x.casoId === c.id);
    const n = ex2.casos.indexOf(c) + 1;
    const nome = r?.grupo ?? c.grupo ?? `Caso ${n}`;
    if (!r) return h("div", { class: "case-row" }, h("span", { class: s.etapa === "concluida" ? "case-ico" : "spin", "aria-hidden": "true" }), h("span", { class: "bold", style: "min-width:60px" }, nome), h("span", { class: "muted grow" }, s.etapa === "concluida" ? "N\xE3o executado (erro de compila\xE7\xE3o)" : "Aguardando\u2026"));
    const liberado = Boolean(c.visivel && ex2.casosAbertos);
    const entrada = liberado && typeof c.entrada === "string" && c.entrada !== "" ? c.entrada : null;
    const saida = liberado && typeof c.saida === "string" && c.saida !== "" ? c.saida : null;
    const saidaEstado = r.saidaEstado ?? (r.obtido != null ? "available" : "unavailable");
    const resumo2 = h(
      "summary",
      null,
      h("span", { class: `case-ico ${r.ok ? "ok" : "err"}`, "aria-hidden": "true" }, icon(r.ok ? "check" : "x", 11)),
      h("span", { class: "bold", style: "min-width:60px" }, nome),
      h("span", { class: "grow" }, r.ok ? "Aceito" : `Rejeitado \xB7 ${r.motivo}`, liberado ? null : h("span", { class: "small muted" }, " \xB7 fechado")),
      h("span", { class: "mono muted" }, `${r.tempoS.toFixed(2).replace(".", ",")} s \xB7 ${r.memMB.toFixed(1).replace(".", ",")} MB`),
      icon("chevron", 12)
    );
    const corpo = h("div", { class: "case-body" });
    if (gerencia(ex2.turmaId) && r.ctestSummary) {
      const resumo3 = r.ctestSummary;
      if ("report" in resumo3) {
        const motivoRelatorio = {
          missing: "O CTest n\xE3o produziu o relat\xF3rio esperado.",
          invalid: "O CTest produziu um relat\xF3rio inv\xE1lido.",
          incomplete: "O relat\xF3rio CTest n\xE3o cont\xE9m um resultado completo."
        }[resumo3.report];
        corpo.append(msg("warn", h("div", null, h("strong", null, "Resultado GoogleTest / CTest: "), motivoRelatorio)));
      } else {
        const falhas = resumo3.failure_names.length ? h("ul", { class: "ctest-failures" }, resumo3.failure_names.map((nome2) => h("li", { class: "mono" }, nome2))) : null;
        const resultado = {
          passed: "Todos os testes executados passaram.",
          runtime_signal: "O programa terminou por sinal durante a execu\xE7\xE3o dos testes.",
          no_tests_executed: "Nenhum teste foi executado; o caso foi reprovado.",
          execution_failed: "A execu\xE7\xE3o do CTest falhou antes de concluir os testes.",
          assertion_failure: "Uma ou mais asser\xE7\xF5es dos testes falharam.",
          failed: "Os testes n\xE3o passaram."
        }[resumo3.result];
        corpo.append(h(
          "section",
          { class: "ctest-result-summary", "aria-label": "Resumo dos testes GoogleTest" },
          h("strong", null, "GoogleTest / CTest"),
          h("p", null, `${resumo3.passed} passaram \xB7 ${resumo3.failed} falharam \xB7 ${resumo3.skipped} ignorados`),
          msg(resumo3.result === "passed" ? "ok" : "warn", resultado),
          falhas,
          resumo3.failed > resumo3.failure_names.length ? h("span", { class: "small muted" }, `Mostrando ${resumo3.failure_names.length} de ${resumo3.failed} falhas.`) : null
        ));
      }
    }
    if (!liberado) {
      corpo.append(msg("info", "Caso fechado: o professor n\xE3o liberou a entrada nem a sa\xEDda esperada deste caso. O resultado e a nota continuam v\xE1lidos."));
    } else if (r.ok) {
      const paineis = [];
      if (entrada != null) paineis.push(h("div", null, h("div", { class: "small muted" }, "Entrada"), h("pre", { class: "code", tabindex: "0" }, entrada)));
      if (saida != null) paineis.push(h("div", null, h("div", { class: "small muted" }, "Sa\xEDda esperada"), h("pre", { class: "code", tabindex: "0" }, saida)));
      if (paineis.length) corpo.append(h("div", { class: "diff" }, paineis));
      corpo.append(msg("ok", "Caso aceito: a sa\xEDda do seu programa foi igual \xE0 esperada. O motor n\xE3o guarda uma c\xF3pia separada da sa\xEDda dos casos corretos."));
    } else if (saidaEstado === "withheld") {
      if (r.esperado != null) corpo.append(h("div", null, h("div", { class: "small muted" }, "Esperado"), h("pre", { class: "code", tabindex: "0" }, r.esperado)));
      corpo.append(msg("info", "O professor n\xE3o liberou a sa\xEDda do seu programa para compara\xE7\xE3o neste caso."));
    } else if (saidaEstado === "binary") {
      if (r.esperado != null) corpo.append(h("div", null, h("div", { class: "small muted" }, "Esperado"), h("pre", { class: "code", tabindex: "0" }, r.esperado)));
      corpo.append(msg("info", "A sa\xEDda do seu programa \xE9 bin\xE1ria e n\xE3o \xE9 exibida como texto."));
    } else if (saidaEstado === "unavailable" || r.obtido == null) {
      if (r.esperado != null) corpo.append(h("div", null, h("div", { class: "small muted" }, "Esperado"), h("pre", { class: "code", tabindex: "0" }, r.esperado)));
      corpo.append(msg("info", "A sa\xEDda do seu programa n\xE3o est\xE1 dispon\xEDvel para compara\xE7\xE3o neste caso."));
    } else if (r.esperado != null) {
      corpo.append(painelDiff(r.esperado, r.obtido, { esperado: "Esperado", obtido: "Sa\xEDda do seu programa" }));
    } else {
      corpo.append(h("p", { class: "muted" }, r.motivo?.startsWith("Tempo") ? "O programa passou do limite de tempo. Procure um algoritmo mais eficiente para entradas grandes." : "Este \xE9 um caso fechado: o professor n\xE3o mostra a entrada nem a sa\xEDda esperada."));
    }
    return h("details", { class: "case" }, resumo2, corpo);
  }
  function painelResultado(ex2, s, titulo = "\xDAltima submiss\xE3o") {
    const etapas = [["Na fila", s.etapa !== "fila", s.etapa === "fila"], ["Compila\xE7\xE3o", s.etapa === "executando" || s.etapa === "concluida", s.etapa === "compilando"], ["Execu\xE7\xE3o", s.etapa === "concluida" && !s.erroCompilacao, s.etapa === "executando"]];
    const feito = s.etapa === "concluida";
    const ok = s.resultados.filter((r) => r.ok).length;
    const meta = s.id > 0 ? `#${s.id} \xB7 ${ha(s.quando)} \xB7 ${s.arquivos.length} arquivo(s)` : "Enviando\u2026";
    const corpo = [
      h("div", { class: "result-meta small muted" }, meta),
      h("ol", { class: "steps", "aria-label": "Etapas da corre\xE7\xE3o" }, etapas.map(([nome, done, now], i) => h(
        "li",
        { class: done ? "done" : now ? "now" : "" },
        done ? icon("check", 14) : now ? h("span", { class: "spin", "aria-hidden": "true" }) : h("span", { class: "dot", style: "opacity:.35", "aria-hidden": "true" }),
        nome,
        done && feito ? h("span", { class: "muted small" }, `${[s.tempos.fila, s.tempos.compilacao, s.tempos.execucao][i].toFixed(1).replace(".", ",")} s`) : null
      )))
    ];
    if (s.erroEnvio) {
      corpo.push(msg("err", h("div", null, h("strong", null, "N\xE3o foi poss\xEDvel enviar. "), "A sele\xE7\xE3o continua no formul\xE1rio; tente novamente.")), h("pre", { class: "code" }, s.erroEnvio));
    } else if (s.erroCompilacao) {
      corpo.push(msg("err", h("div", null, h("strong", null, s.erroCompilacao.startsWith("Uso n\xE3o permitido") ? "Entrega recusada. " : "N\xE3o compilou. "), "Corrija o erro abaixo e envie de novo.")), h("pre", { class: "code", "aria-label": "Sa\xEDda do compilador" }, s.erroCompilacao));
      if (/No such file or directory/.test(s.erroCompilacao)) corpo.push(msg("info", "Dica: com v\xE1rios arquivos, envie tamb\xE9m os cabe\xE7alhos (.h) que o seu c\xF3digo inclui."));
    } else {
      corpo.push(h("div", { class: "card", style: "overflow:hidden" }, ex2.casos.map((c) => detalheCaso(c, ex2, s))));
    }
    return card(titulo, h(
      "div",
      { class: "col" },
      h(
        "div",
        { class: "score-box" },
        h("div", { class: "col", style: "gap:2px" }, h("span", { class: "small muted" }, "Nota"), h("span", { class: "score" }, feito && !s.erroEnvio ? nota(s.nota) : "\u2014", h("span", { class: "muted", style: "font-size:15px;font-weight:400" }, " / 10"))),
        h(
          "div",
          { class: "grow col", style: "gap:6px;min-width:0" },
          h("div", { class: "seg", role: "img", "aria-label": `${ok} de ${ex2.casos.length} casos corretos` }, ex2.casos.map((c) => {
            const r = s.resultados.find((x) => x.casoId === c.id);
            return h("i", { class: r ? r.ok ? "ok" : "err" : "" });
          })),
          h("span", { class: "bold" }, s.erroEnvio ? "Entrega n\xE3o recebida" : s.erroCompilacao ? "Sem casos executados" : `${ok} de ${ex2.casos.length} casos corretos`)
        )
      ),
      ...corpo
    ), s.id > 0 ? linkBtn("Comparar casos", `#/submissao/${s.id}/comparar`, { tipo: "flat" }) : null);
  }
  var casosPublicos = (ex2) => ex2.casosAbertos ? ex2.casos.filter((c) => c.visivel && (c.entrada !== "" || c.saida !== "")) : [];
  function copiarTexto(texto2, rotulo2) {
    const aviso = (ok) => toast(ok ? `${rotulo2} copiada.` : "Selecione o texto e copie manualmente.");
    if (!navigator.clipboard?.writeText) {
      aviso(false);
      return;
    }
    void navigator.clipboard.writeText(texto2).then(() => aviso(true)).catch(() => aviso(false));
  }
  function exemploIo(c, indice) {
    const numero4 = indice > 0 ? ` ${indice + 1}` : "";
    return h(
      "div",
      { class: "io-example" },
      h(
        "div",
        { class: "io-pane" },
        h("div", { class: "io-label" }, h("span", null, `Entrada de exemplo${numero4}`), btn(icon("copy", 13), () => copiarTexto(c.entrada, "Entrada"), { tipo: "flat", cls: "icon", titulo: "Copiar entrada" })),
        h("pre", { class: "code io-code", tabindex: "0", "aria-label": `Entrada de exemplo${numero4}` }, c.entrada || "\u2014")
      ),
      h(
        "div",
        { class: "io-pane" },
        h("div", { class: "io-label" }, h("span", null, "Sa\xEDda esperada"), btn(icon("copy", 13), () => copiarTexto(c.saida, "Sa\xEDda"), { tipo: "flat", cls: "icon", titulo: "Copiar sa\xEDda" })),
        h("pre", { class: "code io-code", tabindex: "0", "aria-label": "Sa\xEDda esperada" }, c.saida || "\u2014")
      )
    );
  }
  function cartaoEnunciado(ex2) {
    const casos = casosPublicos(ex2);
    const bloco = h(
      "section",
      { class: "io-block", "aria-labelledby": "io-title" },
      h("div", { class: "io-head" }, h("h3", { id: "io-title" }, "Entrada e sa\xEDda esperadas"), casos.length ? pill(`${casos.length} exemplo${casos.length === 1 ? "" : "s"} p\xFAblico${casos.length === 1 ? "" : "s"}`, "info") : null),
      h("p", { class: "hint" }, "O programa l\xEA da entrada padr\xE3o (stdin) e escreve na sa\xEDda padr\xE3o (stdout).")
    );
    if (!casos.length) {
      bloco.append(msg("info", "O professor n\xE3o liberou exemplos de entrada e sa\xEDda. A corre\xE7\xE3o usar\xE1 casos fechados."));
    } else {
      bloco.append(exemploIo(casos[0], 0));
      if (casos.length > 1) {
        bloco.append(h("details", { class: "io-more" }, h("summary", null, `Ver outros ${casos.length - 1} exemplo${casos.length === 2 ? "" : "s"}`), ...casos.slice(1).map((c, i) => exemploIo(c, i + 1))));
      }
      bloco.append(h(
        "div",
        { class: "io-foot" },
        h("span", { class: "small muted" }, "Casos fechados n\xE3o mostram entrada nem sa\xEDda."),
        btn("Baixar casos abertos", () => {
          baixarZip(`casos-abertos-${ex2.id}.zip`, casos.map((c, i) => [{ nome: `caso-${i + 1}.in`, conteudo: c.entrada }, { nome: `caso-${i + 1}.out`, conteudo: c.saida }]).flat());
        }, { tipo: "flat", ico: "download" })
      ));
    }
    return card("Enunciado", h("div", { class: "brief-body" }, h("div", { class: "brief-desc" }, markdown(ex2.descricao)), bloco));
  }
  function cartaoEnvio(ex2, aoEnviar) {
    const u = usuarioAtual();
    if (!aberto2(ex2)) {
      const usadas = tentativasDoAluno(ex2, u.id);
      const infoCota = textoTentativas(cotaSubmissoes(ex2.limiteSubmissoes, usadas));
      const mensagem = new Date(ex2.abre) > AGORA ? `Este exerc\xEDcio ainda n\xE3o abriu. Ele fica dispon\xEDvel a partir de ${dataHora(ex2.abre)}.` : `Este exerc\xEDcio foi encerrado em ${dataHora(ex2.prazo)} e n\xE3o aceita novos envios.`;
      return card("Enviar solu\xE7\xE3o", h(
        "div",
        { class: "col" },
        msg("warn", mensagem),
        h("span", { class: "small muted" }, `${infoCota.resumo} \xB7 ${infoCota.detalhe}`),
        h("span", { class: "small muted" }, "Voc\xEA ainda pode consultar o enunciado, o resultado anterior e o material do professor.")
      ));
    }
    let arquivos = [];
    let principal = "";
    let projeto = "";
    let falha = "";
    let origem2;
    let lendo = false;
    let enviando = false;
    let recibo;
    const raiz = h("div");
    const input = h("input", { type: "file", multiple: ex2.multiplos, class: "hide", "aria-label": "Arquivo da solu\xE7\xE3o", onchange: () => {
      void adicionar2(Array.from(input.files ?? []));
      input.value = "";
    } });
    async function adicionar2(fs) {
      if (lendo || !fs.length) return;
      lendo = true;
      falha = "";
      desenhar3();
      try {
        const zip = fs.find((f) => /\.zip$/i.test(f.name));
        if (zip) {
          if (!aceita(ex2, zip.name) || fs.length !== 1) throw new Error("Selecione um \xFAnico ZIP permitido pelo exerc\xEDcio.");
          const entradas = await lerZip(zip, ex2.maxMB * 1024 ** 2);
          arquivos = entradas.map(({ nome, bytes }) => ({ nome, tamanhoKB: bytes.length / 1024, conteudo: new TextDecoder().decode(bytes) }));
          origem2 = zip;
          projeto = zip.name;
        } else {
          if (projeto) arquivos = [];
          projeto = "";
          origem2 = fs.length === 1 ? fs[0] : void 0;
          for (const f of fs) {
            const texto2 = f.size < 2e5 && /\.(c|h|py|txt|cpp|java)$|^makefile$/i.test(f.name) ? await f.text() : void 0;
            arquivos = arquivos.filter((a) => a.nome !== f.name).concat({ nome: f.name, tamanhoKB: f.size / 1024, conteudo: texto2 });
          }
        }
        principal = "";
      } catch (error) {
        falha = error instanceof Error ? error.message : "Falha ao ler os arquivos.";
      } finally {
        lendo = false;
        desenhar3();
        const acao = raiz.querySelector(".btn.primary");
        if (acao && !acao.disabled) acao.focus();
        else raiz.querySelector(".dropzone")?.focus();
      }
    }
    function desenhar3() {
      const usadas = tentativasDoAluno(ex2, u.id);
      const cota = cotaSubmissoes(ex2.limiteSubmissoes, usadas);
      const infoCota = textoTentativas(cota);
      const avisoTentativas = msg(infoCota.tom, h("span", null, h("strong", null, infoCota.resumo), " \xB7 ", infoCota.detalhe));
      const mensagemRecibo = !recibo ? null : recibo.id > 0 ? msg("ok", h("span", null, "Entrega recebida \xB7 ", h("a", { href: `#/submissao/${recibo.id}` }, `Recibo #${recibo.id}`))) : recibo.erroEnvio ? msg("err", "O envio falhou. A sele\xE7\xE3o continua aqui; tente novamente.") : msg("info", "Enviando para a corre\xE7\xE3o\u2026");
      if (cota.estado === "esgotado" && !enviando) {
        raiz.replaceChildren(h(
          "div",
          { class: "col" },
          avisoTentativas,
          mensagemRecibo,
          h("span", { class: "small muted" }, "Voc\xEA ainda pode consultar o enunciado, o hist\xF3rico, os resultados anteriores e o material do professor.")
        ));
        return;
      }
      const bons = arquivos.filter((a) => aceita(ex2, a.nome.slice(a.nome.lastIndexOf("/") + 1)));
      const total = bons.reduce((a, f) => a + f.tamanhoKB, 0);
      const makefile = bons.some((a) => /(^|\/)Makefile$/.test(a.nome));
      const candidatos = bons.filter((a) => /\.(c|py|cpp|java)$/.test(a.nome));
      if (!principal || !candidatos.some((a) => a.nome === principal)) principal = procurarMain(bons) ?? "";
      const erros = [];
      if (!ex2.multiplos && !projeto && bons.length > 1) erros.push("Este exerc\xEDcio aceita um arquivo s\xF3. Remova os outros.");
      if (projeto && arquivos.length !== bons.length) erros.push("O ZIP cont\xE9m arquivos que este exerc\xEDcio n\xE3o aceita.");
      if (projeto && !makefile && !candidatos.length) erros.push("O ZIP precisa conter um arquivo de entrada ou Makefile.");
      if (total > ex2.maxMB * 1024) erros.push(`O total passa de ${ex2.maxMB} MB.`);
      const pode = bons.length > 0 && !erros.length && !lendo && !enviando;
      const sel = h("select", { id: "principal", class: "input mono", onchange: () => {
        principal = sel.value;
        desenhar3();
        raiz.querySelector("#principal")?.focus();
      } }, candidatos.map((a) => h("option", { value: a.nome, selected: a.nome === principal }, a.nome + (a.nome === procurarMain(bons) ? " (detectado)" : ""))));
      const comando = makefile ? "make all && make -s run" : ex2.linguagem === "Python" ? `python ${principal || "main.py"}` : `gcc ${candidatos.filter((a) => a.nome.endsWith(".c")).map((a) => a.nome).join(" ") || "*.c"} -O2 -lm`;
      const zona = h(
        "div",
        {
          class: "dropzone",
          tabindex: "-1",
          ondragover: (e) => {
            e.preventDefault();
            zona.classList.add("over");
          },
          ondragleave: () => zona.classList.remove("over"),
          ondrop: (e) => {
            e.preventDefault();
            zona.classList.remove("over");
            void adicionar2(Array.from(e.dataTransfer?.files ?? []));
          }
        },
        icon("upload", 22),
        h("span", null, ex2.multiplos ? "Arraste todos os arquivos aqui" : "Arraste o arquivo aqui"),
        btn(ex2.multiplos ? "Escolher arquivos\u2026" : "Escolher arquivo\u2026", () => input.click(), { cls: "lg" }),
        h("span", { class: "small muted" }, `${ex2.tipos.join(" \xB7 ")} \xB7 at\xE9 ${ex2.maxMB} MB no total`)
      );
      const ajudaTexto = enviando ? "Enviando os arquivos\u2026" : !bons.length ? "Escolha um arquivo para liberar o envio." : erros.length ? "Corrija os avisos acima para liberar o envio." : "Tudo pronto. A entrega ser\xE1 corrigida automaticamente.";
      const ajuda2 = h("span", { id: "envio-ajuda", class: "hint", role: "status" }, ajudaTexto);
      const acao = btn(enviando ? "Enviando\u2026" : "Enviar para corre\xE7\xE3o", () => {
        if (!pode) return;
        const s = enviar(ex2, u.id, bons, principal, origem2);
        recibo = s;
        falha = "";
        enviando = true;
        desenhar3();
        aoEnviar(s);
      }, { tipo: "primary", cls: "lg block", disabled: !pode });
      acao.setAttribute("aria-describedby", "envio-ajuda");
      raiz.replaceChildren(h(
        "div",
        { class: "col" },
        avisoTentativas,
        input,
        zona,
        lendo ? msg("info", "Lendo arquivos\u2026") : null,
        falha ? msg("err", falha) : null,
        projeto ? h("div", { class: "field" }, h("strong", null, projeto), h("pre", { class: "code", "aria-label": "\xC1rvore do projeto" }, arquivos.map((a) => a.nome).sort().join("\n"))) : null,
        mensagemRecibo,
        arquivos.length ? h("div", { class: "filelist", role: "list", "aria-label": "Arquivos selecionados" }, arquivos.map((a) => {
          const ok = aceita(ex2, a.nome.slice(a.nome.lastIndexOf("/") + 1));
          return h(
            "div",
            { class: `file ${ok ? "" : "bad"}`, role: "listitem" },
            h("span", { class: ok ? "txt-ok" : "txt-err" }, icon(ok ? "check" : "x", 14)),
            h("span", { class: "nm" }, a.nome, ok ? null : h("div", { class: "txt-err bold", style: "font-family:var(--font)" }, "Tipo n\xE3o aceito: ser\xE1 ignorado")),
            h("span", { class: "small muted" }, kb(a.tamanhoKB)),
            btn(icon("x", 14), () => {
              arquivos = arquivos.filter((x) => x !== a);
              if (!arquivos.length) origem2 = void 0;
              projeto = "";
              desenhar3();
            }, { tipo: "flat", cls: "icon", titulo: `Remover ${a.nome}` })
          );
        })) : null,
        erros.map((e) => msg("err", e)),
        candidatos.length ? h("div", { class: "field" }, h("label", { for: "principal" }, ex2.linguagem === "Python" ? "Arquivo principal" : "Arquivo com a fun\xE7\xE3o main"), sel, h("span", { class: "hint mono" }, `$ ${comando}`)) : null,
        acao,
        ajuda2,
        arquivos.length && arquivos.length !== bons.length ? h("span", { class: "small muted center" }, `${arquivos.length - bons.length} arquivo(s) ser\xE1(\xE3o) ignorado(s) \xB7 ${kb(total)} de ${ex2.maxMB} MB`) : null
      ));
    }
    ouvir(window, "rc:submissao", () => {
      if (recibo) {
        if (recibo.id > 0) {
          arquivos = [];
          projeto = "";
          origem2 = void 0;
          enviando = false;
        } else if (recibo.erroEnvio) {
          enviando = false;
        }
      }
      desenhar3();
    });
    ouvir(window, "rc:hidratacao", () => {
      desenhar3();
    });
    desenhar3();
    return card("Enviar solu\xE7\xE3o", raiz);
  }
  var ctx = (ex2) => ({ sub: `${turma(ex2.turmaId)?.codigo} \xB7 prazo ${dataHora(ex2.prazo)} \xB7 ${relativo(ex2.prazo, ex2.abre)}`, t: turma(ex2.turmaId) });
  var MATERIAL_EQUIPE = { listar: listarAnexos, baixar: baixarAnexo, tamanho: tamanhoAnexo };
  var MATERIAL_ALUNO = { listar: materialDoAluno, baixar: baixarAnexoDoAluno, tamanho: tamanhoAnexoDoAluno };
  function cartaoMaterial(ex2, fonte) {
    const id = Number(ex2.id);
    const lista = h("div", { class: "col", style: "gap:6px" }, esqueleto("Carregando material do professor\u2026", esqueletoTexto(3)));
    const cartao3 = card("Material do professor", lista);
    void (async () => {
      try {
        const anexos = await fonte.listar(id);
        if (!anexos.length) {
          cartao3.classList.add("hide");
          return;
        }
        const tamanhos = await Promise.all(anexos.map((anexo) => fonte.tamanho(id, anexo.id)));
        lista.replaceChildren(...anexos.map((anexo, i) => {
          const bytes = tamanhos[i];
          return h(
            "div",
            { class: "row", style: "gap:8px" },
            icon("file", 14),
            h("span", { class: "grow", style: "overflow-wrap:anywhere" }, anexo.path),
            bytes == null ? null : h("span", { class: "small muted" }, formatarTamanho(bytes)),
            btn(icon("download", 14), () => {
              void fonte.baixar(id, anexo.id, anexo.path).catch((error) => {
                toast(error instanceof Error && error.message ? error.message : "Falha ao baixar o material do professor.");
              });
            }, { tipo: "flat", cls: "icon", titulo: `Baixar ${anexo.path}` })
          );
        }));
      } catch (error) {
        const status = httpStatus(error);
        if (status === 403 || status === 404) {
          cartao3.classList.add("hide");
          return;
        }
        lista.replaceChildren(msg("err", error instanceof Error && error.message ? error.message : "Falha ao carregar o material do professor."));
      }
    })();
    return cartao3;
  }
  function visaoAluno(ex2) {
    const u = usuarioAtual();
    const hist = () => submissoesDe(ex2.id, u.id);
    const resultado = h("div", { id: "resultado", class: "col", "aria-busy": "false" });
    const anuncio = h("div", { class: "sr-only", role: "status", "aria-live": "polite", "aria-atomic": "true" });
    const historico = h("div");
    let carregandoMais = false;
    let temMais = true;
    const verResultado = () => {
      const reduzir = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      resultado.scrollIntoView({ behavior: reduzir ? "auto" : "smooth", block: "start" });
      const titulo = resultado.querySelector("h2");
      if (titulo) {
        titulo.setAttribute("tabindex", "-1");
        titulo.focus({ preventScroll: true });
      }
    };
    const desenharResultado = () => {
      const ultima = hist()[0];
      resultado.setAttribute("aria-busy", String(Boolean(ultima && ultima.etapa !== "concluida")));
      const carregando = !ultima && !isHydrationComplete();
      resultado.replaceChildren(ultima ? painelResultado(ex2, ultima, "Resultado da \xFAltima submiss\xE3o") : carregando ? card("Resultado da \xFAltima submiss\xE3o", esqueleto("Carregando resultado\u2026", h("div", { class: "col" }, esqueletoTexto(3), esqueletoTabela(3, 3)))) : card("Resultado da \xFAltima submiss\xE3o", h("div", { class: "empty" }, icon("upload", 26), h("span", null, "Voc\xEA ainda n\xE3o enviou nada para este exerc\xEDcio."), h("span", { class: "small" }, "Envie seu primeiro arquivo para ver a nota e os casos aqui."))));
      if (!hist().length && !isHydrationComplete()) {
        historico.replaceChildren(card("Hist\xF3rico", esqueleto("Carregando hist\xF3rico\u2026", esqueletoTabela(3, 3))));
        return;
      }
      const carregarMais = hist().length >= 20 && temMais ? btn(carregandoMais ? "Carregando\u2026" : "Carregar mais", () => {
        if (carregandoMais) return;
        carregandoMais = true;
        desenharResultado();
        void loadSubmissionPage(ex2.id, hist().length).then((quantidade) => {
          temMais = quantidade === 20;
        }).catch((error) => toast(error instanceof Error ? error.message : "Falha ao carregar mais entregas.")).finally(() => {
          carregandoMais = false;
          desenharResultado();
        });
      }, { tipo: "flat", disabled: carregandoMais }) : null;
      historico.replaceChildren(card("Hist\xF3rico", tabela(
        [{ rotulo: "Envio", cls: "c-sm" }, { rotulo: "Quando", cls: "c" }, { rotulo: "Nota", cls: "c-md", align: "right" }],
        hist().map((s) => {
          const rotulo2 = s.id > 0 ? `#${s.id}` : "Enviando\u2026";
          const situacao2 = s.etapa !== "concluida" ? "Em corre\xE7\xE3o" : s.erroEnvio ? "falha no envio" : s.erroCompilacao ? s.erroCompilacao.startsWith("Uso n\xE3o permitido") ? "recusada" : "erro de compila\xE7\xE3o" : nota(s.nota);
          const linha = [celula("c-sm bold", rotulo2), celula("c muted", ha(s.quando)), celula("c-md bold", situacao2, "right")];
          return s.id > 0 ? h("a", { class: "t-row", href: `#/submissao/${s.id}` }, linha) : h("div", { class: "t-row" }, linha);
        }),
        "Nenhum envio ainda.",
        carregarMais
      ), null, false));
      anuncio.textContent = !ultima ? "Nenhuma entrega ainda." : ultima.erroEnvio ? "Falha no envio. A sele\xE7\xE3o continua no formul\xE1rio." : ultima.etapa !== "concluida" ? "Corre\xE7\xE3o em andamento." : ultima.erroCompilacao ? "Corre\xE7\xE3o conclu\xEDda com erro de compila\xE7\xE3o." : `Corre\xE7\xE3o conclu\xEDda: nota ${nota(ultima.nota)}. ${ultima.resultados.filter((r) => r.ok).length} de ${ultima.resultados.length} casos corretos.`;
    };
    desenharResultado();
    ouvir(window, "rc:submissao", () => {
      desenharResultado();
    });
    ouvir(window, "rc:hidratacao", () => {
      desenharResultado();
    });
    void carregarSecao({
      chave: `aluno:exercicio:${ex2.id}:entregas`,
      signal: sinalSessao(),
      buscar: async (signal) => {
        await refreshExerciseSubmissions(ex2.id, 20, signal);
        return true;
      },
      aoCarregar: () => {
        desenharResultado();
      },
      desenhar: () => {
        desenharResultado();
      },
      aoErro: () => {
        desenharResultado();
      }
    });
    const aceitos = card("O que pode enviar", h(
      "div",
      { class: "col", style: "gap:8px" },
      h("div", { class: "chip-list" }, ex2.tipos.map((t) => pill(t, "info"))),
      ex2.limiteSubmissoes != null ? h("span", { class: "small" }, `Limite: ${ex2.limiteSubmissoes} ${ex2.limiteSubmissoes === 1 ? "tentativa" : "tentativas"} por aluno.`) : h("span", { class: "small muted" }, "Sem limite de tentativas."),
      ex2.multiplos ? h("span", { class: "small muted" }, "Pode enviar v\xE1rios arquivos de uma vez. Sem Makefile, compilamos todos os .c juntos.") : h("span", { class: "small muted" }, "Este exerc\xEDcio aceita um arquivo s\xF3.")
    ));
    return {
      titulo: ex2.titulo,
      sub: ctx(ex2).sub,
      lateral: { tipo: "turma", turmaId: ex2.turmaId },
      acoes: [aberto2(ex2) ? pill("Aberto", "ok", true) : pill(new Date(ex2.abre) > AGORA ? "Ainda n\xE3o abriu" : "Encerrado", "warn")],
      corpo: h(
        "div",
        { class: "exercise-page" },
        h(
          "div",
          { class: "exercise-workbench" },
          h("div", { class: "exercise-brief" }, cartaoEnunciado(ex2)),
          h("div", { class: "exercise-submit" }, cartaoEnvio(ex2, () => {
            desenharResultado();
            window.setTimeout(verResultado, 50);
            toast("Enviado. Acompanhe a corre\xE7\xE3o.");
          }))
        ),
        anuncio,
        resultado,
        h(
          "div",
          { class: "two-col exercise-secondary" },
          h("div", { class: "main" }, historico),
          h("div", { class: "side" }, aceitos, cartaoMaterial(ex2, MATERIAL_ALUNO))
        )
      )
    };
  }
  var baixarDaApi = (caminho3, nome) => {
    void apiDownload(caminho3, nome).catch((error) => {
      toast(error instanceof Error && error.message ? error.message : "Falha ao baixar o arquivo.");
    });
  };
  function abasProf(ex2) {
    const b = `#/exercicio/${ex2.id}`;
    return [{ rotulo: "Resumo", href: b }, { rotulo: "Casos de teste", href: `${b}/casos` }];
  }
  function visaoProfessor(ex2, aba) {
    const alunos = alunosDaTurma(ex2.turmaId);
    const pode = gerencia(ex2.turmaId);
    const limitePill = ex2.limiteSubmissoes != null ? pill(`Limite: ${ex2.limiteSubmissoes} ${ex2.limiteSubmissoes === 1 ? "tentativa" : "tentativas"}`, "info") : null;
    const reprocessarBtn = pode ? btn("Reprocessar entregas", () => {
      const total = alunos.flatMap((a) => submissoesDe(ex2.id, a.id)).filter((s) => s.etapa === "concluida").length;
      if (!total) {
        toast("N\xE3o h\xE1 entregas conclu\xEDdas para reprocessar.");
        return;
      }
      confirmar("Reprocessar entregas", `Repetir a corre\xE7\xE3o de ${total} entrega(s)?`, "Reprocessar", () => {
        void regradeExercise(Number(ex2.id)).then(() => toast("Entregas colocadas na fila")).catch((error) => toast(error instanceof Error ? error.message : "Falha ao reprocessar."));
      });
    }) : null;
    const atualizarBotaoReprocessar = () => {
      if (!reprocessarBtn) return;
      const total = alunos.flatMap((a) => submissoesDe(ex2.id, a.id)).filter((s) => s.etapa === "concluida").length;
      reprocessarBtn.hidden = total === 0;
    };
    atualizarBotaoReprocessar();
    const excluirExercicio = () => {
      const codigo = `E${ex2.id}`;
      const confirmacao = campo({ id: `excluir-ex-${ex2.id}`, rotulo: `Digite ${codigo} para confirmar`, placeholder: codigo, autocomplete: "off" });
      const erro2 = h("div");
      dialogo("Excluir exerc\xEDcio definitivamente", [
        h("p", null, `Esta a\xE7\xE3o remove permanentemente \u201C${ex2.titulo}\u201D, seus casos de teste e arquivos auxiliares.`),
        msg("warn", "Entregas de alunos nunca s\xE3o apagadas por cascata. Se houver qualquer entrega, o servidor recusa com erro 409 e sugere arquivar o exerc\xEDcio."),
        confirmacao.raiz,
        erro2
      ], (fechar) => {
        const confirmarBtn = btn("Excluir definitivamente", () => {
          erro2.replaceChildren();
          confirmarBtn.disabled = true;
          void (async () => {
            try {
              await api(`/exercises/${ex2.id}`, {
                method: "DELETE",
                body: JSON.stringify({ confirmation: confirmacao.input.value.trim() })
              });
              await hydrateReal();
              fechar();
              toast(`Exerc\xEDcio ${codigo} exclu\xEDdo`);
              ir(`/turma/${ex2.turmaId}`);
            } catch (error) {
              erro2.replaceChildren(msg("err", error instanceof Error ? error.message : "N\xE3o foi poss\xEDvel excluir o exerc\xEDcio."));
              confirmarBtn.disabled = false;
            }
          })();
        }, { tipo: "danger", ico: "trash", disabled: true });
        confirmacao.input.addEventListener("input", () => {
          confirmarBtn.disabled = confirmacao.input.value.trim().toUpperCase() !== codigo.toUpperCase();
        });
        return [btn("Cancelar", fechar), confirmarBtn];
      });
    };
    const base = {
      titulo: ex2.titulo,
      sub: ctx(ex2).sub,
      lateral: { tipo: "turma", turmaId: ex2.turmaId },
      abas: abasProf(ex2),
      acoes: [aberto2(ex2) ? pill("Aberto", "ok", true) : pill("Encerrado", "warn"), limitePill, linkBtn("Pr\xE9via do aluno", `#/exercicio/${ex2.id}/previa`), pode ? linkBtn("Validar refer\xEAncia", `#/exercicio/${ex2.id}/validar`) : null, pode ? linkBtn("Editar", `#/exercicio/${ex2.id}/editar`, { ico: "edit" }) : null, reprocessarBtn, pode ? btn("Baixar notas (CSV)", () => baixarDaApi(`/exercises/${ex2.id}/teaching/results.csv`, `exercise-${ex2.id}.csv`), { ico: "download" }) : null, pode ? btn("Baixar entregas (ZIP)", () => baixarDaApi(`/exercises/${ex2.id}/teaching/submissions.zip`, `exercise-${ex2.id}.zip`), { ico: "download" }) : null, pode ? btn("Baixar casos (ZIP)", () => baixarDaApi(`/exercises/${ex2.id}/teaching/cases.zip`, `exercise-${ex2.id}-cases.zip`), { ico: "download" }) : null, pode ? btn("Excluir exerc\xEDcio", excluirExercicio, { tipo: "danger", ico: "trash" }) : null]
    };
    if (aba === "casos") {
      const painelCaso = (rotulo2, conteudo) => {
        const arquivo = conteudo.kind === "file" || conteudo.kind === "file-unavailable" || conteudo.kind === "file-invalid";
        const titulo = arquivo ? `${rotulo2} \xB7 ${conteudo.filename}` : rotulo2;
        let corpo = null;
        if (conteudo.kind === "file-unavailable") {
          corpo = msg("warn", "O arquivo n\xE3o est\xE1 dispon\xEDvel para visualiza\xE7\xE3o ou download.");
        } else if (conteudo.kind === "file-invalid") {
          corpo = msg("warn", "N\xE3o foi poss\xEDvel ler o arquivo de teste.");
        } else if (conteudo.kind === "text") {
          corpo = h("pre", { class: "code", tabindex: "0", "aria-label": titulo }, conteudo.text || "(sem conte\xFAdo)");
        }
        const baixar = conteudo.kind === "file" ? btn("Baixar arquivo", () => {
          try {
            downloadCaseFile(conteudo.filename, conteudo.base64);
          } catch {
            toast("N\xE3o foi poss\xEDvel baixar este arquivo de teste.");
          }
        }, { tipo: "flat", ico: "download", cls: "case-file-download" }) : null;
        return h(
          "div",
          { class: "case-file-panel" },
          h("div", { class: "case-file-heading" }, h("div", { class: "small muted" }, titulo)),
          baixar,
          corpo
        );
      };
      const resumoEntrada = (conteudo) => {
        if (conteudo.kind === "file") return `Arquivo: ${conteudo.filename}`;
        if (conteudo.kind === "file-unavailable") return `Arquivo indispon\xEDvel: ${conteudo.filename}`;
        if (conteudo.kind === "file-invalid") return `Arquivo inv\xE1lido: ${conteudo.filename}`;
        const primeiraLinha = conteudo.text.split(/\r?\n/, 1)[0];
        return primeiraLinha ? `stdin: ${primeiraLinha}` : "stdin vazio";
      };
      const areaCasos = h("div", { class: "col" });
      const renderizarCasos = (casos, atualizando) => {
        areaCasos.replaceChildren(
          ...atualizando ? [h("span", { class: "small muted", role: "status" }, "Atualizando casos\u2026")] : [],
          card(null, h("div", null, casos.map((c, i) => {
            const entrada = caseFieldContent(c.entrada, c.entradaBase64, c.entradaNome, c.entradaTipo === 2);
            const saida = caseFieldContent(c.saida, c.saidaBase64, c.saidaNome, c.saidaTipo === 4);
            const entradaRotulo = entrada.kind === "file" || entrada.kind === "file-unavailable" || entrada.kind === "file-invalid" ? "Arquivo de entrada" : "Entrada padr\xE3o (stdin)";
            const saidaRotulo = saida.kind === "file" || saida.kind === "file-unavailable" || saida.kind === "file-invalid" ? "Arquivo esperado" : "Sa\xEDda esperada (stdout)";
            const vis = resumoVisibilidadeCaso(visibilidadeDoCaso(c));
            const visPill = pill(vis.rotulo, vis.tom);
            visPill.title = vis.detalhe;
            return h(
              "details",
              { class: "case" },
              h(
                "summary",
                null,
                h("span", { class: "bold", style: "min-width:60px" }, c.grupo ?? `Caso ${i + 1}`),
                h("span", { class: "grow mono muted" }, c.grupo ? "Grupo de testes" : resumoEntrada(entrada)),
                visPill,
                h("span", { class: "small muted" }, `peso ${c.peso} \xB7 ${c.tempoS} s`)
              ),
              h("div", { class: "case-body" }, h(
                "div",
                { class: "diff" },
                painelCaso(entradaRotulo, entrada),
                painelCaso(saidaRotulo, saida)
              ))
            );
          })), null, false)
        );
      };
      void carregarSecao({
        chave: `exercicio:${ex2.id}:casos-docente`,
        signal: sinalSessao(),
        buscar: (signal) => loadExerciseTeachingCases(ex2.id, signal),
        aoCarregar: () => {
          areaCasos.replaceChildren(card(null, esqueleto("Carregando casos de teste\u2026", esqueletoTabela(4, 3))));
        },
        desenhar: (casos, atualizando) => {
          renderizarCasos(casos, atualizando);
        },
        aoErro: (mensagem, tentarNovamente) => {
          areaCasos.replaceChildren(msg("err", h("div", { class: "col" }, mensagem, btn("Tentar novamente", tentarNovamente))));
        },
        erroPadrao: "N\xE3o foi poss\xEDvel carregar os casos de teste."
      });
      return { ...base, corpo: h("div", { class: "col" }, h("p", { class: "muted" }, "Casos fechados n\xE3o aparecem para os alunos. Os marcados como vis\xEDveis podem ser baixados por eles."), areaCasos) };
    }
    const resumo2 = h("div", { class: "col" });
    const renderizarResumo = (atualizando) => {
      atualizarBotaoReprocessar();
      const listaAlunos = alunosDaTurma(ex2.turmaId);
      const notas = listaAlunos.map((a) => ({ a, n: melhorNota(a.id, ex2.id), subs: submissoesDe(ex2.id, a.id) }));
      const enviaram = notas.filter((x) => x.n != null);
      const media = enviaram.length ? enviaram.reduce((s, x) => s + (x.n ?? 0), 0) / enviaram.length : null;
      resumo2.replaceChildren(
        ...atualizando ? [h("span", { class: "small muted", role: "status" }, "Atualizando entregas\u2026")] : [],
        h(
          "div",
          { class: "stats" },
          h("div", { class: "card stat" }, h("span", { class: "small muted" }, "Enviaram"), h("span", { class: "v" }, `${enviaram.length}/${listaAlunos.length}`)),
          h("div", { class: "card stat" }, h("span", { class: "small muted" }, "M\xE9dia"), h("span", { class: "v" }, nota(media))),
          h("div", { class: "card stat" }, h("span", { class: "small muted" }, "Notas 10"), h("span", { class: "v" }, String(enviaram.filter((x) => x.n === 10).length)))
        ),
        card(null, tabela(
          [{ rotulo: "Aluno", cls: "c" }, { rotulo: "Envios", cls: "c-sm", align: "right" }, { rotulo: "\xDAltimo envio", cls: "c-md" }, { rotulo: "Melhor nota", cls: "c-md", align: "right" }],
          notas.map(({ a, n, subs }) => {
            const alvo = subs[0] ? `#/submissao/${subs[0].id}` : null;
            const contagem = ex2.limiteSubmissoes != null ? `${subs.length}/${ex2.limiteSubmissoes}` : String(subs.length || (n != null ? "\u2014" : "0"));
            const linha = [celula("c stack", [h("span", { class: "bold" }, a.nome), h("span", { class: "small muted" }, a.nusp)]), celula("c-sm", contagem, "right"), celula("c-md small muted", subs[0] ? ha(subs[0].quando) : n != null ? "anterior" : "sem envio"), celula("c-md bold", nota(n), "right")];
            return alvo ? h("a", { class: "t-row", href: alvo }, linha) : h("div", { class: "t-row" }, linha);
          })
        ), null, false)
      );
    };
    ouvir(window, "rc:hidratacao", () => {
      renderizarResumo(false);
    });
    void carregarSecao({
      chave: `exercicio:${ex2.id}:entregas`,
      signal: sinalSessao(),
      buscar: async (signal) => {
        await refreshExerciseSubmissions(ex2.id, 100, signal);
        return true;
      },
      aoCarregar: () => {
        if (isHydrationComplete()) {
          renderizarResumo(true);
        } else {
          resumo2.replaceChildren(card(null, esqueleto("Carregando entregas dos alunos\u2026", esqueletoTabela(4, 3))));
        }
      },
      desenhar: (_ok, atualizando) => {
        renderizarResumo(atualizando);
      },
      aoErro: (mensagem, tentarNovamente) => {
        resumo2.replaceChildren(msg("err", h("div", { class: "col" }, mensagem, btn("Tentar novamente", tentarNovamente))));
      },
      erroPadrao: "N\xE3o foi poss\xEDvel carregar as entregas deste exerc\xEDcio."
    });
    return { ...base, corpo: h("div", { class: "col" }, resumo2, pode ? cartaoMaterial(ex2, MATERIAL_EQUIPE) : null) };
  }
  rota("/exercicio/:id", (p) => {
    const ex2 = exercicio(p["id"] ?? "");
    if (!ex2 || !papelEm(ex2.turmaId)) return { titulo: "Exerc\xEDcio n\xE3o encontrado", corpo: h("div", { class: "card empty" }, "Este exerc\xEDcio n\xE3o existe ou voc\xEA n\xE3o tem acesso.") };
    return ajuda(ex2.turmaId) ? visaoProfessor(ex2, "resumo") : visaoAluno(ex2);
  });
  rota("/exercicio/:id/casos", (p) => {
    const ex2 = exercicio(p["id"] ?? "");
    if (!ex2 || !ajuda(ex2.turmaId)) return { titulo: "Sem acesso", corpo: h("div", { class: "card empty" }, "Esta p\xE1gina \xE9 s\xF3 para professores e monitores.") };
    return visaoProfessor(ex2, "casos");
  });
  rota("/exercicio/:id/previa", ({ id }) => {
    const ex2 = exercicio(id ?? "");
    if (!ex2 || !ajuda(ex2.turmaId)) return { titulo: "Sem acesso", corpo: msg("warn", "Esta pr\xE9via \xE9 destinada \xE0 equipe da turma.") };
    return {
      titulo: ex2.titulo,
      sub: "Pr\xE9via do aluno",
      lateral: { tipo: "turma", turmaId: ex2.turmaId },
      acoes: linkBtn("Voltar ao exerc\xEDcio", `#/exercicio/${ex2.id}`),
      corpo: h("div", { class: "col" }, card("Enunciado", markdown(ex2.descricao)), card("Envio", h(
        "div",
        { class: "col" },
        h("p", null, `Formatos: ${ex2.tipos.join(", ")} \xB7 limite de ${ex2.maxMB} MB`),
        h("p", null, ex2.limiteSubmissoes != null ? `Tentativas: m\xE1ximo de ${ex2.limiteSubmissoes} ${ex2.limiteSubmissoes === 1 ? "tentativa" : "tentativas"} por aluno` : "Tentativas: sem limite"),
        h("p", null, `Prazo: ${dataHora(ex2.prazo)}`),
        ex2.casosAbertos ? ex2.casos.filter((c) => c.visivel).map((c, i) => h("details", null, h("summary", null, `Caso p\xFAblico ${i + 1}`), h("pre", { class: "code" }, c.entrada), h("pre", { class: "code" }, c.saida))) : null
      )))
    };
  });
  function validacaoReal(ex2) {
    const selector = h("input", { type: "file", id: "solucao-referencia", "aria-label": "Arquivo da solu\xE7\xE3o de refer\xEAncia" });
    const saida = h("div", { role: "status", "aria-live": "polite" });
    const botao = btn("Executar refer\xEAncia", async () => {
      const file = selector.files?.[0];
      if (!file) {
        saida.replaceChildren(msg("err", "Selecione a solu\xE7\xE3o de refer\xEAncia."));
        return;
      }
      botao.disabled = true;
      saida.replaceChildren(msg("info", "Enviando a refer\xEAncia para a fila isolada\u2026"));
      try {
        let run = await startReference(Number(ex2.id), file);
        const render = () => {
          const score = Number(run.score ?? 0).toFixed(2).replace(".", ",");
          const ok = run.correct_cases;
          const total = run.checked_cases;
          saida.replaceChildren(
            msg(
              run.status === "succeeded" ? "ok" : run.status === "failed" ? "err" : "info",
              run.status === "succeeded" ? `Nota ${score} \xB7 ${ok} de ${total} casos corretos` : run.status === "failed" ? run.error : "Executando\u2026"
            ),
            ...(run.results ?? []).map((item2) => h(
              "div",
              { class: "case-row" },
              h("span", { class: `case-ico ${item2.status === 1 ? "ok" : "err"}`, "aria-hidden": "true" }, icon(item2.status === 1 ? "check" : "x", 11)),
              h("span", { class: "bold", style: "min-width:70px" }, `Caso ${item2.case_id}`),
              h("span", { class: "grow" }, item2.status === 1 ? "Aceito" : item2.stderr || item2.signal || "Rejeitado"),
              item2.expected || item2.output ? h("details", null, h("summary", null, "Sa\xEDda"), painelDiff(item2.expected ?? "", item2.output ?? "")) : null
            ))
          );
        };
        render();
        for (; ; ) {
          if (["succeeded", "failed", "cancelled"].includes(run.status)) break;
          await new Promise((resolve) => setTimeout(resolve, 1e3));
          run = await referenceRun(Number(ex2.id), run.id);
          render();
        }
        if (run.status === "succeeded" && Number(run.score) === 10) toast("Refer\xEAncia aprovada");
      } catch (error) {
        saida.replaceChildren(msg("err", error instanceof Error ? error.message : "Falha na valida\xE7\xE3o."));
      } finally {
        botao.disabled = false;
      }
    }, { tipo: "primary" });
    return {
      titulo: "Validar solu\xE7\xE3o de refer\xEAncia",
      sub: ex2.titulo,
      lateral: { tipo: "turma", turmaId: ex2.turmaId },
      acoes: linkBtn("Voltar ao exerc\xEDcio", `#/exercicio/${ex2.id}`),
      corpo: card("Solu\xE7\xE3o de refer\xEAncia", h(
        "div",
        { class: "col" },
        msg("info", "A solu\xE7\xE3o roda em uma fila isolada, com a mesma imagem e os mesmos limites da corre\xE7\xE3o oficial. A nota dos alunos n\xE3o \xE9 alterada."),
        h("label", { for: "solucao-referencia" }, "Arquivo da solu\xE7\xE3o"),
        selector,
        botao,
        saida
      ))
    };
  }
  rota("/exercicio/:id/validar", ({ id }) => {
    const ex2 = exercicio(id ?? "");
    if (!ex2 || !gerencia(ex2.turmaId)) return { titulo: "Sem acesso", corpo: msg("warn", "Esta fun\xE7\xE3o \xE9 destinada ao professor da turma.") };
    return validacaoReal(ex2);
  });
  rota("/exercicio/:id/exemplos", ({ id }) => {
    const ex2 = exercicio(id ?? "");
    const casos = ex2?.casosAbertos ? ex2.casos.filter((c) => c.visivel) : [];
    if (!ex2 || !papelEm(ex2.turmaId) || !casos.length) return { titulo: "Exemplos indispon\xEDveis", corpo: msg("warn", "Este exerc\xEDcio n\xE3o tem exemplos p\xFAblicos dispon\xEDveis.") };
    const selecao = h(
      "select",
      { id: "exemplo-publico", class: "input" },
      casos.map((_, i) => h("option", { value: String(i) }, `Caso p\xFAblico ${i + 1}`))
    );
    const resultado = h("div", { role: "status", "aria-live": "polite" });
    let execucao;
    const cancelar = btn("Cancelar execu\xE7\xE3o", () => {
      window.clearTimeout(execucao);
      execucao = void 0;
      cancelar.disabled = true;
      rodar.disabled = false;
      resultado.replaceChildren(msg("warn", "Execu\xE7\xE3o cancelada."));
    }, { disabled: true });
    const rodar = btn("Rodar exemplo", () => {
      const caso2 = casos[Number(selecao.value)];
      if (!caso2) return;
      rodar.disabled = true;
      cancelar.disabled = false;
      resultado.replaceChildren(msg("info", "Executando exemplo\u2026"));
      execucao = window.setTimeout(() => {
        execucao = void 0;
        rodar.disabled = false;
        cancelar.disabled = true;
        resultado.replaceChildren(h(
          "div",
          { class: "diff" },
          h("div", null, h("strong", null, "Entrada"), h("pre", { class: "code" }, caso2.entrada)),
          h("div", null, h("strong", null, "Sa\xEDda de exemplo"), h("pre", { class: "code" }, caso2.saida))
        ));
      }, 900);
    }, { tipo: "primary" });
    return {
      titulo: "Rodar exemplos",
      sub: ex2.titulo,
      lateral: { tipo: "turma", turmaId: ex2.turmaId },
      acoes: linkBtn("Voltar ao exerc\xEDcio", `#/exercicio/${ex2.id}`),
      corpo: card("Execu\xE7\xE3o de pr\xE1tica", h(
        "div",
        { class: "col" },
        msg("info", "Demonstra\xE7\xE3o da execu\xE7\xE3o local planejada. O resultado \xE9 simulado e n\xE3o gera entrega ou nota."),
        h("label", { for: selecao.id }, "Caso de teste"),
        selecao,
        h("div", { class: "row" }, rodar, cancelar),
        resultado
      ))
    };
  });

  // src/case-test-zip.ts
  var MAX_CASE_BYTES = 1e6;
  var SAFE_FILENAME = /^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$/;
  function textoUtf8(bytes, path) {
    try {
      return new TextDecoder("utf-8", { fatal: true }).decode(bytes);
    } catch {
      throw new Error(`O arquivo \u201C${path}\u201D n\xE3o est\xE1 codificado em UTF-8.`);
    }
  }
  function pathValido(path) {
    const partes = path.split("/");
    return !path.startsWith("/") && !/[\\:\x00-\x1f]/.test(path) && partes.length <= 12 && partes.every((parte) => parte && parte !== "." && parte !== "..");
  }
  function interpretarCasosZip(entries) {
    const grupos = /* @__PURE__ */ new Map();
    const nomesNormalizados = /* @__PURE__ */ new Set();
    const grupo = (nome) => {
      const chave = nome.toLocaleLowerCase("en");
      let atual2 = grupos.get(chave);
      if (!atual2) {
        atual2 = { nome, arquivosEntrada: [], arquivosEsperados: [] };
        grupos.set(chave, atual2);
      }
      return atual2;
    };
    for (const entry of entries) {
      const path = entry.nome;
      if (!pathValido(path)) throw new Error(`Caminho inv\xE1lido no ZIP: \u201C${path}\u201D.`);
      const pathKey = path.normalize("NFC").toLocaleLowerCase("en");
      if (nomesNormalizados.has(pathKey)) {
        throw new Error(`O ZIP cont\xE9m nomes duplicados: \u201C${path}\u201D.`);
      }
      nomesNormalizados.add(pathKey);
      const fileMatch = /^(.*)\.(input|expected)\/([^/]+)$/i.exec(path);
      if (fileMatch) {
        const [, stem, kind, filename] = fileMatch;
        if (!stem || !filename || !SAFE_FILENAME.test(filename)) {
          throw new Error(`Use um nome simples para o arquivo de caso: \u201C${path}\u201D.`);
        }
        const target = kind.toLowerCase() === "input" ? "arquivosEntrada" : "arquivosEsperados";
        grupo(stem)[target].push({ nome: filename, bytes: entry.bytes });
        continue;
      }
      const streamMatch = /^(.*)\.(in|out)$/i.exec(path);
      if (!streamMatch || !streamMatch[1]) {
        throw new Error(
          `Arquivo \u201C${path}\u201D sem padr\xE3o de caso. Use N.in/N.out e, para arquivos, N.input/nome.txt ou N.expected/nome.txt.`
        );
      }
      const current = grupo(streamMatch[1]);
      const stream = streamMatch[2].toLowerCase();
      if (stream === "in") {
        if (current.stdin) throw new Error(`Entrada stdin duplicada para \u201C${streamMatch[1]}\u201D.`);
        current.stdin = entry.bytes;
      } else {
        if (current.stdout) throw new Error(`Sa\xEDda stdout duplicada para \u201C${streamMatch[1]}\u201D.`);
        current.stdout = entry.bytes;
      }
    }
    if (!grupos.size) throw new Error("O ZIP n\xE3o cont\xE9m casos de teste.");
    return [...grupos.values()].sort((left, right) => left.nome.localeCompare(right.nome, "pt-BR", { numeric: true, sensitivity: "base" })).map((item2) => {
      if (item2.arquivosEntrada.length > 1) {
        throw new Error(`O caso \u201C${item2.nome}\u201D cont\xE9m mais de um arquivo de entrada.`);
      }
      if (item2.arquivosEsperados.length > 1) {
        throw new Error(`O caso \u201C${item2.nome}\u201D cont\xE9m mais de um arquivo de sa\xEDda esperada.`);
      }
      const inputFile = item2.arquivosEntrada[0];
      const expectedFile = item2.arquivosEsperados[0];
      if (item2.stdin && inputFile) {
        throw new Error(`O caso \u201C${item2.nome}\u201D tem entrada amb\xEDgua: stdin e arquivo.`);
      }
      if (item2.stdout && expectedFile) {
        throw new Error(`O caso \u201C${item2.nome}\u201D tem sa\xEDda amb\xEDgua: stdout e arquivo esperado.`);
      }
      if (!item2.stdin && !inputFile) {
        throw new Error(`O caso \u201C${item2.nome}\u201D precisa de entrada .in ou arquivo dentro de .input/.`);
      }
      if (!item2.stdout && !expectedFile) {
        throw new Error(`O caso \u201C${item2.nome}\u201D precisa de sa\xEDda esperada .out ou arquivo dentro de .expected/.`);
      }
      const stdinBytes = item2.stdin?.byteLength ?? 0;
      const stdoutBytes = item2.stdout?.byteLength ?? 0;
      const inputBytes = inputFile?.bytes.byteLength ?? 0;
      const expectedBytes = expectedFile?.bytes.byteLength ?? 0;
      if (stdinBytes + stdoutBytes + inputBytes + expectedBytes > MAX_CASE_BYTES) {
        throw new Error(`A entrada e a sa\xEDda esperada do caso \u201C${item2.nome}\u201D excedem 1 MB.`);
      }
      const inputText = item2.stdin ? textoUtf8(item2.stdin, `${item2.nome}.in`) : "";
      const outputText = item2.stdout ? textoUtf8(item2.stdout, `${item2.nome}.out`) : "";
      if (inputFile) textoUtf8(inputFile.bytes, `${item2.nome}.input/${inputFile.nome}`);
      if (expectedFile) textoUtf8(expectedFile.bytes, `${item2.nome}.expected/${expectedFile.nome}`);
      return {
        entradaTipo: inputFile ? 2 : 1,
        saidaTipo: expectedFile ? 4 : 1,
        entrada: inputText,
        saida: outputText,
        ...inputFile ? { entradaNome: inputFile.nome, entradaArquivo: inputFile.bytes } : {},
        ...expectedFile ? { saidaNome: expectedFile.nome, saidaArquivo: expectedFile.bytes } : {}
      };
    });
  }

  // src/draft-attachments.ts
  async function draftFiles(key, update) {
    const db = await new Promise((resolve, reject) => {
      const request = indexedDB.open("runcodes-exercise-drafts", 1);
      request.onupgradeneeded = () => request.result.createObjectStore("attachments");
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error);
    });
    try {
      return await new Promise((resolve, reject) => {
        const transaction = db.transaction("attachments", update ? "readwrite" : "readonly");
        const store = transaction.objectStore("attachments");
        const request = store.get(key);
        let files = [];
        let error;
        request.onsuccess = () => {
          try {
            files = request.result ?? [];
            if (update) {
              files = update(files);
              if (files.length) store.put(files, key);
              else store.delete(key);
            }
          } catch (cause) {
            error = cause;
            transaction.abort();
          }
        };
        transaction.oncomplete = () => resolve(files);
        transaction.onabort = () => reject(error ?? transaction.error);
      });
    } finally {
      db.close();
    }
  }
  function draftAttachments(key) {
    return {
      list: () => draftFiles(key),
      async add(file) {
        let added;
        await draftFiles(key, (files) => {
          if (files.some((item2) => item2.file.name === file.name)) {
            throw new Error("J\xE1 existe um arquivo com esse nome no rascunho.");
          }
          added = { id: Math.max(0, ...files.map((item2) => item2.id)) + 1, file };
          return [...files, added];
        });
        return added;
      },
      async remove(id) {
        await draftFiles(key, (files) => files.filter((item2) => item2.id !== id));
      },
      async clear() {
        await draftFiles(key, () => []);
      }
    };
  }

  // src/prompt-review.ts
  var exercisePath = (id) => `/exercises/${id}/teaching/prompt-review`;
  async function getPromptReview(id) {
    return await api(exercisePath(id));
  }
  async function savePromptReview(id, settings) {
    await api(exercisePath(id), { method: "PUT", body: JSON.stringify(settings) });
  }
  async function reviewSubmission(id) {
    return await api(`/submissions/${id}/teaching/prompt-review`);
  }

  // src/test-groups.ts
  function casosManuais(casos) {
    return casos.filter((caso2) => !caso2.grupo);
  }
  function pesoValido(peso) {
    return Number.isInteger(peso) && peso >= 0 && peso <= 100;
  }
  function parcelasDaNota(pesos, casosSemGrupo) {
    const total = pesos.reduce((soma, peso) => soma + peso, casosSemGrupo);
    return pesos.map((peso) => total ? 10 * peso / total : 0);
  }
  function validarRespostaPacote(value) {
    const item2 = value;
    const grupoValido = (g) => Boolean(g) && typeof g.name === "string" && Number.isSafeInteger(g.case_id) && pesoValido(g.weight) && Number.isSafeInteger(g.tests);
    if (!item2 || !Array.isArray(item2.groups) || !item2.groups.every(grupoValido) || !Array.isArray(item2.ignored) || !item2.ignored.every((nome) => typeof nome === "string")) {
      throw new Error("A resposta do pacote de testes \xE9 inv\xE1lida.");
    }
    return { groups: item2.groups, ignored: item2.ignored };
  }

  // src/pages/pacote-testes.ts
  var rota2 = (exerciseId) => `/exercises/${exerciseId}/teaching/test-suite`;
  var texto = (error) => error instanceof Error ? error.message : "N\xE3o foi poss\xEDvel concluir a opera\xE7\xE3o.";
  async function enviar2(exerciseId, file) {
    const corpo = new FormData();
    corpo.append("file", file);
    return validarRespostaPacote(await api(rota2(exerciseId), { method: "PUT", body: corpo }));
  }
  function cartaoPacote(opcoes) {
    const { exerciseId } = opcoes;
    const rascunho = draftAttachments(`${opcoes.chaveRascunho}:pacote-testes`);
    let pacote = { groups: [], ignored: [] };
    let pendente = "";
    let ocupado = false;
    const aviso = h("div", { "aria-live": "polite" });
    const lista = h("div", { class: "col", style: "gap:6px" });
    const seletor2 = h("input", { type: "file", accept: ".zip,application/zip", class: "hide", "aria-label": "ZIP de testes do exerc\xEDcio" });
    const escolher = btn("Escolher ZIP de testes\u2026", () => seletor2.click(), { tipo: "flat", ico: "upload" });
    async function executar(andamento, acao) {
      if (ocupado) return;
      ocupado = true;
      escolher.disabled = true;
      aviso.replaceChildren(msg("info", andamento));
      try {
        await acao();
      } catch (error) {
        aviso.replaceChildren(msg("err", texto(error)));
      } finally {
        ocupado = false;
        escolher.disabled = false;
        desenhar3();
      }
    }
    function desenhar3() {
      const parcelas = parcelasDaNota(pacote.groups.map((g) => g.weight), opcoes.casosManuais());
      lista.replaceChildren(
        ...pacote.groups.map((grupo, i) => h(
          "label",
          { class: "row", style: "justify-content:space-between;gap:8px" },
          h(
            "span",
            { class: "grow" },
            h("strong", null, grupo.name),
            h("span", { class: "small muted" }, ` \xB7 ${grupo.tests} teste(s) declarado(s) \xB7 ${parcelas[i].toFixed(2).replace(".", ",")} pontos`)
          ),
          h("input", {
            class: "input",
            type: "number",
            min: "0",
            max: "100",
            step: "1",
            style: "width:80px",
            value: String(grupo.weight),
            "aria-label": `Peso do grupo ${grupo.name}`,
            onchange: (event) => {
              event.stopPropagation();
              const peso = Number(event.target.value);
              if (!pesoValido(peso)) {
                aviso.replaceChildren(msg("err", "Use um peso inteiro de 0 a 100."));
                desenhar3();
                return;
              }
              void executar("Salvando peso\u2026", async () => {
                pacote = validarRespostaPacote(await api(rota2(exerciseId), {
                  method: "PATCH",
                  body: JSON.stringify({ groups: [{ name: grupo.name, weight: peso }] })
                }));
                aviso.replaceChildren(msg("ok", "Peso salvo. Para aplicar \xE0s entregas j\xE1 corrigidas, use \u201CReprocessar entregas\u201D."));
              });
            }
          })
        )),
        ...pacote.groups.length ? [btn("Reprocessar entregas", () => confirmar("Reprocessar entregas", "Repete a corre\xE7\xE3o da \xFAltima entrega de cada aluno com os testes e pesos atuais.", "Reprocessar", () => {
          void executar("Colocando na fila\u2026", async () => {
            await regradeExercise(exerciseId);
            aviso.replaceChildren(msg("ok", "Entregas colocadas na fila de corre\xE7\xE3o."));
          });
        }))] : [],
        ...pacote.groups.length ? [btn("Remover pacote", () => confirmar("Remover pacote de testes", "Remove todos os grupos deste pacote. Os casos manuais continuam.", "Remover", () => {
          void executar("Removendo\u2026", async () => {
            await api(rota2(exerciseId), { method: "DELETE" });
            pacote = { groups: [], ignored: [] };
            aviso.replaceChildren(msg("ok", "Pacote removido."));
          });
        }, true), { tipo: "danger", ico: "trash" })] : []
      );
    }
    seletor2.addEventListener("change", (event) => {
      event.stopPropagation();
      const file = seletor2.files?.[0];
      seletor2.value = "";
      if (!file) return;
      const problema = validarPacoteCtest(file);
      if (problema) {
        aviso.replaceChildren(msg("err", problema));
        return;
      }
      void executar("Enviando pacote\u2026", async () => {
        if (exerciseId === null) {
          for (const item2 of await rascunho.list()) await rascunho.remove(item2.id);
          await rascunho.add(file);
          pendente = file.name;
          opcoes.aoEscolher();
          aviso.replaceChildren(msg("ok", `\u201C${file.name}\u201D ser\xE1 enviado ao criar o exerc\xEDcio. Depois, edite-o para ajustar os pesos.`));
          return;
        }
        pacote = await enviar2(exerciseId, file);
        const ignorados = pacote.ignored.length ? ` ${pacote.ignored.length} arquivo(s) n\xE3o usados na corre\xE7\xE3o foram descartados.` : "";
        aviso.replaceChildren(msg("ok", `${pacote.groups.length} grupo(s) de teste.${ignorados}`));
      });
    });
    if (exerciseId === null) {
      void rascunho.list().then(([item2]) => {
        if (!item2) return;
        pendente = item2.file.name;
        aviso.replaceChildren(msg("ok", `\u201C${pendente}\u201D ser\xE1 enviado ao criar o exerc\xEDcio.`));
      }).catch((error) => aviso.replaceChildren(msg("err", texto(error))));
    } else {
      void executar("Carregando pacote\u2026", async () => {
        pacote = validarRespostaPacote(await api(rota2(exerciseId)));
        aviso.replaceChildren();
      });
    }
    return {
      raiz: h(
        "div",
        { class: "col", style: "gap:8px" },
        h("p", { class: "hint" }, "Compacte a pasta do laborat\xF3rio (CMakeLists.txt, test/, lib/, data/). Cada grupo GoogleTest (o primeiro nome em TEST ou TEST_F) vale conforme o peso. O gabarito em src*/ n\xE3o \xE9 armazenado. O exerc\xEDcio precisa aceitar C++."),
        seletor2,
        aviso,
        lista,
        escolher
      ),
      temPacote: () => pacote.groups.length > 0 || pendente !== "",
      descartarPendente: async () => {
        for (const item2 of await rascunho.list()) await rascunho.remove(item2.id);
      },
      enviarPendente: async (id) => {
        const [item2] = await rascunho.list();
        if (!item2) return;
        await enviar2(id, item2.file);
        await rascunho.remove(item2.id);
        pendente = "";
      }
    };
  }

  // src/pages/editor.ts
  var formatosIndividuais = ["c", "cpp", "h", "py", "jl", "go", "java", "r", "m"];
  var extensao2 = (value) => value.replace(/^(?:\*?\.)/, "").toLowerCase();
  var local3 = (iso) => {
    const d = new Date(iso);
    const p = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
  };
  function gerenciadorAnexos(fonte, vazio) {
    const raiz = h("div", { class: "col", style: "gap:6px" });
    const entrada = h("input", { type: "file", class: "hide", "aria-label": `Arquivo de ${fonte.nome}` });
    const tamanhos = /* @__PURE__ */ new Map();
    let itens = [];
    let carregando = false;
    let enviando = false;
    let excluindo = false;
    let erro2 = "";
    const textoErro = (error, padrao) => error instanceof Error && error.message ? error.message : padrao;
    function desenhar3() {
      const lista = itens.length ? h("div", { class: "filelist", role: "list", "aria-label": fonte.nome }, itens.map((item2) => {
        const bytes = tamanhos.get(item2.id);
        return h(
          "div",
          { class: "file", role: "listitem" },
          h("span", { class: "txt-ok" }, icon("file", 14)),
          h("span", { class: "nm" }, item2.path),
          h("span", { class: "small muted" }, bytes == null ? null : formatarTamanho(bytes)),
          btn(icon("download", 14), () => baixar(item2), { tipo: "flat", cls: "icon", titulo: `Baixar ${item2.path}` }),
          btn(icon("trash", 14), () => excluir(item2), { tipo: "flat", cls: "icon", titulo: `Excluir ${item2.path}` })
        );
      })) : h("div", { class: "empty" }, vazio);
      const partes = [
        erro2 ? msg("err", erro2) : null,
        carregando ? msg("info", `Carregando ${fonte.descricao}\u2026`) : null,
        enviando ? msg("info", "Enviando arquivo\u2026") : null,
        lista,
        h(
          "div",
          { class: "row" },
          entrada,
          btn(fonte.rascunho ? "Anexar arquivo\u2026" : "Enviar arquivo\u2026", () => entrada.click(), { ico: "upload", cls: "file-upload-action", disabled: enviando || carregando || excluindo }),
          h("span", { class: "hint" }, "At\xE9 1 MB por arquivo, com nome simples (letras, n\xFAmeros, ponto, h\xEDfen ou sublinhado).")
        )
      ];
      raiz.replaceChildren(...partes.filter((item2) => item2 !== null));
    }
    async function carregar7() {
      carregando = true;
      erro2 = "";
      desenhar3();
      try {
        const encontrados = await fonte.listar();
        const medidos = await Promise.all(encontrados.map((item2) => fonte.tamanho(item2.id)));
        itens = encontrados;
        tamanhos.clear();
        encontrados.forEach((item2, i) => tamanhos.set(item2.id, medidos[i] ?? null));
      } catch (error) {
        itens = [];
        tamanhos.clear();
        erro2 = textoErro(error, `Falha ao carregar ${fonte.descricao}.`);
      } finally {
        carregando = false;
        desenhar3();
      }
    }
    function enviar3(arquivo) {
      if (enviando || excluindo) return;
      const problema = validarArquivo(arquivo);
      if (problema) {
        erro2 = problema;
        desenhar3();
        return;
      }
      void (async () => {
        enviando = true;
        erro2 = "";
        desenhar3();
        try {
          const criado = await fonte.enviar(arquivo);
          itens = [...itens, criado];
          tamanhos.set(criado.id, arquivo.size);
          toast(fonte.rascunho ? `\u201C${criado.path}\u201D anexado ao rascunho` : `\u201C${criado.path}\u201D publicado`);
        } catch (error) {
          erro2 = textoErro(error, `Falha ao enviar ${fonte.descricao}.`);
        } finally {
          enviando = false;
          desenhar3();
        }
      })();
    }
    function baixar(item2) {
      erro2 = "";
      void fonte.baixar(item2).catch((error) => {
        erro2 = textoErro(error, `Falha ao baixar ${fonte.descricao}.`);
        desenhar3();
      });
    }
    function excluir(item2) {
      confirmar("Excluir arquivo", `Excluir \u201C${item2.path}\u201D de ${fonte.descricao}?`, "Excluir", () => {
        if (enviando || excluindo) return;
        excluindo = true;
        void (async () => {
          erro2 = "";
          try {
            await fonte.excluir(item2);
            itens = itens.filter((outro) => outro.id !== item2.id);
            tamanhos.delete(item2.id);
            toast("Arquivo exclu\xEDdo");
          } catch (error) {
            erro2 = textoErro(error, `Falha ao excluir ${fonte.descricao}.`);
          } finally {
            excluindo = false;
            desenhar3();
          }
        })();
      }, true);
    }
    entrada.addEventListener("change", () => {
      const arquivo = entrada.files?.[0];
      entrada.value = "";
      if (arquivo) enviar3(arquivo);
    });
    desenhar3();
    return { raiz, recarregar: () => void carregar7(), ocupado: () => carregando || enviando || excluindo };
  }
  function formulario(base, novo) {
    const chave = `rc-rascunho:${usuarioAtual()?.id}:${novo ? base.turmaId + ":novo" : base.id}`;
    let rascunho;
    try {
      rascunho = JSON.parse(localStorage.getItem(chave) ?? "null") ?? void 0;
    } catch {
    }
    const e = structuredClone(rascunho ?? base);
    if (novo) e.id = base.id;
    e.casos = casosManuais(e.casos);
    let criadoId = novo ? rascunho?.criadoId : void 0;
    const ctestCaseIds = new Set(rascunho?.ctestCaseIds ?? (rascunho?.ctestModeEnabled ? e.casos.map((c) => c.id) : []));
    const usaCtest = (c) => ctestCaseIds.has(c.id);
    const ctestLoading = /* @__PURE__ */ new Set();
    const ctestKey = (c) => `${chave}:caso:${c.id}:ctest-suite`;
    const hasPendingCtest = async (c) => (await draftAttachments(ctestKey(c)).list()).length > 0;
    const originais = new Set(e.casos.flatMap((c) => c.apiId ? [c.apiId] : []));
    let casosCarregando = !novo;
    let casosFalha = "";
    const t = turma(e.turmaId);
    const titulo = campo({ id: "ex-titulo", rotulo: "T\xEDtulo", valor: e.titulo, obrigatorio: true });
    const desc = h("textarea", { id: "desc", class: "input", rows: "9" }, e.descricao);
    const revisaoRascunho = rascunho?.promptReview;
    let revisao = {
      enabled: !!revisaoRascunho?.enabled && (revisaoRascunho.source ?? true),
      patterns: revisaoRascunho?.patterns ?? []
    };
    let revisaoPronta = novo;
    const statusRevisao = h("div");
    const padroes = h("textarea", {
      id: "prompt-patterns",
      class: "input",
      rows: 4,
      "aria-describedby": "prompt-patterns-help"
    }, revisao.patterns.join("\n"));
    const campoPadroes = h(
      "div",
      { class: "field" },
      h("label", { for: padroes.id }, "Marcadores a procurar"),
      padroes,
      h("small", { class: "hint", id: "prompt-patterns-help" }, "Cadastre o coment\xE1rio ou nome de vari\xE1vel que voc\xEA definiu no enunciado ou nos arquivos de apoio. Use um trecho exato por linha (at\xE9 20). Mai\xFAsculas e min\xFAsculas fazem diferen\xE7a.")
    );
    padroes.addEventListener("input", () => {
      revisao.patterns = padroes.value.split("\n").filter((linha) => linha.trim());
    });
    const opcaoDeteccao = check("Buscar marcadores nas entregas", revisao.enabled, (ativa) => {
      revisao.enabled = ativa;
      desenharRevisao();
    });
    function desenharRevisao() {
      opcaoDeteccao.input.disabled = !revisaoPronta;
      opcaoDeteccao.input.checked = revisao.enabled;
      campoPadroes.hidden = !revisaoPronta || !revisao.enabled;
    }
    async function carregarRevisao() {
      statusRevisao.replaceChildren(msg("info", "Carregando configura\xE7\xE3o da busca\u2026"));
      try {
        const salva = await getPromptReview(Number(base.id));
        if (!rascunho?.promptReview) revisao = salva;
        padroes.value = revisao.patterns.join("\n");
        revisaoPronta = true;
        statusRevisao.replaceChildren();
      } catch {
        statusRevisao.replaceChildren(
          msg("err", "N\xE3o foi poss\xEDvel carregar a configura\xE7\xE3o da busca."),
          btn("Tentar novamente", () => {
            void carregarRevisao();
          })
        );
      } finally {
        desenharRevisao();
      }
    }
    desenharRevisao();
    if (!novo) void carregarRevisao();
    const previa = h("div", { class: "card card-pad hide", "aria-live": "polite" });
    const abre = h("input", { id: "abre", class: "input", type: "datetime-local", value: local3(e.abre) });
    const prazo = h("input", { id: "prazo", class: "input", type: "datetime-local", value: local3(e.prazo) });
    const limiteSub = campo({
      id: "limite-submissoes",
      rotulo: "Limite de submiss\xF5es por aluno (opcional)",
      tipo: "number",
      valor: e.limiteSubmissoes != null ? String(e.limiteSubmissoes) : "",
      placeholder: "Sem limite",
      dica: `Deixe vazio para tentativas ilimitadas, ou informe um n\xFAmero inteiro de 1 a ${MAX_LIMITE_SUBMISSOES}.`
    });
    limiteSub.input.min = "1";
    limiteSub.input.max = String(MAX_LIMITE_SUBMISSOES);
    limiteSub.input.step = "1";
    limiteSub.input.setAttribute("inputmode", "numeric");
    const erro2 = h("div");
    const tabelaCasos = h("div");
    const avisoCtest = h("div");
    const pacoteTestes = cartaoPacote({
      exerciseId: novo ? criadoId ?? null : Number(base.id),
      chaveRascunho: chave,
      casosManuais: () => e.casos.length,
      // O caso em branco de um exercício novo não deve valer nota junto do pacote.
      aoEscolher: () => {
        e.casos = e.casos.filter((c) => c.apiId || c.entrada || c.saida || usaCtest(c));
        desenharCasos();
        guardarRascunho();
      }
    });
    async function carregarPacoteCtest(c) {
      if (!c.apiId || ctestLoading.has(c.id) || c.ctestSuiteLoaded || c.ctestSuiteLoadFailed) return;
      ctestLoading.add(c.id);
      desenharCasos();
      try {
        c.ctestSuite = await obterPacoteCtest(Number(e.id), c.apiId);
        c.ctestSuiteLoaded = true;
        if (c.ctestSuite) {
          ctestCaseIds.add(c.id);
          guardarRascunho();
        }
      } catch {
        c.ctestSuiteLoadFailed = true;
      } finally {
        ctestLoading.delete(c.id);
        desenharCasos();
      }
    }
    function controlesCtest(c) {
      const seletorArquivo = h("input", { type: "file", accept: ".zip,application/zip", class: "hide", "aria-label": `Pacote GoogleTest do caso ${e.casos.indexOf(c) + 1}` });
      const estado2 = h("div", { class: "col", style: "gap:4px" });
      const atualizar2 = async () => {
        const pendente = await hasPendingCtest(c).catch(() => false);
        if (ctestLoading.has(c.id)) estado2.replaceChildren(msg("info", "Carregando pacote de testes\u2026"));
        else if (c.ctestSuiteLoadFailed) estado2.replaceChildren(msg("err", "N\xE3o foi poss\xEDvel verificar o pacote CTest."), btn("Tentar novamente", () => {
          c.ctestSuiteLoadFailed = false;
          void carregarPacoteCtest(c);
        }, { tipo: "flat" }));
        else if (pendente) estado2.replaceChildren(msg("ok", "Novo ZIP selecionado. Ele ser\xE1 enviado ao salvar o exerc\xEDcio."));
        else if (c.ctestSuite) estado2.replaceChildren(msg("ok", `Pacote ativo \xB7 ${formatarTamanho(c.ctestSuite.size_bytes)}`));
        else estado2.replaceChildren();
      };
      if (!e.tipos.some((tipo) => extensao2(tipo) === "cpp")) {
        estado2.replaceChildren(msg("info", "GoogleTest requer que o exerc\xEDcio aceite arquivos C++."));
      }
      seletorArquivo.addEventListener("change", () => {
        const file = seletorArquivo.files?.[0];
        seletorArquivo.value = "";
        if (!file) return;
        const problema = validarPacoteCtest(file);
        if (problema) {
          estado2.replaceChildren(msg("err", problema));
          return;
        }
        void (async () => {
          const arquivos = draftAttachments(ctestKey(c));
          for (const item2 of await arquivos.list()) await arquivos.remove(item2.id);
          await arquivos.add(file);
          guardarRascunho();
          desenharCasos();
        })().catch((error) => estado2.replaceChildren(msg("err", error instanceof Error ? error.message : "N\xE3o foi poss\xEDvel guardar o pacote no rascunho.")));
      });
      void atualizar2();
      if (c.apiId && !c.ctestSuiteLoaded && !c.ctestSuiteLoadFailed) queueMicrotask(() => {
        void carregarPacoteCtest(c);
      });
      return h(
        "div",
        { class: "col", style: "gap:6px" },
        seletorArquivo,
        estado2,
        btn(c.ctestSuite ? "Substituir pacote de testes\u2026" : "Escolher pacote de testes\u2026", () => seletorArquivo.click(), {
          tipo: "flat",
          ico: "upload",
          cls: "file-upload-action ctest-suite-upload-action",
          disabled: ctestLoading.has(c.id) || !c.ctestSuiteLoaded && Boolean(c.apiId)
        })
      );
    }
    const zipRascunho = rascunho?.zipConfig;
    let zipHabilitado = zipRascunho?.habilitado ?? !!rascunho?.tipos.includes(".zip");
    let zipLinguagem = zipRascunho?.linguagem ?? "c";
    let zipPontoEntrada = zipRascunho?.entrada ?? "";
    let zipCarregando = !novo;
    let zipExistente = false;
    let zipFalha = "";
    const zipAviso = h("div");
    const zipAtivo = check("Aceitar projeto ZIP", zipHabilitado, (v) => definirZip(v));
    const zipLang = seletor("zip-lang", "Linguagem do projeto", ZIP_LANGUAGES.map(({ value, label }) => [value, label]), zipLinguagem);
    const zipPonto = h("input", { id: "zip-entry", class: "input", value: zipPontoEntrada, placeholder: "main.py", autocomplete: "off", maxlength: "255", "aria-describedby": "zip-entry-dica" });
    const zipPontoDica = h("span", { class: "hint", id: "zip-entry-dica" });
    const zipPontoCampo = h("div", { class: "field" }, h("label", { for: "zip-entry" }, "Ponto de entrada"), zipPonto, zipPontoDica);
    const zipCampos = h("div", { class: "col" }, zipLang.raiz, zipPontoCampo);
    zipAtivo.input.setAttribute("aria-controls", "exercise-zip-fields");
    zipCampos.id = "exercise-zip-fields";
    zipPonto.addEventListener("input", () => {
      zipPontoEntrada = zipPonto.value;
    });
    zipLang.sel.addEventListener("change", () => {
      zipLinguagem = zipLang.sel.value;
      sincronizarZip();
    });
    function guardarRascunho() {
      const limiteInterpretado = interpretarLimiteSubmissoes(limiteSub.input.value);
      const copia = {
        ...e,
        criadoId,
        promptReview: revisaoPronta ? revisao : rascunho?.promptReview,
        titulo: titulo.input.value,
        descricao: desc.value,
        limiteSubmissoes: limiteInterpretado.ok ? limiteInterpretado.valor : e.limiteSubmissoes,
        ctestCaseIds: [...ctestCaseIds],
        zipConfig: { habilitado: zipHabilitado, linguagem: zipLinguagem, entrada: zipPontoEntrada }
      };
      if (abre.value) copia.abre = new Date(abre.value).toISOString();
      if (prazo.value) copia.prazo = new Date(prazo.value).toISOString();
      try {
        localStorage.setItem(chave, JSON.stringify(copia));
      } catch {
      }
    }
    const zip = h("input", { type: "file", accept: ".zip", class: "hide", "aria-label": "ZIP de casos de teste" });
    zip.addEventListener("change", async () => {
      const file = zip.files?.[0];
      zip.value = "";
      if (!file) return;
      try {
        const entradas = await lerZip(file, 5 * 1024 ** 2);
        const importados = interpretarCasosZip(entradas);
        const casos = importados.map((item2) => ({
          entradaTipo: item2.entradaTipo,
          saidaTipo: item2.saidaTipo,
          entrada: item2.entrada,
          saida: item2.saida,
          entradaNome: item2.entradaNome,
          saidaNome: item2.saidaNome,
          id: crypto.randomUUID(),
          tempoS: 3,
          peso: 1,
          visivel: false
        }));
        try {
          for (const [index, caso2] of casos.entries()) {
            const item2 = importados[index];
            if (item2.entradaArquivo && caso2.entradaNome) {
              const bytes = item2.entradaArquivo.slice().buffer;
              await draftAttachments(`${chave}:caso:${caso2.id}:entrada`).add(
                new File([bytes], caso2.entradaNome)
              );
            }
            if (item2.saidaArquivo && caso2.saidaNome) {
              const bytes = item2.saidaArquivo.slice().buffer;
              await draftAttachments(`${chave}:caso:${caso2.id}:saida`).add(
                new File([bytes], caso2.saidaNome)
              );
            }
          }
        } catch (error) {
          await Promise.all(casos.flatMap((caso2) => [
            draftAttachments(`${chave}:caso:${caso2.id}:entrada`).clear(),
            draftAttachments(`${chave}:caso:${caso2.id}:saida`).clear()
          ]));
          throw error;
        }
        e.casos.push(...casos);
        desenharCasos();
        guardarRascunho();
        erro2.replaceChildren();
        toast(`${casos.length} caso(s) importado(s)`);
      } catch (error) {
        erro2.replaceChildren(msg("err", error instanceof Error ? error.message : "Falha ao importar ZIP."));
      }
    });
    const desenharCasos = () => {
      if (casosCarregando) {
        tabelaCasos.replaceChildren(esqueleto("Carregando casos de teste\u2026", esqueletoTabela(3, 4)));
        return;
      }
      if (casosFalha) {
        tabelaCasos.replaceChildren(msg("err", h("div", { class: "col" }, casosFalha, btn("Tentar novamente", () => {
          void carregarCasosDocente();
        }))));
        return;
      }
      const campoCaso = (c, k, rot) => {
        const entrada = k === "entrada";
        const tipo = entrada ? c.entradaTipo ?? (c.entradaTipo = 1) : c.saidaTipo ?? (c.saidaTipo = 1);
        const nome = entrada ? c.entradaNome : c.saidaNome;
        const chaveArquivo = `${chave}:caso:${c.id}:${k}`;
        const seletorTipo = h(
          "select",
          { class: "input", "aria-label": `Formato de ${rot.toLowerCase()} do caso ${e.casos.indexOf(c) + 1}` },
          (entrada ? [["1", "Texto pelo stdin"], ["2", "Arquivo de texto"]] : [["1", "Texto no stdout"], ["2", "Num\xE9rica no stdout"], ["4", "Arquivo de texto"]]).map(([value, label]) => h("option", { value, selected: String(tipo) === value }, label))
        );
        const conteudo = h("div", { class: "col", style: "gap:4px" });
        const desenharConteudo = () => {
          const arquivo = entrada ? c.entradaTipo === 2 : c.saidaTipo === 4;
          if (!arquivo) {
            const ta = h("textarea", { class: "input", rows: "2", "aria-label": `${rot} do caso ${e.casos.indexOf(c) + 1}`, style: "min-height:56px" }, c[k]);
            ta.addEventListener("input", () => {
              c[k] = ta.value;
            });
            conteudo.replaceChildren(ta);
            return;
          }
          const seletorArquivo = h("input", { type: "file", class: "hide", "aria-label": `Selecionar arquivo de ${rot.toLowerCase()} do caso ${e.casos.indexOf(c) + 1}` });
          const arquivoNome = h("span", { class: "small muted file-upload-name", role: "status" }, nome ?? "");
          seletorArquivo.addEventListener("change", () => {
            const file = seletorArquivo.files?.[0];
            seletorArquivo.value = "";
            if (!file) return;
            if (file.size > 1e6 || !/^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$/.test(file.name)) {
              toast("Use nome simples e arquivo de at\xE9 1 MB.");
              return;
            }
            void (async () => {
              const attachments = draftAttachments(chaveArquivo);
              for (const current of await attachments.list()) await attachments.remove(current.id);
              await attachments.add(file);
              if (entrada) {
                c.entradaNome = file.name;
                c.entradaBase64 = void 0;
              } else {
                c.saidaNome = file.name;
                c.saidaBase64 = void 0;
              }
              arquivoNome.textContent = file.name;
              guardarRascunho();
            })().catch((error) => toast(error instanceof Error ? error.message : "Falha ao guardar o arquivo do caso."));
          });
          conteudo.replaceChildren(
            h(
              "div",
              { class: "row" },
              seletorArquivo,
              arquivoNome,
              btn("Escolher arquivo\u2026", () => seletorArquivo.click(), { ico: "upload", cls: "file-upload-action" })
            ),
            h("small", { class: "hint" }, entrada ? "Seu c\xF3digo poder\xE1 ler este arquivo durante o teste." : "A corre\xE7\xE3o compara este arquivo com o que seu c\xF3digo gerar.")
          );
        };
        seletorTipo.addEventListener("change", () => {
          const selected = Number(seletorTipo.value);
          if (entrada) c.entradaTipo = selected === 2 ? 2 : 1;
          else c.saidaTipo = selected === 4 ? 4 : selected === 2 ? 2 : 1;
          desenharConteudo();
          guardarRascunho();
        });
        desenharConteudo();
        return h("div", { class: "col", style: "gap:6px" }, seletorTipo, conteudo);
      };
      const linhasCaso = e.casos.map((c, i) => {
        const numero4 = h("strong", { class: "case-number" }, `Caso ${i + 1}`);
        const tempo = h("label", { class: "field case-time" }, "Tempo (s)", h("input", {
          class: "input",
          type: "number",
          min: "1",
          value: String(c.tempoS),
          "aria-label": `Tempo do caso ${i + 1}`,
          onchange: (ev) => {
            c.tempoS = Number(ev.target.value) || 1;
          }
        }));
        const peso = h("label", { class: "field case-weight" }, "Peso", h("input", {
          class: "input",
          type: "number",
          min: "0",
          max: "100",
          step: "1",
          value: String(c.peso),
          "aria-label": `Peso do caso ${i + 1}`,
          onchange: (ev) => {
            const parsed = Number(ev.target.value);
            c.peso = Number.isInteger(parsed) && parsed >= 0 && parsed <= 100 ? parsed : 1;
            ev.target.value = String(c.peso);
          }
        }));
        const vis = visibilidadeDoCaso(c);
        const visivel = h(
          "fieldset",
          { class: "case-visibility-group" },
          h("legend", { class: "small muted" }, "Mostrar ao aluno:"),
          check("Entrada", vis.mostrarEntrada, (v) => {
            aplicarVisibilidadeNoCaso(c, { mostrarEntrada: v });
            guardarRascunho();
          }).raiz,
          check("Sa\xEDda esperada", vis.mostrarEsperado, (v) => {
            aplicarVisibilidadeNoCaso(c, { mostrarEsperado: v });
            guardarRascunho();
          }).raiz,
          check("Sa\xEDda do aluno", vis.mostrarObtido, (v) => {
            aplicarVisibilidadeNoCaso(c, { mostrarObtido: v });
            guardarRascunho();
          }).raiz
        );
        const acoes = h(
          "span",
          { class: "c-sm right case-actions" },
          btn(icon("file", 14), () => abrirArquivosDoCaso(c), {
            tipo: "flat",
            cls: "icon",
            disabled: !c.apiId,
            titulo: c.apiId ? `Arquivos do caso ${i + 1}` : "Salve o exerc\xEDcio para anexar arquivos a este caso"
          }),
          btn(icon("trash", 14), () => {
            void Promise.all([
              draftAttachments(`${chave}:caso:${c.id}:entrada`).clear(),
              draftAttachments(`${chave}:caso:${c.id}:saida`).clear(),
              draftAttachments(ctestKey(c)).clear()
            ]);
            ctestCaseIds.delete(c.id);
            e.casos.splice(i, 1);
            desenharCasos();
            guardarRascunho();
          }, { tipo: "flat", cls: "icon", titulo: `Remover caso ${i + 1}` })
        );
        const toggleCtest = check("Usar GoogleTest / CTest neste caso", usaCtest(c), (ligado) => {
          if (ligado && !e.tipos.some((tipo) => extensao2(tipo) === "cpp")) {
            toggleCtest.input.checked = false;
            avisoCtest.replaceChildren(msg("warn", "Inclua C++ (.cpp) nos formatos aceitos antes de ativar GoogleTest / CTest."));
            return;
          }
          if (!ligado && usaCtest(c) && c.ctestSuite) {
            toggleCtest.input.checked = true;
            confirmar("Desativar GoogleTest / CTest neste caso", "Ao salvar, o ZIP de testes deste caso ser\xE1 removido e ele voltar\xE1 a comparar entrada e sa\xEDda.", "Desativar e remover ZIP", () => {
              ctestCaseIds.delete(c.id);
              toggleCtest.input.checked = false;
              avisoCtest.replaceChildren();
              desenharCasos();
              guardarRascunho();
            }, true);
            return;
          }
          if (ligado) ctestCaseIds.add(c.id);
          else ctestCaseIds.delete(c.id);
          avisoCtest.replaceChildren();
          guardarRascunho();
          desenharCasos();
        });
        toggleCtest.input.disabled = Boolean(c.apiId && !c.ctestSuiteLoaded && !c.ctestSuiteLoadFailed);
        const entrada = usaCtest(c) ? h(
          "div",
          { class: "col ctest-case-controls" },
          h("p", { class: "hint ctest-case-help" }, "Selecione o ZIP CMake/CTest deste caso. Todos os testes do pacote contam juntos e usam o peso definido aqui."),
          controlesCtest(c)
        ) : h("div", { class: "col standard-case-controls" }, h("strong", null, "Entrada"), campoCaso(c, "entrada", "Entrada"));
        const saida = usaCtest(c) ? null : h("div", { class: "col case-output" }, h("strong", null, "Sa\xEDda esperada"), campoCaso(c, "saida", "Sa\xEDda"));
        return h(
          "div",
          { class: "t-row test-case-grid" },
          h("div", { class: "case-toolbar" }, numero4, tempo, peso, visivel, acoes),
          h("div", { class: "case-mode" }, toggleCtest.raiz),
          h("div", { class: usaCtest(c) ? "case-io case-io-ctest" : "case-io" }, entrada, saida)
        );
      });
      tabelaCasos.replaceChildren(h(
        "div",
        { class: "test-case-list" },
        e.casos.length ? linhasCaso : h("div", { class: "empty" }, "Nenhum caso de teste ainda.")
      ));
      for (const c of e.casos) {
        if (c.apiId && !c.ctestSuiteLoaded && !c.ctestSuiteLoadFailed && !ctestLoading.has(c.id)) {
          queueMicrotask(() => {
            void carregarPacoteCtest(c);
          });
        }
      }
    };
    desenharCasos();
    const tipos = h("div", { class: "chip-list" });
    const avisoCompilacao = h("div");
    function mostrarCompilacao() {
      const usaC = e.tipos.some((tipo) => [".c", ".cpp"].includes(tipo.toLowerCase()));
      const usaZipC = zipHabilitado && (zipLinguagem === "c" || zipLinguagem === "cpp");
      avisoCompilacao.replaceChildren(...usaC || usaZipC ? [
        msg("info", h(
          "div",
          null,
          h("strong", null, "Compila\xE7\xE3o de C e C++"),
          h(
            "p",
            null,
            "Nas imagens atualizadas, a compila\xE7\xE3o direta usa ",
            h("code", null, "-Wall -Wextra -pedantic"),
            ". Avisos do compilador permitem que a corre\xE7\xE3o prossiga. Projetos com Makefile usam as op\xE7\xF5es do projeto."
          )
        ))
      ] : []);
    }
    let formatos = null;
    let carregandoFormatos = false;
    async function carregarFormatos() {
      if (carregandoFormatos) return;
      carregandoFormatos = true;
      tipos.replaceChildren(msg("info", "Carregando formatos dispon\xEDveis\u2026"));
      try {
        formatos = (await offeringFormats(Number(e.turmaId))).filter((item2) => extensao2(item2.extension) !== "zip");
        const porExtensao = new Map(formatos.map((item2) => [extensao2(item2.extension), item2]));
        const chaves = formatosIndividuais.filter((key) => porExtensao.has(key));
        const existentes = new Set(novo ? [] : base.tipos.map(extensao2));
        e.tipos = e.tipos.filter((tipo) => {
          const key = extensao2(tipo);
          return porExtensao.has(key) && (chaves.includes(key) || existentes.has(key));
        });
        tipos.replaceChildren(...chaves.map((key) => {
          const rotulo2 = `.${key}`;
          const item2 = check(h("span", { class: "mono" }, rotulo2), e.tipos.some((tipo) => extensao2(tipo) === key), (ativo) => {
            if (!ativo && key === "cpp" && e.casos.some(usaCtest)) {
              item2.input.checked = true;
              avisoCtest.replaceChildren(msg("warn", "Desative GoogleTest / CTest nos casos antes de remover C++ dos formatos aceitos."));
              return;
            }
            e.tipos = ativo ? [...e.tipos, rotulo2] : e.tipos.filter((tipo) => extensao2(tipo) !== key);
            mostrarCompilacao();
          });
          return item2.raiz;
        }));
        if (!chaves.length) tipos.append(msg("warn", "Nenhum formato individual est\xE1 dispon\xEDvel nesta turma."));
        mostrarCompilacao();
      } catch {
        tipos.replaceChildren(
          msg("err", "N\xE3o foi poss\xEDvel carregar os formatos dispon\xEDveis."),
          btn("Tentar novamente", () => {
            void carregarFormatos();
          })
        );
      } finally {
        carregandoFormatos = false;
      }
    }
    function sincronizarZip() {
      mostrarCompilacao();
      const bloqueado = zipCarregando || !!zipFalha;
      zipAtivo.input.checked = zipHabilitado;
      zipAtivo.input.disabled = bloqueado;
      const aviso = zipFalha ? msg("err", h("div", { class: "col" }, zipFalha, btn("Tentar novamente", () => {
        void carregarZipPerfil();
      }))) : zipCarregando ? msg("info", "Carregando configura\xE7\xE3o do projeto ZIP\u2026") : null;
      zipAviso.replaceChildren(...aviso ? [aviso] : []);
      const python = zipLinguagem === "py";
      zipCampos.hidden = bloqueado || !zipHabilitado;
      zipLang.sel.disabled = zipCampos.hidden;
      zipPontoCampo.hidden = !python;
      zipPonto.disabled = zipCampos.hidden || !python;
      zipPontoDica.textContent = "Informe o caminho relativo do arquivo Python que inicia o programa.";
    }
    function definirZip(v) {
      zipHabilitado = v;
      sincronizarZip();
      guardarRascunho();
    }
    async function carregarZipPerfil() {
      zipCarregando = true;
      zipFalha = "";
      sincronizarZip();
      try {
        const perfil = await getZipProfile(Number(e.id));
        zipExistente = true;
        if (!zipRascunho) {
          if (!ZIP_LANGUAGES.some((item2) => item2.value === perfil.language)) throw new Error("Linguagem do perfil ZIP n\xE3o suportada.");
          zipHabilitado = true;
          zipLinguagem = perfil.language;
          zipPontoEntrada = perfil.entry_point ?? "";
          zipLang.sel.value = zipLinguagem;
          zipPonto.value = zipPontoEntrada;
        }
      } catch (error) {
        if (httpStatus(error) !== 404) zipFalha = "N\xE3o foi poss\xEDvel carregar a configura\xE7\xE3o do projeto ZIP.";
      } finally {
        zipCarregando = false;
        sincronizarZip();
      }
    }
    void carregarFormatos();
    sincronizarZip();
    if (!novo) void carregarZipPerfil();
    const temporarios = novo ? draftAttachments(chave) : null;
    const material = temporarios ? gerenciadorAnexos({
      nome: "Arquivos de apoio do rascunho",
      descricao: "o rascunho",
      rascunho: true,
      listar: async () => (await temporarios.list()).map(({ id, file }) => ({ id, path: file.name })),
      enviar: async (arquivo) => {
        const { id } = await temporarios.add(arquivo);
        return { id, path: arquivo.name };
      },
      baixar: async ({ id }) => {
        const item2 = (await temporarios.list()).find((arquivo) => arquivo.id === id);
        if (!item2) throw new Error("Arquivo indispon\xEDvel no rascunho.");
        const url = URL.createObjectURL(item2.file);
        h("a", { href: url, download: item2.file.name }).click();
        setTimeout(() => URL.revokeObjectURL(url), 1e3);
      },
      excluir: ({ id }) => temporarios.remove(id),
      tamanho: async (id) => (await temporarios.list()).find((item2) => item2.id === id)?.file.size ?? null
    }, "Nenhum arquivo anexado ao rascunho.") : gerenciadorAnexos({
      nome: "Material do professor",
      descricao: "o material do professor",
      listar: () => listarAnexos(Number(e.id)),
      enviar: (arquivo) => enviarAnexo(Number(e.id), arquivo),
      baixar: (item2) => baixarAnexo(Number(e.id), item2.id, item2.path),
      excluir: (item2) => excluirAnexo(Number(e.id), item2.id),
      tamanho: (fileId) => tamanhoAnexo(Number(e.id), fileId)
    }, "Nenhum material publicado ainda.");
    material.recarregar();
    function abrirArquivosDoCaso(c) {
      if (!c.apiId) return;
      const caseId = c.apiId;
      const nome = `Arquivos do caso ${e.casos.indexOf(c) + 1}`;
      const anexos = gerenciadorAnexos({
        nome,
        descricao: "os arquivos do caso",
        listar: async () => (await listarArquivosCaso(Number(e.id), caseId)).filter((item2) => item2.path !== c.entradaNome),
        enviar: (arquivo) => enviarArquivoCaso(Number(e.id), caseId, arquivo),
        baixar: (item2) => baixarArquivoCaso(Number(e.id), caseId, item2.id, item2.path),
        excluir: (item2) => excluirArquivoCaso(Number(e.id), caseId, item2.id),
        tamanho: (fileId) => tamanhoArquivoCaso(Number(e.id), caseId, fileId)
      }, "Nenhum arquivo extra neste caso.");
      dialogo(nome, h("div", { class: "col" }, msg("info", "Arquivos extras que acompanham este caso de teste."), anexos.raiz), (fechar) => btn("Fechar", fechar));
      anexos.recarregar();
    }
    async function carregarCasosDocente() {
      casosCarregando = true;
      casosFalha = "";
      desenharCasos();
      try {
        const carregados = casosManuais(await loadExerciseTeachingCases(base.id, sinalSessao()));
        originais.clear();
        for (const c of carregados) if (c.apiId) originais.add(c.apiId);
        if (!rascunho) e.casos = structuredClone(carregados);
      } catch {
        casosFalha = "N\xE3o foi poss\xEDvel carregar os casos de teste deste exerc\xEDcio.";
      } finally {
        casosCarregando = false;
        desenharCasos();
      }
    }
    if (!novo) void carregarCasosDocente();
    const textoSalvar = criadoId ? "Concluir exerc\xEDcio" : novo ? "Criar exerc\xEDcio" : "Salvar altera\xE7\xF5es";
    const salvar2 = btn(textoSalvar, void 0, { tipo: "primary", type: "submit", cls: "lg" });
    erro2.tabIndex = -1;
    const mostrarErro = (conteudo) => {
      erro2.replaceChildren(conteudo);
      erro2.focus();
    };
    const destino = () => criadoId ? `/exercicio/${criadoId}` : novo ? `/turma/${e.turmaId}` : `/exercicio/${e.id}`;
    const descartar = btn("Descartar rascunho", () => {
      confirmar("Descartar rascunho", criadoId ? "Apaga o rascunho local e os anexos ainda pendentes. O exerc\xEDcio criado permanece na turma." : "Apaga o rascunho e os arquivos anexados neste navegador.", "Descartar", () => {
        if (salvar2.disabled || material.ocupado()) return;
        salvar2.disabled = true;
        material.raiz.inert = true;
        void (async () => {
          try {
            await temporarios?.clear();
            await limparArquivosDosCasos();
            await pacoteTestes.descartarPendente();
            localStorage.removeItem(chave);
            ir(destino());
          } catch {
            mostrarErro(msg("err", "N\xE3o foi poss\xEDvel descartar o rascunho. Tente novamente."));
          } finally {
            salvar2.disabled = false;
            material.raiz.inert = false;
          }
        })();
      }, true);
    }, { ico: "trash", cls: "exercise-editor-discard" });
    async function casePayload(c) {
      const ctest = usaCtest(c);
      const peso = Number.isInteger(c.peso) && c.peso >= 0 && c.peso <= 100 ? c.peso : 1;
      const vis = visibilidadeDoCaso(c);
      const payload = {
        input_type: ctest ? 1 : c.entradaTipo ?? 1,
        output_type: ctest ? 1 : c.saidaTipo ?? 1,
        seconds: Math.max(1, Math.round(c.tempoS)),
        weight: peso,
        show_input: vis.mostrarEntrada,
        show_expected_output: vis.mostrarEsperado,
        show_user_output: vis.mostrarObtido,
        abs_error: !ctest && c.saidaTipo === 2 ? 0 : null
      };
      const fileBase64 = async (key, fallback) => {
        const [pending] = await draftAttachments(key).list();
        if (!pending) {
          if (fallback !== void 0) return fallback;
          throw new Error("Selecione os arquivos de entrada e sa\xEDda de texto dos casos.");
        }
        if (pending.file.size > 1e6) throw new Error(`O arquivo \u201C${pending.file.name}\u201D excede 1 MB.`);
        const bytes = new Uint8Array(await pending.file.arrayBuffer());
        if (!new TextDecoder("utf-8", { fatal: true }).decode(bytes)) {
        }
        let binary = "";
        for (let offset = 0; offset < bytes.length; offset += 32768) {
          binary += String.fromCharCode(...bytes.subarray(offset, offset + 32768));
        }
        return btoa(binary);
      };
      let inputBytes = 0;
      let outputBytes = 0;
      if (ctest) {
        payload.input = "";
        payload.output = "";
      } else if (c.entradaTipo === 2) {
        if (!c.entradaNome || !/^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$/.test(c.entradaNome)) {
          throw new Error(`Informe um nome simples para o arquivo de entrada do caso ${e.casos.indexOf(c) + 1}.`);
        }
        payload.input_filename = c.entradaNome;
        const encoded = await fileBase64(`${chave}:caso:${c.id}:entrada`, c.entradaBase64);
        inputBytes = atob(encoded).length;
        payload.input_base64 = encoded;
      } else {
        payload.input = c.entrada;
        inputBytes = new TextEncoder().encode(c.entrada).length;
      }
      if (ctest) {
      } else if (c.saidaTipo === 4) {
        if (!c.saidaNome || !/^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$/.test(c.saidaNome)) {
          throw new Error(`Informe um nome simples para o arquivo de sa\xEDda do caso ${e.casos.indexOf(c) + 1}.`);
        }
        payload.output_filename = c.saidaNome;
        const encoded = await fileBase64(`${chave}:caso:${c.id}:saida`, c.saidaBase64);
        outputBytes = atob(encoded).length;
        payload.output_base64 = encoded;
      } else if (c.saidaTipo === 3) {
        payload.output_base64 = c.saidaBase64;
        outputBytes = c.saidaBase64 ? atob(c.saidaBase64).length : 0;
      } else {
        payload.output = c.saida;
        outputBytes = new TextEncoder().encode(c.saida).length;
      }
      if (inputBytes + outputBytes > 1e6) {
        throw new Error(`A entrada e a sa\xEDda do caso ${e.casos.indexOf(c) + 1} devem somar at\xE9 1 MB.`);
      }
      return payload;
    }
    async function limparArquivosDosCasos() {
      await Promise.all(e.casos.flatMap((c) => [
        draftAttachments(`${chave}:caso:${c.id}:entrada`).clear(),
        draftAttachments(`${chave}:caso:${c.id}:saida`).clear(),
        draftAttachments(ctestKey(c)).clear()
      ]));
    }
    const salvarTudo = (ev) => {
      ev.preventDefault();
      if (salvar2.disabled) return;
      const problemas = [];
      if (material.ocupado()) problemas.push("Aguarde a opera\xE7\xE3o com os arquivos de apoio terminar.");
      if (!titulo.input.value.trim()) problemas.push("Informe um t\xEDtulo.");
      if (!abre.value || !prazo.value || new Date(prazo.value) <= new Date(abre.value)) problemas.push("O prazo precisa ser depois da abertura.");
      const limiteInterpretado = interpretarLimiteSubmissoes(limiteSub.input.value);
      if (!limiteInterpretado.ok) problemas.push(limiteInterpretado.erro);
      if (!formatos) problemas.push("Aguarde o carregamento dos formatos dispon\xEDveis.");
      else if (!e.tipos.length) problemas.push("Escolha pelo menos um formato de arquivo individual.");
      if (zipCarregando || zipFalha) problemas.push("A configura\xE7\xE3o ZIP precisa ser carregada antes de salvar.");
      if (zipHabilitado && zipLinguagem === "py") {
        const problema = zipEntryPointError(zipPontoEntrada);
        if (problema) problemas.push(problema);
      }
      if (!revisaoPronta) problemas.push("Carregue a configura\xE7\xE3o da busca antes de salvar.");
      if (revisao.patterns.length > 20 || revisao.patterns.some((pattern) => [...pattern].length > 200)) {
        problemas.push("Informe at\xE9 20 padr\xF5es exatos, com at\xE9 200 caracteres por linha.");
      }
      if (!e.casos.length && !pacoteTestes.temPacote()) problemas.push("Adicione pelo menos um caso de teste ou um pacote de testes.");
      if (casosCarregando || casosFalha) problemas.push("Os casos de teste precisam ser carregados antes de salvar.");
      if (pacoteTestes.temPacote() && !e.tipos.some((tipo) => extensao2(tipo) === "cpp")) {
        problemas.push("O pacote de testes exige que o exerc\xEDcio aceite arquivos C++.");
      }
      if (e.casos.some(usaCtest) && !e.tipos.some((tipo) => extensao2(tipo) === "cpp")) {
        problemas.push("GoogleTest / CTest exige que o exerc\xEDcio aceite arquivos C++.");
      }
      for (const [index, c] of e.casos.entries()) {
        if (c.apiId && !c.ctestSuiteLoaded && !c.ctestSuiteLoadFailed) {
          problemas.push(`Aguarde a verifica\xE7\xE3o do pacote do caso ${index + 1}.`);
        }
        if (c.ctestSuiteLoadFailed) problemas.push(`N\xE3o foi poss\xEDvel verificar o pacote CTest do caso ${index + 1}.`);
        if (!usaCtest(c)) {
          if (c.entradaTipo === 2 && !c.entradaNome) problemas.push(`Selecione o arquivo de entrada do caso ${index + 1}.`);
          if (c.saidaTipo === 4 && !c.saidaNome) problemas.push(`Selecione o arquivo de sa\xEDda esperada do caso ${index + 1}.`);
        }
      }
      if (problemas.length) {
        mostrarErro(msg("err", h("ul", { style: "margin:0;padding-left:18px" }, problemas.map((p) => h("li", null, p)))));
        return;
      }
      erro2.replaceChildren();
      salvar2.disabled = true;
      salvar2.textContent = "Salvando\u2026";
      material.raiz.inert = true;
      e.titulo = titulo.input.value.trim();
      e.descricao = desc.value;
      e.abre = new Date(abre.value).toISOString();
      e.prazo = new Date(prazo.value).toISOString();
      e.limiteSubmissoes = limiteInterpretado.ok ? limiteInterpretado.valor : null;
      void (async () => {
        try {
          const anexosPendentes = await temporarios?.list() ?? [];
          for (const [index, c] of e.casos.entries()) {
            if (!usaCtest(c)) continue;
            const pacotePendente = await hasPendingCtest(c);
            if (!pacotePendente && !c.ctestSuite) {
              throw new Error(`Selecione o pacote CMake/CTest do caso ${index + 1} antes de salvar.`);
            }
          }
          const allowed = e.tipos.flatMap((tipo) => {
            const found = formatos?.find((item2) => extensao2(item2.extension) === extensao2(tipo));
            return found ? [found.id] : [];
          });
          if (!allowed.length) throw new Error("Nenhum formato selecionado est\xE1 dispon\xEDvel na instala\xE7\xE3o.");
          const saved = await saveExercise(novo ? criadoId ?? null : Number(e.id), Number(e.turmaId), {
            title: e.titulo,
            description: e.descricao,
            open_date: e.abre,
            deadline: e.prazo,
            markdown: true,
            allowed_files: allowed,
            max_submissions: e.limiteSubmissoes ?? null
          });
          const exerciseId = saved.id;
          if (novo) {
            criadoId = exerciseId;
            guardarRascunho();
          }
          if (zipHabilitado) {
            await saveZipProfile(exerciseId, {
              language: zipLinguagem,
              entry_point: zipLinguagem === "py" ? zipPontoEntrada.trim() : ""
            });
          } else if (zipExistente) {
            try {
              await deleteZipProfile(exerciseId);
            } catch (error) {
              if (httpStatus(error) !== 404) throw error;
            }
          }
          const existing = /* @__PURE__ */ new Set();
          for (const c of e.casos) {
            const values = await casePayload(c);
            if (c.apiId) {
              await updateCase(exerciseId, c.apiId, values);
              existing.add(c.apiId);
            }
          }
          const novas = e.casos.filter((c) => !c.apiId);
          for (const c of novas) {
            const [createdId] = await createCases(exerciseId, [await casePayload(c)]);
            if (!createdId) throw new Error("A API n\xE3o retornou o identificador do caso criado.");
            c.apiId = createdId;
            existing.add(createdId);
            originais.add(createdId);
            if (novo) guardarRascunho();
          }
          for (const c of e.casos) {
            if (!c.apiId) continue;
            const arquivos = draftAttachments(ctestKey(c));
            const [pendente] = await arquivos.list();
            if (usaCtest(c) && pendente) {
              await enviarPacoteCtest(exerciseId, c.apiId, pendente.file);
              await arquivos.remove(pendente.id);
              c.ctestSuite = { filename: "ctest-suite.zip", size_bytes: pendente.file.size };
              c.ctestSuiteLoaded = true;
            } else if (!usaCtest(c) && c.ctestSuite) {
              await excluirPacoteCtest(exerciseId, c.apiId);
              c.ctestSuite = null;
              c.ctestSuiteLoaded = true;
              ctestCaseIds.delete(c.id);
            }
          }
          for (const old of originais) if (!existing.has(old)) await deleteCase(exerciseId, old);
          await pacoteTestes.enviarPendente(exerciseId);
          await limparArquivosDosCasos();
          for (const { id, file } of anexosPendentes) {
            try {
              await enviarAnexo(exerciseId, file);
              await temporarios?.remove(id);
            } catch (error) {
              const detalhe = error instanceof Error ? error.message : "Tente novamente.";
              throw new Error(`Falha ao publicar \u201C${file.name}\u201D. ${detalhe}`);
            }
          }
          await savePromptReview(exerciseId, revisao);
          try {
            localStorage.removeItem(chave);
          } catch {
          }
          await hydrateReal();
          toast("Exerc\xEDcio salvo");
          ir(`/exercicio/${exerciseId}`);
        } catch (error) {
          mostrarErro(msg("err", error instanceof Error ? error.message : "Falha ao salvar o exerc\xEDcio."));
          if (criadoId) material.recarregar();
        } finally {
          salvar2.disabled = false;
          salvar2.textContent = criadoId ? "Concluir exerc\xEDcio" : textoSalvar;
          material.raiz.inert = false;
        }
      })();
    };
    const corpo = h(
      "form",
      { class: "col exercise-editor", onsubmit: salvarTudo, oninput: () => queueMicrotask(guardarRascunho), onchange: () => queueMicrotask(guardarRascunho), novalidate: true },
      erro2,
      rascunho ? msg("info", "Rascunho local recuperado.") : null,
      h(
        "div",
        { class: "exercise-editor-grid" },
        h(
          "div",
          { class: "col" },
          card("Geral", h(
            "div",
            { class: "col" },
            titulo.raiz,
            h("div", { class: "field" }, h("label", { for: "desc" }, "Descri\xE7\xE3o (Markdown)"), desc, h("div", { class: "row" }, btn("Visualizar", () => {
              previa.classList.toggle("hide");
              previa.replaceChildren(markdown(desc.value));
            }, { ico: "search" }), h("span", { class: "hint" }, "Aceita **negrito**, `c\xF3digo`, listas com \u201C- \u201D e blocos com ```.")), previa),
            h(
              "div",
              { class: "exercise-editor-dates" },
              h("div", { class: "field" }, h("label", { for: abre.id }, "Abre em"), abre),
              h("div", { class: "field" }, h("label", { for: prazo.id }, "Prazo"), prazo)
            )
          )),
          card("Envio dos alunos", h(
            "div",
            { class: "col" },
            h("fieldset", { class: "exercise-editor-formats" }, h("legend", null, "Formatos de arquivo individual"), tipos),
            limiteSub.raiz,
            zipAtivo.raiz,
            zipAviso,
            zipCampos
          )),
          card("Arquivos de apoio para os alunos", h(
            "div",
            { class: "col" },
            novo ? h("p", { class: "hint" }, "Os arquivos ficam neste navegador com o rascunho e s\xE3o enviados ao criar o exerc\xEDcio.") : null,
            material.raiz
          )),
          card("Pacote de testes (GoogleTest)", pacoteTestes.raiz),
          card("Casos de teste", h(
            "div",
            { class: "col" },
            avisoCtest,
            tabelaCasos,
            h("div", { class: "row" }, btn("Adicionar caso", () => {
              e.casos.push({ id: `${e.id}c${Date.now()}`, entrada: "", saida: "", tempoS: 3, peso: 1, visivel: false });
              desenharCasos();
              guardarRascunho();
            }, { ico: "plus" }), zip, btn("Importar casos (.zip)\u2026", () => zip.click(), { ico: "upload" }), btn("Remover todos", () => confirmar("Remover todos os casos", "Apaga todos os casos de teste deste exerc\xEDcio.", "Remover", () => {
              e.casos = [];
              ctestCaseIds.clear();
              desenharCasos();
              guardarRascunho();
            }, true), { tipo: "danger", ico: "trash" }))
          ))
        ),
        h(
          "aside",
          { class: "col", "aria-label": "Revis\xE3o do exerc\xEDcio" },
          card("Marcadores no c\xF3digo entregue", h(
            "div",
            { class: "col" },
            opcaoDeteccao.raiz,
            statusRevisao,
            campoPadroes
          )),
          avisoCompilacao
        )
      ),
      h(
        "footer",
        { class: "exercise-editor-actions" },
        novo ? descartar : null,
        h(
          "div",
          { class: "exercise-editor-submit-actions" },
          btn(novo ? "Voltar" : "Cancelar", () => ir(destino())),
          salvar2
        )
      )
    );
    return { titulo: novo ? "Novo exerc\xEDcio" : `Editar \u2014 ${e.titulo}`, sub: `${t.codigo} \xB7 ${t.periodo}`, lateral: { tipo: "turma", turmaId: e.turmaId }, corpo };
  }
  var negado = () => ({ titulo: "Sem acesso", corpo: h("div", { class: "card empty" }, "S\xF3 professores da turma podem editar exerc\xEDcios.") });
  rota("/exercicio/:id/editar", (p) => {
    const ex2 = exercicio(p["id"] ?? "");
    return ex2 && gerencia(ex2.turmaId) ? formulario(ex2, false) : negado();
  });
  rota("/turma/:id/exercicio/novo", (p) => {
    const id = p["id"] ?? "";
    if (!turma(id) || !gerencia(id)) return negado();
    const fim = new Date(AGORA.getTime() + 14 * 864e5);
    const base = { id: `e${estado.exercicios.length + 1}`, turmaId: id, titulo: "", descricao: "Explique o problema aqui.\n\n## Entrada\n\n## Sa\xEDda\n", abre: AGORA.toISOString(), prazo: fim.toISOString(), linguagem: "C", tipos: [".c", ".h"], multiplos: true, maxMB: 1, casosAbertos: true, arquivosProfessor: [], casos: [{ id: "novo1", entrada: "", saida: "", tempoS: 3, peso: 1, visivel: true }] };
    return formulario(base, true);
  });

  // src/pages/submissao.ts
  function revisaoDaEntrega(id) {
    const area = h("div");
    const carregar7 = () => {
      void reviewSubmission(id).then(({ alerts, partial }) => {
        const avisos = alerts.map(({ matches }) => h("li", null, matches === 1 ? "1 arquivo cont\xE9m um marcador cadastrado" : `${matches} arquivos cont\xEAm marcadores cadastrados`));
        area.replaceChildren(...avisos.length || partial ? [
          card("Marcadores no c\xF3digo entregue", h(
            "div",
            { class: "col" },
            avisos.length ? msg("warn", h("ul", null, avisos)) : null,
            partial ? msg("info", "A revis\xE3o cobriu apenas o conte\xFAdo textual que p\xF4de ser lido dentro dos limites.") : null
          ))
        ] : []);
      }).catch(() => {
        area.replaceChildren(msg("err", h(
          "div",
          { class: "col" },
          "N\xE3o foi poss\xEDvel revisar a entrega.",
          btn("Tentar novamente", carregar7)
        )));
      });
    };
    carregar7();
    ouvir(window, "rc:submissao", (event) => {
      if (event.detail === id) carregar7();
    });
    return area;
  }
  function botaoBaixarEntrega(id) {
    const botao = btn("Baixar entrega", () => {
      botao.disabled = true;
      void apiDownload(`/submissions/${id}/file`, `entrega-${id}.zip`).catch((error) => toast(error instanceof Error && error.message ? error.message : "Falha ao baixar o arquivo da entrega.")).finally(() => {
        botao.disabled = false;
      });
    }, { ico: "download", titulo: `Baixar o arquivo original da entrega #${id}` });
    return botao;
  }
  async function aceitaNotaManual(exercicioId) {
    try {
      const dados = await api(`/exercises/${exercicioId}`);
      return dados.type === 1;
    } catch {
      return false;
    }
  }
  function cartaoNotaManual(s) {
    const nota2 = campo({
      id: `nota-manual-${s.id}`,
      rotulo: "Nota (0 a 10)",
      tipo: "number",
      valor: String(s.nota),
      dica: "Nota de 0 a 10, com passo de 0,1."
    });
    nota2.input.min = "0";
    nota2.input.max = "10";
    nota2.input.step = "0.1";
    nota2.input.setAttribute("inputmode", "decimal");
    const erro2 = h("div");
    let salvando = false;
    const salvar2 = btn("Salvar nota", void 0, { tipo: "primary", type: "submit" });
    return card("Nota manual", h("form", { class: "col", novalidate: true, onsubmit: (ev) => {
      ev.preventDefault();
      if (salvando) return;
      const valor = Number(nota2.input.value.trim().replace(",", "."));
      if (!nota2.input.value.trim() || !Number.isFinite(valor) || valor < 0 || valor > 10) {
        erro2.replaceChildren(msg("err", "Informe uma nota entre 0 e 10."));
        nota2.input.focus();
        return;
      }
      erro2.replaceChildren();
      salvando = true;
      salvar2.disabled = true;
      salvar2.textContent = "Salvando\u2026";
      void api(`/submissions/${s.id}/teaching/grade`, {
        method: "PATCH",
        body: JSON.stringify({ score: valor })
      }).then(async () => {
        toast("Nota salva.");
        await hydrateReal();
        atualizar();
      }).catch((error) => {
        const texto2 = error instanceof Error && error.message ? error.message : "Falha ao salvar a nota.";
        erro2.replaceChildren(msg("err", texto2));
        toast(texto2);
        salvando = false;
        salvar2.disabled = false;
        salvar2.textContent = "Salvar nota";
      });
    } }, nota2.raiz, erro2, salvar2));
  }
  function esqueletoEnvio(titulo, rotulo2) {
    return card(titulo, esqueleto(rotulo2, h(
      "div",
      { class: "col" },
      esqueletoTexto(3),
      esqueletoTabela(3, 3)
    )));
  }
  rota("/submissao/:id", (p) => {
    const id = Number(p["id"]);
    const s = submissao(id);
    const ex2 = s ? exercicio(s.exercicioId) : void 0;
    const u = usuarioAtual();
    const pode = s && ex2 && (s.alunoId === u.id || u.tipo === "admin" || papelEm(ex2.turmaId) === "professor" || papelEm(ex2.turmaId) === "monitor");
    if (!s) {
      const area = h("div");
      void carregarSecao({
        chave: `submissao:${id}`,
        signal: sinalSessao(),
        buscar: (signal) => loadSubmissionById(id, signal),
        aoCarregar: () => {
          area.replaceChildren(esqueletoEnvio("Envio", "Carregando envio\u2026"));
        },
        desenhar: (carregada) => {
          if (carregada) atualizar();
          else area.replaceChildren(h("div", { class: "card empty" }, "Este envio n\xE3o existe ou voc\xEA n\xE3o tem acesso."));
        },
        aoErro: (mensagem, tentarNovamente) => {
          area.replaceChildren(msg("err", h("div", { class: "col" }, mensagem, btn("Tentar novamente", tentarNovamente))));
        },
        erroPadrao: "N\xE3o foi poss\xEDvel carregar este envio."
      });
      return { titulo: `Envio #${id}`, corpo: area };
    }
    if (!ex2 || !pode) return { titulo: "Envio n\xE3o encontrado", corpo: h("div", { class: "card empty" }, "Este envio n\xE3o existe ou voc\xEA n\xE3o tem acesso.") };
    const autor = usuario(s.alunoId);
    const revisao = ajuda(ex2.turmaId) || u.tipo === "admin" ? revisaoDaEntrega(s.id) : null;
    const resultado = h("div", null, painelResultado(ex2, s, "Resultado"));
    ouvir(window, "rc:submissao", (ev) => {
      if (ev.detail === s.id) resultado.replaceChildren(painelResultado(ex2, s, "Resultado"));
    });
    const comentario = h("textarea", { id: "comentario-envio", class: "input", rows: "4" });
    const podeComentar = ["professor", "monitor"].includes(papelEm(ex2.turmaId) ?? "");
    const comentarios = card("Feedback da equipe", h(
      "div",
      { class: "col" },
      s.comentarios?.length ? s.comentarios.map((c) => h("div", null, h("strong", null, c.autor), h("p", null, c.texto))) : h("p", { class: "muted" }, "Ainda n\xE3o h\xE1 coment\xE1rios."),
      podeComentar ? h("form", { class: "col", onsubmit: (ev) => {
        ev.preventDefault();
        const texto2 = comentario.value.trim();
        if (!texto2) return;
        void addComment(s.id, texto2).then(async () => {
          await hydrateReal();
          atualizar();
        }).catch((error) => toast(error instanceof Error ? error.message : "Falha ao publicar."));
      } }, h("label", { for: comentario.id }, "Novo coment\xE1rio"), comentario, btn("Publicar coment\xE1rio", void 0, { type: "submit", tipo: "primary" })) : null
    ));
    const arquivos = card("Arquivos enviados", tabela(
      [{ rotulo: "Arquivo", cls: "c" }, { rotulo: "Tamanho", cls: "c-md", align: "right" }],
      s.arquivos.map((a) => h("div", { class: "t-row" }, celula("c mono", `${a.nome}${a.nome === s.principal ? "  (principal)" : ""}`), celula("c-md small muted", kb(a.tamanhoKB), "right")))
    ), botaoBaixarEntrega(s.id), false);
    const notaManual = h("div");
    if (gerencia(ex2.turmaId) && s.etapa === "concluida") {
      void aceitaNotaManual(ex2.id).then((manual) => {
        if (manual) notaManual.replaceChildren(cartaoNotaManual(s));
      });
    }
    return {
      titulo: `Envio #${s.id}`,
      sub: `${ex2.titulo} \xB7 ${autor?.nome ?? ""} \xB7 ${dataHora(s.quando)}`,
      lateral: { tipo: "turma", turmaId: ex2.turmaId },
      acoes: [botaoBaixarEntrega(s.id), gerencia(ex2.turmaId) && s.etapa === "concluida" ? btn("Reprocessar", () => confirmar("Reprocessar envio", "A corre\xE7\xE3o vai executar novamente.", "Reprocessar", () => {
        void requeueSubmission(s.id).then(async () => {
          await hydrateReal();
          atualizar();
        }).catch((error) => toast(error instanceof Error ? error.message : "Falha ao reprocessar."));
      })) : null, linkBtn("Comparar todos os casos", `#/submissao/${s.id}/comparar`), linkBtn("Voltar ao exerc\xEDcio", `#/exercicio/${ex2.id}`)],
      corpo: h(
        "div",
        { class: "two-col" },
        h("div", { class: "main col" }, resultado, comentarios),
        h("div", { class: "side" }, arquivos, revisao, notaManual)
      )
    };
  });
  function comparacaoCaso(r) {
    const mostraEntrada = r.mostrarEntrada !== false && r.entrada != null;
    const mostraEsperado = r.mostrarEsperado !== false && r.esperado != null;
    const mostraObtido = r.mostrarObtido !== false && r.obtido != null;
    const corpo = [
      h(
        "div",
        { class: "row", style: "display:flex;flex-wrap:wrap;gap:8px;align-items:center" },
        h("strong", null, r.grupo ?? `Caso ${r.n}`),
        r.ok ? pill("Aceito", "ok", true) : pill(`Rejeitado \xB7 ${r.motivo ?? "Incorreto"}`, "err", true),
        h("span", { class: "muted small" }, `${r.tempoS.toFixed(2).replace(".", ",")} s \xB7 ${r.memMB.toFixed(1).replace(".", ",")} MB`)
      )
    ];
    if (mostraEntrada) {
      corpo.push(h("div", null, h("div", { class: "small muted" }, "Entrada"), h("pre", { class: "code" }, r.entrada ?? "")));
    }
    const saidaNaoArmazenada = r.ok && (r.obtido == null || r.obtido === "");
    if (mostraEsperado && mostraObtido && !saidaNaoArmazenada) {
      corpo.push(painelDiff(r.esperado ?? "", r.obtido ?? ""));
    } else if (saidaNaoArmazenada) {
      if (mostraEsperado) corpo.push(h("div", null, h("div", { class: "small muted" }, "Esperado"), h("pre", { class: "code" }, r.esperado ?? "")));
      corpo.push(msg("info", "Caso aceito: a sa\xEDda do aluno \xE9 igual \xE0 esperada. O motor n\xE3o guarda uma c\xF3pia separada da sa\xEDda dos casos corretos."));
    } else {
      if (mostraEsperado) corpo.push(h("div", null, h("div", { class: "small muted" }, "Esperado"), h("pre", { class: "code" }, r.esperado ?? "")));
      if (mostraObtido) corpo.push(h("div", null, h("div", { class: "small muted" }, "Obtido"), h("pre", { class: "code" }, r.obtido ?? "")));
      if (!mostraEsperado && !mostraObtido) {
        corpo.push(r.mostrarEsperado === false || r.mostrarObtido === false ? msg("info", "O professor optou por n\xE3o revelar as sa\xEDdas deste caso.") : msg("warn", "As sa\xEDdas deste caso n\xE3o est\xE3o dispon\xEDveis para compara\xE7\xE3o."));
      } else {
        if (r.mostrarEsperado === false) corpo.push(msg("info", "A sa\xEDda esperada n\xE3o foi revelada neste caso."));
        if (r.mostrarObtido === false) corpo.push(msg("info", "A sa\xEDda do aluno n\xE3o foi revelada neste caso."));
      }
    }
    if (!mostraEntrada && r.mostrarEntrada === false) {
      corpo.push(msg("info", "A entrada deste caso tamb\xE9m n\xE3o foi revelada."));
    }
    return h("section", { class: "card" }, h("div", { class: "card-pad col" }, corpo));
  }
  rota("/submissao/:id/comparar", (p) => {
    const id = Number(p["id"]);
    const s = submissao(id);
    const ex2 = s ? exercicio(s.exercicioId) : void 0;
    const u = usuarioAtual();
    const pode = s && ex2 && (s.alunoId === u.id || u.tipo === "admin" || papelEm(ex2.turmaId) === "professor" || papelEm(ex2.turmaId) === "monitor");
    if (!s) {
      const area = h("div");
      void carregarSecao({
        chave: `submissao:${id}`,
        signal: sinalSessao(),
        buscar: (signal) => loadSubmissionById(id, signal),
        aoCarregar: () => {
          area.replaceChildren(esqueletoEnvio("Compara\xE7\xE3o de casos", "Carregando casos\u2026"));
        },
        desenhar: (carregada) => {
          if (carregada) atualizar();
          else area.replaceChildren(h("div", { class: "card empty" }, "Este envio n\xE3o existe ou voc\xEA n\xE3o tem acesso."));
        },
        aoErro: (mensagem, tentarNovamente) => {
          area.replaceChildren(msg("err", h("div", { class: "col" }, mensagem, btn("Tentar novamente", tentarNovamente))));
        },
        erroPadrao: "N\xE3o foi poss\xEDvel carregar os casos deste envio."
      });
      return { titulo: `Comparar casos \xB7 Envio #${id}`, corpo: area };
    }
    if (!ex2 || !pode) return { titulo: "Envio n\xE3o encontrado", corpo: h("div", { class: "card empty" }, "Este envio n\xE3o existe ou voc\xEA n\xE3o tem acesso.") };
    const autor = usuario(s.alunoId);
    const casos = [...s.resultados].sort((a, b) => a.n - b.n);
    const acertos = casos.filter((r) => r.ok).length;
    return {
      titulo: `Comparar casos \xB7 Envio #${s.id}`,
      sub: `${ex2.titulo} \xB7 ${autor?.nome ?? ""} \xB7 ${acertos} de ${casos.length} casos corretos`,
      lateral: { tipo: "turma", turmaId: ex2.turmaId },
      acoes: [linkBtn("Voltar ao envio", `#/submissao/${s.id}`), linkBtn("Voltar ao exerc\xEDcio", `#/exercicio/${ex2.id}`)],
      corpo: h(
        "div",
        { class: "col" },
        ajuda(ex2.turmaId) ? msg("info", "Como professor, monitor ou administrador, voc\xEA v\xEA todos os casos, inclusive os que n\xE3o s\xE3o revelados aos alunos.") : msg("info", "A API libera a entrada e as sa\xEDdas apenas dos casos que o professor escolheu revelar."),
        casos.length ? h("div", { class: "col" }, casos.map(comparacaoCaso)) : card("Casos corrigidos", "Nenhum caso foi executado nesta entrega.", null)
      )
    };
  });

  // src/layout.ts
  var atual = (href) => caminho() === href.replace(/^#/, "") ? "page" : void 0;
  var comecaCom = (href) => caminho().startsWith(href.replace(/^#/, "")) ? "page" : void 0;
  function item(rotulo2, href, ico, ativo) {
    return h("a", { href, "aria-current": ativo }, icon(ico), rotulo2);
  }
  function gaveta(l) {
    const itens = [];
    if (l.tipo === "turma") {
      const t = turma(l.turmaId);
      const base = `#/turma/${l.turmaId}`;
      itens.push(
        h("a", { href: "#/turmas" }, icon("back", 14), "Todas as turmas"),
        h("hr"),
        h("div", { class: "drawer-title" }, t ? `${t.codigo} \xB7 ${t.periodo}` : "Turma"),
        item("Exerc\xEDcios", base, "file", atual(base)),
        item("Listas", `${base}/listas`, "book", atual(`${base}/listas`))
      );
      if (ajuda(l.turmaId)) itens.push(item("Progresso", `${base}/progresso`, "chart", atual(`${base}/progresso`)));
      itens.push(item(gerencia(l.turmaId) || ajuda(l.turmaId) ? "Notas da turma" : "Minhas notas", `${base}/notas`, "chart", atual(`${base}/notas`)));
      if (ajuda(l.turmaId)) itens.push(item("Participantes", `${base}/participantes`, "users", atual(`${base}/participantes`)));
      if (gerencia(l.turmaId)) itens.push(
        item("Hist\xF3rico", `${base}/historico`, "chart", atual(`${base}/historico`)),
        item("Estat\xEDsticas", `${base}/estatisticas`, "chart", atual(`${base}/estatisticas`)),
        item("Arquivados", `${base}/arquivados`, "book", atual(`${base}/arquivados`)),
        item("Configura\xE7\xF5es", `${base}/config`, "settings", atual(`${base}/config`))
      );
    } else if (l.tipo === "admin") {
      itens.push(h("div", { class: "drawer-title" }, "Administra\xE7\xE3o"));
      if (usuarioAtual()?.tipo === "admin") {
        itens.push(
          item("Vis\xE3o geral", "#/admin", "home", atual("/admin")),
          item("Contas", "#/admin/usuarios", "users", atual("/admin/usuarios")),
          item("Atividade", "#/admin/atividade", "clock", atual("/admin/atividade")),
          item("Institui\xE7\xF5es", "#/admin/instituicoes", "shield", atual("/admin/instituicoes")),
          item("Disciplinas", "#/admin/disciplinas", "book", atual("/admin/disciplinas")),
          item("Opera\xE7\xE3o", "#/admin/operacao", "chart", atual("/admin/operacao")),
          item("E-mail (SMTP)", "#/admin/smtp", "settings", atual("/admin/smtp")),
          item("Linguagens", "#/admin/linguagens", "file", atual("/admin/linguagens")),
          item("Estat\xEDsticas hist\xF3ricas", "#/admin/estatisticas", "chart", atual("/admin/estatisticas")),
          item("FAQ", "#/admin/faq", "help", atual("/admin/faq")),
          item("Tickets", "#/admin/tickets", "help", atual("/admin/tickets")),
          item("Avisos", "#/admin/avisos", "alert", atual("/admin/avisos"))
        );
      }
    } else {
      itens.push(
        item("In\xEDcio", "#/", "home", atual("/")),
        item("Todas as turmas", "#/turmas", "book", atual("/turmas")),
        h("hr"),
        h("div", { class: "drawer-title" }, "Minhas turmas"),
        turmasDoUsuario().map((t) => item(`${t.codigo} \xB7 ${t.periodo}`, `#/turma/${t.id}`, "book", comecaCom(`/turma/${t.id}`))),
        h("hr"),
        item("Biblioteca", "#/biblioteca", "book", atual("/biblioteca")),
        item("Suporte", "#/suporte", "help", atual("/suporte")),
        item("FAQ", "#/faq", "help", atual("/faq"))
      );
      if (usuarioAtual()?.tipo === "admin") {
        itens.push(
          h("hr"),
          h("div", { class: "drawer-title" }, "Administra\xE7\xE3o"),
          item("Administra\xE7\xE3o", "#/admin", "shield", comecaCom("/admin"))
        );
      }
    }
    return h("nav", { id: "navegacao-lateral", class: "drawer", "aria-label": "Navega\xE7\xE3o lateral" }, itens);
  }
  function menuUsuario() {
    const u = usuarioAtual();
    const iniciais = u.nome.split(/[\s@.]+/).filter(Boolean).slice(0, 2).map((p) => p[0]).join("").toUpperCase() || "MR";
    const caixa = h("div", { class: "rel" });
    let aberto3 = null;
    const fechar = () => {
      aberto3?.remove();
      aberto3 = null;
      document.removeEventListener("click", fora);
      document.removeEventListener("keydown", esc);
      gatilho.setAttribute("aria-expanded", "false");
    };
    const fora = (e) => {
      if (!caixa.contains(e.target)) fechar();
    };
    const esc = (e) => {
      if (e.key === "Escape") {
        fechar();
        gatilho.focus();
      }
    };
    const tema = (v, rotulo2) => h("button", { type: "button", role: "menuitemradio", "aria-checked": String(estado.tema === v), onclick: () => {
      definirTema(v);
      fechar();
    } }, rotulo2);
    const gatilho = h("button", {
      type: "button",
      class: "btn flat",
      "aria-haspopup": "menu",
      "aria-expanded": "false",
      "aria-label": `Menu de ${u.email}`,
      onclick: () => {
        if (aberto3) {
          fechar();
          return;
        }
        aberto3 = h(
          "div",
          { class: "menu", role: "menu" },
          h("div", { class: "hd" }, u.email),
          h("button", { type: "button", role: "menuitem", onclick: () => {
            fechar();
            ir("/perfil");
          } }, icon("user"), "Meu perfil"),
          h("div", { class: "sep" }),
          h("div", { class: "hd" }, "Tema"),
          tema("auto", "Autom\xE1tico"),
          tema("claro", "Claro"),
          tema("escuro", "Escuro"),
          h("div", { class: "sep" }),
          h("button", { type: "button", role: "menuitem", onclick: () => {
            fechar();
            void logoutReal().finally(() => {
              estado.usuarioId = null;
              ir("/entrar");
              atualizar();
            });
          } }, icon("logout"), "Sair")
        );
        caixa.appendChild(aberto3);
        gatilho.setAttribute("aria-expanded", "true");
        setTimeout(() => {
          document.addEventListener("click", fora);
          document.addEventListener("keydown", esc);
        }, 0);
      }
    }, h("span", { "aria-hidden": "true", class: "brand-mark", style: "width:26px;height:26px;border-radius:50%" }, iniciais), h("span", { class: "hide-sm" }, u.email));
    caixa.appendChild(gatilho);
    return caixa;
  }
  function montar(p) {
    if (p.isolada) return h("main", { id: "conteudo", tabindex: "-1" }, p.corpo);
    const u = usuarioAtual();
    const lateral = p.lateral ?? { tipo: "geral" };
    const nav = gaveta(lateral);
    const fundo = h("div", { class: "drawer-backdrop", "aria-hidden": "true" });
    let menuAberto = false;
    const fecharMenu = () => {
      if (!menuAberto) return;
      menuAberto = false;
      nav.classList.remove("open");
      fundo.classList.remove("open");
      botaoMenu.setAttribute("aria-expanded", "false");
      botaoMenu.setAttribute("aria-label", "Abrir menu de navega\xE7\xE3o");
      document.removeEventListener("keydown", escMenu);
    };
    const escMenu = (e) => {
      if (e.key === "Escape") {
        fecharMenu();
        botaoMenu.focus();
      }
    };
    const alternarMenu = () => {
      if (menuAberto) {
        fecharMenu();
        return;
      }
      menuAberto = true;
      nav.classList.add("open");
      fundo.classList.add("open");
      botaoMenu.setAttribute("aria-expanded", "true");
      botaoMenu.setAttribute("aria-label", "Fechar menu de navega\xE7\xE3o");
      document.addEventListener("keydown", escMenu);
    };
    const botaoMenu = h("button", {
      type: "button",
      class: "btn flat drawer-toggle",
      "aria-label": "Abrir menu de navega\xE7\xE3o",
      "aria-expanded": "false",
      "aria-controls": "navegacao-lateral",
      onclick: alternarMenu
    }, icon("menu", 18));
    fundo.addEventListener("click", fecharMenu);
    nav.addEventListener("click", (e) => {
      if (e.target?.closest("a")) fecharMenu();
    });
    return h(
      "div",
      { class: "app" },
      h("a", { href: "#conteudo", class: "skip-link", onclick: (e) => {
        e.preventDefault();
        const alvo = document.getElementById("conteudo");
        if (alvo) alvo.focus();
      } }, "Pular para o conte\xFAdo"),
      h(
        "header",
        { class: "topbar" },
        botaoMenu,
        h(
          "a",
          { href: "#/", class: "brand" },
          h("img", { src: "assets/mecha-runcodes-icon.svg", alt: "", "aria-hidden": "true", class: "brand-logo", width: "28", height: "28" }),
          h("span", { class: "brand-text" }, h("em", null, "mecha"), ".run.codes")
        ),
        h(
          "nav",
          { class: "topnav", "aria-label": "Principal" },
          h("a", { href: "#/", "aria-current": atual("/") }, "In\xEDcio"),
          h("a", { href: "#/turmas", "aria-current": comecaCom("/turma") }, "Turmas"),
          u?.tipo === "admin" ? h("a", { href: "#/admin", "aria-current": comecaCom("/admin") }, "Administra\xE7\xE3o") : null
        ),
        h("span", { class: "spacer" }),
        u ? menuUsuario() : null
      ),
      h(
        "div",
        { class: "shell" },
        fundo,
        nav,
        h(
          "div",
          { class: "content" },
          h("div", { class: "toolbar" }, h("div", { class: "toolbar-title" }, h("h1", { id: "titulo", tabindex: "-1" }, p.titulo), p.sub ? h("div", { class: "sub" }, p.sub) : null), p.acoes),
          p.abas ? h("nav", { class: "tabs", "aria-label": "Se\xE7\xF5es" }, p.abas.map((a) => h("a", { href: a.href, "aria-current": atual(a.href) }, a.rotulo))) : null,
          h("main", { id: "conteudo", tabindex: "-1", class: `page ${p.estreita ? "narrow" : ""}`.trim() }, p.corpo)
        )
      )
    );
  }

  // src/main.ts
  var PUBLICAS = /* @__PURE__ */ new Set(["/entrar", "/cadastro", "/recuperar", "/redefinir"]);
  var SEM_CONTA = /* @__PURE__ */ new Set(["/cadastro"]);
  function desenhar2() {
    mark("route:start");
    document.querySelectorAll("dialog").forEach((d) => d.remove());
    novaSessao();
    const path = caminho();
    const publica = PUBLICAS.has(path) || path.startsWith("/confirmar/");
    const logado = usuarioAtual() !== void 0;
    if (!logado && !publica && path !== "/faq") {
      ir("/entrar");
      return;
    }
    if (logado && publica) {
      ir("/");
      return;
    }
    if (SEM_CONTA.has(path)) {
      ir("/entrar");
      return;
    }
    const r = resolver(path);
    const pagina = r ? r.handler(r.params) : { titulo: "P\xE1gina n\xE3o encontrada", corpo: h("div", { class: "card empty" }, "N\xE3o encontramos esta p\xE1gina.", h("a", { href: "#/" }, "Voltar ao in\xEDcio")) };
    document.title = `${pagina.titulo} \u2014 mecha.run.codes`;
    document.getElementById("app").replaceChildren(montar(pagina));
    const t = document.getElementById("titulo");
    if (t) t.focus({ preventScroll: true });
    window.scrollTo(0, 0);
    mark("route:end");
    measure("route:render", "route:start", "route:end");
  }
  aplicarTema();
  window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", aplicarTema);
  window.addEventListener("hashchange", desenhar2);
  mark("boot:start");
  void (async () => {
    const app = document.getElementById("app");
    app.replaceChildren(h("div", { class: "page" }, esqueleto("Carregando dados do servidor\u2026", h("div", { class: "col" }, h("div", { class: "skeleton skeleton-title" }), h("div", { class: "skeleton skeleton-subtitle" }), esqueletoCards(2), esqueletoTabela(4, 3)))));
    try {
      mark("hydrate:start");
      const hidratado = await hydrateReal({ profundidade: "resumida" });
      mark("hydrate:end");
      measure("hydrate:initial", "hydrate:start", "hydrate:end");
      if (hidratado) {
        if (caminho() === "/entrar") ir("/");
      } else if (caminho() !== "/faq" && !PUBLICAS.has(caminho()) && !caminho().startsWith("/confirmar/")) {
        ir("/entrar");
      }
    } catch (error) {
      app.replaceChildren(h("div", { class: "card empty" }, `N\xE3o foi poss\xEDvel carregar a API: ${error instanceof Error ? error.message : String(error)}`));
      return;
    }
    if (!location.hash) location.hash = usuarioAtual() ? "/" : "/entrar";
    desenhar2();
    mark("boot:end");
    measure("boot:total", "boot:start", "boot:end");
    if (usuarioAtual()) {
      window.setTimeout(() => {
        mark("hydrate:deep:start");
        void hydrateDeepDetails().then(() => {
          mark("hydrate:deep:end");
          measure("hydrate:deep", "hydrate:deep:start", "hydrate:deep:end");
        }).catch(() => {
        });
      }, 0);
    }
  })();
})();
//# sourceMappingURL=app.js.map
