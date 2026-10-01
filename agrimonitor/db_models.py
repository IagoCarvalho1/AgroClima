"""Modelos de Banco de Dados Relacional (SQLAlchemy ORM) para o SaaS AgroClima.

Este módulo define as 3 tabelas fundamentais de um produto SaaS:
1. `Plan` (Planos de Assinatura):
   - Define os limites de fazendas que o cliente pode cadastrar (ex: Free=1, Pro=5, Enterprise=999).
   - Define quais canais de notificação estão liberados no plano (WhatsApp, Telegram, E-mail).

2. `User` (Usuários / Clientes Fazendeiros):
   - Guarda o e-mail, nome, senha criptografada (hash) e qual plano o cliente contratou.

3. `FarmEntity` (Propriedades Rurais do Cliente):
   - Cada fazenda pertence obrigatoriamente a um `user_id` (Chave Estrangeira - ForeignKey).
   - Guarda o nome, coordenadas (latitude/longitude), cultura agrícola (Soja, Café, etc.) e fuso horário.
"""

from __future__ import annotations

from datetime import datetime, timezone
import uuid
from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

# pyrefly: ignore [missing-import]
from agrimonitor.database import Base


class Plan(Base):
    """Tabela de Planos Comerciais do SaaS AgroClima."""
    __tablename__ = "plans"

    # Identificador do plano (ex: 'free', 'pro', 'enterprise')
    id = Column(String(50), primary_key=True, index=True)
    # Nome visível para o cliente (ex: 'Produtor Start', 'Produtor Pro')
    name = Column(String(100), nullable=False)
    # Limite máximo de propriedades rurais que o cliente pode cadastrar simultaneamente
    max_farms = Column(Integer, default=1, nullable=False)
    # Preço em centavos para evitar erros de arredondamento de float (ex: R$ 149,00 = 14900)
    price_cents = Column(Integer, default=0, nullable=False)
    # Descrição dos benefícios inclusos
    description = Column(String(255), default="")
    # Canais de notificação liberados separados por vírgula (ex: 'email' ou 'email,whatsapp,telegram')
    allowed_channels = Column(String(100), default="email", nullable=False)

    # Relacionamento 1:N com os usuários que assinam este plano
    users = relationship("User", back_populates="plan")


class User(Base):
    """Tabela de Usuários (Fazendeiros, Produtores Rurais e Agrônomos)."""
    __tablename__ = "users"

    # ID único do usuário em formato UUID textual (ex: 'c3f4e1a0-...')
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()), index=True)
    # E-mail de login (deve ser único em todo o sistema)
    email = Column(String(255), unique=True, index=True, nullable=False)
    # Hash seguro da senha (a senha real NUNCA é salva em texto puro)
    hashed_password = Column(String(255), nullable=False)
    # Nome completo do produtor ou da empresa agrícola
    full_name = Column(String(255), nullable=False)
    # Chave estrangeira indicando o plano do usuário
    plan_id = Column(String(50), ForeignKey("plans.id"), default="free", nullable=False)
    # Indica se a conta está ativa ou suspensa
    is_active = Column(Boolean, default=True, nullable=False)
    # Indica se o usuário é administrador geral da plataforma
    is_admin = Column(Boolean, default=False, nullable=False)
    # Data de criação do cadastro (em UTC)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    # Telefone WhatsApp para recebimento de alertas matinais (ex: '+5561999999999')
    phone_number = Column(String(50), nullable=True)
    # ID do cliente no gateway de pagamento (Stripe / Asaas / Mercado Pago)
    customer_id = Column(String(100), nullable=True, index=True)
    # Relacionamentos
    plan = relationship("Plan", back_populates="users")
    # Um usuário pode ter várias fazendas (relação 1:N)
    farms = relationship("FarmEntity", back_populates="owner", cascade="all, delete-orphan")
    # Histórico de transações e assinaturas
    payments = relationship("SubscriptionPayment", back_populates="user", cascade="all, delete-orphan")


class SubscriptionPayment(Base):
    """Tabela de Histórico de Cobranças e Assinaturas (Billing / Webhooks)."""
    __tablename__ = "subscription_payments"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()), index=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    plan_id = Column(String(50), ForeignKey("plans.id"), nullable=False)
    # Identificador da transação no gateway externo (ex: 'sub_123', 'pay_456')
    gateway_payment_id = Column(String(100), unique=True, index=True, nullable=True)
    gateway = Column(String(50), default="asaas_stripe", nullable=False) # 'asaas', 'stripe', 'mercadopago'
    amount_cents = Column(Integer, nullable=False)
    status = Column(String(50), default="pending", nullable=False) # 'pending', 'paid', 'failed', 'canceled'
    payment_method = Column(String(50), default="pix", nullable=False) # 'pix', 'credit_card', 'boleto'
    pix_qr_code = Column(Text, nullable=True) # Código copia e cola do PIX
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    paid_at = Column(DateTime, nullable=True)

    user = relationship("User", back_populates="payments")
    plan = relationship("Plan")


class FarmEntity(Base):
    """Tabela de Propriedades Rurais cadastradas pelos produtores."""
    __tablename__ = "farms"

    # ID único da fazenda
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()), index=True)
    # Usuário dono desta propriedade (Tenant Isolation)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    # Nome da propriedade (ex: 'Fazenda Santa Rita - Talhão 03')
    name = Column(String(255), nullable=False)
    # Coordenadas geográficas reais para consulta meteorológica
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    # Fuso horário para ajuste da previsão local
    timezone = Column(String(100), default="America/Sao_Paulo", nullable=False)
    # Cultura predominante (Soja, Milho, Café, Algodão, Trigo, etc.)
    crop = Column(String(100), default="Geral", nullable=False)
    # Status de monitoramento ativo
    enabled = Column(Boolean, default=True, nullable=False)
    # Data de cadastro da fazenda
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    # Relacionamento de volta com o usuário proprietário
    owner = relationship("User", back_populates="farms")
    # Histórico de alertas da fazenda
    alerts = relationship("WeatherAlertHistoryEntity", back_populates="farm", cascade="all, delete-orphan")


class WeatherAlertHistoryEntity(Base):
    """Tabela de Histórico e Auditoria de Alertas Agroclimáticos disparados."""
    __tablename__ = "weather_alerts_history"

    id = Column(Integer, primary_key=True, autoincrement=True)
    farm_id = Column(String(36), ForeignKey("farms.id"), nullable=False, index=True)
    forecast_date = Column(String(10), nullable=False, index=True) # Data em formato 'YYYY-MM-DD'
    severity = Column(String(20), nullable=False) # 'INFO', 'ATENÇÃO', 'CRÍTICO'
    messages = Column(Text, nullable=False, default="[]") # JSON serializado com as mensagens
    alert_fingerprint = Column(String(32), nullable=False, index=True)
    dispatched_channels = Column(String(100), default="web", nullable=False)
    delivered = Column(Boolean, default=True, nullable=False)
    sent_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    farm = relationship("FarmEntity", back_populates="alerts")

