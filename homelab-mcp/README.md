# Homelab MCP

Servidor MCP do homelab. Ele disponibiliza ferramentas de saude, Docker, deploy e reinicio de servicos por HTTP. O dashboard financeiro é mantido no repositório [homelab-finance](https://github.com/douglasdalves/homelab-finance); este projeto mantém as ferramentas MCP que integram com a API financeira e as rotinas de backup.

## Requisitos

- Python 3.8+
- Acesso ao Docker, se as ferramentas Docker forem utilizadas
- `sudo` sem prompt de senha para os comandos de deploy e restart

## Configuracao

O MCP valida na inicialização as variáveis inteiras `MCP_PORT`,
`DEPLOY_COMMAND_TIMEOUT` e `FINANCE_BACKUP_COMMAND_TIMEOUT`. A porta deve estar
entre 1 e 65535; os tempos limite devem ser inteiros positivos. Um valor inválido
gera uma mensagem indicando a variável que precisa ser corrigida.

Crie o arquivo `../.env` na raiz de `automation`:

```env
MCP_NAME=name
MCP_HOST=127.0.0.1
MCP_PORT=port
ENVIRONMENT=ambiente
FINANCE_DASHBOARD_DATA_URL=http://127.0.0.1:8085/api/data
FINANCE_DASHBOARD_SAVE_URL=http://127.0.0.1:8085/api/save
FINANCE_WRITE_TOKEN=gere_um_token_longo_e_aleatorio
DEPLOY_REPOSITORY_DIR=path
FINANCE_REPOSITORY_DIR=path
DEPLOY_COMMAND_TIMEOUT=number
DEPLOY_SERVICES=service_value
FINANCE_BACKUP_SCRIPT=/usr/local/bin/finance_backup.sh
FINANCE_BACKUP_DIR=/var/backups/finance
FINANCE_BACKUP_COMMAND_TIMEOUT=900
```

O `.env` e carregado por `app/config.py` e pelo servico de deploy. Segredos
podem ficar no arquivo privado `../.env.token`, que tambem e carregado pelo
MCP com prioridade sobre `.env`; mantenha `FINANCE_WRITE_TOKEN` igual ao valor
usado pelo bot.

## Instalacao

Na raiz do projeto:

```bash
cd /home/dalves/automation/homelab-mcp
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Execucao manual

```bash
cd /home/dalves/automation/homelab-mcp
source .venv/bin/activate
python run.py
```

O endpoint MCP fica disponivel em:

```text
http://localhost:5080/mcp
```

Quando o bot e o MCP rodam no mesmo host, mantenha `MCP_HOST=127.0.0.1` e
configure `MCP_URL=http://127.0.0.1:5080/mcp` no bot. Assim, o MCP aceita
conexoes locais, sem escutar diretamente nas interfaces da rede. Se o bot
rodar em outro host, configure um endereco de rede para o MCP e restrinja o
acesso na firewall ao host do bot.

## Ferramentas

- `get_health`: consulta CPU, memoria, disco, uptime e containers.
- `get_homelab_diagnostics`: verifica configurações relevantes, serviços configurados, estado de todos os containers e o backup financeiro local mais recente.
- Ferramentas Docker: consulta e gerencia containers conforme os tools registrados.
- `deploy_homelab`: executa `git pull`, instala o app-config-sync e reinicia os servicos configurados.
- `deploy_sync`: executa o `app-config-sync` instalado para copiar os arquivos definidos em `sync.conf`, sem `git pull` ou reinicio de servicos.
- `deploy_finance_app`: executa `git pull` em `FINANCE_REPOSITORY_DIR` e reinicia os containers `dc-finance-api` e `dc-finance-dash`.
- `get_current_finance_summary`: consulta na API do dashboard o resumo do mês atual.
- `get_finance_summary`: consulta o resumo financeiro de um mês exato no formato `Mmm/aa`; também aceita mês vazio para usar o comportamento do mês atual.
- `list_finance_months`: lista os meses cadastrados anteriores ao mês atual, opcionalmente filtrados por ano em formato `AA` ou `AAAA`.
- `get_current_finance_investments`: consulta na API do dashboard os investimentos do mês atual.
- `get_finance_investments`: consulta itens e total de investimentos de uma competência exata no formato `Mmm/aa`; mês vazio consulta o mês atual.
- `get_current_finance_accounts`: consulta na API do dashboard as contas fixas e extras do mês atual.
- `search_finance_history_items`: busca lançamentos de contas fixas, extras ou investimentos por correspondência parcial do nome nos meses anteriores. Aceita filtros opcionais `start_month` e `end_month` no formato `Mmm/aa`.
- `get_latest_speedtest`: consulta o teste mais recente no Speedtest Tracker.
- `get_speedtest_statistics`: consulta médias de 24h, 7 dias ou 30 dias.
- `count_speedtests_below_expected`: conta resultados abaixo das velocidades mínimas configuradas, até 30 dias.
- `set_current_finance_fixed_account`: define/substitui o valor de uma conta fixa no mês indicado (atual se omitido); exige `FINANCE_WRITE_TOKEN`.
- `start_finance_backup`: executa, como root e sem argumentos, o script definido em `FINANCE_BACKUP_SCRIPT`.
- `restart_homelab_service`: reinicia um servico listado em `DEPLOY_SERVICES`.

O `/diagnostico` mostra a presença de configurações sem expor seus valores e verifica
o último arquivo `finance-*.zip` ou `finance-*.db.gz` no diretório `FINANCE_BACKUP_DIR`. Configure
`FINANCE_BACKUP_DIR` com o mesmo valor de `BACKUP_DIR` em
`/etc/finance-backup.conf`. Um backup com mais de 36 horas é sinalizado como antigo.
O `/finance_bkp` mostra o remote e o caminho do arquivo enviado, e só confirma sucesso
depois de comparar os bytes remotos com o ZIP validado localmente. A última cópia confirmada fica em `finance-latest.zip`.
O estado dos serviços é consultado sem reiniciá-los; containers parados são listados
como aviso para que possam ser avaliados conforme o uso esperado.

## O que o deploy faz

Quando `deploy_homelab` e chamado, as etapas sao executadas nesta ordem:

1. Verifica se `DEPLOY_REPOSITORY_DIR` existe.
2. Executa `git pull --ff-only origin <branch-atual>` nesse repositorio, sem depender de upstream configurado. O modo `--ff-only` evita criar merge automatico.
3. Copia `sync.conf` para `/etc/app-config-sync/`.
4. Copia `sync-configs.sh` para `/usr/local/bin/` e garante permissao de execucao.
5. Copia as unidades `app-config-sync.service` e `app-config-sync.path` para o systemd.
6. Executa `systemctl daemon-reload` e ativa o observador `app-config-sync.path`.
7. Executa imediatamente `app-config-sync.service` para sincronizar os arquivos.
8. Reinicia, em ordem, cada servico definido em `DEPLOY_SERVICES`.

O deploy nao executa se ja houver outro deploy em andamento. Se qualquer etapa falhar, ele para naquele ponto e retorna a etapa, o servico envolvido e o erro. Os comandos possuem o limite definido por `DEPLOY_COMMAND_TIMEOUT`.

Por padrao, somente o homelab-mcp reinicia. Pelo Telegram, o MCP agenda seu reinicio para tres segundos depois das outras etapas. Mantenha o bot Docker fora da lista de servicos do systemd. Essa lista pode ser alterada no `.env`:

```env
DEPLOY_SERVICES=homelab-mcp
```

O `/deploy` do bot apenas chama essa ferramenta MCP e mostra o resultado no Telegram.
O `/deploy_sync` sincroniza somente os arquivos ja definidos em `/etc/app-config-sync/sync.conf`.
O `/deploy_finance` atualiza o repositorio financeiro definido em `FINANCE_REPOSITORY_DIR` (por padrao, `/home/dalves/homelab-finance`). Esse repositorio e independente de `DEPLOY_REPOSITORY_DIR`, usado pelo bot e pelo MCP. O comando aguarda o `git pull` terminar com sucesso e entao reinicia os dois containers do painel financeiro.
O `/finance [mês/ano]` consulta o resumo atual ou, quando informado, o resumo exato via `get_finance_summary`. Configure `FINANCE_DASHBOARD_DATA_URL` com a URL acessível pelo servidor MCP; no Compose local padrão, use `http://127.0.0.1:8085/api/data`.
Mensagens naturais ao Grok podem listar os meses anteriores com `list_finance_months`, consultar o saldo geral com `get_finance_summary` e listar investimentos de uma competência com `get_finance_investments`, por exemplo “saldo geral e investimentos de Nov/26” ou “liste os meses disponíveis de 2026”.
O `/finance_invest [mês/ano]` consulta `get_current_finance_investments` para o mês atual ou `get_finance_investments` para a competência indicada e exibe os itens e total.

## Speedtest Tracker

O MCP integra com a API REST do Speedtest Tracker (`/api/v1`). Configure a URL
da aplicação e os limites contratados no `.env` compartilhado:

```env
SPEEDTEST_TRACKER_URL=http://127.0.0.1:8080
SPEEDTEST_MIN_DOWNLOAD_MBPS=valor_download_mbps
SPEEDTEST_MIN_UPLOAD_MBPS=valor_upload_mbps
```

Crie um token em `/admin/api-tokens` com somente a permissão `Read Results` e
grave `SPEEDTEST_TRACKER_API_TOKEN` em `../.env.token`. Não coloque tokens no
`.env`, em mensagens ao Grok, nem no Git. As ferramentas MCP consultam o último
resultado, calculam médias de `24h`, `7d` ou `30d` com a API de leitura e contam
resultados abaixo dos limites (período de até 30 dias). Um teste é considerado
abaixo do esperado quando download **ou** upload fica abaixo do respectivo limite.
Os valores de velocidade recebidos em bytes por segundo são convertidos para Mbps
antes de serem retornados ou comparados com os limites. Os horários dos resultados
são apresentados no fuso local do servidor, com o deslocamento UTC explícito.

### Alertas automáticos

O MCP não faz polling periódico. Para alertas, o serviço systemd separado
consulta somente quando existe um novo teste, evitando contagem duplicada:
notifica após dois resultados consecutivos ruins, eleva para crítico no terceiro,
não repete avisos durante a falha persistente e envia recuperação no próximo
resultado normal. Os limites de download e upload acima são obrigatórios.

Revise `User`, `WorkingDirectory` e `ExecStart` em
`systemd/homelab-speedtest-alert.service` para o caminho/usuário do servidor.
Depois de instalar e ajustar os arquivos de unidade:

```bash
sudo cp systemd/homelab-speedtest-alert.service /etc/systemd/system/
sudo cp systemd/homelab-speedtest-alert.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now homelab-speedtest-alert.timer
sudo systemctl start homelab-speedtest-alert.service
sudo systemctl status homelab-speedtest-alert.timer
```

O alerta é enviado ao usuário configurado em `SPEEDTEST_ALERT_CHAT_ID`; se
omitido, usa `TELEGRAM_ALLOWED_USER_ID`. O token usado é o `TELEGRAM_BOT_TOKEN`
privado já existente em `.env.token`. O estado persistente é salvo em
`/var/lib/homelab-speedtest-alert/` pelo systemd.
O `/finance_contas` consulta `get_current_finance_accounts` pelo MCP e detalha cada conta fixa e conta extra com seu valor.
Mensagens em linguagem natural, como “quanto gastei com luz nos meses anteriores?” ou “liste meus investimentos em Tesouro de Jan/26 a Jun/26”, podem usar `search_finance_history_items`; a busca cobre apenas meses anteriores ao atual e compara o termo sem diferenciar maiúsculas de minúsculas.
O `/conta_fixa <nome> <valor> [mês/ano]` pede confirmação e então define o valor mensal do item usando `set_current_finance_fixed_account`. Se o mês for omitido, usa o atual; para contas recebidas antecipadamente, informe por exemplo `Nov/26`. A ferramenta de escrita exige o mesmo `FINANCE_WRITE_TOKEN` configurado no bot e no MCP; a IA não recebe essa ferramenta em linguagem natural.

## systemd

```bash
sudo cp scripts-services/homelab-mcp.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable homelab-mcp
sudo systemctl start homelab-mcp
sudo systemctl status homelab-mcp
```

Para acompanhar os logs:

```bash
journalctl -u homelab-mcp -f
```

## Permissoes do sudo

O usuario do servico precisa executar os comandos usados pelo deploy e pelo restart sem prompt de senha. Configure uma regra em:

```bash
sudo visudo -f /etc/sudoers.d/homelab-deploy
```

Inclua os comandos necessarios para `mkdir`, `cp`, `chmod` e `systemctl`, sempre usando caminhos absolutos e somente os servicos permitidos.

Para o backup manual, inclua tambem a regra restrita ao script instalado:

```sudoers
dalves ALL=(root) NOPASSWD: /usr/local/bin/finance_backup.sh
```

## Atualizar o agente com /deploy_infra

O MCP deve rodar como o dono de ~/homelab-deploy, com a sessão systemd
de usuário disponível, deploy.toml configurado e acesso Git ao origin.
O comando usa a main, testa o commit remoto em um clone temporário e
aceita somente avanço direto. Instala as duas unidades em ~/.config/systemd/user,
recarrega o systemd do usuário e reinicia homelab-deploy.timer, mesmo se parado.
O timer pode iniciar um deploy automático após um minuto. Para persistir após
reinicialização, mantenha o timer habilitado e o linger configurado.
O /deploy_sync continua independente. Publique o MCP antes do novo bot.
