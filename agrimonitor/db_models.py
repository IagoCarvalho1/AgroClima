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
    """Tabela de Planos Comerciais e Limites de Uso do SaaS AgroClima.
    
    💼 ESTRUTURA E REGRAS DE NEGÓCIO DA TABELA 'plans':
    Define os níveis de assinatura contratáveis no sistema:
    - Plano Free: Acesso gratuito para testes e pequenos produtores (1 fazenda cadastrável, alertas em tela).
    - Plano Pro: Permite até 5 fazendas cadastradas com disparo de alertas via canais automáticos (WhatsApp/E-mail).
    - Plano Enterprise: Destinado a cooperativas e grandes operações agrícolas com propriedades ilimitadas.
    
    Cada usuário registrado na tabela 'users' possui uma chave estrangeira apontando para o seu plano ativo.
    """
    __tablename__ = "plans"

    # Identificador do plano em formato de texto limpo (ex: 'free', 'pro', 'enterprise')
    # primary_key=True -> É a 'Identidade / RG' do plano no banco.
    id = Column(String(50), primary_key=True, index=True)

    # Nome comercial bonito exibido na interface visual (ex: 'Produtor Start', 'Produtor Pro')
    name = Column(String(100), nullable=False)

    # COTA MÁXIMA DE FAZENDAS:
    # Se o plano permitir 1, quando o usuário tentar cadastrar a 2ª fazenda, o sistema bloqueia!
    max_farms = Column(Integer, default=1, nullable=False)

    # PREÇO EM CENTAVOS:
    # Por que guardar R$ 149,00 como 14900 (inteiro) em vez de 149.00 (float)?
    # Em computação financeira, números decimais de ponto flutuante podem sofrer pequenos
    # desvios matemáticos de arredondamento (ex: 0.1 + 0.2 = 0.30000000000000004).
    # Guardando centavos exatos (R$ 149,00 = 14900 centavos), o cálculo é 100% à prova de falhas!
    price_cents = Column(Integer, default=0, nullable=False)

    # Resumo descritivo dos benefícios inclusos para a tela de preços
    description = Column(String(255), default="")

    # CANAIS DE COMUNICAÇÃO LIBERADOS:
    # Lista separada por vírgula dos canais permitidos (ex: 'email' ou 'email,whatsapp,telegram')
    allowed_channels = Column(String(100), default="email", nullable=False)

    # RELACIONAMENTO BIDIRECIONAL (1 para N):
    # Um mesmo plano pode ser contratado por MILHARES de usuários.
    # O SQLAlchemy gerencia essa ligação automaticamente através de 'back_populates'.
    users = relationship("User", back_populates="plan")


class User(Base):
    """Tabela de Usuários (Produtores Rurais, Fazendeiros e Agrônomos).
    
    👤 QUEM É ESTA ENTIDADE?
    Representa a pessoa física ou jurídica que criou conta no AgroClima para gerenciar suas lavouras.
    Cada usuário possui seu próprio isolamento de dados (Multi-Tenancy): ele só enxerga as suas próprias fazendas!
    """
    __tablename__ = "users"

    # UUID v4 (Universally Unique Identifier):
    # Em vez de números sequenciais (1, 2, 3), usamos um código hexadecimal aleatório de 36 caracteres.
    # Exemplo: 'c3f4e1a0-4b2a-4c8d-9b5e-1a2b3c4d5e6f'
    # Vantagem: Ninguém consegue adivinhar o ID de outro cliente no sistema!
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()), index=True)

    # E-mail de acesso único: unique=True garante que ninguém use o mesmo e-mail duas vezes
    email = Column(String(255), unique=True, index=True, nullable=False)

    # HASH CRIPTOGRÁFICO DA SENHA:
    # A senha real NUNCA é salva em texto puro. Se a senha for 'minhasenha', aqui guardamos
    # algo como 'pbkdf2:sha256:100000$...'. Se o banco for invadido, a senha continua ilegível.
    hashed_password = Column(String(255), nullable=False)

    # Nome completo ou razão social da empresa rural
    full_name = Column(String(255), nullable=False)

    # CHAVE ESTRANGEIRA (Foreign Key):
    # Liga este usuário à tabela 'plans.id'. Por padrão todo novo usuário começa no plano 'free'.
    plan_id = Column(String(50), ForeignKey("plans.id"), default="free", nullable=False)

    # STATUS DA CONTA:
    # Permite desativar temporariamente o acesso do usuário sem precisar deletar o histórico dele
    is_active = Column(Boolean, default=True, nullable=False)

    # NÍVEL ADMINISTRATIVO:
    # Se True, o usuário tem privilégios de administrador do sistema para auditar todas as contas
    is_admin = Column(Boolean, default=False, nullable=False)

    # Data e hora do cadastro (sempre em horário UTC universal)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    # Telefone com DDD e código do país para receber boletins no WhatsApp (ex: '+5561999999999')
    phone_number = Column(String(50), nullable=True)

    # ID do cliente no gateway financeiro externo (Mercado Pago / Stripe / Asaas)
    customer_id = Column(String(100), nullable=True, index=True)

    # RELACIONAMENTOS (Ligações inteligentes do SQLAlchemy):
    # 1. plan: Objeto Python do plano do cliente (permite acessar user.plan.max_farms diretamente)
    plan = relationship("Plan", back_populates="users")

    # 2. farms: Lista de todas as propriedades rurais pertencentes a este produtor.
    # cascade="all, delete-orphan": Se o usuário for deletado da plataforma,
    # todas as suas fazendas filhas são limpas automaticamente, não deixando 'lixo' no banco!
    farms = relationship("FarmEntity", back_populates="owner", cascade="all, delete-orphan")

    # 3. payments: Histórico de todas as faturas e cobranças PIX geradas por ele
    payments = relationship("SubscriptionPayment", back_populates="user", cascade="all, delete-orphan")


class SubscriptionPayment(Base):
    """Tabela de Histórico de Cobranças e Assinaturas (Billing / Webhooks).
    
    💳 A AUDITORIA FINANCEIRA DO SAAS:
    Cada vez que um fazendeiro clica em 'Fazer Upgrade para o Plano Pro',
    uma nova linha nasce aqui registrando o valor, o código Pix gerado e o status de pagamento.
    """
    __tablename__ = "subscription_payments"

    # ID único da transação financeira em UUID v4
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()), index=True)

    # Quem é o usuário que está pagando (Chave Estrangeira apontando para 'users.id')
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)

    # Qual plano ele está comprando (Chave Estrangeira apontando para 'plans.id')
    plan_id = Column(String(50), ForeignKey("plans.id"), nullable=False)

    # ID gerado pelo banco/gateway parceiro (ex: ID da cobrança no Mercado Pago '123456789')
    gateway_payment_id = Column(String(100), unique=True, index=True, nullable=True)

    # Gateway que processou a cobrança ('mercadopago_pix', 'asaas', 'stripe', 'simulated_pix')
    gateway = Column(String(50), default="asaas_stripe", nullable=False)

    # Valor exato da mensalidade em centavos (ex: R$ 149,00 = 14900)
    amount_cents = Column(Integer, nullable=False)

    # ESTADO DO PAGAMENTO (Máquina de Estados):
    # - 'pending': Pix gerado aguardando o cliente ler o QR Code
    # - 'paid': Dinheiro caiu na conta! Usuário é promovido na hora
    # - 'failed': Transação rejeitada ou erro de cartão
    # - 'canceled': Cobrança expirada ou cancelada
    status = Column(String(50), default="pending", nullable=False)

    # Meio de pagamento escolhido ('pix', 'credit_card', 'boleto')
    payment_method = Column(String(50), default="pix", nullable=False)

    # Linha digitável 'Pix Copia e Cola' para o usuário colar no app do banco dele
    pix_qr_code = Column(Text, nullable=True)

    # Carimbo de data/hora de quando a ordem foi criada
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    # Carimbo de data/hora de quando o banco confirmou o recebimento do dinheiro
    paid_at = Column(DateTime, nullable=True)

    # Ligações ORM para consulta rápida no Python
    user = relationship("User", back_populates="payments")
    plan = relationship("Plan")


class FarmEntity(Base):
    """Tabela de Propriedades Rurais cadastradas pelos produtores.
    
    🌾 O QUE É ESTA TABELA?
    Representa os talhões ou fazendas geográficas que precisam ser monitoradas pelo robô climático.
    Cada fazenda tem latitude, longitude e cultura agrícola (ex: Soja, Milho, Café).
    """
    __tablename__ = "farms"

    # ID único da fazenda em formato UUID v4
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()), index=True)

    # ISOLAMENTO MULTI-TENANT:
    # user_id é a chave estrangeira obrigatória. Nenhuma fazenda pode existir sem um fazendeiro dono!
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)

    # Nome amigável escolhido pelo produtor (ex: 'Fazenda Santa Rita - Talhão 03')
    name = Column(String(255), nullable=False)

    # COORDENADAS GEOGRÁFICAS (GPS):
    # latitude (-90 a +90) e longitude (-180 a +180).
    # São esses dois números que enviamos para o satélite do Open-Meteo saber onde choverá!
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)

    # FUSO HORÁRIO LOCAL:
    # Garante que as previsões das 06h00 da manhã correspondam ao nascer do sol local
    # (ex: 'America/Sao_Paulo', 'America/Cuiaba')
    timezone = Column(String(100), default="America/Sao_Paulo", nullable=False)

    # Cultura plantada (Soja, Café, Milho, Algodão, Citrus, etc.)
    # Usado para calibrar a tolerância a secas e chuvas excessivas
    crop = Column(String(100), default="Geral", nullable=False)

    # LIGA / DESLIGA:
    # Se False, o robô meteorológico pula esta fazenda e não gasta chamadas de API desnecessárias
    enabled = Column(Boolean, default=True, nullable=False)

    # Data de inclusão da propriedade na plataforma
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    # RELACIONAMENTOS:
    # Retorna o objeto do proprietário rural
    owner = relationship("User", back_populates="farms")

    # Lista de todos os alertas históricos já disparados para esta fazenda
    alerts = relationship("WeatherAlertHistoryEntity", back_populates="farm", cascade="all, delete-orphan")


class WeatherAlertHistoryEntity(Base):
    """Tabela de Histórico e Auditoria de Alertas Agroclimáticos disparados.
    
    📋 OBJETIVO E PERSISTÊNCIA DA TABELA 'weather_alerts_history':
    Armazena o registro histórico de todos os eventos de risco detectados pelo motor de regras:
    - Sempre que o sistema identifica um evento de risco (ex.: vento acima do limite seguro de pulverização),
      um registro imutável é gravado com data, gravidade, mensagens detalhadas e fingerprint anti-duplicação.
    
    Aplicações práticas:
    - Consulta de histórico no Dashboard pelo produtor rural para tomada de decisão retrospectiva.
    - Exportação de dados comprobatórios de eventos climáticos para seguradoras agrícolas e auditorias.
    """
    __tablename__ = "weather_alerts_history"

    # Identificador sequencial da ocorrência
    id = Column(Integer, primary_key=True, autoincrement=True)

    # Qual fazenda sofreu o evento de risco (Chave Estrangeira para 'farms.id')
    farm_id = Column(String(36), ForeignKey("farms.id"), nullable=False, index=True)

    # Data da previsão do tempo que gerou o alerta (formato 'YYYY-MM-DD')
    forecast_date = Column(String(10), nullable=False, index=True)

    # Nível de gravidade do alerta ('INFO', 'ATENÇÃO' ou 'CRÍTICO')
    severity = Column(String(20), nullable=False)

    # Textos detalhados dos avisos agronômicos guardados em formato JSON
    # Ex: '["Vento a 28 km/h: Suspender pulverização defensiva para evitar deriva."]'
    messages = Column(Text, nullable=False, default="[]")

    # IMPRESSÃO DIGITAL ÚNICA (Anti-Spam Fingerprint):
    # Hash MD5 gerado a partir do conteúdo do alerta. Impede que o mesmo alerta seja
    # enviado repetidas vezes para o produtor se ele atualizar a tela 5 vezes no mesmo dia!
    alert_fingerprint = Column(String(32), nullable=False, index=True)

    # Canais por onde o aviso foi despachado (ex: 'web', 'whatsapp', 'email')
    dispatched_channels = Column(String(100), default="web", nullable=False)

    # Confirmação de entrega com sucesso
    delivered = Column(Boolean, default=True, nullable=False)

    # Horário em que o alerta foi gravado e despachado (em UTC)
    sent_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    # Ligação com a fazenda correspondente
    farm = relationship("FarmEntity", back_populates="alerts")

