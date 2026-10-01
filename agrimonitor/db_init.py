"""Inicialização e Carga Inicial (Seed) do Banco de Dados SaaS AgroClima.

Este módulo é executado automaticamente ao ligar o servidor web:
1. Cria todas as tabelas (users, plans, farms) caso ainda não existam.
2. Cadastra os planos comerciais (Produtor Start, Produtor Pro, Agro Enterprise).
3. Cria uma conta de demonstração inicial ('demo@agroclima.com' com senha 'senha123')
   já com uma fazenda modelo cadastrada, permitindo testar o sistema imediatamente!
"""

from __future__ import annotations

import logging
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from agrimonitor.auth import get_password_hash
# pyrefly: ignore [missing-import]
from agrimonitor.database import Base, engine, SessionLocal
# pyrefly: ignore [missing-import]
from agrimonitor.db_models import FarmEntity, Plan, User, WeatherAlertHistoryEntity

logger = logging.getLogger("AgroClima_Seed")


def init_database() -> None:
    """Cria as tabelas físicas no banco de dados SQLite/PostgreSQL e insere dados padrão."""
    # Cria todas as tabelas mapeadas pelo SQLAlchemy
    Base.metadata.create_all(bind=engine)

    # Migração leve para garantir novas colunas em bancos SQLite já existentes
    from sqlalchemy import text
    with engine.connect() as conn:
        try:
            conn.execute(text("ALTER TABLE users ADD COLUMN phone_number VARCHAR(50)"))
            conn.commit()
        except Exception:
            pass  # Coluna já existe

        try:
            conn.execute(text("ALTER TABLE users ADD COLUMN customer_id VARCHAR(100)"))
            conn.commit()
        except Exception:
            pass  # Coluna já existe

    db: Session = SessionLocal()
    try:
        # 1. Criação dos Planos Comerciais Padrão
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
                price_cents=14900,  # R$ 149,00
                description="Até 5 propriedades rurais, alertas via WhatsApp, Telegram e E-mail.",
                allowed_channels="web,email,whatsapp,telegram",
            ),
            Plan(
                id="enterprise",
                name="Agro Enterprise",
                max_farms=999,
                price_cents=49900,  # R$ 499,00
                description="Fazendas ilimitadas, múltiplos usuários, suporte agrônomo dedicado.",
                allowed_channels="web,email,whatsapp,telegram,api",
            ),
        ]

        for p in default_plans:
            existing = db.query(Plan).filter(Plan.id == p.id).first()
            if not existing:
                db.add(p)
        db.commit()

        # 2. Criação do Usuário de Demonstração (Demo)
        demo_email = "demo@agroclima.com"
        demo_user = db.query(User).filter(User.email == demo_email).first()

        if not demo_user:
            demo_user = User(
                email=demo_email,
                hashed_password=get_password_hash("senha123"),
                full_name="Produtor Rural Modelo",
                plan_id="pro",  # Começa no plano Pro para testes de múltiplas fazendas
                is_active=True,
                is_admin=True,
            )
            db.add(demo_user)
            db.commit()
            db.refresh(demo_user)

            # 3. Adiciona a fazenda padrão de Brasília para o usuário demo
            demo_farm = FarmEntity(
                user_id=demo_user.id,
                name="Fazenda PAD-DF (Brasília)",
                latitude=-15.9862,
                longitude=-47.4326,
                timezone="America/Sao_Paulo",
                crop="Soja / Milho",
                enabled=True,
            )
            # Adiciona uma segunda fazenda de exemplo em Goiás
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
        logger.error("Erro durante a inicialização do banco: %s", exc)
        db.rollback()
    finally:
        db.close()


if __name__ == "__main__":
    init_database()
    print("Banco de dados do AgroClima inicializado com sucesso!")
