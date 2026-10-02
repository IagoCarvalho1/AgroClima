# 🌾 Manual de Arquitetura, Governança e Guia do Código do AgroClima 2.0
### Guia Completo e Didático para Iniciantes: Aprenda o que Cada Parte do Código Faz!

> **Objetivo deste Documento:**  
> Este documento foi escrito para que qualquer pessoa — mesmo sem experiência prévia profunda em programação ou arquitetura de banco de dados — consiga abrir este projeto, entender com clareza **o papel de cada arquivo, cada tabela do banco e cada linha de código**, compreendendo também as regras de segurança corporativa (LGPD, Multi-Tenancy e Alta Disponibilidade).

---

## 🏛️ 1. Governança, Segurança e Regras do Jogo

Antes de escrever código, um bom arquiteto de software estabelece regras claras para que o sistema seja confiável e seguro:

```
┌───────────────────────────────────────────────────────────────────────────┐
│                     PILARES DE COMPLIANCE DO AGROCLIMA                    │
├───────────────────┬───────────────────┬───────────────────┬───────────────┤
│ 1. Zero Hardcoded │ 2. LGPD & Dados   │ 3. Isolamento     │ 4. Rastreabi- │
│    Secrets        │    Pessoais       │    Multi-Tenant   │    lidade     │
│ (Sem senhas no Git│ (Anonimização de  │ (Isolamento total │ (Logs de      │
│  ou no código)    │  senhas e sigilo) │  entre fazendeiros│  auditoria)   │
└───────────────────┴───────────────────┴───────────────────┴───────────────┘
```

1. **Zero Hardcoded Secrets (Nada de Senhas no Código):**
   * *O que significa:* Nunca escrevemos senhas de banco ou chaves secretas dentro dos arquivos `.py` ou `.js`.
   * *Como funciona:* Elas ficam em arquivos especiais chamados `.env` (variáveis de ambiente), que o Git ignora propositalmente para não vazarem na internet.
2. **LGPD (Lei Geral de Proteção de Dados):**
   * *Senhas Criptografadas:* Usamos algoritmo PBKDF2 com Salt aleatório. A senha original nunca é salva no banco.
   * *Soft Delete (Exclusão Suave):* Quando um produtor apaga uma fazenda, o sistema não destrói a linha no mesmo segundo; ele carimba uma data em `deleted_at`. Isso atende à auditoria jurídica sem perder o rastro histórico.
3. **Multi-Tenancy (Isolamento entre Clientes):**
   * Em um SaaS com milhares de produtores rurais, o Fazendeiro A **jamais** pode ver os talhões ou alertas do Fazendeiro B. Todas as buscas no banco filtram obrigatoriamente pelo ID do usuário logado.

---

## 🏗️ 2. A Arquitetura do Sistema: Analogia do Restaurante

Para entender a arquitetura moderna do AgroClima, imagine o funcionamento de um **Restaurante de Alta Gastronomia**:

```
[ Cliente no Celular / Navegador ]       <--- (Frontend: HTML, CSS, JavaScript)
                 │
           (Faz o Pedido)
                 ▼
[ O Garçom e a Recepção (API) ]          <--- (Backend: FastAPI em Python no web_api.py)
          │             │
    (Checa crachá)  (Registra na mesa)
          │             ▼
          │      [ A Despensa Central ]  <--- (Banco de Dados PostgreSQL 16)
          ▼
[ Fornecedores Externos de Clima ]       <--- (API Pública da Open-Meteo)
```

* **O Frontend (O Salão do Restaurante):** É a tela que o usuário vê (botões bonitos, cards de previsão, gráficos e alertas em vermelho/amarelo).
* **O Backend (O Garçom / Gerente):** Recebe o clique do usuário, confere se o crachá digital (Token JWT) é válido e processa a lógica de negócio.
* **O Banco de Dados (A Despensa / Livro de Registros):** Onde guardamos usuários, senhas criptografadas, fazendas e faturas de pagamento.
* **Os Satélites Meteorológicos (Provedor Externo Open-Meteo):** Onde consultamos a previsão do tempo real para as coordenadas exatas da fazenda.

---

## 🗄️ 3. A Engenharia do Banco de Dados (PostgreSQL 16)

O AgroClima opera com **3 Bancos de Dados Independentes** para garantir a segurança da operação:

| Banco | Ambiente | Função Explicada para Iniciantes |
| :--- | :--- | :--- |
| **`agroclima_prod`** | **Produção (PROD)** | O banco "valendo". É aqui que estão os produtores reais e suas lavouras monitoradas diariamente. |
| **`agroclima_hml`** | **Homologação (HML)** | O banco de "treinamento / teste visual". Usado para demonstrar telas novas para clientes ou validar mudanças antes de subir para produção. |
| **`agroclima_test`** | **Testes Automatizados (TEST)** | O laboratório dos robôs. Quando rodamos a suíte de testes de integração, os robôs criam e limpam dados aqui sem jamais sujar o banco de produção. |

### As 5 Tabelas do Schema `agroclima` e Para Que Servem:

1. **`plans` (Catálogo de Planos Comerciais):**
   * Define as regras de cada plano de assinatura:
     * `free`: Até 1 fazenda, alertas na web.
     * `pro`: Até 5 fazendas, alertas por WhatsApp, Telegram e E-mail.
     * `enterprise`: Fazendas ilimitadas e suporte dedicado.
2. **`users` (Produtores Rurais Cadastrados):**
   * Guarda o e-mail, nome, senha em formato hash e a qual plano o cliente pertence.
3. **`farms` (Propriedades Rurais e Talhões):**
   * Guarda o nome da fazenda, coordenadas de Latitude e Longitude, fuso horário e a cultura plantada (Soja, Café, Milho, etc.).
4. **`subscription_payments` (Histórico de Cobranças e Pix):**
   * Guarda as faturas, código Copia e Cola do Pix e se o pagamento foi confirmado pelo gateway bancário.
5. **`weather_alerts_history` (Histórico Inteligente de Alertas):**
   * Guarda os alertas de risco gerados (chuva forte, geada, vento perigoso) com um código identificador único (fingerprint) para nunca enviar spam repetido para o celular do produtor.

---

## 📂 4. Mapa Completo dos Arquivos do Projeto

Aqui está a lista de todos os arquivos do projeto e a responsabilidade de cada um:

```text
AgroClima/
├── agrimonitor/                   # O Cérebro do Sistema (Lógica de Negócio em Python)
│   ├── alert_store.py             # Deduplicador que impede envio de alertas repetidos
│   ├── analyzer.py                # Motor agronômico: calcula riscos de vento, chuva e geada
│   ├── auth.py                    # Segurança: gera senhas com hash e emite tokens JWT
│   ├── config.py                  # Lê os arquivos .env e valida limites (ex: latitude entre -90 e 90)
│   ├── database.py                # Cria a conexão com o banco de dados (SQLite local ou PostgreSQL)
│   ├── db_init.py                 # Cria as tabelas e cadastra os planos e o usuário Demo de início
│   ├── db_models.py               # Mapeamento das tabelas em classes Python (SQLAlchemy ORM)
│   ├── models.py                  # Formatos dos dados de previsão e alertas na memória (Dataclasses)
│   ├── notifier.py                # Robô de envio de mensagens (WhatsApp Twilio, E-mail e Telegram)
│   └── weather_service.py         # Cliente que busca a previsão na API de satélites da Open-Meteo
│
├── frontend/                      # A Cara do Sistema (Interface com o Usuário)
│   ├── index.html                 # A estrutura visual da página, formulários e modais
│   ├── style.css                  # Cores modernas, modo escuro e design com vidro (Glassmorphism)
│   └── app.js                     # Código JavaScript que chama o backend e atualiza a tela
│
├── tests/                         # O Esquadrão de Qualidade (Auditoria com Pytest)
│   ├── test_analyzer.py           # Garante que os cálculos agronômicos nunca errem
│   ├── test_billing.py            # Testa a geração e a aprovação de assinaturas Pix
│   ├── test_config.py             # Testa o bloqueio de dados errados de configuração
│   ├── test_notifier.py           # Testa se os canais de aviso funcionam mesmo com falhas de rede
│   ├── test_saas_auth.py          # Testa se um usuário é impedido de bisbilhotar a fazenda do outro
│   └── test_weather_service.py    # Testa o comportamento do sistema quando a internet cai
│
├── database_schema_template.sql   # DDL com todos os comandos SQL para criar o banco de dados padrão
├── init-db.sql                    # Script do Docker que cria os bancos PROD, HML e TEST
├── docker-compose.yml             # Orquestrador dos containers (sobe o banco e o servidor web)
├── start_containers.bat           # Atalho de 2 cliques para ligar tudo no Windows sem erros
├── stop_containers.bat            # Atalho de 2 cliques para desligar tudo com segurança
├── Dockerfile                     # Receita de bolo que monta a imagem do container Python
├── pyproject.toml                 # Lista de bibliotecas Python instaladas no projeto
└── web_api.py                     # Ponto de entrada: o servidor FastAPI que recebe as requisições
```

---

## 🔍 5. Como o Código Funciona Passo a Passo

### 5.1. Como o motor agronômico toma decisões (`analyzer.py`)
O produtor rural precisa saber se pode ou não pulverizar veneno ou colher a safra hoje. O arquivo `analyzer.py` aplica regras práticas da agronomia:
* **Vento para Pulverização:**
  * Abaixo de $3 \text{ km/h}$: Risco de inversão térmica (o remédio fica parado no ar como névoa e evapora).
  * Entre $3 \text{ e } 15 \text{ km/h}$: **Condição Perfeita!** O vento suave assenta as gotas nas folhas.
  * Acima de $20 \text{ km/h}$: **Perigo de Deriva!** O vento forte arrasta o defensivo para o vizinho ou rio.
* **Geada:**
  * Temperatura $\le 2^\circ\text{C}$: Emite alerta crítico imediato para que o produtor tome medidas emergenciais.

### 5.2. Como o sistema impede invasões (`auth.py`)
* Quando você faz login, o sistema gera uma assinatura digital chamada **JWT (JSON Web Token)**.
* Esse token é como uma pulseira VIP de balada: ele tem sua identidade carimbada com uma data de validade de 7 dias. A cada clique no painel, o navegador mostra essa pulseira para a API. Se alguém tentar falsificar, a assinatura matemática falha e a porta é fechada na hora com código HTTP 401.

### 5.3. Como o banco de dados evita perda de dados (`database_schema_template.sql`)
* **Chaves Estrangeiras (`FOREIGN KEY`):** Uma fazenda não pode existir solta no espaço; ela é amarrada obrigatoriamente a um usuário (`ON DELETE CASCADE`). Se o usuário for excluído, suas fazendas são limpas para não deixar "lixo" no banco.
* **Índices de Busca:** Funcionam exatamente como o índice remissivo no final de um livro grosso. Sem o índice, para achar uma fazenda o banco teria que ler 1 milhão de linhas. Com o índice, ele vai direto na página certa em 0.001 segundo.

---

## 🚀 6. Como Rodar o Projeto na Prática

Você não precisa decorar comandos difíceis de terminal. O projeto está 100% automatizado:

### Opção 1: Rodando com Docker (Recomendado para Produção e Banco Completo)
1. Na pasta do projeto, dê 2 cliques no arquivo:
   ```cmd
   start_containers.bat
   ```
2. O Docker vai subir o **PostgreSQL 16** e a aplicação **FastAPI**.
3. Abra no navegador:
   * **Aplicação Web:** [http://localhost:8000](http://localhost:8000)
   * **Documentação das Rotas (Swagger):** [http://localhost:8000/docs](http://localhost:8000/docs)
4. Para desligar: dê 2 cliques em `stop_containers.bat`.

### Opção 2: Rodando Localmente com Python e Testes
1. Para rodar todos os testes automatizados e validar se tudo está funcionando:
   ```bash
   uv run pytest -v
   ```
2. Para ligar o servidor web direto no Python:
   ```bash
   uv run python web_api.py
   ```
3. Use o usuário modelo pré-configurado:
   * **E-mail:** `demo@agroclima.com`
   * **Senha:** `senha123`
