-- ==============================================================================
-- PROJETO AGROCLIMA 2.0 - INICIALIZADOR AUTOMÁTICO DE BANCOS DE DADOS
-- ==============================================================================
-- 💡 O QUE ESTE ARQUIVO FAZ?
-- Quando você liga o Docker pela primeira vez em um computador novo ou servidor,
-- o PostgreSQL acorda sabendo apenas o banco principal ('agroclima_prod').
-- Este arquivo é executado pelo Docker automaticamente para:
-- 1. Criar os bancos irmãos: 'agroclima_hml' (Homologação) e 'agroclima_test' (Testes).
-- 2. Dar a chave de acesso (privilégios totais) ao usuário 'agro_admin'.
-- 3. Injetar a estrutura completa de tabelas e regras em cada um dos 3 bancos.
-- ==============================================================================

-- Passo 1: Cria o banco de Homologação se ele ainda não existir
SELECT 'CREATE DATABASE agroclima_hml'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'agroclima_hml')\gexec

-- Passo 2: Cria o banco de Testes Automatizados se ele ainda não existir
SELECT 'CREATE DATABASE agroclima_test'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'agroclima_test')\gexec

-- Passo 3: Garante que o usuário da aplicação (agro_admin) seja o dono absoluto dos 3 bancos
GRANT ALL PRIVILEGES ON DATABASE agroclima_prod TO agro_admin;
GRANT ALL PRIVILEGES ON DATABASE agroclima_hml TO agro_admin;
GRANT ALL PRIVILEGES ON DATABASE agroclima_test TO agro_admin;

-- Passo 4: Conecta no banco de Produção (agroclima_prod) e constrói todas as tabelas
\i /docker-entrypoint-initdb.d/database_schema_template.sql

-- Passo 5: Troca de sala, conecta no banco de Homologação (agroclima_hml) e constrói a mesma estrutura
\c agroclima_hml
\i /docker-entrypoint-initdb.d/database_schema_template.sql

-- Passo 6: Troca de sala novamente, conecta no banco de Testes (agroclima_test) e constrói a mesma estrutura
\c agroclima_test
\i /docker-entrypoint-initdb.d/database_schema_template.sql
