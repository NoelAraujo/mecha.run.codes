# Demonstração de entrada e saída por arquivo

O pacote contém um exercício com quatro casos que cobrem stdin/stdout,
arquivo/stdout, stdin/arquivo e arquivo/arquivo. O enunciado pede que o aluno
leia um modo (`STDOUT` ou `ARQUIVO`) e um inteiro, duplique o valor e imprima
ou grave o resultado em `resultado.txt`, conforme o modo.

## Criar e publicar pelo CLI

Extraia o pacote e, já autenticado com `runcodes login`, rode:

```sh
./criar-lista.sh ID_DA_TURMA ID_DO_FORMATO
```

O formato deve ser um dos IDs retornados por `runcodes exercicios formatos
--turma ID_DA_TURMA`. O script cria o exercício, importa os quatro casos do
ZIP interno, cria uma lista com data de abertura imediata e prazo em 14 dias,
adiciona o exercício e publica a lista para a turma.

Os IDs criados são mostrados ao final. Para confirmar a visão do aluno, acesse
a turma como aluno e abra a lista “Arquivos: entrada e saída”.

Para importar somente os casos em um exercício já criado:

```sh
runcodes casos importar --exercicio ID_DO_EXERCICIO --file casos-arquivo.zip
```

O ZIP interno é diretamente compatível com `casos importar`.
