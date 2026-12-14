# Backend Django do mecha.run.codes

O Compose na raiz sobe Caddy, Django e uma base de homologação local PostgreSQL 18
inicializada com o schema legado. O mockup é servido em `http://127.0.0.1:18090/`
e a API fica na mesma origem em `/api/v1/`. A definição OpenAPI está em
[openapi.yaml](openapi.yaml).

Para iniciar a instalação local já criada no Docker rootless, use na raiz do
checkout:

```sh
./iniciar.sh
```

O script carrega Docker/Compose via Nix quando necessário, inicia os containers
existentes sem recriar o banco e abre o site no navegador. Para um ambiente
novo sem esses containers, siga os passos de instalação abaixo.

O estado do Docker local (banco, entregas e imagens) fica em
`~/.local/share/runcodes-docker`; `RUNCODES_DOCKER_STATE` muda a pasta. Não use
`/tmp`, que é limpo pelo sistema. Se a pasta tiver um `compose.env`, carregue-o
com `. ~/.local/share/runcodes-docker/compose.env` antes de usar `docker compose`.

```sh
export RUNCODES_POSTGRES_PASSWORD="$(openssl rand -hex 32)"
export RUNCODES_DB_PASSWORD="$(openssl rand -hex 32)"
docker compose up -d --build --wait
docker compose run --rm web .venv/bin/python manage.py migrate --noinput
```

Guarde essas duas senhas em configuração local protegida e reutilize-as ao
reiniciar a mesma instalação. Em volumes PostgreSQL existentes, as senhas
precisam corresponder às dos papéis `postgres` e `runcodes`. A inicialização
só define senhas em volumes novos. Para trocar as de um volume existente,
altere os papéis no PostgreSQL e atualize a configuração dos serviços juntos.

Para ativar o perfil `grading`, configure `RUNCODES_DOCKER_SOCKET` com o
caminho de um daemon Docker dedicado à correção, preferencialmente rootless.
O daemon precisa ter acesso ao diretório configurado em
`RUNCODES_GRADING_WORK` e às imagens do corretor. O socket dá aos workers os
privilégios desse daemon.


As migrações são uma etapa independente do deploy. A tabela legada `courses`
foi inspecionada pelo Django e mapeada como `LegacyCourse`, com a gestão do
schema mantida no legado. A imagem de desenvolvimento antiga do PostgreSQL
contém a versão 12.22. O Compose novo constrói o PostgreSQL 18 a partir do
submódulo e inicializa um volume próprio para homologação.

## Operação da homologação

A rota `/api/v1/health` verifica o processo. `/api/v1/ready` verifica a
conexão com PostgreSQL e responde 503 se a conexão falhar. O coletor Prometheus
pode acessar `web:8000/internal/metrics` na rede do Compose. Caddy bloqueia
essa rota no acesso externo. As métricas têm cardinalidade por nome de rota e
status. Gunicorn registra método, caminho, status e duração em microssegundos.

O contêiner usa um processo Gunicorn com duas threads. A configuração padrão
fecha a conexão de banco ao concluir a requisição. A coleta de métricas
é local ao processo, portanto o número de processos deve permanecer em um até
adotar agregação multiprocesso. O papel Django lê as tabelas legadas usando os
modelos mapeados. A primeira migração registra os modelos no estado do Django
e as tabelas seguem sob gestão do legado.

O login e logout da API usam sessão Django e CSRF. A rota
`GET /api/v1/session/csrf` fornece o token para o cabeçalho `X-CSRFToken`.
O login recebe e-mail e senha em JSON e devolve o token rotacionado. A conta
Django usa o e-mail como nome de usuário. A transição das contas CakePHP e a
identidade institucional estão na etapa 3 do plano.

## Identidade e acesso acadêmico

A recuperação recebe e-mail em `POST /api/v1/session/recovery` com CSRF.
O link de uso único é enviado para contas Django ativas com senha. Na VM,
o SMTP fica isolado no Compose. O reset invalida o token depois de alterar
a senha. O domínio público usado no link é configurado em
`RUNCODES_PUBLIC_HOST` e `RUNCODES_PUBLIC_HTTPS`.

A autenticação institucional segue Google OpenID Connect, integração já
presente no CakePHP. Configure `RUNCODES_GOOGLE_CLIENT_ID`,
`RUNCODES_GOOGLE_CLIENT_SECRET`, `RUNCODES_GOOGLE_HOSTED_DOMAIN` e
`RUNCODES_GOOGLE_REDIRECT_URI`. O callback é
`/api/v1/session/google/callback`. A conta deve trazer e-mail verificado
do domínio configurado e corresponder a uma conta confirmada no
legado. No primeiro acesso o Django cria uma conta sem senha local.
A sessão Django usa o e-mail como nome de usuário e consulta os vínculos no
legado a cada acesso acadêmico. Durante a transição, contas CakePHP sem Google
continuam acessando o legado e recebem conta Django por redefinição
administrada quando forem migradas. A senha antiga permanece no CakePHP.

### Contas novas e primeiro administrador

Em uma instalação nova, crie o primeiro administrador no servidor. A senha
vem de `RUNCODES_ADMIN_PASSWORD` ou de um prompt, nunca de um argumento. O
comando valida a senha, recusa e-mails que já existem e não altera contas
existentes.

```sh
docker compose run --rm -e RUNCODES_ADMIN_PASSWORD web \
  .venv/bin/python manage.py create_administrator --email admin@exemplo.br --name "Administrador" --no-input
```

Depois, em **Administração acadêmica → Contas → Nova conta**, o administrador
informa e-mail, nome e papel. `POST /api/v1/administration/accounts` cria o
cadastro acadêmico (`confirmed=false`) e a conta Django sem senha em uma só
transação e envia pelo SMTP um link de uso único. Se o envio falhar, nada é
gravado e a API responde 503. A pessoa define a senha pelo link, que expira
conforme `PASSWORD_RESET_TIMEOUT` (3 dias por padrão), e a conta passa a
`confirmed=true`. `POST /api/v1/administration/accounts/{email}/invite`
reenvia o convite de uma conta pendente e invalida o link anterior. Contas
já ativadas recusam o reenvio, e uma conta suspensa não se reativa pela
recuperação de senha.

As rotas acadêmicas expõem a turma, o exercício, o resultado da submissão e
seu arquivo pelo volume de armazenamento. Um aluno pode consultar a própria
submissão. Monitores e professores consultam entregas da turma. O administrador
tem acesso global. A API consulta a nota no PostgreSQL e serve o arquivo do
diretório de entregas configurado. A integração local testa a matriz de
papéis e o reset com PostgreSQL. O callback Google foi exercitado com respostas
simuladas do provedor. O login institucional real depende do cadastro do
callback e das credenciais OAuth da instalação.

## Qualidade e testes

A CI roda `ruff check`, `ruff format --check`, a suíte rápida e a
comparação com o OpenAPI versionado. A suíte nomeada de integração roda
contra o PostgreSQL da homologação e valida permissões, links de recuperação
e concorrência de redefinição com duas conexões reais.

Os testes de operação em `tests/test_administration_operations.py` precisam
do schema legado e por isso ficam fora da suíte rápida: sem `RUNCODES_DB_HOST`
eles são ignorados. Com a base de teste já preparada, rode:

```sh
PGPASSWORD=asdasd33 RUNCODES_DB_HOST=127.0.0.1 RUNCODES_DB_PORT=55432 \
RUNCODES_DB_PASSWORD=asdasd33 .venv/bin/pytest \
  tests/test_administration_operations.py -q --reuse-db
```

Os horários acadêmicos legados foram gravados como horários locais sem fuso.
`RUNCODES_LEGACY_TIME_ZONE` configura o fuso do Django e da sessão PostgreSQL
e tem padrão `America/Sao_Paulo`, que coincide com o legado observado na VM.
Os testes cobrem o instante de abertura e confirmam que uma atividade já
aberta continua consultável no prazo e depois dele. O bloqueio do envio no
prazo pertence ao endpoint de entrega da etapa 4.

## Jornada conectada de entrega

O endereço `http://127.0.0.1:18090/` abre o mockup conectado ao
Django. Para a homologação com correção Python, use o perfil `grading` do
Compose e carregue
a imagem Python de correção fixada no manifesto. Em Docker rootless,
`RUNCODES_DOCKER_SOCKET` aponta para o socket e `RUNCODES_GRADING_WORK` para
um diretório de trabalho no mesmo host.

A API recebe multipart em `POST /api/v1/exercises/{id}/submissions`, com
campos `file` e `attempt` (UUID). A primeira aceitação retorna 201. O mesmo
arquivo e UUID recuperam o recibo com 200, mesmo após o prazo. Trocar os
bytes sob o mesmo UUID retorna 409. A escrita do arquivo temporário ocorre
antes da transação. Um lock por tentativa serializa a publicação do arquivo
e o registro da entrega. Falhas antes da publicação deixam um temporário.
Falhas entre a publicação e o commit podem deixar um objeto sem referência.

O comando `manage.py reconcile_uploads` remove temporários e objetos web
sem referência com mais de 24 horas. Aguarde o término da janela de
24 horas para o caso de um processo interrompido. A limpeza de objetos
publicados usa o mesmo lock da tentativa e consulta o banco antes de
remover o arquivo. O comando pode ser executado separadamente pela operação.

O [teste Playwright](../deploy/verification/journey.spec.cjs) verifica envio,
reenvio da tentativa, nota por caso e recuperação do recibo pelo histórico.
O [script de homologação](../scripts/check-stage4.sh) cria uma turma e conta
sintéticas em um Compose já ativo e executa esse cenário. Use
`RUNCODES_COMPOSE_PROJECT` para selecionar o projeto e `RUNCODES_CHROMIUM`
para utilizar um Chromium local.

## Fluxos de professor e administração

As operações usam a mesma sessão e o mesmo CSRF da jornada do aluno.
Consulte [OpenAPI](openapi.yaml) para os corpos e códigos de resposta.

| Rota sob `/api/v1` | Acesso |
| --- | --- |
| `/administration/universities` e `/administration/courses` | Administrador lista, cadastra e edita. |
| `/administration/statistics` | Administrador lê os agregados de contas, turmas, exercícios, entregas, logs e e-mails. |
| `/administration/logs` | Administrador consulta a auditoria paginada, com filtros por e-mail e por trecho da ação. |
| `/administration/mail-logs` | Administrador consulta o histórico de e-mails, filtrando por destinatário e por aberto/não aberto. |
| `/administration/accounts` e `/administration/activity` | Administrador pesquisa e edita contas e consulta as últimas 100 entregas. |
| `/teaching/profile` e `/teaching/catalog` | Sessão recebe suas permissões globais. Docentes autorizados consultam instituições e disciplinas para o editor. |
| `/teaching/offerings` e `/teaching/offerings/{id}` | Professor global ou administrador cria a turma. Professor da turma ou administrador edita. |
| `/enrollments` | Aluno autenticado entra em uma turma pelo código, quando a matrícula está aberta; repetir o código é idempotente. |
| `/offerings/{id}/enrollments` | Monitor consulta. Professor gerencia alunos e monitores. Administrador gerencia também professores, preservando um professor ativo. |
| `/offerings/{id}/exercises` e `/exercises/{id}` | Professor da turma ou administrador publica e edita com datas e formatos explícitos. |
| `/exercises/{id}/teaching/cases` e `/exercises/{id}/teaching/auxiliary` | Professor da turma ou administrador gerencia casos e anexos, inclusive anexos por caso. |
| `/exercises/{id}/auxiliary/{file_id}` | Aluno matriculado baixa os anexos auxiliares publicados no exercício visível; a equipe também lê, inclusive antes da abertura. Arquivos de caso não entram nessa visão. |
| `/offerings/{id}/teaching/sources` | Professor copia exercícios de suas turmas ou que foram explicitamente compartilhados. Administrador pode copiar qualquer exercício original ativo. |
| `/teaching/exercises/{id}/zip-profile` | Equipe lê o perfil de projeto ZIP; professor ou administrador habilita linguagem e ponto de entrada. |
| `/exercises/{id}/teaching/archive` | Professor da turma ou administrador arquiva ou restaura o exercício na turma, preservando entregas. |
| `/exercises/{id}/teaching/{results,results.csv,submissions.zip}` | Equipe da turma ou administrador consulta as últimas 100 entregas ou exporta resultados. |
| `/submissions/{id}/teaching/{grade,requeue}` | Professor ou administrador lança nota em exercício manual. Equipe da turma ou administrador recoloca uma entrega automática concluída na fila. |
| `/exercises/{id}/teaching/jobs` | Equipe da turma ou administrador acompanha e baixa exportações em segundo plano. Professor ou administrador solicita reprocessamento em lote. |

Os endpoints de operação são somente leitura. `logs` e `mail_logs` são
tabelas legadas mapeadas como `managed=False`: a API não grava auditoria,
não envia e-mail, não reenvia convites e não altera aberturas. O histórico
de e-mails expõe apenas destinatário, assunto, data de envio e aberturas;
o corpo da mensagem e o hash de abertura ficam fora da resposta porque
podem carregar links de uso único e credenciais. As listas usam paginação
de 50 itens por página (máximo 100) e recusam filtros com mais de 255
caracteres.

O lote de casos aceita até 25 pares e 1 MB no total. A API aceita pares
de texto e arquivos, com comparação textual, numérica ou binária e
tempo de CPU por caso. Memória, pilha e tamanho de saída seguem os
limites configurados no motor. Cada anexo aceita até 1 MB e nomes
repetidos são rejeitados. A edição de arquivos e casos exige que as
correções do exercício tenham terminado. A remoção de um caso exige
que nenhum resultado registrado faça referência a ele. A cópia de um
exercício usa os arquivos no volume local e aceita até 100 casos,
200 anexos e 25 MB no total. O CSV é transmitido
em partes. O ZIP aceita até 100 entregas e 25 MB, usa disco temporário acima
de 2 MB e informa qual entrega está indisponível caso falte um arquivo.
O reprocessamento atualiza a fila e limpa o resultado anterior em uma
transação. A correção ocorre no motor e o recibo da entrega expõe seu estado.

No mockup conectado, professores e administradores têm acesso aos formulários
de turmas, matrículas, exercícios, casos e arquivos. A equipe da turma pode
abrir **Ver entregas da turma** para visualizar os resultados e baixar
CSV e ZIP. Monitores também consultam matrículas. A área **Administração
acadêmica** reúne instituições, disciplinas, contas e a atividade recente.
O teste de jornada usa contas sintéticas de aluno, monitor, professor e
administrador. Na VM, um ensaio separado enviou 25 casos e um arquivo auxiliar
pela API. O motor Python corrigiu a solução com nota 10 e a exportação ZIP
recuperou o arquivo original. O lote levou 0,43 s e o ZIP com uma entrega
levou 0,006 s em um único ensaio local.

A suíte de integração usa PostgreSQL e um diretório temporário no volume
do Compose. Execute na homologação.

```sh
docker compose exec -T web .venv/bin/python manage.py shell < backend/tests/smoke_academic.py
```

### Projetos ZIP

O professor habilita ZIP por exercício em **Editar exercício → Projeto ZIP**
(`PUT /api/v1/teaching/exercises/{id}/zip-profile`). O perfil define a
linguagem (`c`, `cpp`, `java`, `py` ou `make`) e, para Python, o ponto de
entrada. Habilitar acrescenta o formato `zip` aos formatos aceitos, e
`DELETE` o remove. A leitura do perfil vale para quem lê a turma. A cópia de
um exercício leva o perfil junto. A tabela `exercise_zip_profiles` pertence
ao Django, e o motor lê dela a coluna `entry_point`.

`POST /api/v1/exercises/{id}/submissions/inspect` valida o ZIP e devolve a
árvore, a pasta externa ignorada e os fontes usados, sem criar entrega. O
envio repete a mesma validação e guarda o ZIP original byte a byte.

Política de aceitação, aplicada pelo servidor e repetida pelo motor:

- Limites: 5 MB compactados, 25 MB descompactados (contados nos bytes
  realmente lidos), 200 arquivos e 8 níveis de pastas.
- Recusados: caminhos absolutos, com `..` ou unidade de disco, links e
  arquivos especiais, ZIP com senha ou corrompido, e nomes duplicados depois
  de normalizar Unicode e ignorar maiúsculas. Uma barra invertida vale como
  separador de pasta, como no PowerShell 5.1.
- Os nomes são extraídos em Unicode composto (NFC). Um ZIP do macOS, que
  guarda acentos decompostos, abre `ação.txt` do mesmo jeito que no editor do
  aluno.
- Uma única pasta externa que envolve o projeto é ignorada, assim como
  `__MACOSX` e `.DS_Store`. O Makefile precisa ficar na raiz do projeto.
- Nomes de arquivos de código só podem ter letras (com acentos), números e
  `. + - _ /`, porque o script do corretor recebe a lista sem aspas. Arquivos de
  dados podem ter espaços.
- Linguagens compiladas recebem todos os fontes do projeto. Python usa o
  ponto de entrada configurado, senão `main.py` ou `__main__.py` na raiz, senão
  o único `.py`. Projetos com Makefile seguem o fluxo antigo do Makefile.
- Em C e C++, o motor passa `-I` para cada pasta que tem cabeçalhos
  (`.h`, `.hpp`), por `include_flags` no `container.config`. Pastas com
  nomes fora da regra acima ficam de fora. Os scripts das imagens de C e C++
  precisam da versão que lê `${include_flags}` (imagens a reconstruir).

### Processamento em lote

Depois de aplicar as migrações, habilite o processo docente do Compose.
Ele usa a imagem do backend, PostgreSQL e o mesmo volume local.

```sh
docker compose exec -T web .venv/bin/python manage.py migrate --noinput
docker compose --profile teaching up -d teaching-jobs
```

O reprocessamento seleciona a última tentativa de cada aluno disponível
no momento do pedido, até 5.000 alunos. A tarefa informa quantas entregas
voltaram à fila e quantas foram ignoradas, por exemplo por estarem em
correção. O progresso da correção é consultado na entrega.

A exportação aceita até 2.000 arquivos e 250 MB em segundo plano. A tarefa
mostra o estado e disponibiliza o ZIP por sete dias. Em caso de interrupção
do processo durante a tarefa, o PostgreSQL libera a reserva e a operação
volta a ficar disponível para o processador. O comando
`manage.py run_teaching_jobs --once` processa até uma tarefa. O comando
contínuo limpa tarefas e ZIPs vencidos.

### Correspondência das rotinas do PHP

| Rotina legada | Operação correspondente no deploy Python |
| --- | --- |
| Coleta de sessões expiradas | `manage.py clearsessions` para o armazenamento de sessões Django. |
| Fila de correção e recuperação | Serviço `worker` e comando `manage.py grading_queue` para falhas esgotadas. |
| Monitoramento | Readiness e métricas Prometheus, incluindo o alerta de tentativas esgotadas. |
| Backup | PostgreSQL e volume local, com cópia coordenada e restauração em ambiente isolado prevista na etapa 11. |
| Envio de mensagens e avisos | A recuperação de senha usa SMTP. Em uma instalação existente, identifique os envios legados que precisam continuar durante o corte. |
| Arquivamento em S3 e geração de dados de exemplo | Armazenamento local e fixtures de homologação. |

Durante a troca de uma instalação existente, a operação confirma cada
rotina ativa e mantém um único agendador por tarefa. [Inventário do legado](../deploy/verification/legacy-contract.md)

## Migração do acervo histórico

Use o dump do PostgreSQL e a exportação de arquivos do mesmo ponto de
corte, com as escritas suspensas durante a captura final. Restaure o dump
num banco isolado com o schema legado, aplique as migrações do Django
nessa cópia e aponte o serviço de migração para ela. Mantenha o banco e
o armazenamento originais disponíveis para recuperação.

Organize a exportação em quatro diretórios abaixo de uma única raiz.
Se os contêineres de origem usarem nomes com prefixo, remova o prefixo
apenas do nome da pasta de categoria. Preserve a grafia, o conteúdo e o
caminho interno de cada arquivo.

| Diretório | Chaves internas esperadas |
| --- | --- |
| `commits/` | Chave original de `commits.aws_key`, como `22/solucao.py` |
| `cases/` | `ID/in`, `ID/out` e `ID/files/NOME` |
| `files/` | `exercisefiles/ID/NOME` e `compilationfiles/ID/NOME` |
| `outputfiles/` | Artefatos exportados, como `ID_DA_ENTREGA.zip`, quando existentes |

Com o Compose apontando para o banco restaurado e a exportação legível
pelo usuário do contêiner, execute:

```sh
export ARCHIVE_EXPORT=/caminho/absoluto/da/exportacao
docker compose run --rm -v "$ARCHIVE_EXPORT:/legacy-export:ro" web \
  .venv/bin/python manage.py migrate_historical_archive /legacy-export
docker compose run --rm -v "$ARCHIVE_EXPORT:/legacy-export:ro" web \
  .venv/bin/python manage.py migrate_historical_archive /legacy-export --apply
docker compose run --rm -v "$ARCHIVE_EXPORT:/legacy-export:ro" web \
  .venv/bin/python manage.py migrate_historical_archive /legacy-export --verify
```

O primeiro comando inventaria e verifica as referências, sem gravar arquivos.
Resolva ausências e divergências antes de aplicar. A cópia publica cada
arquivo após verificá-lo por SHA-256 e preserva arquivos idênticos já no
destino. Repita o mesmo comando após uma interrupção. A etapa final compara
os arquivos do volume com a exportação e deve retornar `pending: 0` e
`identical` igual a `files`. O comando lê as referências do PostgreSQL e
preserva os IDs, datas e notas presentes no dump. A migração dos arquivos
não coloca entregas na fila de correção.

Execute `scripts/check-historical-archive.sh` para ensaiar em um projeto
Compose descartável. O script restaura um dump PostgreSQL em outro banco,
copia os arquivos para um volume vazio e confere três tentativas pela API.
A liberação do piloto também exige verificar uma amostra da instalação
migrada e ensaiar o retorno ao legado conforme a etapa 11.

### Recibos, prévia e acompanhamento

O histórico mostra o número e o horário de cada tentativa, com fuso
explícito, e dá acesso ao download do arquivo enviado. A resposta
do corretor usa diagnósticos estruturados. Saídas privadas de teste
e caminhos internos do compilador ficam no servidor.

O docente pode abrir a **Prévia como aluno** para conferir enunciado,
formatos, janela de envio e partes dos exemplos marcadas para divulgação.
A inspeção da solução de referência valida o arquivo e a configuração
dos casos antes da publicação. A execução isolada da solução de
referência tem um item próprio no plano.

O reprocessamento percorre lotes de até 100 entregas, exibe o progresso
e lista as tentativas ignoradas. A ação de repetição seleciona somente
as entregas pendentes da tarefa anterior. O comando
`manage.py run_teaching_jobs --once` processa até um lote. As exportações
ZIP exibem o erro se o arquivo final não puder ser gerado.

A [prévia unkernel](../deploy/verification/unkernel/README.md) é um
experimento arquivado. A decisão de 25/11/2026 mantém o Docker como executor
oficial no piloto e na produção; o servidor continua responsável pelas
entregas e pelas notas oficiais.

## Solução de referência em fila isolada

O professor pode enviar a solução de referência em **Conferir solução de
referência → Executar referência**. A API grava o arquivo e uma linha
`reference_runs`; o worker `python -m rcc.reference` (serviço
`reference-worker` no perfil `grading`) executa os casos com a mesma imagem,
o mesmo `monitor` e os mesmos limites de uma entrega, mas **não escreve em
`commits`**. O professor vê a nota esperada, a nota obtida, os casos corretos e
a comparação entre saída esperada e obtida.

Rotas: `POST/GET /api/v1/exercises/{id}/teaching/reference-runs`,
`GET .../{run_id}` e `POST .../{run_id}/cancel`. Só a equipe da turma acessa.
O worker recupera execuções interrompidas depois de
`RUNCODES_REFERENCE_LEASE_SECONDS` (900 s por padrão), com até duas
tentativas. O ensaio
[`reference_flow.py`](../deploy/verification/reference_flow.py) valida
referência correta, resposta errada, erro de sintaxe, cancelamento, retomada e
que nenhuma entrega oficial é criada.

## Importação e exportação grandes

A importação de casos por CSV (`POST .../teaching/cases/import`) cria uma
tarefa `import` em segundo plano. O CSV é UTF-8 com as colunas `input` e
`output` e, opcionalmente, `seconds`, `output_type` e `abs_error`; aceita até
5.000 linhas e 5 MB. Cada linha inválida entra em `item_errors` com o número da
linha, e a tarefa continua. A retomada usa `processed`: uma interrupção não
repete as linhas já tentadas.

A exportação ZIP em segundo plano grava `processed` a cada lote, registra
arquivos ausentes em `item_errors` sem abortar o restante e pode ser retomada
pelo botão **Tentar novamente** ou por
`POST /api/v1/exercises/{id}/teaching/jobs/{job_id}/retry`. Tarefas presas em
`running` por mais de uma hora voltam para a fila, até três tentativas.
`GET .../teaching/jobs` e `.../jobs/{id}` expõem `processed`, `total`,
`item_errors`, `skipped_submissions` e o link do ZIP. O ensaio
[`teaching_jobs_flow.py`](../deploy/verification/teaching_jobs_flow.py)
verifica linhas inválidas, arquivo ausente, ZIP final e retomada.

## Metadados de execução da correção

Cada publicação oficial grava uma linha em `grading_executions` com o executor
(`docker` ou `unkernel`), a versão/identificador do runtime e os metadados da
execução. O motor grava na mesma transação da nota e dos resultados por caso;
uma republicação cria uma nova linha. `GET /api/v1/submissions/{id}` devolve
`execution` com `executor`, `runtime` e `created_at`, e o recibo mostra essa
informação. A migração `core.0011` cria a tabela sem alterar `commits`.

### Contas sem SMTP para um piloto fechado

Quando a instalação ainda não tem SMTP, o comando `create_account` cria a
conta acadêmica e a conta Django confirmadas, com senha local, sem enviar
e-mail. A senha vem de `RUNCODES_ACCOUNT_PASSWORD` ou de um prompt; nunca de
um argumento. O comando recusa e-mails duplicados.

```sh
docker compose run --rm -e RUNCODES_ACCOUNT_PASSWORD web \
  .venv/bin/python manage.py create_account \
    --email aluno1@escola.invalid --name "Aluno 1" --role aluno --no-input
```

Papéis: `aluno`, `monitor`, `professor` e `administrador`; `--university ID`
é opcional. A tela **Nova conta** continua dependendo do SMTP e deve ficar
desativada nesse modo. Para redefinir a senha de uma conta já criada, use
`manage.py changepassword <email>` (o cadastro acadêmico já está confirmado).
O primeiro administrador continua sendo criado por `create_administrator`.

## Comentários de feedback na entrega

A equipe da turma pode publicar comentários em uma entrega. `GET` e `POST
/api/v1/submissions/{id}/comments` são autorizados pela mesma regra da entrega:
o aluno lê os próprios comentários; monitor, professor e administrador leem e
publicam. O texto é limitado a 10.000 caracteres e fica na tabela
`submission_comments`, separada do schema legado. O mockup exibe e
publica esses comentários na página da submissão.

## Suporte: FAQ, tickets e avisos

As tabelas legadas `questions`, `tickets` e `alerts` são mapeadas por modelos
`managed = False` e continuam sob gestão do schema antigo. O contrato está em
`apps/core/support.py` e as rotas em `config/urls.py`.

| Rota sob `/api/v1` | Acesso |
| --- | --- |
| `/faq` e `/faq/{id}` | Leitura pública; criação, edição e exclusão por administrador. |
| `/tickets` e `/tickets/{id}` | Aluno autenticado criar e consultar os próprios; administrador lista todos e edita. |
| `/tickets/{id}/close` e `/tickets/{id}/solve` | Administrador fecha (`status=1`) ou marca como resolvido (`solved=true`). |
| `/alerts` e `/alerts/{id}` | Usuário autenticado lê avisos válidos; administrador vê todos e faz o CRUD. |
| `/alerts` (POST) | Administrador publica com tipo, destinatários, turma opcional, validade, título e mensagem. |

O FAQ aceita `?search=` (até 350 caracteres). As listagens devolvem até 500
registros. Avisos vencidos não aparecem para usuários comuns, mas continuam
disponíveis para o administrador. A tabela `tickets` tem um único campo
`message`, sem coluna de resposta: a resposta do administrador atualiza esse
texto, sem histórico separado.

A página `mockup-novo-site/src/pages/suporte.ts` cobre `#/faq`, `#/suporte`,
`#/admin/faq`, `#/admin/tickets` e `#/admin/avisos`. Ela ainda não é importada
por `main.ts`; a entrada no menu e o `import` serão integrados no checkout
principal.

**Fora deste MVP:** mensagens (`MessagesController`), logs de auditoria,
estatísticas e integração Slack. Elas não têm rota nem tela nesta entrega.

Os contratos sem banco rodam na suíte normal. A integração com as tabelas
legadas é opt-in e executa numa transação com rollback:

```sh
RUNCODES_DB_HOST=127.0.0.1 RUNCODES_DB_PORT=55432 \
RUNCODES_DB_PASSWORD=... RUNCODES_SUPPORT_DB_TESTS=1 \
.venv/bin/python -m pytest tests/test_support_api.py -q
```
