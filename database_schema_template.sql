-- ==============================================================================
-- PROJETO AGROCLIMA 2.0 - DDL ENTERPRISE & ARQUITETURA DE DADOS RELACIONAL
-- ==============================================================================
-- 💡 O QUE É ESTE ARQUIVO?
-- Este é o "manual de instruções" em linguagem SQL que ensina ao banco de dados 
-- PostgreSQL como criar as gavetas (tabelas), regras de trânsito (chaves e índices),
-- tipos especiais de dados (enums) e relógios automáticos (triggers) do sistema.
--
-- 🎯 PARA QUEM É ESTE ARQUIVO?
-- Compatível com: PostgreSQL 14+ (Testado em PostgreSQL 16 Alpine).
-- Executado em 3 ambientes independentes:
-- 1. agroclima_prod  -> Banco onde os produtores rurais reais usam no dia a dia.
-- 2. agroclima_hml   -> Banco espelho para testar telas novas antes de ir ao ar.
-- 3. agroclima_test  -> Banco usado por robôs de testes automatizados.
--
-- 🧠 PRINCÍPIOS DE ENGENHARIA DE DADOS EXPLICADOS DE FORMA SIMPLES:
-- 1. Esquema Dedicado 'agroclima': Em vez de jogar tudo na pasta comum ('public'),
--    criamos uma pasta privativa chamada 'agroclima' para organizar nossa casa.
-- 2. Identificadores UUID: Cada usuário e fazenda ganha um código universal único
--    gerado matematicamente (ex: 'c4e5fc90-898b...'), impossível de ser adivinhado por hackers.
-- 3. Fuso Horário UTC: Toda data/hora é guardada no padrão universal (TIMESTAMPTZ em UTC),
--    evitando confusões entre o horário de verão ou fusos de diferentes estados agrícolas.
-- 4. Dinheiro em Centavos (price_cents): Computadores podem errar contas de centavos
--    se usarmos números decimais simples (float). Guardamos R$ 149,00 como 14900 inteiros!
-- 5. Soft Delete (deleted_at): Quando o produtor clica em "apagar fazenda", nós não
--    destruímos o registro no mesmo segundo; apenas carimbamos a data de desativação.
--    Isso garante segurança jurídica e conformidade com a LGPD.
-- 6. Idempotência (IF NOT EXISTS): Você pode rodar este script 100 vezes seguidas.
--    Se uma tabela já existir, ele não dá erro nem apaga seus dados; ele só atualiza!
-- ==============================================================================

-- ------------------------------------------------------------------------------
-- 1. EXTENSÕES & INFRAESTRUTURA BÁSICA
-- ------------------------------------------------------------------------------
-- Extensões são "pacotes de superpoderes" extras para o PostgreSQL.
-- 'uuid-ossp' e 'pgcrypto' permitem gerar números e chaves criptográficas aleatórias.
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- Criação da gaveta (schema) privativa do AgroClima
CREATE SCHEMA IF NOT EXISTS agroclima;

-- Informa ao PostgreSQL que, quando fizermos uma consulta sem digitar o schema,
-- ele deve procurar primeiro dentro de 'agroclima' e depois em 'public'.
SET search_path TO agroclima, public;

-- ------------------------------------------------------------------------------
-- 2. TIPOS DE DADOS CUSTOMIZADOS (ENUMS)
-- ------------------------------------------------------------------------------
-- Um ENUM funciona como uma lista fechada de opções válidas (um menu de opções).
-- Se alguém tentar cadastrar um pagamento com status "banana", o banco rejeita na hora!

DO $$
BEGIN
    -- Lista de níveis de risco do clima agrícola:
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'alert_severity_type') THEN
        CREATE TYPE agroclima.alert_severity_type AS ENUM ('INFO', 'ATENÇÃO', 'CRÍTICO');
    END IF;

    -- Lista de estados de uma cobrança de assinatura:
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'payment_status_type') THEN
        CREATE TYPE agroclima.payment_status_type AS ENUM ('pending', 'paid', 'failed', 'canceled', 'refunded');
    END IF;

    -- Gateways (empresas financeiras parceiras que processam o cartão/Pix):
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'payment_gateway_type') THEN
        CREATE TYPE agroclima.payment_gateway_type AS ENUM ('mercadopago', 'asaas', 'stripe', 'manual');
    END IF;

    -- Meios de pagamento aceitos:
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'payment_method_type') THEN
        CREATE TYPE agroclima.payment_method_type AS ENUM ('pix', 'credit_card', 'boleto');
    END IF;
END $$;

-- ------------------------------------------------------------------------------
-- 3. FUNÇÃO DE GATILHO UNIVERSAL PARA AUDITORIA (UPDATED_AT)
-- ------------------------------------------------------------------------------
-- Esta pequena função em PL/pgSQL funciona como um carimbo automático:
-- Toda vez que qualquer linha de uma tabela for alterada (UPDATE), ela pega o relógio
-- atual em UTC e carimba na coluna 'updated_at', sem que o programador precise lembrar.
CREATE OR REPLACE FUNCTION agroclima.set_updated_at_timestamp()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = TIMEZONE('utc', NOW());
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- ------------------------------------------------------------------------------
-- 4. TABELAS DE DOMÍNIO (ONDE OS DADOS REALMENTE FICAM GUARDADOS)
-- ------------------------------------------------------------------------------

-- [TABELA 1: PLANS] - Catálogo dos Planos Comerciais do SaaS
-- Guarda as opções de assinatura que os fazendeiros podem contratar (Free, Pro, etc.).
CREATE TABLE IF NOT EXISTS agroclima.plans (
    id VARCHAR(50) PRIMARY KEY,                             -- Código único do plano (ex: 'free', 'pro', 'enterprise')
    name VARCHAR(100) NOT NULL,                             -- Nome bonito para o cliente (ex: 'Produtor Start')
    max_farms INTEGER NOT NULL DEFAULT 1 CHECK (max_farms >= 1), -- Quantas fazendas o assinante tem direito
    price_cents INTEGER NOT NULL DEFAULT 0 CHECK (price_cents >= 0), -- Valor em centavos (ex: 14900 = R$ 149,00)
    description VARCHAR(255) DEFAULT '',                    -- Texto explicando o que vem no plano
    allowed_channels VARCHAR(100) NOT NULL DEFAULT 'web',   -- Canais liberados (ex: 'web,email,whatsapp,telegram')
    is_active BOOLEAN NOT NULL DEFAULT TRUE,                -- Se o plano está à venda no momento
    created_at TIMESTAMPTZ NOT NULL DEFAULT (TIMEZONE('utc', NOW())), -- Data de cadastro do plano
    updated_at TIMESTAMPTZ NOT NULL DEFAULT (TIMEZONE('utc', NOW()))  -- Data da última alteração de preço/regras
);

-- [TABELA 2: USERS] - Produtores Rurais e Assinantes da Plataforma
-- Guarda as informações de login e perfil de cada cliente do AgroClima.
CREATE TABLE IF NOT EXISTS agroclima.users (
    id VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text, -- Código único do usuário (UUID v4)
    email VARCHAR(255) NOT NULL UNIQUE,                         -- E-mail para entrar no sistema (não pode haver 2 iguais)
    hashed_password VARCHAR(255) NOT NULL,                      -- Senha ultra-criptografada (a senha real nunca fica salva)
    full_name VARCHAR(255) NOT NULL,                            -- Nome do produtor ou razão social da fazenda
    phone_number VARCHAR(50),                                   -- Telefone WhatsApp para receber alertas no campo
    customer_id VARCHAR(100),                                   -- Código do cliente no gateway financeiro (Mercado Pago/Asaas)
    plan_id VARCHAR(50) NOT NULL DEFAULT 'free',                -- Chave do plano contratado
    is_active BOOLEAN NOT NULL DEFAULT TRUE,                    -- Se a conta está funcionando normalmente
    is_admin BOOLEAN NOT NULL DEFAULT FALSE,                    -- Se este usuário tem acesso ao painel de administração
    created_at TIMESTAMPTZ NOT NULL DEFAULT (TIMEZONE('utc', NOW())), -- Quando a conta foi criada
    updated_at TIMESTAMPTZ NOT NULL DEFAULT (TIMEZONE('utc', NOW())), -- Quando os dados cadastrais foram mexidos
    deleted_at TIMESTAMPTZ NULL,                                -- Carimbo de exclusão suave (Soft Delete)

    -- Regra de amarração: Um usuário só pode ter um plano que exista de verdade na tabela 'plans'
    CONSTRAINT fk_user_plan FOREIGN KEY (plan_id) 
        REFERENCES agroclima.plans(id) ON UPDATE CASCADE ON DELETE RESTRICT
);

-- [TABELA 3: FARMS] - Propriedades Rurais Cadastradas
-- Guarda os talhões e fazendas que o satélite precisa vigiar todo dia.
CREATE TABLE IF NOT EXISTS agroclima.farms (
    id VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text, -- Identificador único da propriedade rural
    user_id VARCHAR(36) NOT NULL,                               -- Dono desta fazenda (amarração com a tabela 'users')
    name VARCHAR(255) NOT NULL,                                 -- Nome carinhoso da fazenda (ex: 'Fazenda Santa Rita')
    latitude DOUBLE PRECISION NOT NULL CHECK (latitude BETWEEN -90.0 AND 90.0),   -- Coordenada Norte/Sul no mapa global
    longitude DOUBLE PRECISION NOT NULL CHECK (longitude BETWEEN -180.0 AND 180.0), -- Coordenada Leste/Oeste no mapa global
    timezone VARCHAR(100) NOT NULL DEFAULT 'America/Sao_Paulo', -- Fuso horário local para acertar a hora da chuva
    crop VARCHAR(100) NOT NULL DEFAULT 'Geral',                 -- O que está plantado (ex: 'Soja', 'Café', 'Milho')
    area_hectares NUMERIC(10, 2) DEFAULT 0.0 CHECK (area_hectares >= 0.0), -- Tamanho total da área produtiva
    enabled BOOLEAN NOT NULL DEFAULT TRUE,                      -- Liga ou desliga o monitoramento do satélite nesta fazenda
    created_at TIMESTAMPTZ NOT NULL DEFAULT (TIMEZONE('utc', NOW())), -- Quando a fazenda foi cadastrada
    updated_at TIMESTAMPTZ NOT NULL DEFAULT (TIMEZONE('utc', NOW())), -- Quando as coordenadas foram alteradas
    deleted_at TIMESTAMPTZ NULL,                                -- Se a fazenda foi excluída pelo produtor (Soft Delete)

    -- Regra de amarração: Cada fazenda pertence obrigatoriamente a um usuário cadastrado
    CONSTRAINT fk_farm_user FOREIGN KEY (user_id) 
        REFERENCES agroclima.users(id) ON UPDATE CASCADE ON DELETE CASCADE
);

-- [TABELA 4: SUBSCRIPTION_PAYMENTS] - Cobranças, Faturas e Pix
-- Livro caixa financeiro de todas as assinaturas geradas no sistema.
CREATE TABLE IF NOT EXISTS agroclima.subscription_payments (
    id VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text, -- Código único da fatura
    user_id VARCHAR(36) NOT NULL,                               -- Qual cliente está pagando
    plan_id VARCHAR(50) NOT NULL,                               -- Qual plano ele está comprando
    gateway_payment_id VARCHAR(100) UNIQUE,                     -- Código da transação bancária no gateway externo
    gateway agroclima.payment_gateway_type NOT NULL DEFAULT 'mercadopago', -- Qual financeira intermediou
    amount_cents INTEGER NOT NULL CHECK (amount_cents >= 0),    -- Valor real cobrado em centavos
    status agroclima.payment_status_type NOT NULL DEFAULT 'pending', -- Status: pendente, pago ou cancelado
    payment_method agroclima.payment_method_type NOT NULL DEFAULT 'pix', -- Forma de pagamento utilizada
    pix_qr_code TEXT,                                           -- O código "Copia e Cola" do Pix
    created_at TIMESTAMPTZ NOT NULL DEFAULT (TIMEZONE('utc', NOW())), -- Momento em que a fatura foi gerada
    paid_at TIMESTAMPTZ,                                        -- Momento exato em que o banco confirmou o Pix
    updated_at TIMESTAMPTZ NOT NULL DEFAULT (TIMEZONE('utc', NOW())), -- Atualização automática de status

    CONSTRAINT fk_payment_user FOREIGN KEY (user_id) 
        REFERENCES agroclima.users(id) ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT fk_payment_plan FOREIGN KEY (plan_id) 
        REFERENCES agroclima.plans(id) ON UPDATE CASCADE ON DELETE RESTRICT
);

-- [TABELA 5: WEATHER_ALERTS_HISTORY] - Histórico e Inteligência de Alertas
-- Registra todos os alertas meteorológicos perigosos que o motor disparou para o produtor.
CREATE TABLE IF NOT EXISTS agroclima.weather_alerts_history (
    id BIGSERIAL PRIMARY KEY,                                   -- Contador sequencial numérico (1, 2, 3...)
    farm_id VARCHAR(36) NOT NULL,                               -- Em qual fazenda o evento climático aconteceu
    forecast_date DATE NOT NULL,                                -- Para qual dia o evento foi previsto
    severity agroclima.alert_severity_type NOT NULL,            -- Gravidade do risco: INFO, ATENÇÃO ou CRÍTICO
    messages JSONB NOT NULL DEFAULT '[]'::jsonb,                -- Lista com os textos explicativos em formato JSON rápido
    alert_fingerprint VARCHAR(32) NOT NULL,                     -- "Impressão digital" única do alerta para evitar spam repetido
    dispatched_channels VARCHAR(100) NOT NULL DEFAULT 'web',    -- Por onde o aviso foi enviado (WhatsApp, E-mail, etc.)
    delivered BOOLEAN NOT NULL DEFAULT TRUE,                    -- Se a entrega do aviso foi concluída com sucesso
    sent_at TIMESTAMPTZ NOT NULL DEFAULT (TIMEZONE('utc', NOW())), -- Carimbo de data/hora do disparo

    CONSTRAINT fk_alert_farm FOREIGN KEY (farm_id) 
        REFERENCES agroclima.farms(id) ON UPDATE CASCADE ON DELETE CASCADE
);

-- ------------------------------------------------------------------------------
-- 5. TRIGGERS AUTOMÁTICOS DE AUDITORIA
-- ------------------------------------------------------------------------------
-- Aqui colocamos os "sensores" que disparam a função set_updated_at_timestamp()
-- sempre que alguém atualiza uma linha das tabelas.
DROP TRIGGER IF EXISTS trg_plans_updated_at ON agroclima.plans;
CREATE TRIGGER trg_plans_updated_at
BEFORE UPDATE ON agroclima.plans
FOR EACH ROW EXECUTE FUNCTION agroclima.set_updated_at_timestamp();

DROP TRIGGER IF EXISTS trg_users_updated_at ON agroclima.users;
CREATE TRIGGER trg_users_updated_at
BEFORE UPDATE ON agroclima.users
FOR EACH ROW EXECUTE FUNCTION agroclima.set_updated_at_timestamp();

DROP TRIGGER IF EXISTS trg_farms_updated_at ON agroclima.farms;
CREATE TRIGGER trg_farms_updated_at
BEFORE UPDATE ON agroclima.farms
FOR EACH ROW EXECUTE FUNCTION agroclima.set_updated_at_timestamp();

DROP TRIGGER IF EXISTS trg_payments_updated_at ON agroclima.subscription_payments;
CREATE TRIGGER trg_payments_updated_at
BEFORE UPDATE ON agroclima.subscription_payments
FOR EACH ROW EXECUTE FUNCTION agroclima.set_updated_at_timestamp();

-- ------------------------------------------------------------------------------
-- 6. ÍNDICES DE ALTA PERFORMANCE (COMO O ÍNDICE DE UM LIVRO)
-- ------------------------------------------------------------------------------
-- Sem índices, para achar um usuário o banco teria que ler 1 milhão de linhas, uma por uma.
-- Com índices, o banco salta direto para a página certa em milissegundos!

-- Índices da tabela de Usuários:
CREATE INDEX IF NOT EXISTS idx_users_email_active ON agroclima.users (email) WHERE deleted_at IS NULL;
CREATE INDEX IF NOT EXISTS idx_users_customer_id ON agroclima.users (customer_id) WHERE customer_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_users_plan_id ON agroclima.users (plan_id);

-- Índices da tabela de Fazendas:
CREATE INDEX IF NOT EXISTS idx_farms_user_id ON agroclima.farms (user_id) WHERE deleted_at IS NULL;
CREATE INDEX IF NOT EXISTS idx_farms_geo ON agroclima.farms (latitude, longitude);

-- Índices da tabela de Pagamentos:
CREATE INDEX IF NOT EXISTS idx_payments_user_status ON agroclima.subscription_payments (user_id, status);
CREATE INDEX IF NOT EXISTS idx_payments_created_at_desc ON agroclima.subscription_payments (created_at DESC);

-- Índices da tabela de Alertas Históricos:
CREATE INDEX IF NOT EXISTS idx_alerts_farm_date ON agroclima.weather_alerts_history (farm_id, forecast_date DESC);
CREATE INDEX IF NOT EXISTS idx_alerts_fingerprint ON agroclima.weather_alerts_history (alert_fingerprint, forecast_date);
CREATE INDEX IF NOT EXISTS idx_alerts_gin_messages ON agroclima.weather_alerts_history USING GIN (messages);

-- ------------------------------------------------------------------------------
-- 7. SEED DATA DEFAULT (OS PLANOS COMERCIAIS DE FÁBRICA)
-- ------------------------------------------------------------------------------
-- Garante que o banco nunca fique vazio. Se os planos já existirem, atualiza os dados
-- sem duplicar registros (graças ao 'ON CONFLICT DO UPDATE').
INSERT INTO agroclima.plans (id, name, max_farms, price_cents, description, allowed_channels)
VALUES
    ('free', 'Produtor Start (Gratuito)', 1, 0, 'Monitoramento climático para 1 propriedade rural via painel web.', 'web'),
    ('pro', 'Produtor Pro', 5, 14900, 'Até 5 propriedades rurais, alertas via WhatsApp, Telegram e E-mail.', 'web,email,whatsapp,telegram'),
    ('enterprise', 'Agro Enterprise', 999, 49900, 'Fazendas ilimitadas, múltiplos usuários, suporte agrônomo dedicado.', 'web,email,whatsapp,telegram,api')
ON CONFLICT (id) DO UPDATE SET
    name = EXCLUDED.name,
    max_farms = EXCLUDED.max_farms,
    price_cents = EXCLUDED.price_cents,
    description = EXCLUDED.description,
    allowed_channels = EXCLUDED.allowed_channels,
    updated_at = TIMEZONE('utc', NOW());

-- ------------------------------------------------------------------------------
-- 8. COMPATIBILIDADE DE SEARCH_PATH E PERMISSÕES DO USUÁRIO
-- ------------------------------------------------------------------------------
-- Configura o usuário da nossa aplicação ('agro_admin') para que ele tenha
-- passe livre total e prioridade de leitura dentro do schema 'agroclima'.
ALTER USER agro_admin SET search_path TO agroclima, public;
GRANT ALL PRIVILEGES ON SCHEMA agroclima TO agro_admin;
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA agroclima TO agro_admin;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA agroclima TO agro_admin;
ALTER DEFAULT PRIVILEGES IN SCHEMA agroclima GRANT ALL ON TABLES TO agro_admin;
ALTER DEFAULT PRIVILEGES IN SCHEMA agroclima GRANT ALL ON SEQUENCES TO agro_admin;
