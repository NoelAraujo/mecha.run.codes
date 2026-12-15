#!/usr/bin/env bash
# Compila localmente as imagens do motor de correção (sem depender de ghcr.io/runcodes-icmc).
# Uso: ./scripts/build-images.sh [python c cpp ...]
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
IMAGE_PREFIX="${RUNCODES_IMAGE_PREFIX:-mecha-runcodes/compiler-images}"
MONITOR_IMAGE="${RUNCODES_MONITOR_IMAGE:-mecha-runcodes/compiler-monitor:latest}"

if command -v podman >/dev/null 2>&1; then
  ENGINE="podman"
elif command -v docker >/dev/null 2>&1; then
  ENGINE="docker"
else
  echo "Erro: nem podman nem docker encontrado no PATH." >&2
  exit 1
fi

LANGS=("$@")
if [ "${#LANGS[@]}" -eq 0 ]; then
  LANGS=(python c cpp)
fi

echo "[1/3] Compilando monitor ($MONITOR_IMAGE)..."
"$ENGINE" build -t "$MONITOR_IMAGE" -f "$ROOT_DIR/compiler-monitor/Dockerfile" "$ROOT_DIR/compiler-monitor"

echo "[2/3] Compilando base (${IMAGE_PREFIX}-base:latest)..."
"$ENGINE" build -t "${IMAGE_PREFIX}-base:latest" -f "$ROOT_DIR/compiler-images/base/Dockerfile" "$ROOT_DIR/compiler-images/base"

echo "[3/3] Compilando linguagens: ${LANGS[*]}"
for lang in "${LANGS[@]}"; do
  dir="$ROOT_DIR/compiler-images/$lang"
  if [ ! -f "$dir/Dockerfile" ]; then
    echo "Aviso: Dockerfile não encontrado para '$lang' ($dir)." >&2
    exit 1
  fi
  echo "  -> ${IMAGE_PREFIX}-${lang}:latest"
  "$ENGINE" build -t "${IMAGE_PREFIX}-${lang}:latest" -f "$dir/Dockerfile" "$dir"
done

echo "[OK] Imagens compiladas localmente com sucesso."
