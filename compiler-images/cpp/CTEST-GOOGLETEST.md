# Pacote de testes GoogleTest/CTest

## Um ZIP por exercício (recomendado)

No editor do exercício, no cartão **Pacote de testes (GoogleTest)**:

1. Compacte a pasta do laboratório: `CMakeLists.txt`, `test/`, `lib/`,
   `include/`, `data/`.
2. Envie o ZIP. Cada grupo (o primeiro nome em `TEST`, `TEST_F`, `TEST_P`) vira
   um caso.
3. Ajuste o peso de cada grupo (0 a 100; com 0 o grupo roda, mas não conta). A nota é
   `10 × peso dos grupos aprovados ÷ peso total`; um grupo só é aprovado se
   todos os seus testes passarem. Casos manuais do mesmo exercício valem 1.

O que o `CMakeLists.txt` precisa ter:

- o código do aluno vem de `CES12_SRC` ou `RUNCODES_SUBMISSION_DIR`;
- GoogleTest por `FetchContent` com o nome `googletest` (a URL é ignorada, usa-se
  a versão instalada na imagem) ou por `find_package(GTest)`;
- testes registrados com `gtest_discover_tests` (`enable_testing()` é opcional);
- arquivos de dados lidos como `../data/arquivo`.

Pastas que começam com `src`, além de `old_cmake`, `build` e arquivos sem uso na
correção, são descartadas no envio. Não coloque o gabarito em outro lugar.

Limites: ZIP de 10 MB, 25 MB descompactado, 25 grupos. O aluno envia as fontes
(`.cpp` ou ZIP) como de costume.

Os grupos são lidos do texto dos testes. Blocos desligados por `#ifdef` ou
`#if 0` são ignorados; testes gerados por macros próprias não são detectados.
Mudar pesos não recalcula notas já publicadas: use **Reprocessar entregas**, que
repete a correção da última entrega de cada aluno.

## Proteção contra fraude

O código do aluno roda no mesmo processo dos testes. Em exercícios com pacote de
testes o corretor recusa a entrega (nota zero, com o motivo) se o código:
chama `exit` e semelhantes, define `main`, mexe no GoogleTest, redefine nomes
usados pelos testes, grava arquivos, executa programas, usa assembly ou
cabeçalhos de sistema, ou se a entrega traz binários. Além disso, um grupo só
conta se o GoogleTest chegar ao fim da execução.

É uma barreira, não uma garantia: não impede, por exemplo, corrupção deliberada
de memória, nem que o aluno decore as respostas dos arquivos de teste. Em
provas, revise o código das entregas.

## Um pacote por caso

O arquivo `ctest-suite.zip` deve conter um `CMakeLists.txt` na raiz e os testes
do professor. O corretor extrai o pacote com limites, configura e compila a
suíte no contêiner C++ sem rede, e executa CTest como um único caso. O pacote
deve usar o GoogleTest instalado na imagem (`1.16.0`) e CMake `3.31.6`.

O caminho das fontes enviadas pelo aluno é passado em
`RUNCODES_SUBMISSION_DIR`. Exemplo para uma implementação de biblioteca:

```cmake
cmake_minimum_required(VERSION 3.20)
project(testes_do_exercicio LANGUAGES CXX)

include(CTest)
find_package(GTest 1.16 REQUIRED)

add_executable(testes testes.cpp "${RUNCODES_SUBMISSION_DIR}/resposta.cpp")
target_include_directories(testes PRIVATE "${RUNCODES_SUBMISSION_DIR}")
target_link_libraries(testes PRIVATE GTest::gtest_main)
include(GoogleTest)
gtest_discover_tests(testes)
```

Liste explicitamente os arquivos da solução que a suíte precisa e ajuste os
nomes do exemplo. Se a entrega incluir um `main.cpp` de programa interativo,
não o compile junto com `GTest::gtest_main`; prefira testar funções expostas em
outros arquivos. Dependências externas precisam estar incluídas no pacote ou
na imagem: `FetchContent` fica em modo desconectado e o contêiner não tem rede.

O relatório JUnit é usado apenas para exibir contagens e nomes de testes que
falharam. A nota usa o código de saída de CTest observado pelo monitor; uma
suíte sem testes falha (`--no-tests=error`).
