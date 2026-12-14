#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 2 ]]; then
  echo "Uso: $0 ID_DA_TURMA ID_DO_FORMATO" >&2
  exit 2
fi

turma_id=$1
formato_id=$2
abertura=$(date --iso-8601=seconds)
prazo=$(date -d '+14 days' --iso-8601=seconds)
base_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
tmp_dir=$(mktemp -d)
trap 'rm -rf "$tmp_dir"' EXIT

runcodes --json exercicios criar \
  --turma "$turma_id" \
  --titulo 'Arquivos: entrada e saída' \
  --descricao 'Leia um modo (STDOUT ou ARQUIVO) e um inteiro. Duplique o valor. No modo STDOUT, imprima o resultado. No modo ARQUIVO, grave o resultado em resultado.txt. A entrada chegará pelo stdin ou pelo arquivo entrada.txt, conforme cada caso de teste.' \
  --abertura "$abertura" \
  --prazo "$prazo" \
  --formatos "$formato_id" > "$tmp_dir/exercicio.json"

exercicio_id=$(python -c 'import json,sys; print(json.load(open(sys.argv[1]))["id"])' "$tmp_dir/exercicio.json")
runcodes casos importar --exercicio "$exercicio_id" --file "$base_dir/casos-arquivo.zip" --json

runcodes --json listas criar \
  --turma "$turma_id" \
  --titulo 'Arquivos: entrada e saída' \
  --descricao 'Exercício demonstrativo dos quatro modos de entrada e saída por arquivo.' \
  --abertura "$abertura" \
  --prazo "$prazo" > "$tmp_dir/lista.json"

lista_id=$(python -c 'import json,sys; print(json.load(open(sys.argv[1]))["id"])' "$tmp_dir/lista.json")
runcodes listas adicionar --id "$lista_id" --exercicio "$exercicio_id" --json
runcodes listas publicar --id "$lista_id" --json

printf 'Lista %s publicada com exercício %s na turma %s.\n' "$lista_id" "$exercicio_id" "$turma_id"
