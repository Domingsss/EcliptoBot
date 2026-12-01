<p align="center">
  <img src="docs/assets/banner.png" alt="EcliptoBot: bot financeiro para Telegram em Python com SQLite, cálculo em centavos, faturas parceladas e relatórios agendados" width="100%" />
</p>

<p align="center">
  <img alt="Python 3.10+" src="https://img.shields.io/badge/Python-3.10+-3767A8?style=flat-square&labelColor=1B2632&logo=python&logoColor=white">
  <img alt="python-telegram-bot" src="https://img.shields.io/badge/Telegram-Bot_API_v21+-2F8A5B?style=flat-square&labelColor=1B2632&logo=telegram&logoColor=white">
  <img alt="SQLite" src="https://img.shields.io/badge/DB-SQLite-5A4BD1?style=flat-square&labelColor=1B2632&logo=sqlite&logoColor=white">
  <img alt="Testes" src="https://img.shields.io/badge/tests-unittest-8A6A3F?style=flat-square&labelColor=1B2632">
</p>

**Bot financeiro pessoal para Telegram com persistência em SQLite**: registre receitas, gastos à vista, compras parceladas (1x a 60x) com regra de fechamento do cartão, despesas fixas recorrentes e reserva de lazer — tudo protegido por `OWNER_ID` e com relatório automático mensal.

```mermaid
flowchart LR
    User["Dono (Telegram)"] -->|Comandos / Botões| App["Bot & Handlers (app.py / handlers.py)"]
    App -->|Valida OWNER_ID| Domain["Regras & Planejamento (utils.py / planning.py)"]
    Domain -->|Transações SQLite| DB[("financeiro.db")]
    App -->|Relatórios| Reports["reports.py / presentation.py"]
    Job["JobQueue (09:00 / dia 1)"] -->|Disparo agendado| Reports
```

<p align="center"><sub>Visão simplificada do fluxo. Detalhes de cada módulo em <a href="#arquitetura-e-decisões">Arquitetura e Decisões</a>.</sub></p>

## Como rodar

Requer **Python 3.10+**.

```sh
git clone https://github.com/Domingsss/EcliptoBot && cd EcliptoBot
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Preencha `TELEGRAM_TOKEN` e `OWNER_ID` no `.env` e inicie:

```sh
python bot.py
```

*(No Windows PowerShell, ative com `.venv\Scripts\Activate.ps1`.)*

Para rodar a suíte de testes (sem precisar de token do Telegram):

```sh
python -m unittest discover -s tests -v
```

### Variáveis de ambiente (`.env`)

| Variável | Padrão | Descrição |
|---|---|---|
| `TELEGRAM_TOKEN` | *(obrigatório)* | Token gerado no `@BotFather` |
| `OWNER_ID` | *(obrigatório)* | ID numérico do dono; bloqueia acesso de terceiros |
| `BOT_TZ` | `America/Sao_Paulo` | Fuso horário usado no fechamento e no relatório agendado |
| `CARD_CLOSING_DAY` | `0` | Dia de fechamento do cartão (`1`–`31` joga compras após o dia para o mês seguinte; `0` desativa) |
| `DB_PATH` | `./financeiro.db` | Caminho opcional do banco SQLite |

## Como usar

Use `/start` ou `/menu` para navegar pelos botões interativos, ou envie atalhos diretos no chat:

| Comando | Exemplo | O que faz |
|---|---|---|
| `/salario` | `/salario 5000` | Registra entrada/salário no mês atual |
| `/gasto` | `/gasto 45,90 Almoço #eu` | Registra gasto à vista com categoria/tag |
| `/cartao` | `/cartao 1200 6x Notebook #pai` | Lança compra parcelada (1x a 60x) respeitando `CARD_CLOSING_DAY` |
| `/resumo` | `/resumo 11/2026` | Exibe o resumo financeiro do mês |
| `/relatorio` | `/relatorio` | Gera o relatório detalhado do mês |
| `/fixos` / `/fixo` | `/fixos` | Gerencia despesas fixas recorrentes |
| `/lazer` | `/lazer` | Controla reserva e orçamento mensal de lazer |
| `/parcelas` / `/andamento` | `/parcelas` | Lista parcelamentos ativos e progresso de quitação |
| `/ultimos` | `/ultimos 10` | Lista os últimos lançamentos |
| `/apagar` | `/apagar ID` | Remove um lançamento específico pelo ID |

- **Relatório automático:** agendado via `JobQueue` para rodar diariamente às **09:00** no fuso `BOT_TZ` e enviar o fechamento no primeiro dia do mês.

## Arquitetura e Decisões

| Responsabilidade | Como funciona | Onde está |
|---|---|---|
| **Aritmética monetária** | Valores convertidos e armazenados em **centavos (`int`)** para evitar erros de arredondamento de ponto flutuante (`parse_amount` / `money`) | [`finance_bot/utils.py`](finance_bot/utils.py) |
| **Controle de acesso** | Decorator `owner_only` + filtro `filters.User(OWNER_ID)` garantem que apenas o dono consulte ou altere o banco | [`finance_bot/handlers.py`](finance_bot/handlers.py) |
| **Persistência e migração** | SQLite com gravação transacional em 4 tabelas (`purchases`, `entries`, `recurring`, `settings`) e migração automática de schema (ex.: coluna `method`) | [`finance_bot/database.py`](finance_bot/database.py) |
| **Planejamento e recorrência** | Cálculo isolado de despesas fixas por competência, reserva de lazer e acompanhamento de parcelas | [`finance_bot/planning.py`](finance_bot/planning.py) |
| **Relatórios e paginação** | Consolidação mensal e quebra automática de mensagens longas (`split_text`, limite de 3500 chars do Telegram) | [`finance_bot/reports.py`](finance_bot/reports.py), [`finance_bot/presentation.py`](finance_bot/presentation.py) |
| **Configuração e segredos** | Carregamento do `.env` a partir da raiz do projeto com prioridade para variáveis já definidas no ambiente | [`finance_bot/config.py`](finance_bot/config.py) |
| **Testes** | 4 módulos de teste cobrindo config, finanças, planejamento e handlers sem depender de rede ou API do Telegram | [`tests/`](tests/) |

## Estrutura do repositório

```text
.
├── bot.py                        # Ponto de entrada
├── finance_bot/
│   ├── app.py                    # Registro de handlers e JobQueue
│   ├── config.py                 # Leitura e validação de .env
│   ├── database.py               # Conexão SQLite, schema e migrações
│   ├── handlers.py               # Comandos principais e controle owner_only
│   ├── feature_handlers.py       # Comandos de lazer, fixos e parcelas
│   ├── planning.py               # Recorrências, reserva e parcelas
│   ├── reports.py                # Resumos e relatórios mensais
│   ├── presentation.py           # Formatação e split de mensagens
│   └── utils.py                  # Parsing monetário (centavos) e datas
├── tests/                        # Testes unitários (unittest)
├── .env.example                  # Modelo de variáveis de ambiente
└── requirements.txt              # Dependências Python
```
