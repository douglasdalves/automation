# Homelab Automation

<mark style="background-color: #e8f5e9; color: #1b5e20;">Controle o homelab pelo Telegram: consulte o estado do host, opere containers e execute deploys por comandos ou pedidos em linguagem natural.</mark>

## Ficha do projeto

| Campo | Descrição |
| --- | --- |
| **Projeto** | Homelab Automation |
| **Objetivo** | Centralizar consultas e operações do homelab e automatizar tarefas de manutenção. |
| **Interface** | Bot do Telegram com comandos e suporte a linguagem natural por IA. |
| **Camada de execução** | Servidor MCP via HTTP, integrado a serviços do sistema, Docker e scripts locais. |
| **Ambiente principal** | Raspberry Pi / host local do homelab. |
| **Python** | 3.8+; a CI verifica sintaxe, lint e tipos em Python 3.8 e 3.11. |
| **Áreas cobertas** | Saúde do sistema, Docker, deploy, sincronização de configurações e finanças. |
| **Controle de acesso** | ID permitido configurado em `TELEGRAM_ALLOWED_USER_ID`. |

## Resumo operacional

<mark style="background-color: #e8f5e9; color: #1b5e20;">Envie um comando para executar uma rotina conhecida ou descreva a tarefa em uma mensagem. O bot valida o acesso, encaminha a operação ao MCP e devolve o resultado real no Telegram.</mark>

1. **Solicite uma ação** no Telegram, por comando ou texto livre.
2. **O bot valida sua identidade** usando o ID permitido.
3. **A solicitação é encaminhada:** comandos conhecidos seguem para seus handlers; texto livre segue para a IA com a lista atual de ferramentas MCP.
4. **A ferramenta executa a operação** no host — por exemplo, consultar métricas, gerir um container ou iniciar um deploy.
5. **O bot retorna o resultado** ou informa claramente a falha.

Para texto livre, a IA pode solicitar ferramentas MCP e usar as respostas reais dessas ferramentas para formular a resposta. A integração usa um provedor compatível com `POST /chat/completions` e tool calling.

## Ações disponíveis

| Preciso... | Use |
| --- | --- |
| Consultar CPU, memória, disco, uptime e containers ativos | `/status` |
| Verificar serviços, containers, configurações e último backup financeiro | `/diagnostico` |
| Atualizar o repositório e aplicar o deploy geral | `/deploy` |
| Sincronizar somente os arquivos de configuração | `/deploy_sync` |
| Atualizar o agente de releases e reiniciar seu timer | `/deploy_infra` |
| Consultar versões da API e do dashboard do Finance | `/versao` |
| Consultar finanças atuais ou de um mês com `/finance Mmm/aa` e `/finance_invest Mmm/aa`, lançar uma conta fixa ou iniciar backup | `/finance`, `/finance_invest`, `/finance_contas`, `/conta_fixa`, `/finance_bkp` |
| Reiniciar um serviço permitido | `/restart_service` |
| Iniciar, parar ou reiniciar um container Docker | `/start_docker`, `/stop_docker`, `/restart_docker` |
| Criar/iniciar um container via Compose | `/create_docker` |
| Ver a lista de comandos | `/options` |

Também é possível descrever o pedido em linguagem natural. A IA só deve afirmar que uma ação ocorreu quando a ferramenta retornar esse resultado.

## Arquitetura

```text
        Telegram Bot                       Agente IA local
       (repo separado)                     (repo separado)
        MCP via HTTP                      MCP via túnel SSH
              │                                   │
              └─────────────────┬─────────────────┘
                                ↕
                  ┌───────────────────────────┐
                  │   Homelab MCP (FastMCP)   │
                  │  HTTP · tools e serviços  │
                  └───────────────────────────┘
                                │
              ┌─────────────────┴─────────────────┐
              │                                   │
┌───────────────────────────┐       ┌───────────────────────────┐
│   Raspberry Pi / Linux    │       │     Integrações HTTP      │
│     Docker · systemd      │       │        Finance API        │
│   Métricas · manutenção   │       │     Speedtest Tracker     │
└───────────────────────────┘       └───────────────────────────┘
              │
              ├── configs-apps / sincronização
              ├── dc-local / Docker Compose
              ├── raspberry-scripts / rotinas e backups
              └── homelab-deploy / agente de releases

               GitHub Actions (runner self-hosted)
                                ↓
              Rotina local de deploy do automation
```

O bot e o agente de IA local são mantidos em repositórios independentes:
[homelab-telegram-bot](https://github.com/douglasdalves/homelab-telegram-bot) e
[homelab-ai-agent](https://github.com/douglasdalves/homelab-ai-agent). O servidor
MCP em [homelab-mcp](homelab-mcp) registra as ferramentas e delega a execução
às integrações e aos serviços locais. O agente de releases é o
[homelab-deploy](https://github.com/douglasdalves/homelab-deploy), que atualiza
as imagens versionadas do bot e do Finance.

### O que cada ação de deploy faz

- **`/deploy`:** atualiza a branch atual de `origin` com `git pull --ff-only`, aplica a configuração do serviço de sincronização, atualiza o systemd e reinicia os serviços permitidos (por padrão, MCP).
- **`/deploy_sync`:** inicia `app-config-sync.service` para copiar os arquivos definidos, sem atualizar o repositório nem reiniciar todos os serviços.
- **`/deploy_infra`:** testa e atualiza o agente de releases e reinicia seu timer de usuário.
- O Finance e o bot usam imagens versionadas e o projeto `homelab-deploy`. O MCP bloqueia o Compose antigo em `/create_docker`.

Deploy e sincronização usam um bloqueio para impedir operações simultâneas. As configurações de sincronização ficam em [configs-apps/app-config-sync](configs-apps/app-config-sync).

### Deploy pelo GitHub Actions

O workflow manual [Deploy homelab](.github/workflows/deploy-homelab.yml) oferece uma alternativa ao comando `/deploy`, sem remover o deploy pelo Telegram. Ele roda no próprio servidor por meio de um runner self-hosted e chama a rotina de deploy já instalada no MCP; o servidor busca as atualizações com `git pull --ff-only`.

Para habilitá-lo:

1. Instale no servidor um runner self-hosted Linux registrado neste repositório, com o rótulo adicional `homelab`.
2. Execute o serviço do runner com um usuário que possa atravessar e atualizar o checkout, executar o Python virtual do MCP e usar as permissões `sudo` já necessárias ao deploy do MCP. O `git pull` precisa gravar em `.git` (incluindo `FETCH_HEAD`) e atualizar os arquivos do checkout. Preferencialmente, use como runner o mesmo usuário dono do checkout.
3. Em **Settings → Secrets and variables → Actions → Variables**, crie `HOMELAB_REPOSITORY_DIR` com o caminho absoluto do checkout no servidor, por exemplo `/home/dalves/automation`.
4. No GitHub, abra **Actions → Deploy homelab → Run workflow** e selecione `main`.

Se o runner dedicado `githubrunner` não for o dono do checkout, conceda a ele acesso de escrita persistente usando ACLs (instale `acl` antes, se necessário; substitua o caminho pelo checkout real):

```bash
sudo setfacl -R -m u:githubrunner:rwX /home/dalves/automation
sudo find /home/dalves/automation -type d -exec setfacl -m d:u:githubrunner:rwx {} +
```

O checkout no servidor deve estar na mesma branch selecionada ao iniciar o workflow (atualmente, `main`). Se o Git informar que as branches divergiram, verifique `git status`, `git branch -vv` e os commits locais antes de integrar ou descartar qualquer alteração; não use `reset --hard` sem confirmar que os commits locais podem ser perdidos.

Se o checkout pertencer a outro usuário e o Git bloquear o acesso por segurança, marque-o como confiável para o usuário do runner, ajustando os nomes conforme sua instalação:

```bash
sudo -u githubrunner git config --global --add safe.directory /home/dalves/automation
```

O workflow não roda em pull requests e só aceita execução na branch `main`. Restrinja o acesso de escrita ao repositório: um runner self-hosted executa código no servidor. A concorrência entre execuções deste workflow é serializada; não inicie ao mesmo tempo `/deploy` no bot e o deploy pelo GitHub.

## Componentes

| Componente | Papel no fluxo |
| --- | --- |
| [homelab-telegram-bot](https://github.com/douglasdalves/homelab-telegram-bot) | Repositório separado: recebe solicitações, valida acesso e integra a IA e o cliente MCP. |
| [homelab-ai-agent](https://github.com/douglasdalves/homelab-ai-agent) | Agente de terminal com Ollama local e acesso ao MCP por SSH. |
| [homelab-deploy](https://github.com/douglasdalves/homelab-deploy) | Agente de atualização de imagens por releases e Docker Compose. |
| [homelab-mcp](homelab-mcp) | Expõe ferramentas MCP para consultar e operar os serviços do homelab. |
| [configs-apps](configs-apps) | Mantém configurações compartilhadas e sincronização de arquivos. |
| [dc-local](dc-local) | Guarda arquivos Docker Compose usados para subir serviços locais. |
| [raspberry-scripts](raspberry-scripts) | Reúne rotinas de manutenção, alertas, backups e tarefas agendadas. |

O dashboard financeiro é mantido separadamente em
[homelab-finance](https://github.com/douglasdalves/homelab-finance). Este
repositório mantém a integração financeira pelo MCP, além das
rotinas de backup do homelab.

## Configuração e acesso

Configure os arquivos de ambiente usados pelo bot e pelo MCP antes de iniciar os serviços. O bot precisa do token do Telegram, do ID de usuário permitido, da URL do MCP e, para linguagem natural, dos dados do provedor de IA:

- `TELEGRAM_BOT_TOKEN` e `TELEGRAM_ALLOWED_USER_ID`
- `MCP_URL`
- `AI_API_URL`, `AI_API_KEY` e `AI_MODEL`

Os módulos de configuração estão em [app/config.py do bot](https://github.com/douglasdalves/homelab-telegram-bot/blob/main/app/config.py) e [homelab-mcp/app/config.py](homelab-mcp/app/config.py). Não publique tokens ou chaves em documentação ou no Git.
As configurações obrigatórias do bot e os valores inteiros do MCP são validados
na inicialização; erros informam qual variável deve ser corrigida.
Quando bot e MCP estiverem no mesmo host, use `MCP_HOST=127.0.0.1` e
`MCP_URL=http://127.0.0.1:5080/mcp`. Para hosts separados, exponha o MCP
somente na interface necessária e restrinja o acesso na firewall ao host do bot.

<mark style="background-color: #e8f5e9; color: #1b5e20;">As ações privilegiadas dependem das permissões do host. Mantenha os serviços, containers e caminhos autorizados restritos às configurações necessárias.</mark>

## Referências

- [Servidor MCP](homelab-mcp/README.md)
- [Bot do Telegram](https://github.com/douglasdalves/homelab-telegram-bot)
- [Sincronização de configurações](configs-apps/app-config-sync/README.md)
- [Dashboard financeiro](https://github.com/douglasdalves/homelab-finance)
