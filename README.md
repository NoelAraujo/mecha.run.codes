<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/mecha-runcodes-horizontal-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="docs/assets/mecha-runcodes-horizontal.svg">
    <img alt="mecha.run.codes" src="docs/assets/mecha-runcodes-horizontal.svg" width="560">
  </picture>
</p>

<p align="center">
  <strong>Uma nova roupagem para o run.codes</strong> — backend moderno em Python/Django, interface renovada, motor de correção isolado, CLI e servidor MCP.
</p>

---

## Por que *mecha*?

O **mecha.run.codes** nasce com o objetivo de dar uma **nova roupagem** ao clássico [run.codes](https://run.codes) (ICMC/USP), preservando o núcleo acadêmico de submissão e correção automática de código enquanto moderniza toda a sua armadura:

- **Nova base web e API**: substitui o stack legado por uma API REST tipada em **Python / Django / DRF** com contrato OpenAPI (`backend/openapi.yaml`) e fila reativa via PostgreSQL `LISTEN/NOTIFY`.
- **Nova interface**: front-end leve em TypeScript com diff visual de saídas (destacando espaços, tabulações e quebras de linha), controle de limite de submissões, pesos reais por caso, controles independentes de visibilidade e fluxos docentes completos.
- **Automação moderna**: cliente de linha de comando (`runcodes`) com login via navegador (PKCE) e tokens pessoais revogáveis, além de servidor **MCP** (`stdio` e Streamable HTTP) para fluxos assistidos por agentes com revisão e aprovação explícita na web.

Assim como o *Mechagodzilla* veste um clássico com uma nova estrutura mecânica, o **mecha.run.codes** mantém a essência do corretor que alunos e professores já conhecem, reconstruído para ser mais rápido, seguro e fácil de evoluir.

---

## Estrutura do repositório

- `backend/` — API REST em Django + DRF + OpenAPI (`backend/openapi.yaml`), PostgreSQL 18, fila com `LISTEN/NOTIFY`, autenticação por sessão ou tokens pessoais revogáveis (`Bearer`), limite de submissões, pesos por caso, fluxos docentes e planos de publicação.
- `mockup-novo-site/` — Interface web em TypeScript/CSS (empacotada em `dist/app.js`) com diff visual de saídas, editor de casos com visibilidade independente, gestão de turma, listas e aprovação de planos.
- `compiler-engine/` — Motor assíncrono de correção em Python que consome a fila do PostgreSQL e executa entregas em contêineres isolados.
- `compiler-images/` — Imagens de compiladores e executores (Python, C, C++ com GoogleTest/CTest, Java, Fortran, Julia, C#, Go, Octave, Rust).
- `compiler-monitor/` — Monitor de execução em C para limites de CPU, memória e saída.
- `database/` — Schema SQL e Dockerfile do PostgreSQL 18.
- `cli/` — Cliente de linha de comando (`runcodes`) e servidor MCP (`stdio` e Streamable HTTP em `--http`).
- `deploy/` e `compose.yaml` — Configuração Docker/Podman Compose, Caddyfile e regras de monitoramento.
- `docs/assets/` — Identidade visual em SVG (`mecha-runcodes-icon.svg` e versões horizontais para tema claro/escuro).

## Como executar com Docker Compose

1. Configure as senhas do banco e o host desejado (veja `deploy/pilot.env.example`):

   ```bash
   export RUNCODES_POSTGRES_PASSWORD="troque-esta-senha-admin"
   export RUNCODES_DB_PASSWORD="troque-esta-senha-app"
   ```

2. Suba a aplicação (banco, backend Django e frontend atrás do Caddy na porta `18090`):

   ```bash
   docker compose up -d --build --wait
   docker compose run --rm web .venv/bin/python manage.py migrate --noinput
   ```

3. Para habilitar o motor de correção e jobs docentes:

   ```bash
   docker compose --profile grading --profile teaching up -d --build
   ```

4. Acesse `http://127.0.0.1:18090/`.

## CLI e MCP

```bash
# Login pelo navegador (Authorization Code + PKCE S256)
PYTHONPATH=cli python3 -m runcodes_cli.main --url http://127.0.0.1:18090 login --browser

# Uso com token pessoal revogável
export RUNCODES_TOKEN="rc_..."
PYTHONPATH=cli python3 -m runcodes_cli.main --url http://127.0.0.1:18090 turmas listar

# Servidor MCP local (stdio) ou Streamable HTTP (POST /mcp)
PYTHONPATH=cli python3 -m runcodes_cli.main --url http://127.0.0.1:18090 mcp
PYTHONPATH=cli python3 -m runcodes_cli.main --url http://127.0.0.1:18090 mcp --http --host 127.0.0.1 --port 8765
```

## Testes

```bash
# Backend
cd backend && uv run --locked ruff check . && uv run --locked ruff format --check . && uv run --locked pytest -q

# Frontend
cd mockup-novo-site && npm run check && npm run build && npm run test:diff && npm run test:limits && npm run test:loader && npm run test:visibility

# Motor de correção (testes unitários)
cd compiler-engine && uv run --locked ruff check src/rcc && PYTHONPATH=src uv run --locked python -m unittest discover -s src/rcc/tests -p "test_*.py"

# CLI e MCP
cd cli && PYTHONPATH=. python3 -m unittest discover -s tests -q
```
