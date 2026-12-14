// Arquivos de exemplo para demonstrar o envio de vários arquivos sem precisar de arquivos reais.
import type { ArquivoEnviado } from './types';

const HEADER = `#ifndef ORDENACAO_H
#define ORDENACAO_H

void ordenar(int *v, int n);

#endif
`;

const MAIN = `#include <stdio.h>
#include <stdlib.h>
#include "ordenacao.h"

int main(void) {
    int n;
    scanf("%d", &n);
    int *v = malloc(n * sizeof(int));
    for (int i = 0; i < n; i++) scanf("%d", &v[i]);
    ordenar(v, n);
    for (int i = 0; i < n; i++) printf("%d%c", v[i], i % 5 == 4 || i == n - 1 ? '\\n' : ' ');
    free(v);
    return 0;
}
`;

const MERGE = `#include <stdlib.h>
#include <string.h>
#include "ordenacao.h"

static void intercala(int *v, int *aux, int ini, int meio, int fim) {
    int i = ini, j = meio, k = ini;
    while (i < meio && j < fim) aux[k++] = v[i] <= v[j] ? v[i++] : v[j++];
    while (i < meio) aux[k++] = v[i++];
    while (j < fim) aux[k++] = v[j++];
    memcpy(v + ini, aux + ini, (fim - ini) * sizeof(int));
}

static void merge_sort(int *v, int *aux, int ini, int fim) {
    if (fim - ini < 2) return;
    int meio = (ini + fim) / 2;
    merge_sort(v, aux, ini, meio);
    merge_sort(v, aux, meio, fim);
    intercala(v, aux, ini, meio, fim);
}

void ordenar(int *v, int n) {
    int *aux = malloc(n * sizeof(int));
    merge_sort(v, aux, 0, n);
    free(aux);
}
`;

const BOLHA = `#include "ordenacao.h"

/* bubble sort: O(n^2) */
void ordenar(int *v, int n) {
    for (int i = 0; i < n; i++)
        for (int j = 0; j + 1 < n - i; j++)
            if (v[j] > v[j + 1]) { int t = v[j]; v[j] = v[j + 1]; v[j + 1] = t; }
}
`;

const COM_BUG = MERGE.replace('v[i] <= v[j]', 'v[i] < v[j] /* BUG: perde a ordem dos iguais */');

const arq = (nome: string, conteudo: string): ArquivoEnviado => ({ nome, conteudo, tamanhoKB: Math.max(0.1, conteudo.length / 1024) });

export const EXEMPLOS: { id: string; titulo: string; detalhe: string; arquivos: () => ArquivoEnviado[] }[] = [
  { id: 'ok', titulo: 'Solução correta (3 arquivos)', detalhe: 'main.c + ordenacao.c (merge sort) + ordenacao.h',
    arquivos: () => [arq('main.c', MAIN), arq('ordenacao.c', MERGE), arq('ordenacao.h', HEADER)] },
  { id: 'lenta', titulo: 'Solução lenta (bubble sort)', detalhe: 'Passa nos casos pequenos e estoura o tempo nos grandes',
    arquivos: () => [arq('main.c', MAIN), arq('ordenacao.c', BOLHA), arq('ordenacao.h', HEADER)] },
  { id: 'bug', titulo: 'Solução com erro de lógica', detalhe: 'Compila, mas um caso devolve a ordem errada',
    arquivos: () => [arq('main.c', MAIN), arq('ordenacao.c', COM_BUG), arq('ordenacao.h', HEADER)] },
  { id: 'semh', titulo: 'Esqueci o ordenacao.h', detalhe: 'Mostra o erro de compilação que vários arquivos podem causar',
    arquivos: () => [arq('main.c', MAIN), arq('ordenacao.c', MERGE)] },
];
