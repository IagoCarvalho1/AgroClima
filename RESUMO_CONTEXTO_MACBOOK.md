# 🌾 Resumo Executivo & Contexto de Migração — AgroClima 2.0 (Para uso no MacBook / macOS)

> **Como usar este arquivo:**  
> Ao abrir o projeto no seu **MacBook (macOS)** no VS Code / Antigravity, envie a seguinte mensagem para a IA:  
> *"Chat, leia o arquivo RESUMO_CONTEXTO_MACBOOK.md para se situar de tudo o que fizemos até agora e continuar de onde paramos."*

---

## 🎯 1. O Que é o Projeto AgroClima 2.0?
O **AgroClima 2.0** é uma plataforma SaaS (Software as a Service) multi-tenant de inteligência e monitoramento agroclimático para produtores rurais.
* **Backend:** Python 3.11+ / FastAPI / SQLAlchemy 2.0 / Pydantic / Uvicorn.
* **Frontend:** Vanilla HTML5, CSS3 corporativo (Dark Mode com Glassmorphism) e JavaScript ES6 puro com Chart.js.
* **Banco de Dados:** PostgreSQL 16 Alpine gerenciado via Docker com Schema dedicado (`agroclima`).
* **Satélites e APIs:** Consumo resiliente da API Open-Meteo (tempo, vento para pulverização, chuva e solo, geada).

---

## 🗄️ 2. Arquitetura dos Bancos de Dados (PostgreSQL 16)
O ambiente possui **3 bancos de dados independentes** criados e operacionais no mesmo container:

| Banco de Dados | Ambiente | Usuário | Senha | Finalidade |
| :--- | :--- | :--- | :--- | :--- |
| **`agroclima_prod`** | Produção | `agro_admin` | `agro_secure_password_2026!` | Uso em operação real |
| **`agroclima_hml`** | Homologação | `agro_admin` | `agro_secure_password_2026!` | Testes visuais e validação de features |
| **`agroclima_test`** | Testes | `agro_admin` | `agro_secure_password_2026!` | Testes automatizados com Pytest |

* **Porta:** `5432` | **Host:** `localhost` (ou `127.0.0.1`)
* **Schema Corporativo:** `agroclima` (com `search_path` configurado para `agroclima, public`).
* **As 5 Tabelas do Domínio:**
  1. `plans`: Planos Free, Pro e Enterprise com cotas de fazendas e canais liberados.
  2. `users`: Produtores rurais com senhas criptografadas (PBKDF2/Salt), telefone e ID de gateway.
  3. `farms`: Propriedades rurais cadastradas com Latitude, Longitude, Fuso Horário e Cultura.
  4. `subscription_payments`: Faturas, cobranças e Pix Copia e Cola.
  5. `weather_alerts_history`: Registro histórico de auditoria de alertas com deduplicação por hash (`alert_fingerprint`).

---

## 🛠️ 3. O Que Foi Desenvolvido e Concluído Recentemente
1. **Infraestrutura Docker & Multi-Database:**
   - Criação do script de provisionamento automático [`init-db.sql`](file:///init-db.sql) montado no container para recriar os 3 bancos (`prod`, `hml`, `test`) caso o volume seja recriado do zero.
   - Script corporativo [`database_schema_template.sql`](file:///database_schema_template.sql) com UUIDs, enums, triggers automáticos para `updated_at` em UTC e índices de alta performance (B-Tree e GIN).
2. **Histórico Corporativo de Alertas na Tela (Opção 1):**
   - Entidade [`WeatherAlertHistoryEntity`](file:///agrimonitor/db_models.py) mapeada no SQLAlchemy ORM.
   - Endpoint `GET /api/alerts/history` criado no [`web_api.py`](file:///web_api.py) com isolamento por usuário.
   - Toda consulta de clima (`GET /api/report`) grava alertas severos no banco automaticamente.
   - Na interface web ([`index.html`](file:///frontend/index.html) e [`app.js`](file:///frontend/app.js)):
     - Botão *"📜 Ver Histórico Corporativo"* no Dashboard.
     - Item *"🚨 Alert History"* na barra lateral com badge contador de alertas.
     - Tabela dinâmica e holográfica mostrando alertas salvos, severidade e diagnósticos.
3. **Documentação para Iniciantes:**
   - [`GUIA_DO_CODIGO_INICIANTES.md`](file:///GUIA_DO_CODIGO_INICIANTES.md) totalmente reescrito com analogias simples (restaurante, crachá digital, índice de livro) e comentários didáticos linha a linha no SQL.
4. **Qualidade de Software (QA):**
   - Suíte de 33 testes automatizados rodando e passando 100% no Pytest (`uv run pytest -v`).

---

## 💻 4. Como Rodar no MacBook (macOS)

No macOS (Unix), o terminal utiliza **Bash** ou **Zsh** e os comandos do Docker funcionam de forma nativa e direta.

### 4.1. Subindo os Containers no Mac:
Certifique-se de que o **Docker Desktop para Mac** está aberto. No terminal da pasta do projeto, execute:
```bash
docker compose up -d --build
```
Para checar se os containers subiram:
```bash
docker ps
```
*(Você verá `agroclima_app` na porta 8000 e `agroclima_postgres` na porta 5432).*

### 4.2. Acessando a Aplicação:
* **Interface Web:** [http://localhost:8000](http://localhost:8000)
* **Documentação Swagger da API:** [http://localhost:8000/docs](http://localhost:8000/docs)
* **Usuário Demo:** `demo@agroclima.com` | **Senha:** `senha123`

### 4.3. Rodando Testes Automatizados no Mac:
```bash
# Com o gerenciador moderno uv:
uv run pytest -v

# Ou caso use o virtualenv padrão:
source .venv/bin/activate
pytest -v
```

### 4.4. Conectando no DBeaver no Mac:
* **Host:** `localhost` | **Porta:** `5432`
* **Usuário:** `agro_admin` | **Senha:** `agro_secure_password_2026!`
* **Bancos para testar:** `agroclima_prod`, `agroclima_hml` ou `agroclima_test`.

---

## 🧭 5. Próximos Passos Sugeridos para Continuar
Quando abrir este chat no seu Mac, você pode pedir para continuarmos com:
1. **Opção 2:** Integrar o Checkout e Gateway de Pagamento Real (Pix Mercado Pago / Asaas com Webhook).
2. **Opção 3:** Ativar Notificações Reais (WhatsApp Twilio ou Bot do Telegram).
3. **Opção 4:** Configurar Migrações de Banco com Alembic.
