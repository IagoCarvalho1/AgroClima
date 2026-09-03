# Plano de Implementação — Transformação do AgroClima em SaaS Multi-Tenant

Transformar o AgroClima de um script individual de RPA em uma plataforma **SaaS (Software as a Service) comercializável**, onde cada produtor rural possui seu login, gerencia suas próprias fazendas (coordenadas, culturas e talhões) e tem acesso a funcionalidades e cotas conforme seu plano contratado.

---

## 1. Visão Geral da Arquitetura SaaS

```
+-------------------------------------------------------------------------------+
|                             CAMADA DE APRESENTAÇÃO                            |
|  - Login / Cadastro Modal ou Tela Dedicada                                    |
|  - Dashboard AgroClima 2.0 (Glassmorphism + Dark Emerald)                      |
|  - Gestão de Fazendas (Adicionar/Editar Propriedades com Mapa/Coordenadas)    |
|  - Gestão de Assinatura & Limites do Plano                                    |
+---------------------------------------+---------------------------------------+
                                        | HTTP / JSON (JWT Bearer Token)
+---------------------------------------v---------------------------------------+
|                            BACKEND FASTAPI (web_api.py)                       |
|  - /api/auth/register & /api/auth/login                                       |
|  - /api/auth/me (Perfil do usuário & Plano ativo)                             |
|  - /api/farms (CRUD de Fazendas isolado por Usuário/Tenant)                   |
|  - /api/report (Análise meteorológica validada pela cota do plano)            |
|  - /api/plans (Informações de tiers: Grátis, Pro, Enterprise)                 |
+---------------------------------------+---------------------------------------+
                                        | ORM / Engine
+---------------------------------------v---------------------------------------+
|                  BANCO DE DADOS (SQLite local / PostgreSQL ready)             |
|  - Users (id, email, hashed_password, full_name, plan_id, created_at)         |
|  - Plans (id, name, max_farms, channels_allowed, history_days, price_cents)   |
|  - Farms (id, user_id, name, latitude, longitude, timezone, crop, active)     |
|  - AlertPreferences (user_id, email_active, telegram_chat_id, whatsapp_num)  |
+-------------------------------------------------------------------------------+
```

---

## 2. Estrutura de Planos do SaaS

| Plano | Preço Sugerido | Limite de Fazendas | Canais de Notificação | Funcionalidades |
| :--- | :--- | :--- | :--- | :--- |
| **Produtor Start (Free / Trial)** | R$ 0 / mês | 1 propriedade | Apenas E-mail / Painel Web | Previsão 3 dias, alertas de deriva e encharcamento |
| **Produtor Pro** | R$ 149 / mês | Até 5 propriedades | WhatsApp + Telegram + E-mail | Previsão 7 dias, deduplicação anti-spam, relatórios em PDF |
| **Agro Enterprise / Cooperativa** | Sob consulta | Ilimitadas | Multi-usuários + API Dedicada | Monitoramento por talhões, webhook e suporte agrônomo |

---

## 3. Mudanças Propostas

### A. Banco de Dados & Modelagem (`agrimonitor/database.py` e `agrimonitor/db_models.py`)
- [NEW] `agrimonitor/database.py`: Inicialização do SQLAlchemy / SQLite leve (não requer instalar servidores externos no computador do usuário, arquivo local `data/agroclima.db`).
- [NEW] `agrimonitor/db_models.py`:
  - `User`: Credenciais, nome, plano, data de expiração da assinatura.
  - `Farm`: Propriedades pertencentes ao `user_id`.
  - `Plan`: Definição de limites de fazendas e canais liberados.
- [NEW] `agrimonitor/auth.py`: Funções para hashing de senha com salt e geração/validação de tokens JWT.

### B. Camada de API REST (`web_api.py`)
- [MODIFY] `web_api.py`:
  - Endpoints de autenticação:
    - `POST /api/auth/register` (Novo cadastro de produtor)
    - `POST /api/auth/login` (Login retornando token de acesso)
    - `POST /api/auth/logout`
    - `GET /api/auth/me` (Dados do usuário logado e status do plano)
  - Endpoints protegidos de fazendas:
    - `GET /api/farms` (Retorna apenas as fazendas do usuário logado)
    - `POST /api/farms` (Cadastra nova fazenda respeitando o limite do plano)
    - `DELETE /api/farms/{farm_id}` (Remove ou desativa propriedade)
  - Endpoint de previsão meteorológica:
    - `GET /api/report` (Garante que a fazenda solicitada pertence ao usuário logado)

### C. Camada de Frontend (`frontend/index.html`, `frontend/app.js`, `frontend/style.css`)
- [MODIFY] `frontend/index.html`:
  - Adição de tela/modal elegante de **Login e Cadastro** (Glassmorphism escuro com detalhes em verde esmeralda).
  - Modal para o produtor **Cadastrar Nova Fazenda** com nome, coordenadas (latitude/longitude) e cultura.
  - Seção do Perfil no topo da barra lateral mostrando o plano do usuário (Ex: "Badge Pro").
- [MODIFY] `frontend/app.js`:
  - Gerenciamento de sessão (guarda o JWT no `localStorage`).
  - Redirecionamento automático: se não estiver logado, exibe tela de login; se logado, carrega o dashboard da fazenda.
  - Fluxo de logout e alternância de contas.
- [MODIFY] `frontend/style.css`:
  - Estilos para formulários, modais de login, botões de autenticação e badges de planos.

### D. Dados Iniciais de Demonstração (Seed)
- Script automático para criar os planos padrão (Start, Pro, Enterprise) e uma conta de demonstração (`demo@agroclima.com` / `senha123`) para testes imediatos.

---

## 4. Plano de Verificação

### Testes Automatizados
- Novos testes em `tests/test_auth.py`:
  - Registro de usuário e validação de duplicidade de e-mail.
  - Login com credenciais válidas e inválidas.
  - Verificação de bloqueio ao tentar cadastrar mais fazendas do que o plano permite.
  - Isolamento de dados (Usuário A não pode acessar as fazendas do Usuário B).

### Teste Manual de Interface
1. Iniciar o servidor com `uv run python web_api.py`.
2. Acessar `http://localhost:8000/` (ou `http://192.168.16.215:8000/`).
3. Registrar uma nova conta de produtor rural.
4. Cadastrar 2 fazendas personalizadas (com nomes e coordenadas de escolha).
5. Visualizar o dashboard climatológico atualizando instantaneamente para a nova fazenda cadastrada.
