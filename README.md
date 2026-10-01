# AgroClima 2.0

Sistema profissional de inteligência e monitoramento agroclimático automatizado em Python. O AgroClima coleta previsões meteorológicas de alta resolução, processa regras agronômicas para identificar riscos operacionais (como deriva em pulverização, encharcamento do solo e extremos térmicos) e distribui boletins e alertas multicanal para produtores e gerentes de campo.

---

## Objetivo

Transformar dados meteorológicos brutos em informações acionáveis e alertas operacionais para propriedades rurais, auxiliando na tomada de decisão diária no campo (janelas de pulverização, plantio, colheita e tráfego de maquinário pesado) sem depender de prescrições agronômicas invasivas.

---

## Features

- 🛰️ **Monitoramento Meteorológico de Alta Precisão:** Coleta automática de previsões via Open-Meteo com sessão HTTP resiliente e backoff exponencial.
- 🌾 **Motor de Regras Agronômicas Extensível:** Avaliação de risco com padrão Strategy para:
  - **Chuva Intensa e Acumulada:** Riscos à trafegabilidade de maquinário e atolamento.
  - **Vento e Deriva Operacional:** Identificação de condições desfavoráveis para pulverização de defensivos.
  - **Extremos Térmicos:** Alertas de estresse calórico e risco crítico de geada.
- 🎯 **Classificação de Severidade Padrão:**
  - `INFO`: Condições operacionais normais e favoráveis.
  - `WARNING`: Condições que merecem atenção operacional imediata.
  - `CRITICAL`: Condições meteorológicas severamente adversas.
- 📢 **Disparo Multi-Canal Desacoplado:** Envio isolado de relatórios por **Telegram**, **WhatsApp** (Twilio) e **E-mail** (SMTP). A falha de um canal não bloqueia os demais.
- 🛑 **Deduplicação Inteligente de Alertas:** Armazenamento de fingerprints de alertas para evitar spam em execuções periódicas agendadas.
- 🧪 **Modo de Simulação (`DRY_RUN`):** Executa todo o pipeline, gera boletins e calcula alertas sem efetuar envios externos reais de notificações.
- 🏡 **Preparado para Multi-Fazendas:** Abstração `Farm` desacoplada para suportar monitoramento simultâneo de múltiplos talhões e propriedades.
- 📝 **Observabilidade e Logs:** Rastreamento estruturado de execução, tempo de ciclo e status com compatibilidade UTF-8 nativa.

---

## Arquitetura do Sistema

```mermaid
flowchart TD
    API[Open-Meteo API] --> WS[WeatherService]
    WS --> MD[Modelos Meteorológicos / DailyForecast]
    MD --> AA[AgronomicAnalyzer]
    subgraph Rules [Agronomic Rules Engine]
        AA --> R1[RainRule]
        AA --> R2[WindRule]
        AA --> R3[TemperatureRule]
    end
    Rules --> SEV[Classificação de Severidade & Riscos]
    SEV --> REP[Boletim Consolidado / WeatherReport]
    REP --> DEDUP[AlertDeduplicator]
    DEDUP --> NOT[Notifier Multi-Canal]
    subgraph Channels [Canais de Notificação]
        NOT --> EM[EmailNotifier SMTP]
        NOT --> WA[WhatsAppNotifier Twilio]
        NOT --> TG[TelegramNotifier Bot API]
    end
```

---

## Estrutura do Projeto

```text
AgroClima/
├── main.py                     # Orquestrador principal do pipeline
├── pyproject.toml              # Configurações do projeto e dependências
├── requirements.txt            # Dependências em formato pip tradicional
├── README.md                   # Documentação completa do sistema
├── .env.example                # Template seguro de variáveis de ambiente
├── .gitignore                  # Arquivos e pastas ignorados no git
├── agrimonitor/                # Pacote principal
│   ├── __init__.py             # Exports centralizados e versão
│   ├── alert_store.py          # Deduplicação de alertas com estado persistente
│   ├── analyzer.py             # Motor de regras agronômicas e formatação
│   ├── config.py               # Gerenciador tipado de configurações e validações
│   ├── models.py               # Dataclasses tipadas (Farm, Forecast, Alert, Report)
│   ├── notifier.py             # Arquitetura desacoplada de notificação
│   └── weather_service.py      # Cliente Open-Meteo resiliente
├── tests/                      # Suíte de testes unitários com pytest
│   ├── test_alert_store.py
│   ├── test_analyzer.py
│   ├── test_config.py
│   ├── test_notifier.py
│   └── test_weather_service.py
└── logs/                       # Arquivos de log e cache de alertas
```

---

## Instalação

### Pré-requisitos
- Python `>= 3.11` (testado e compatível até Python 3.14)
- Ferramenta [uv](https://github.com/astral-sh/uv) ou `pip`/`venv` padrão.

### Usando uv (Recomendado)
```bash
# Clone o repositório
git clone https://github.com/IagoCarvalho1/AgroClima.git
cd AgroClima

# Instale as dependências
uv sync
```

### Usando pip tradicional
```bash
python -m venv .venv
# Ativação Windows:
.venv\Scripts\activate
# Ativação Linux/Mac:
source .venv/bin/activate

pip install -r requirements.txt
```

---

## Configuração

Copie o arquivo [.env.example](file:///.env.example) para `.env`:

```bash
cp .env.example .env
```

Edite o arquivo `.env` com os parâmetros da fazenda e credenciais dos canais que desejar ativar:

```ini
# Coordenadas da Fazenda
FARM_NAME="Fazenda Modelo - PAD-DF"
LATITUDE=-15.9862
LONGITUDE=-47.4326

# Limiares de Alerta Agronômico (Configuráveis)
RAIN_WARNING_MM=30.0
RAIN_CRITICAL_MM=60.0
WIND_WARNING_KMH=20.0
WIND_CRITICAL_KMH=40.0
TEMP_MIN_WARNING_C=5.0
TEMP_MIN_CRITICAL_C=2.0
TEMP_MAX_WARNING_C=35.0
TEMP_MAX_CRITICAL_C=40.0

# Execução e Simulação
DRY_RUN=false

# Canais de Notificação (Ative apenas os que for utilizar)
EMAIL_ENABLED=false
WHATSAPP_ENABLED=false
TELEGRAM_ENABLED=false
```

---

## Execução

### Modo Normal / Produção
```bash
uv run python main.py
# ou via Python no ambiente virtual:
python main.py
```

### Modo de Simulação (Dry Run)
Para testar o fluxo completo de consulta meteorológica e cálculo de alertas sem enviar mensagens reais:

```bash
# Via variável no comando (Windows CMD)
set DRY_RUN=true && python main.py

# Via PowerShell
$env:DRY_RUN="true"; python main.py

# Ou defina no .env:
# DRY_RUN=true
```

### Modo Dashboard Web & API REST
Para rodar a interface gráfica com painel de inteligência, gráficos interativos e indicadores de campo:

```bash
uv run python web_api.py
```
Acesse no seu navegador: **[http://localhost:8000](http://localhost:8000)**

---

## Testes Automatizados

A suíte conta com **33 testes unitários e de integração** cobrindo todos os módulos do sistema (analisador agronômico, autenticação JWT, multi-tenancy, integração com Mercado Pago e falhas de rede):

```bash
uv run pytest -v
```

---

## Deploy e Prontidão para Nuvem (Docker & PaaS)

O AgroClima está 100% contêinerizado e preparado para deploy em qualquer provedor de nuvem (Render, Railway, AWS ECS/App Runner, DigitalOcean ou VPS):

### 1. Rodando com Docker Compose (API + PostgreSQL 16)
Para subir o ambiente completo de produção localmente com PostgreSQL gerenciado e volume persistente:

```bash
docker compose up --build -d
```
* Acesse: **http://localhost:8000**
* O banco PostgreSQL subirá automaticamente na porta `5432` com healthchecks configurados.

### 2. Deploy em 1 Clique no Render
O repositório já inclui o arquivo [render.yaml](file:///render.yaml). Basta conectar o repositório no [Render.com](https://render.com) e o Blueprint criará a API FastAPI e a instância de PostgreSQL automaticamente.

---

## Segurança & Compliance

- **Zero Hardcoded Secrets:** Nenhuma credencial de API, senha SMTP ou chave privada permanece no código-fonte ou no repositório Git.
- **Isolamento de Ambientes:** Separação estrita via `.env.base`, `.env.development`, `.env.test` e `.env.production`.
- **CORS Restrito:** Suporte a restrição de domínios corporativos autorizados via `CORS_ORIGINS`.
- **LGPD & Criptografia:** Senhas com hash irreversível PBKDF2-HMAC-SHA256 (NIST) e tokens JWT assinados com HS256.

---

## Roadmap e Recursos Concluídos

- [x] **Interface Web / Dashboard:** Painel gerencial moderno com tema escuro e glassmorphism.
- [x] **Banco de Dados Relacional:** Suporte a SQLite local e PostgreSQL em nuvem via SQLAlchemy.
- [x] **Múltiplas Fazendas Dinâmicas:** Cadastro multi-tenant de clientes com gestão de talhões e culturas específicas.
- [x] **Autenticação e Perfis de Acesso:** Tokens digitais JWT com renovação segura.
- [x] **Monetização e Faturamento SaaS:** Cobranças Pix dinâmicas integradas ao Mercado Pago e Webhooks.
- [x] **Worker Agendado:** Disparo matinal automático de boletins no WhatsApp para assinantes Pro.
- [x] **Contêinerização:** Dockerfile leve com usuário non-root e docker-compose com PostgreSQL.

