# Changelog

Todas as mudanças relevantes do projeto serão documentadas neste arquivo.

O formato é baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.0.0/), e a versão segue o [Semantic Versioning](https://semver.org/lang/pt-BR/).

## [Unreleased]

### Adicionado
- `homelab-speedtest-alert.service` incluído no menu do `auto-system.sh`
- Configuração do sincronizador para atualizar as unidades systemd do monitor Speedtest no servidor
- Consulta dos investimentos de qualquer competência pelo comando `/finance_invest Mmm/aa` e por linguagem natural via Grok; `/finance Mmm/aa` também permite escolher a competência
- Consulta natural pelo Telegram/Grok do saldo geral por mês/ano e listagem dos meses financeiros anteriores disponíveis
- Busca de lançamentos históricos de contas e investimentos por nome nas consultas em linguagem natural do Telegram
- Aba Moradia no dashboard, com importação da planilha de energia e dados isolados do fluxo financeiro
- Bloqueio de acesso estático pelo Nginx a arquivos de planilha e PDF na pasta do dashboard
- Modo de demonstração do dashboard financeiro com dados fictícios locais e sem acesso à API
- Gráficos de consolidado anual por categoria para contas fixas, contas extras e investimentos no painel financeiro
- Importação local de PDFs consolidados do BTG com posições de renda fixa BTG/Nubank e histórico mensal persistente na carteira
- Inclusão opcional de CDB/RDB do PDF no gráfico e nas métricas anuais, com data estimada pelo vencimento menos dois anos
- Comando Telegram `/diagnostico` para verificar configurações, serviços, containers e a data do último backup financeiro
- Comando Telegram `/conta_fixa` para registrar valores de contas fixas em mês selecionado, com confirmação e token de escrita no MCP
- Workflow manual do GitHub Actions para deploy no servidor via runner self-hosted
- Gráfico de evolução mensal do saldo geral, saldo anterior e investimentos no resumo do painel financeiro
- Carteira de investimentos integrada ao painel, com importação persistente no servidor e dados privados ignorados pelo Git
- Estilos da carteira de investimentos separados em `cart-invest.css`
- Comando Telegram `/deploy_sync` para sincronizar os arquivos definidos no `app-config-sync` sem executar o deploy completo
- Script de backup consistente do SQLite financeiro com envio via rclone
- Comando Telegram `/deploy_finance` para atualizar o repositorio e reiniciar o painel financeiro
- Campo `ganho_extra` com detalhamento por item no cadastro e no painel financeiro
- Detalhamento mensal por item para contas fixas e investimentos no painel financeiro
- Documentação principal do projeto em [README.md](README.md)
- Suporte para listar arquivos Docker Compose em `dc-local`
- Comando Telegram `/create_docker` para iniciar um compose selecionado
- Ferramentas MCP para listar e iniciar compose locais
- Validação de nomes de arquivos YAML para evitar uso indevido de caminhos
- Comando Telegram `/options` para listar rapidamente todas as ações disponíveis no bot
- Painel financeiro local com conversão da planilha Excel para JSON
- Compose de dashboard financeiro em [dc-local/dc-finan-dashboard.yaml](dc-local/dc-finan-dashboard.yaml)

### Ajustado
- Diagrama de arquitetura atualizado no README, com os repositórios independentes e o agente de releases.
- Bot Telegram movido para o repositório/pasta `/home/dalves/homelab-telegram-bot`, com unidade systemd e deploy atualizados
- Correções de tipagem na validação de mês e leitura de rótulos do painel financeiro
- Deploy `/deploy_finance` passa a atualizar o repositório financeiro independente de `DEPLOY_REPOSITORY_DIR`
- CI fixa Ubuntu 22.04 para manter disponivel o Python 3.8 nos runners hospedados
- Painel financeiro reorganizado em abas mensal e anual, com totais do ano e gráficos mais amplos
- Visual do dashboard financeiro atualizado com cartões e layout responsivo para telas em retrato e paisagem
- Backup financeiro informa qual configuração do rclone usa e verifica o arquivo no destino remoto antes de retornar sucesso
- Validação na inicialização das configurações obrigatórias do bot e dos valores inteiros do MCP, com mensagens de erro indicando a variável inválida
- CI com matriz Python 3.8 e 3.11 para validar sintaxe, lint e tipos
- MCP passa a escutar apenas em `127.0.0.1` por padrão, com orientações para acesso local ou restrito pela rede
- Comando `/conta_fixa` passa a gravar o mês com a inicial maiúscula, como `Nov/26`
- Carregamento de segredos do arquivo privado `.env.token` pelo servidor MCP
- Compatibilidade com Python 3.8 nas anotações e nos context managers do cliente MCP
- Ruff configurado para Python 3.8 para preservar APIs compatíveis com a versão mínima suportada
- Estilos do painel e da tela de cadastro financeiro separados em arquivos CSS próprios
- Validação de permissão de escrita do runner self-hosted no Git checkout antes do deploy, com instruções de configuração de acesso
- Validação de correspondência entre a branch do checkout do servidor e a branch selecionada no workflow de deploy
- Detalhamento por item do painel financeiro passa a exibir tabelas de contas extras e ganhos extras
- Resumo mensal do painel financeiro passa a exibir investimentos antes do saldo geral e descontá-los no cálculo do saldo
- Handlers do bot Telegram organizados na pasta `homelab-telegram-bot/handlers`
- Arquivos locais do SQLite financeiro (`finance.db`, `finance.db-wal` e `finance.db-shm`) passam a ser ignorados pelo Git
- Dados importados da carteira de investimentos passam a ser persistidos localmente, sem cache HTTP e sem versionamento no Git
- Reorganização das seções do painel financeiro entre evolução de contas e composição de investimentos
- Tela de cadastro financeiro permite remover uma conta fixa por item e por mês
- Melhor organização da documentação e arquitetura do homelab
- Ajuste de memória do compose do Filebrowser para uso mais estável em Raspberry Pi 4
- Gráficos de composição e evolução do painel financeiro passam a abrir no mês atual
- Total de investimentos passa a ser calculado pela soma de `investimentos_itens`
- Persistência do painel financeiro migrada para SQLite, mantendo inserções pelo `dashboard-insert`
- Removidos cache do navegador, fallback JSON e ferramentas antigas de importação por planilha

### Removido
- Campo `reserva` do fluxo ativo e exportações JSON/CSV do dashboard de inserção
- Código do dashboard financeiro removido deste repositório e transferido para [homelab-finance](https://github.com/douglasdalves/homelab-finance); a integração pelo bot/MCP e as rotinas de backup permanecem aqui
- Exclusão das pastas de testes e dos artefatos de cache do projeto, sem impacto na execução principal do homelab

### Corrigido
- Horário dos resultados do Speedtest convertido de UTC para o fuso local do servidor
- Conversão das velocidades do Speedtest Tracker de bytes/s para Mbps nas consultas, estatísticas e alertas
- Leitura do resultado mais recente do Speedtest Tracker ajustada para o envelope `data` da API
- Importações e logging do monitor Speedtest ajustados para passar na validação Ruff
- Backup financeiro passa a capturar o banco configurado no container da API (`/app/finance.db`)
- Instalação das dependências Python da aplicação financeira ao iniciar o serviço da API
- Tamanho do gráfico da carteira de investimentos alinhado à altura dos demais gráficos de composição
- Comandos do bot mostram instruções quando não conseguem conectar ao MCP, em vez de exibir um erro de conexão vazio
- Painel e respostas financeiras do bot mantêm o mês atual (ou o registro anterior) como referência mesmo com meses futuros cadastrados
- Deploy do homelab atualiza a branch atual de `origin` mesmo quando o checkout não tem upstream configurado
- Preservação de receita e saldo anterior ao cadastrar itens pelo dashboard de inserção
- Ordenação cronológica dos meses no gráfico de receitas e despesas do painel financeiro
- Soma dos itens de `investimentos_recentes` no campo mensal `investimentos`
- Cálculo de `contas_mensais` pela soma das categorias e remoção do campo das interfaces de entrada e fluxo
- Ajustes de segurança na execução de compose para aceitar somente arquivos válidos dentro da pasta permitida
- Correção do caminho de resolução do diretório `dc-local`, evitando erro ao procurar o compose fora da pasta correta do projeto

## [0.1.0] - 2026-08-29

### Adicionado
- Estrutura inicial do repositório para automação do homelab
- Servidor MCP com ferramentas de saúde, Docker e deploy
- Bot Telegram para status, deploy e reinício de serviços
- Integração com IA via API compatível com OpenAI para consultas no homelab
- Configuração inicial de serviços e scripts do Raspberry Pi

### Documentado
- Guia de uso do projeto em [README.md](README.md)
- Descrição dos comandos do bot e da arquitetura do sistema
