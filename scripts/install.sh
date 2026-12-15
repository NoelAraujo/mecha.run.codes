#!/usr/bin/env bash
# Instalador inicial do mecha.run.codes (interativo ou não-interativo).
# Gera .env seguro (chmod 600), executa migrações, cria instituição/admin e sobe a stack.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="$ROOT_DIR/.env"
NON_INTERACTIVE=0
GENERATE_ONLY=0
FORCE_SECRETS=0
WITH_GRADING=1

usage() {
  cat <<'EOF'
Uso: ./scripts/install.sh [opções]

Opções:
  --env-file <caminho>  Arquivo .env de saída (padrão: ./.env)
  --non-interactive     Usa variáveis já definidas no ambiente/.env ou padrões
  --generate-only       Gera/atualiza apenas o .env sem subir containers
  --no-grading          Sobe sem os workers de correção (apenas web + banco + caddy)
  --force-secrets       Regenera senhas internas e SECRET_KEY mesmo se já existirem
  -h, --help            Mostra esta ajuda
EOF
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --env-file) ENV_FILE="$2"; shift 2 ;;
    --non-interactive) NON_INTERACTIVE=1; shift ;;
    --generate-only) GENERATE_ONLY=1; shift ;;
    --no-grading) WITH_GRADING=0; shift ;;
    --force-secrets) FORCE_SECRETS=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Opção desconhecida: $1" >&2; usage; exit 1 ;;
  esac
done

gen_secret() {
  local bytes="${1:-24}"
  if command -v python3 >/dev/null 2>&1; then
    python3 -c "import secrets; print(secrets.token_urlsafe($bytes))"
  elif command -v openssl >/dev/null 2>&1; then
    openssl rand -hex "$bytes"
  else
    head -c "$bytes" /dev/urandom | od -An -tx1 | tr -d ' \n'
  fi
}

detect_compose() {
  if docker compose version >/dev/null 2>&1; then
    echo "docker compose"
  elif podman compose version >/dev/null 2>&1; then
    echo "podman compose"
  elif command -v docker-compose >/dev/null 2>&1; then
    echo "docker-compose"
  else
    echo ""
  fi
}

detect_socket() {
  if [ -S "/var/run/docker.sock" ]; then
    echo "/var/run/docker.sock"
  elif [ -n "${XDG_RUNTIME_DIR:-}" ] && [ -S "${XDG_RUNTIME_DIR}/podman/podman.sock" ]; then
    echo "${XDG_RUNTIME_DIR}/podman/podman.sock"
  else
    echo "/var/run/docker.sock"
  fi
}

prompt_val() {
  local var_name="$1"
  local label="$2"
  local default_val="$3"
  local current_val="${!var_name:-$default_val}"
  if [ "$NON_INTERACTIVE" -eq 1 ]; then
    printf -v "$var_name" '%s' "$current_val"
    return
  fi
  local answer=""
  read -r -p "$label [$current_val]: " answer
  printf -v "$var_name" '%s' "${answer:-$current_val}"
}

prompt_secret() {
  local var_name="$1"
  local label="$2"
  local current_val="${!var_name:-}"
  if [ "$NON_INTERACTIVE" -eq 1 ]; then
    if [ -z "$current_val" ]; then
      echo "Erro: defina $var_name em modo --non-interactive." >&2
      exit 1
    fi
    return
  fi
  while true; do
    local p1="" p2=""
    read -r -s -p "$label: " p1; echo ""
    if [ "${#p1}" -lt 8 ]; then
      echo "  A senha precisa ter pelo menos 8 caracteres."
      continue
    fi
    read -r -s -p "Confirme a senha: " p2; echo ""
    if [ "$p1" != "$p2" ]; then
      echo "  As senhas não coincidem. Tente novamente."
      continue
    fi
    printf -v "$var_name" '%s' "$p1"
    return
  done
}

# Carrega .env existente (se houver) para preservar segredos já criados
if [ -f "$ENV_FILE" ]; then
  set -a
  # shellcheck disable=SC1090
  source "$ENV_FILE"
  set +a
fi

echo "=== Instalação inicial do mecha.run.codes ==="

# 1. Segredos internos
if [ "$FORCE_SECRETS" -eq 1 ] || [ -z "${RUNCODES_POSTGRES_PASSWORD:-}" ]; then
  RUNCODES_POSTGRES_PASSWORD="$(gen_secret 24)"
fi
if [ "$FORCE_SECRETS" -eq 1 ] || [ -z "${RUNCODES_DB_PASSWORD:-}" ]; then
  RUNCODES_DB_PASSWORD="$(gen_secret 24)"
fi
if [ "$FORCE_SECRETS" -eq 1 ] || [ -z "${RUNCODES_SECRET_KEY:-}" ] || [ "${RUNCODES_SECRET_KEY:-}" = "local-development-only" ]; then
  RUNCODES_SECRET_KEY="$(gen_secret 40)"
fi

# 2. Rede, domínio e TLS
prompt_val RUNCODES_TLS_MODE "Modo HTTPS (caddy=TLS automático Let's Encrypt 80/443, proxy=HTTPS em proxy institucional, none=HTTP local)" "caddy"
case "$RUNCODES_TLS_MODE" in
  caddy)
    RUNCODES_PUBLIC_HTTPS="1"
    RUNCODES_BIND_ADDRESS="${RUNCODES_BIND_ADDRESS:-0.0.0.0}"
    RUNCODES_HTTP_PORT="${RUNCODES_HTTP_PORT:-80}"
    prompt_val RUNCODES_PUBLIC_HOST "Domínio DNS institucional (ex.: runcodes.instituicao.edu.br)" "runcodes.example.invalid"
    RUNCODES_SITE_ADDRESS="$RUNCODES_PUBLIC_HOST"
    ;;
  proxy)
    RUNCODES_PUBLIC_HTTPS="1"
    prompt_val RUNCODES_BIND_ADDRESS "Endereço de bind interno para o proxy (127.0.0.1 ou 0.0.0.0)" "127.0.0.1"
    prompt_val RUNCODES_HTTP_PORT "Porta HTTP interna recebida do proxy" "18090"
    prompt_val RUNCODES_PUBLIC_HOST "Domínio DNS público servido pelo proxy (ex.: runcodes.instituicao.edu.br)" "runcodes.example.invalid"
    RUNCODES_SITE_ADDRESS=":80"
    ;;
  none)
    RUNCODES_PUBLIC_HTTPS="0"
    prompt_val RUNCODES_BIND_ADDRESS "Endereço de bind (127.0.0.1 local ou 0.0.0.0 rede)" "127.0.0.1"
    prompt_val RUNCODES_HTTP_PORT "Porta HTTP exposta pelo Caddy" "18090"
    default_pub="127.0.0.1:${RUNCODES_HTTP_PORT}"
    prompt_val RUNCODES_PUBLIC_HOST "Host público (ex.: IP:porta)" "$default_pub"
    RUNCODES_SITE_ADDRESS=":80"
    ;;
  *)
    echo "Erro: RUNCODES_TLS_MODE deve ser 'caddy', 'proxy' ou 'none'." >&2
    exit 1
    ;;
esac

host_only="${RUNCODES_PUBLIC_HOST%%:*}"
default_allowed="${host_only},localhost,127.0.0.1,app"
prompt_val RUNCODES_ALLOWED_HOSTS "Hosts permitidos (ALLOWED_HOSTS)" "$default_allowed"
prompt_val RUNCODES_LEGACY_TIME_ZONE "Fuso horário da instituição" "America/Sao_Paulo"

# 3. Instituição e primeiro administrador
prompt_val RUNCODES_INIT_UNIVERSITY_ABBR "Sigla da instituição (ex.: ITA, USP, UNICAMP)" "INST"
prompt_val RUNCODES_INIT_UNIVERSITY_NAME "Nome completo da instituição" "Instituição Padrão"
prompt_val RUNCODES_INIT_IDENTIFIER_LABEL "Rótulo do identificador do aluno (ex.: Matrícula, NUSP, RA)" "Matrícula"
prompt_val RUNCODES_INIT_ADMIN_EMAIL "E-mail do primeiro administrador" "admin@example.invalid"
prompt_val RUNCODES_INIT_ADMIN_NAME "Nome do primeiro administrador" "Administrador"
prompt_secret RUNCODES_ADMIN_PASSWORD "Senha do primeiro administrador (mín. 8 caracteres)"

# 4. Motor de correção
prompt_val RUNCODES_COMPILER_CONCURRENCY "Concorrência do motor de correção (containers simultâneos)" "2"
default_sock="$(detect_socket)"
prompt_val RUNCODES_DOCKER_SOCKET "Socket Docker/Podman para o motor de correção" "$default_sock"
prompt_val RUNCODES_GRADING_WORK "Diretório temporário de execução do motor" "/tmp/runcodes-python-work"

# 5. SMTP (opcional — também configurável depois em #/admin/smtp)
RUNCODES_SMTP_HOST="${RUNCODES_SMTP_HOST:-}"
RUNCODES_SMTP_PORT="${RUNCODES_SMTP_PORT:-587}"
RUNCODES_SMTP_USER="${RUNCODES_SMTP_USER:-}"
RUNCODES_SMTP_PASSWORD="${RUNCODES_SMTP_PASSWORD:-}"
RUNCODES_SMTP_TLS="${RUNCODES_SMTP_TLS:-1}"
RUNCODES_SMTP_SSL="${RUNCODES_SMTP_SSL:-0}"
RUNCODES_SMTP_TIMEOUT="${RUNCODES_SMTP_TIMEOUT:-15}"
RUNCODES_FROM_EMAIL="${RUNCODES_FROM_EMAIL:-no-reply@mecha.run.codes}"

umask 077
cat > "$ENV_FILE" <<EOF
# Gerado por scripts/install.sh em $(date -Iseconds)
# Não faça commit deste arquivo.

# --- Banco de dados e segurança ---
RUNCODES_POSTGRES_PASSWORD=${RUNCODES_POSTGRES_PASSWORD}
RUNCODES_DB_PASSWORD=${RUNCODES_DB_PASSWORD}
RUNCODES_SECRET_KEY=${RUNCODES_SECRET_KEY}

# --- Rede, domínio e TLS ---
RUNCODES_TLS_MODE=${RUNCODES_TLS_MODE}
RUNCODES_SITE_ADDRESS=${RUNCODES_SITE_ADDRESS}
RUNCODES_BIND_ADDRESS=${RUNCODES_BIND_ADDRESS}
RUNCODES_HTTP_PORT=${RUNCODES_HTTP_PORT}
RUNCODES_PUBLIC_HOST=${RUNCODES_PUBLIC_HOST}
RUNCODES_PUBLIC_HTTPS=${RUNCODES_PUBLIC_HTTPS}
RUNCODES_ALLOWED_HOSTS=${RUNCODES_ALLOWED_HOSTS}
RUNCODES_LEGACY_TIME_ZONE=${RUNCODES_LEGACY_TIME_ZONE}

# --- Bootstrap inicial (idempotente) ---
RUNCODES_INIT_UNIVERSITY_ABBR=${RUNCODES_INIT_UNIVERSITY_ABBR}
RUNCODES_INIT_UNIVERSITY_NAME=${RUNCODES_INIT_UNIVERSITY_NAME}
RUNCODES_INIT_IDENTIFIER_LABEL=${RUNCODES_INIT_IDENTIFIER_LABEL}
RUNCODES_INIT_ADMIN_EMAIL=${RUNCODES_INIT_ADMIN_EMAIL}
RUNCODES_INIT_ADMIN_NAME=${RUNCODES_INIT_ADMIN_NAME}

# --- Motor de correção ---
RUNCODES_COMPILER_CONCURRENCY=${RUNCODES_COMPILER_CONCURRENCY}
RUNCODES_DOCKER_SOCKET=${RUNCODES_DOCKER_SOCKET}
RUNCODES_GRADING_WORK=${RUNCODES_GRADING_WORK}

# --- SMTP (opcional; também pode ser configurado em #/admin/smtp) ---
RUNCODES_SMTP_HOST=${RUNCODES_SMTP_HOST}
RUNCODES_SMTP_PORT=${RUNCODES_SMTP_PORT}
RUNCODES_SMTP_USER=${RUNCODES_SMTP_USER}
RUNCODES_SMTP_PASSWORD=${RUNCODES_SMTP_PASSWORD}
RUNCODES_SMTP_TLS=${RUNCODES_SMTP_TLS}
RUNCODES_SMTP_SSL=${RUNCODES_SMTP_SSL}
RUNCODES_SMTP_TIMEOUT=${RUNCODES_SMTP_TIMEOUT}
RUNCODES_FROM_EMAIL=${RUNCODES_FROM_EMAIL}
EOF
chmod 600 "$ENV_FILE"
echo "[OK] Arquivo $ENV_FILE salvo com permissão 600 (a senha do admin não foi gravada em disco)."

if [ "$GENERATE_ONLY" -eq 1 ]; then
  echo "Modo --generate-only concluído."
  exit 0
fi

COMPOSE_CMD="$(detect_compose)"
if [ -z "$COMPOSE_CMD" ]; then
  echo "Erro: nem 'docker compose' nem 'podman compose' foi encontrado no PATH." >&2
  exit 1
fi

COMPOSE_FILES="-f $ROOT_DIR/compose.yaml"
if [ "$RUNCODES_TLS_MODE" = "caddy" ]; then
  COMPOSE_FILES="$COMPOSE_FILES -f $ROOT_DIR/compose.tls.yaml"
fi

echo "[1/3] Subindo banco de dados e preparando volume de armazenamento..."
# shellcheck disable=SC2086
$COMPOSE_CMD --env-file "$ENV_FILE" $COMPOSE_FILES up -d database storage-init

echo "[2/3] Aplicando migrações e criando instituição/administrador inicial..."
# shellcheck disable=SC2086
$COMPOSE_CMD --env-file "$ENV_FILE" $COMPOSE_FILES run --rm \
  -e "RUNCODES_ADMIN_PASSWORD=${RUNCODES_ADMIN_PASSWORD}" \
  web /app/.venv/bin/python manage.py bootstrap_install

echo "[3/3] Subindo aplicação web, proxy e workers..."
if [ "$WITH_GRADING" -eq 1 ]; then
  mkdir -p "$RUNCODES_GRADING_WORK"
  # shellcheck disable=SC2086
  $COMPOSE_CMD --env-file "$ENV_FILE" $COMPOSE_FILES \
    --profile grading --profile teaching up -d web caddy worker reference-worker teaching-jobs
else
  # shellcheck disable=SC2086
  $COMPOSE_CMD --env-file "$ENV_FILE" $COMPOSE_FILES \
    --profile teaching up -d web caddy teaching-jobs
fi

scheme="http"
[ "$RUNCODES_PUBLIC_HTTPS" = "1" ] && scheme="https"
echo ""
echo "=== mecha.run.codes instalado e ativo ==="
echo "  URL:    ${scheme}://${RUNCODES_PUBLIC_HOST}/"
echo "  Admin:  ${RUNCODES_INIT_ADMIN_EMAIL}"
echo "  SMTP:   configure ou teste em ${scheme}://${RUNCODES_PUBLIC_HOST}/#/admin/smtp"
