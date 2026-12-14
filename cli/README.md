# run.codes CLI

Cliente de linha de comando e servidor MCP local para a API `/api/v1` do
run.codes. Usa apenas a biblioteca padrão do Python (3.11+) e cobre as
operações de professora/professor: leitura, criação e edição de exercícios,
casos, listas, anexos, notas, exportações e validação de solução de referência.

A CLI **não decide permissões**. Cada chamada é autorizada pela API, exatamente
como na interface web. Operações de escrita exigem vínculo de **professor da
turma** (ou conta **administradora**); a API responde `403` quando a conta não
tem esse vínculo e a CLI traduz o erro.

```sh
export RUNCODES_API_URL=http://127.0.0.1:18090

# login interativo (a senha é digitada no prompt e nunca vai para argv/log)
PYTHONPATH=cli python -m runcodes_cli.main login --email professora@example.invalid
PYTHONPATH=cli python -m runcodes_cli.main turmas listar

# ou instale o pacote (script `runcodes`)
python -m pip install -e cli
runcodes turmas listar
```

## Autenticação e sessão

| Variável / opção | Significado |
| --- | --- |
| `RUNCODES_API_URL` | URL base da API. Padrão: `http://127.0.0.1:18090`. |
| `RUNCODES_SESSION` | Cookie `sessionid=...` (e opcionalmente `csrftoken=...`). |
| `RUNCODES_SESSION_FILE` | Arquivo da sessão. Padrão: `$XDG_CONFIG_HOME/runcodes/session` ou `~/.config/runcodes/session`. |
| `RUNCODES_TIMEOUT` | Tempo limite HTTP em segundos. Padrão: 30. |
| `--url` | Sobrepõe `RUNCODES_API_URL`. |
| `--session` | Sobrepõe `RUNCODES_SESSION` e o arquivo. |
| `--session-file` | Sobrepõe o caminho do arquivo. |
| `--timeout` | Tempo limite HTTP em segundos. |

Precedência: `--session` > `RUNCODES_SESSION` > arquivo salvo. `--url`,
`--session`, `--session-file`, `--timeout` e `--json` são opções globais e vêm
antes do subcomando; `--json` também é aceito depois do comando folha.

### `login` e `logout`

```sh
runcodes login --email professora@example.invalid
runcodes logout
```

- `login` faz `POST /api/v1/session/login` com o CSRF obtido de
  `/api/v1/session/csrf`. A senha é lida com `getpass` (prompt), nunca de
  `argv`, variável de ambiente, histórico ou log.
- O único material salvo é o cookie `sessionid` + `csrftoken`, em um arquivo
  com modo **0600** (o diretório é criado com 0700). A senha não é gravada.
- `logout` chama `POST /api/v1/session/logout` e remove o arquivo local. Se a
  API falhar, o arquivo local ainda é removido e o erro é relatado.
- Sem sessão salva, use `--session`/`RUNCODES_SESSION` (útil em CI e scripts).

## Comandos

### Turmas

| Comando | O que faz | Endpoint |
| --- | --- | --- |
| `turmas listar` | Lista as turmas autorizadas. | `GET /offerings` |
| `turmas mostrar --id ID` | Configuração da turma (`can_edit`, `can_delete`, `deliveries`). | `GET /teaching/offerings/{id}` |
| `turmas participantes --id ID` | Lista participantes com papel e banimento. | `GET /offerings/{id}/enrollments` |
| `turmas participantes --id ID --adicionar --email E [--papel 0/1/2] [--banido]` | Cria/atualiza participante. Papel 2 exige administrador. | `POST /offerings/{id}/enrollments` |
| `turmas email --id ID --assunto S --mensagem M` | Registra e tenta entregar mensagem à turma. | `POST /offerings/{id}/teaching/mail` |
| `turmas email --id ID --outbox` | Consulta o histórico (outbox) e se o SMTP está configurado. | `GET /offerings/{id}/teaching/mail` |
| `turmas config --id ID` | Mostra a configuração. | `GET /teaching/offerings/{id}` |
| `turmas config --id ID [--ano N] [--periodo N] [--sala T] [--fim DATA] [--inscricoes-abertas/--no-inscricoes-abertas] [--codigo C]` | Altera a configuração. | `PATCH /teaching/offerings/{id}` |

### Exercícios

| Comando | O que faz | Endpoint |
| --- | --- | --- |
| `exercicios listar --turma ID [--arquivados]` | Lista exercícios (ou arquivados). | `GET /offerings/{id}/exercises` ou `GET /offerings/{id}/teaching/archived` |
| `exercicios mostrar --id ID [--config]` | Detalhe (ou configuração editável). | `GET /exercises/{id}` ou `GET /exercises/{id}/teaching/config` |
| `exercicios criar --turma ID --titulo T --abertura DATA --prazo DATA --formatos 1,3 [--descricao D] [--tipo 0/1] [--mostrar-antes] [--markdown] [--publico]` | Cria exercício. | `POST /offerings/{id}/exercises` |
| `exercicios editar --id ID [--titulo T] [--descricao D] [--tipo N] [--abertura DATA] [--prazo DATA] [--formatos 1,3] [--mostrar-antes/--no-mostrar-antes] [--markdown/--no-markdown] [--publico/--no-publico]` | Edita somente os campos informados. | `PATCH /exercises/{id}` |
| `exercicios arquivar --id ID` | Arquiva sem apagar entregas. | `POST /exercises/{id}/teaching/archive` |
| `exercicios restaurar --id ID` | Restaura um arquivado. | `POST /exercises/{id}/teaching/archive` |
| `exercicios copiar --turma ID --origem ID --abertura DATA --prazo DATA [--mostrar-antes]` | Copia exercício de outra turma sua ou público. | `POST /offerings/{id}/teaching/sources` |
| `exercicios fontes --turma ID [--busca T]` | Lista fontes copiáveis. | `GET /offerings/{id}/teaching/sources` |
| `exercicios formatos --turma ID` | Lista formatos permitidos com IDs para `--formatos`. | `GET /offerings/{id}/teaching/formats` |

### Casos de teste

| Comando | O que faz | Endpoint |
| --- | --- | --- |
| `casos listar --exercicio ID` | Lista casos. | `GET /exercises/{id}/teaching/cases` |
| `casos criar --exercicio ID (--entrada TEXTO --saida TEXTO OU --entrada-file A --saida-file B) [--segundos N] [--saida-tipo 1/2/3] [--erro-abs F] [--mostrar-entrada] [--mostrar-saida-esperada] [--mostrar-saida-usuario]` | Cria caso. Saída binária (`--saida-tipo 3`) é enviada em Base64. | `POST /exercises/{id}/teaching/cases` |
| `casos editar --exercicio ID --caso ID [mesmos campos]` | Edita somente os campos informados. | `PATCH /exercises/{id}/teaching/cases/{case_id}` |
| `casos remover --exercicio ID --caso ID` | Remove caso sem resultados no histórico. | `DELETE /exercises/{id}/teaching/cases/{case_id}` |
| `casos importar --exercicio ID --file casos.csv` | Importa CSV (colunas `input` e `output`). | `POST /exercises/{id}/teaching/cases/import` |
| `casos importar --exercicio ID --file casos.zip` | Importa um CSV único legado ou cria casos pelo formato de arquivos descrito abaixo. | CSV: `POST /exercises/{id}/teaching/cases/import`; casos: `POST /exercises/{id}/teaching/cases` |
| `casos importar --exercicio ID --texto "input,output\n1,2\n"` | Importa CSV inline. | idem |

`--entrada-file`/`--saida-file` enviam o conteúdo do arquivo; se não for
UTF-8, use `--saida-tipo 3` (binária) para a saída.

#### ZIP de casos com arquivos

O mesmo formato usado no cadastro web pode ser importado pela CLI. Cada caso
tem um nome/identificador comum e exatamente uma entrada e uma saída esperada:

| Arquivos dentro do ZIP | Entrada do caso | Saída esperada |
| --- | --- | --- |
| `1.in` + `1.out` | stdin | stdout |
| `2.input/entrada.txt` + `2.out` | arquivo `entrada.txt` no diretório do programa | stdout |
| `3.in` + `3.expected/resultado.txt` | stdin | arquivo `resultado.txt` |
| `4.input/dados.txt` + `4.expected/resultado.txt` | arquivo `dados.txt` | arquivo `resultado.txt` |

Subpastas comuns são aceitas, por exemplo `casos/1.in` e
`casos/1.expected/resultado.txt`. Os nomes dos arquivos usados pelo programa
devem ser simples (`A-Z`, `a-z`, números, `_`, `-` e `.`). Arquivos precisam
estar em UTF-8. Cada caso pode somar até 1 MB; o ZIP pode conter até 200
arquivos e 5 MB compactados/descompactados. Exemplo:

```sh
runcodes casos importar --exercicio 42 --file casos-arquivo.zip
```

Um ZIP contendo apenas um CSV continua usando o importador CSV legado. Para
criar uma lista e disponibilizá-la aos alunos, crie os exercícios e seus casos,
depois use `listas criar`, `listas adicionar` (uma vez por exercício) e
`listas publicar`.

### Entregas

| Comando | O que faz | Endpoint |
| --- | --- | --- |
| `submissoes listar --exercicio ID [--equipe]` | Entregas na visão do aluno ou da equipe. | `GET /exercises/{id}/history` ou `GET /exercises/{id}/teaching/results` |
| `submissoes mostrar --id ID` | Detalhe da entrega (`entrega mostrar` é alias). | `GET /submissions/{id}` |
| `submissoes casos --id ID` | Resultados por caso. | `GET /submissions/{id}/cases` |
| `submissoes reprocessar --id ID` | Reenfileira uma entrega. | `POST /submissions/{id}/teaching/requeue` |
| `submissoes reprocessar-todas --exercicio ID` | Cria job `regrade` do exercício. | `POST /exercises/{id}/teaching/jobs` |
| `submissoes nota --id ID --nota 9.5 [--razao "texto"]` | Nota manual (exercício tipo 1). Com `--razao`, registra a justificativa como comentário. | `PATCH /submissions/{id}/teaching/grade` + `POST /submissions/{id}/comments` |
| `submissoes comentarios --id ID` | Lista comentários. | `GET /submissions/{id}/comments` |
| `submissoes comentar --id ID --texto T` | Adiciona comentário. | `POST /submissions/{id}/comments` |

### Solução de referência

```sh
runcodes referencia validar --exercicio 7 --file solucao.py
runcodes referencia validar --exercicio 7 --file solucao.py --tempo-limite 60 --intervalo 2 --json
runcodes referencia listar --exercicio 7
runcodes referencia mostrar --exercicio 7 --execucao 3
runcodes referencia cancelar --exercicio 7 --execucao 3
```

`referencia validar` envia a pré-validação
(`POST /exercises/{id}/teaching/reference-preflight`), cria a execução
(`POST /exercises/{id}/teaching/reference-runs`) e consulta
`GET .../reference-runs/{run_id}` até `succeeded`, `failed` ou `cancelled`.
`--tempo-limite` (padrão 120 s) esgota com código `6` sem cancelar a execução no
servidor; `--sem-esperar` apenas envia. O worker do motor precisa estar ativo
para a execução sair de `queued`.

### Exportações

| Comando | O que faz | Endpoint |
| --- | --- | --- |
| `exportar notas --exercicio ID --out ARQUIVO/DIRETÓRIO` | CSV de notas. | `GET /exercises/{id}/teaching/results.csv` |
| `exportar entregas --exercicio ID --out ARQUIVO/DIRETÓRIO` | ZIP das entregas (até 100). | `GET /exercises/{id}/teaching/submissions.zip` |

`--out` aceita um diretório (o nome vem de `Content-Disposition`) ou um caminho
de arquivo. `--json` imprime `{arquivo, nome, bytes}`.

### Listas de exercícios

| Comando | O que faz | Endpoint |
| --- | --- | --- |
| `listas listar --turma ID` | Lista as listas da turma. | `GET /offerings/{id}/exercise-lists` |
| `listas mostrar --id ID` | Detalhe com itens e revisão. | `GET /exercise-lists/{id}` |
| `listas criar --turma ID --titulo T --abertura DATA --prazo DATA [--descricao D]` | Cria rascunho. | `POST /offerings/{id}/exercise-lists` |
| `listas editar --id ID [--titulo T] [--descricao D] [--abertura DATA] [--prazo DATA] [--revisao N]` | Edita rascunho. | `PATCH /exercise-lists/{id}` |
| `listas adicionar --id ID --exercicio ID [--revisao N]` | Acrescenta item ao fim. | `POST /exercise-lists/{id}/items` |
| `listas adicionar --id ID --sequencia 7,8,9 [--revisao N]` | Substitui composição/ordem. | `PUT /exercise-lists/{id}/items` |
| `listas publicar --id ID [--revisao N]` | Publica e copia datas aos exercícios. | `POST /exercise-lists/{id}/publish` |
| `listas remover --id ID [--revisao N]` | Remove a lista (não os exercícios). | `DELETE /exercise-lists/{id}?expected_revision=N` |
| `listas remover --id ID --exercicio ID [--revisao N]` | Remove um item. | `DELETE /exercise-lists/{id}/items/{exercise_id}` |

`--revisao` é a `expected_revision`: a API recusa (`409`) uma gravação sobre uma
versão que o cliente não leu.

### Anexos auxiliares

| Comando | O que faz | Endpoint |
| --- | --- | --- |
| `anexos listar --exercicio ID` | Lista arquivos auxiliares. | `GET /exercises/{id}/teaching/auxiliary` |
| `anexos enviar --exercicio ID --file ANEXO` | Envia arquivo (até 1 MB, nome simples). | `POST /exercises/{id}/teaching/auxiliary` |
| `anexos baixar --exercicio ID --id ANEXO --out DESTINO` | Baixa o arquivo. | `GET /exercises/{id}/teaching/auxiliary/{file_id}` |
| `anexos remover --exercicio ID --id ANEXO` | Remove o arquivo. | `DELETE /exercises/{id}/teaching/auxiliary/{file_id}` |

### Biblioteca pública

| Comando | O que faz | Endpoint |
| --- | --- | --- |
| `biblioteca listar [--busca T] [--extensao c,cpp] [--turma ID]` | Lista exercícios públicos. | `GET /library/exercises` |
| `biblioteca copiar --exercicio ID --turma ID --abertura DATA --prazo DATA [--mostrar-antes]` | Copia para uma turma sua. | `POST /library/exercises/{id}/copy` |
| `biblioteca ofertas` | Turmas em que a conta pode copiar. | `GET /library/offerings` |
| `biblioteca formatos` | Formatos da biblioteca. | `GET /library/formats` |

### Escape hatch `api`

Para qualquer rota `/api/v1` ainda não encapsulada (incluindo criação/exclusão
de turma e outras rotas futuras):

```sh
runcodes api GET /offerings/3/exercises --json
runcodes api POST /exercises/7/teaching/archive --data '{"archived": true}'
runcodes api POST /exercises/7/teaching/cases/import --file file=casos.csv
runcodes api GET /exercises/7/teaching/results.csv --out ./notas.csv
```

`METODO` aceita `GET`, `POST`, `PUT`, `PATCH` e `DELETE`. `--data` recebe JSON;
`--file campo=arquivo` é repetível e monta `multipart/form-data`; `--out` salva
a resposta binária. Se a resposta for binária e não houver `--out`, a CLI pede
o destino em vez de despejar bytes no terminal.

## Datas, IDs e erros

- Datas aceitam ISO 8601 com fuso (`2026-11-01T12:00:00-03:00`), UTC
  (`2026-11-01T12:00:00Z`), `datetime-local` (`2026-11-01T12:00` ou com espaço)
  e data (`2026-11-01`, interpretada como meia-noite). A CLI valida o formato
  antes de enviar e devolve código `2` com mensagem clara.
- IDs são inteiros; `--turma`, `--id`, `--exercicio`, `--caso`, `--anexo` etc.
  rejeitam texto com código `2`.
- Erros da API preservam o `detail` do DRF (incluindo erros por campo) e os
  status `400`, `401`, `403`, `404`, `409`, `5xx`.

## Saída e códigos de saída

Tabelas são alinhadas por espaço. `--json` imprime o corpo da API formatado;
respostas `204` viram `{"ok": true}`.

| Código | Significado |
| --- | --- |
| `0` | Sucesso. |
| `2` | Uso incorreto ou validação local (argumento, data, JSON, arquivo). |
| `3` | Sem sessão, `401`, `403` ou falha de CSRF. |
| `4` | Erro da API (`400`, `404`, `409`, `5xx`) ou referência `failed`/`cancelled`. |
| `5` | Rede indisponível: a API configurada não respondeu. |
| `6` | Tempo esgotado no acompanhamento da referência (a execução continua no servidor). |

## Servidor MCP local

`runcodes mcp` inicia um servidor MCP por stdio, sem dependência externa. Ele lê
uma mensagem JSON-RPC 2.0 por linha de `stdin` e escreve uma resposta por linha
em `stdout`; diagnósticos vão para `stderr`, de modo que o canal do protocolo
nunca é poluído. O processo não aceita caminhos arbitrários, não executa comandos
e só acessa `RUNCODES_API_URL`.

```json
{
  "mcpServers": {
    "runcodes": {
      "command": "python",
      "args": ["-m", "runcodes_cli.main", "mcp"],
      "env": {
        "PYTHONPATH": "/caminho/para/runcodes/cli",
        "RUNCODES_API_URL": "http://127.0.0.1:18090",
        "RUNCODES_SESSION": "sessionid=...; csrftoken=..."
      }
    }
  }
}
```

Métodos: `initialize`, `notifications/initialized` (notificação, sem resposta),
`ping`, `tools/list` e `tools/call`. A negociação responde com a versão pedida
quando ela está entre `2025-11-25`, `2025-06-18`, `2025-03-26` e `2024-11-05`;
caso contrário responde com a mais nova suportada.

Todas as ferramentas de leitura anteriores continuam disponíveis. As ferramentas
de escrita exigem IDs e argumentos explícitos; **não aceitam caminhos de
arquivo**. Uploads usam `conteudo_base64` + `nome`; downloads devolvem o conteúdo
em texto (CSV) ou Base64 (ZIP/anexo).

| Grupo | Ferramentas |
| --- | --- |
| Conta e turmas | `quem_sou`, `listar_turmas`, `mostrar_turma`, `listar_participantes`, `adicionar_participante`, `enviar_email_turma`, `consultar_outbox`, `editar_turma` |
| Exercícios | `listar_exercicios`, `listar_exercicios_arquivados`, `mostrar_config_exercicio`, `criar_exercicio`, `editar_exercicio`, `arquivar_exercicio`, `restaurar_exercicio`, `listar_fontes_exercicio`, `listar_formatos_turma`, `copiar_exercicio` |
| Casos | `listar_casos`, `criar_casos`, `editar_caso`, `remover_caso`, `importar_casos` |
| Entregas | `listar_submissoes`, `consultar_entrega`, `listar_casos_entrega`, `reprocessar_entrega`, `reprocessar_todas`, `atribuir_nota`, `listar_comentarios`, `comentar_entrega` |
| Progresso e referência | `consultar_progresso`, `validar_referencia`, `consultar_referencia`, `listar_referencias`, `cancelar_referencia` |
| Exportações | `exportar_notas`, `exportar_entregas` |
| Listas | `listar_listas`, `mostrar_lista`, `criar_lista`, `editar_lista`, `adicionar_exercicio_lista`, `remover_item_lista`, `publicar_lista`, `remover_lista` |
| Anexos | `listar_anexos`, `enviar_anexo`, `baixar_anexo`, `remover_anexo` |
| Biblioteca | `listar_biblioteca`, `copiar_biblioteca` |

Cada `tools/call` devolve `content` com um texto JSON e `isError`. Falhas da API
não derrubam o processo: viram `isError: true` com
`{"erro": {"status", "kind", "message", "detail"}}`, onde `kind` é
`unauthorized`, `forbidden`, `not_found`, `conflict`, `network`, `invalid`,
`timeout` ou `api`. Erros de protocolo usam JSON-RPC: `-32700` para JSON
inválido, `-32601` para método desconhecido, `-32602` para nome de ferramenta ou
parâmetros inválidos e `-32600` para mensagem malformada. Sem sessão, as
ferramentas respondem `401` sem chamar a rede; o servidor ainda inicia, para que
o agente mostre o erro.

## Testes

Os testes usam `unittest` da biblioteca padrão e um servidor HTTP falso em
`127.0.0.1`; não precisam de banco, Docker, navegador, SMTP, OAuth nem rede
externa. O `pytest` do ambiente do backend executa a suíte:

```sh
PYTHONPATH=cli python -m pytest cli/tests -q
# equivalente, sem pytest:
PYTHONPATH=cli python -m unittest discover -s cli/tests -t cli -q
```

A cobertura inclui cliente HTTP (CSRF por cookie e por `/session/csrf`,
multipart, download com `Content-Disposition`, `204`, erros e falha de rede),
CLI de cada grupo (incluindo login/logout, datas, arquivos e códigos de saída) e
MCP (todas as ferramentas novas, schemas, erro de API/`isError`, Base64, timeout
de referência e continuidade do processo). Há teste explícito de que uma escrita
**não é enviada** quando o CSRF não está disponível.

## Limitações e pendências

- **Autenticação:** `login` usa e-mail/senha e guarda apenas o cookie. Login com
  Authorization Code/PKCE, token revogável com escopos, renovação, cofre de
  credenciais do sistema (keyring/secret service) e OAuth remoto **continuam
  pendentes**; dependem de um provedor de autorização para clientes. O arquivo
  local é protegido por modo 0600, mas não é um cofre criptografado.
- **Somente APIs existentes:** a CLI não altera backend, frontend nem banco.
  Rotas ainda não encapsuladas podem ser chamadas pelo `api`, respeitando a
  autorização da API. Não há comando dedicado para criar/excluir turma, remover
  participante ou baixar o arquivo de uma entrega; use `api` se a rota existir
  e a conta tiver vínculo.
- **Importação de casos:** a rota do backend aceita apenas **CSV** de até 5 MB.
  Não existe rota de importação de casos em ZIP; a CLI descompacta localmente um
  ZIP com um único CSV e envia o CSV. ZIPs com mais de um CSV são recusados.
- **Nota manual:** a API só aceita nota manual em exercício de avaliação manual
  (tipo 1) e nos status previstos; a CLI não contorna essa regra.
- **SMTP:** sem SMTP configurado no servidor, `turmas email` registra a mensagem
  no outbox como `pending` e a CLI informa que a entrega externa não ocorreu.
- **Referência:** `referencia validar` depende do worker do motor. O timeout da
  CLI não cancela a execução; use `referencia cancelar`.
- **Exportação de entregas:** a rota interativa aceita até 100 entregas. Acima
  disso, a API responde erro; não há paginação própria na CLI.
- **Paginação:** as rotas usadas devolvem a lista limitada pela API; não há
  paginação explícita na CLI.
- **Códigos de situação:** a CLI traduz os códigos legados de `commits.status`
  conhecidos e imprime o número cru para códigos novos.
- **MCP:** transporte `stdio` apenas. MCP remoto com Streamable HTTP e OAuth,
  delegação de audiência/escopo e implantação própria não existem.
