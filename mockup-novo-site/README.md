# mecha.run.codes — front-end do piloto (estilo KDE Breeze)

Este é o front-end do **mecha.run.codes**, sucessor do run.codes. Ele é **sempre conectado à API Django**: autentica
na API, hidrata turmas/exercícios/envios/notas do PostgreSQL e usa a fila real do
motor para corrigir. Não há mais modo de demonstração nem `?modo=real`.

## Como abrir

A aplicação é servida pelo Caddy da pilha local:

```text
http://127.0.0.1:18090/
```

Não abra `index.html` direto do disco: sem o mesmo origin da API o navegador
bloqueia as chamadas. Para subir a pilha, veja `deploy/pilot.env.example` e o
`compose.yaml` na raiz do repositório.

Contas do piloto são criadas pelo responsável com `create_account`; não há
cadastro público nem envio de e-mail. Exemplos usados nos testes locais:

```text
aluno@local.invalid      / aluno-local-12345
professor@local.invalid  / professor-local-12345
admin@local.invalid      / admin-local-12345
```

## Desenvolvimento

```bash
export PATH="$HOME/.npm-global/bin:$PATH"
npm install          # só na primeira vez (esbuild + typescript)
npm run watch        # recompila dist/app.js a cada mudança em src/
npm run check        # verifica os tipos
npm run build        # gera dist/app.js (arquivo versionado)
node scripts/verificar.mjs  # fumaça: abre a URL do piloto e confere a tela de entrada
```

`dist/app.js` é versionado. Depois de alterar `src/`, rode `npm run build` e
commite o bundle junto.

## O que está ligado na API

- Login, logout e sessão por cookie/CSRF.
- Turmas do usuário, criação de turma, exercícios e histórico de envios.
- Envio de arquivo único ou ZIP, acompanhamento de fila/compilação/execução,
  casos, nota e comentários.
- Edição de exercício e casos de teste, importação de casos por ZIP, validação
  de solução de referência e reprocessamento de entregas.
- Participantes: adicionar por e-mail, trocar papel e bloquear/reativar.
- Matrícula do aluno por código, com abertura/fechamento controlado pelo professor.
- Notas e estatísticas calculadas a partir dos envios reais, exportações CSV e
  ZIP servidas pela API, download do arquivo original da entrega e nota manual.
- Arquivar, restaurar e copiar exercícios entre turmas.
- Perfil de projeto ZIP no editor de exercício.
- Listas com abertura/prazo comuns e publicação em lote.
- Configurações da turma: exclusão segura e outbox de e-mail sem SMTP.
- Estatísticas históricas por turma/exercício/período.
- Administração acadêmica: contas, atividade, instituições e disciplinas.
- Suporte: FAQ, tickets e avisos (`#/faq`, `#/suporte` e telas `#/admin/*`).
- Biblioteca de exercícios públicos, com busca, detalhe e cópia para uma turma.
- Perfil autenticado e recuperação de senha; OAuth Google pronto no código, sem
  validação externa nesta instalação.
- Operação administrativa somente leitura: estatísticas, logs e histórico de
  e-mails.
- Progresso aluno × exercício e comparação esperado × obtido por caso.
- Anexos de exercício e arquivos de caso.

### Formato do ZIP de casos de teste

O ZIP mantém o formato simples existente: arquivos `1.in` e `1.out` formam um
caso de stdin/stdout. Para casos que usam arquivos, o identificador do caso
fica antes do sufixo: `2.input/entrada.txt` fornece um arquivo que o programa
abre com esse nome; `2.expected/resultado.txt` define o arquivo que o corretor
vai comparar. Os pares podem ser combinados:

```text
1.in                         entrada stdin
1.out                        saída stdout esperada
2.input/entrada.txt          arquivo lido pelo programa
2.out                        saída stdout esperada
3.in                         entrada stdin
3.expected/resultado.txt     arquivo de saída esperado
4.input/dados.txt            arquivo lido pelo programa
4.expected/resultado.txt     arquivo de saída esperado
```

Cada caso precisa de exatamente uma modalidade de entrada (`.in` ou `.input/`)
e uma modalidade de saída esperada (`.out` ou `.expected/`). Os arquivos devem
ser UTF-8; os nomes dentro de `.input/` e `.expected/` devem ser simples, e a
entrada mais a saída esperada do caso podem somar até 1 MB. Rode
`npm run test:zip` para testar a interpretação deste formato (Node.js 22 ou
superior).

Ainda sem contrato completo no backend: mensagens, Slack e calendário. A CLI/MCP local existe; MCP remoto/PKCE continuam pendentes. As páginas antigas de UI "real" foram removidas;
`src/real-data.ts` é a única ponte com a API. O checklist do que ainda falta
portar do PHP está em
[PLANO-MIGRACAO-PYTHON.md](../PLANO-MIGRACAO-PYTHON.md#checklist-detalhado-de-paridade-para-retirar-o-php).

## Estrutura

```text
index.html            casca; carrega css/app.css e dist/app.js
css/                  tokens, base, layout, componentes e páginas
src/
  main.ts             rotas (#/caminho), tema, carga inicial da API
  real-data.ts        cliente da API e hidratação do estado
  router.ts layout.ts casca do site e roteador
  ui.ts               h() para criar DOM, ícones e componentes
  store.ts data.ts    cache de renderização e dados de apoio
  grading.ts          upload e acompanhamento da submissão
  zip-profile.ts      perfil de projeto ZIP do exercício
  admin-api.ts        cliente da administração acadêmica
  estatisticas-historicas.ts  página de séries históricas
  anexos.ts           anexos de exercício e arquivos de caso
  progresso.ts        situação aluno × exercício
  pages/              auth, perfil, inicio, turmas, turma, exercicio, editor,
                      submissao, administracao, suporte, biblioteca,
                      operacao, turma-config, estatisticas-historicas
scripts/verificar.mjs fumaça HTTP/Chromium da tela de entrada
```

## Limites conhecidos

- Sem SMTP validado: recuperação/convite e e-mail para turma têm código e
  outbox, mas envio externo não foi exercitado; mensagens de turma ficam
  pendentes. OAuth Google também não foi validado externamente.
- Listagens administrativas e exportações têm limites da API (100 registros;
  exportação ZIP até 100 entregas).
- A nota manual só se aplica a exercícios de avaliação manual (`type=1`).
- A matrícula por código só funciona com a turma aberta para matrícula.
- Tabelas largas rolam na horizontal no celular.
