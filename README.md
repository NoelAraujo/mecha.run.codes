# mecha.run.codes

Sistema de submissão e correção automática de exercícios de programação em Python/Django, com interface web estática, motor de correção isolado em contêineres, CLI e servidor MCP.

## Estrutura do repositório

- `backend/` — API REST em Django + DRF + OpenAPI (`backend/openapi.yaml`), PostgreSQL 18, fila com `LISTEN/NOTIFY`, autenticação por sessão ou tokens pessoais revogáveis (`Bearer`), controle de limite de submissões, pesos por caso, fluxos docentes e planos de publicação.
- `mockup-novo-site/` — Interface web em TypeScript/CSS (empacotada em `dist/app.js`) com visualização de diff de saídas (incluindo espaços/tabs/quebras), editor com controles independentes de visibilidade, gestão de turma, listas e aprovação de planos.
- `compiler-engine/` — Motor assíncrono de correção em Python que consome a fila do PostgreSQL e executa entregas em contêineres isolados.
- `compiler-images/` — Imagens de compiladores e executores (Python, C, C++ com GoogleTest/CTest, Java, Fortran, Julia, C#, Go, Octave, Rust).
- `compiler-monitor/` — Monitor de execução em C para limites de CPU, memória e saída.
- `database/` — Schema SQL e Dockerfile do PostgreSQL 18.
- `cli/` — Cliente de linha de comando (`runcodes`) e servidor MCP (`stdio` e Streamable HTTP em `--http`).
- `deploy/` e `compose.yaml` — Configuração Docker/Podman Compose, Caddyfile e regras de monitoramento.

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
