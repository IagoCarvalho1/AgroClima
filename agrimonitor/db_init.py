"""Inicialização Automática e Carga de Dados Iniciais (Seeds) do Banco de Dados.

💡 O QUE É ESTE ARQUIVO? (EXPLICAÇÃO PARA LEIGOS)
Pense neste arquivo como o 'Decorador e Estoquista' da fazenda no dia da inauguração!
Quando ligamos o servidor pela primeira vez com o banco de dados vazio:
1. Ele ergue as paredes das tabelas físicas (`Base.metadata.create_all`).
2. Cadastra os planos comerciais de prateleira (Produtor Start, Pro e Enterprise).
3. Cria um usuário modelo para testes (`demo@agroclima.com` com senha `senha123`).
4. Cadastra duas fazendas reais (uma em Brasília/DF e outra em Rio Verde/GO).

Tudo isso acontece em menos de 1 segundo! Assim, qualquer desenvolvedor ou cliente
que abrir o sistema já encontra tudo funcionando perfeitamente sem telas em branco!
"""

from __future__ import annotations

import logging
from sqlalchemy import text
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from agrimonitor.auth import get_password_hash
# pyrefly: ignore [missing-import]
from agrimonitor.database import Base, engine, SessionLocal
# pyrefly: ignore [missing-import]
from agrimonitor.db_models import FarmEntity, Plan, User, WeatherAlertHistoryEntity

logger = logging.getLogger("AgroClima_Seed")


def init_database() -> None:
    """Função mestre que garante que o banco de dados esteja com todas as tabelas e dados padrão."""
    
    # --------------------------------------------------------------------------
    # PASSO 1: CRIAÇÃO FÍSICA DAS TABELAS (DDL)
    # --------------------------------------------------------------------------
    # Lê todos os modelos mapeados (User, FarmEntity, Plan, etc.) e cria as tabelas
    # que ainda não existirem no SQLite ou PostgreSQL. Se já existirem, não altera nada.
    Base.metadata.create_all(bind=engine)

    # --------------------------------------------------------------------------
    # PASSO 2: MIGRAÇÃO PREVENTIVA DE COLUNAS
    # --------------------------------------------------------------------------
    # Se o desenvolvedor estiver usando um arquivo SQLite antigo no computador dele,
    # garantimos que as colunas 'phone_number' e 'customer_id' existam na tabela 'users'.
    with engine.connect() as conn:
        try:
            conn.execute(text("ALTER TABLE users ADD COLUMN phone_number VARCHAR(50)"))
            conn.commit()
        except Exception:
            pass  # A coluna já existe, segue em frente!

        try:
            conn.execute(text("ALTER TABLE users ADD COLUMN customer_id VARCHAR(100)"))
            conn.commit()
        except Exception:
            pass  # A coluna já existe, segue em frente!

    # --------------------------------------------------------------------------
    # PASSO 3: CARGA DOS PLANOS COMERCIAIS PADRÃO (SEEDS)
    # --------------------------------------------------------------------------
    db: Session = SessionLocal()
    try:
        default_plans = [
            Plan(
                id="free",
                name="Produtor Start (Gratuito)",
                max_farms=1,
                price_cents=0,
                description="Monitoramento climático para 1 propriedade rural via painel web.",
                allowed_channels="web",
            ),
            Plan(
                id="pro",
                name="Produtor Pro",
                max_farms=5,
                price_cents=14900,  # R$ 149,00/mês em centavos
                description="Até 5 propriedades rurais, alertas via WhatsApp, Telegram e E-mail.",
                allowed_channels="web,email,whatsapp,telegram",
            ),
            Plan(
                id="enterprise",
                name="Agro Enterprise",
                max_farms=999,
                price_cents=49900,  # R$ 499,00/mês em centavos
                description="Fazendas ilimitadas, múltiplos usuários, suporte agrônomo dedicado.",
                allowed_channels="web,email,whatsapp,telegram,api",
            ),
        ]

        # Só adiciona o plano se ele ainda não estiver cadastrado no banco
        for p in default_plans:
            existing = db.query(Plan).filter(Plan.id == p.id).first()
            if not existing:
                db.add(p)
        db.commit()

        # ----------------------------------------------------------------------
        # PASSO 4: CRIAÇÃO DO USUÁRIO DE DEMONSTRAÇÃO (CONTA DEMO)
        # ----------------------------------------------------------------------
        demo_email = "demo@agroclima.com"
        demo_user = db.query(User).filter(User.email == demo_email).first()

        if not demo_user:
            demo_user = User(
                email=demo_email,
                hashed_password=get_password_hash("senha123"), # Senha criptografada com salt
                full_name="Produtor Rural Modelo",
                plan_id="pro",  # Começa no plano Pro para permitir cadastrar várias fazendas
                is_active=True,
                is_admin=True,
            )
            db.add(demo_user)
            db.commit()
            db.refresh(demo_user)

            # ------------------------------------------------------------------
            # PASSO 5: CADASTRO DAS DUAS FAZENDAS DE EXEMPLO
            # ------------------------------------------------------------------
            # 1. Fazenda do Distrito Federal (Cerrado)
            demo_farm = FarmEntity(
                user_id=demo_user.id,
                name="Fazenda PAD-DF (Brasília)",
                latitude=-15.9862,
                longitude=-47.4326,
                timezone="America/Sao_Paulo",
                crop="Soja / Milho",
                enabled=True,
            )
            # 2. Fazenda em Goiás (Polo de grãos)
            demo_farm_2 = FarmEntity(
                user_id=demo_user.id,
                name="Fazenda Esperança - Rio Verde (GO)",
                latitude=-17.7924,
                longitude=-50.9192,
                timezone="America/Sao_Paulo",
                crop="Milho Safrinha",
                enabled=True,
            )
            db.add(demo_farm)
            db.add(demo_farm_2)
            db.commit()
            logger.info("Conta de demonstração criada com sucesso: demo@agroclima.com / senha123")

    except Exception as exc:
        logger.error("Erro durante a inicialização automática do banco de dados: %s", exc)
        db.rollback()
    finally:
        db.close()


if __name__ == "__main__":
    init_database()
    print("Banco de dados do AgroClima inicializado com sucesso!")
