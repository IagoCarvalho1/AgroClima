"""Servidor Web e API REST Multi-Tenant para o SaaS AgroClima 2.0.

📡 PAPEL E RESPONSABILIDADES DESTE ARQUIVO (BACKEND HTTP API):
1. O QUE ESTE ARQUIVO FAZ:
   Este arquivo implementa o servidor web em FastAPI que recebe e responde a todas as requisições HTTP:
   - O Frontend (navegador com HTML, CSS e JavaScript) envia requisições HTTP (GET, POST, DELETE).
   - O Backend (este arquivo FastAPI) processa a requisição, valida regras de negócio e devolve JSON ou arquivos (PDF).
   - Valida a identidade e permissões do usuário através de tokens de autenticação JWT.
   - Comunica-se com o banco de dados PostgreSQL e com a API meteorológica externa Open-Meteo.
   - Formata as respostas com códigos HTTP padronizados (200 OK, 201 Created, 401 Unauthorized, 404 Not Found).

2. AS 4 GRANDES ESTAÇÕES DE TRABALHO DESTE BACKEND:
   a) 🔐 Autenticação e Segurança (/api/auth):
      Cadastra produtores, valida senhas com hash seguro e emite tokens JWT de acesso.
   b) 💳 Faturamento e Planos (/api/billing):
      Lista os planos disponíveis, integra pagamentos Pix e atualiza permissões de cota de fazendas.
   c) 🌾 Gestão de Fazendas (/api/farms):
      Cria, consulta e remove fazendas garantindo isolamento de dados por usuário (Multi-Tenant).
   d) ⛅ Boletins Climáticos e Histórico (/api/report e /api/alerts/history):
      Consulta a previsão meteorológica, processa os riscos agronômicos e grava o histórico de alertas.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Query, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

# Importações dos módulos internos do AgroClima
# pyrefly: ignore [missing-import]
from agrimonitor.analyzer import AgronomicAnalyzer
# pyrefly: ignore [missing-import]
from agrimonitor.auth import create_access_token, get_current_user, get_password_hash, verify_password
# pyrefly: ignore [missing-import]
from agrimonitor.config import CONFIG
# pyrefly: ignore [missing-import]
from agrimonitor.database import get_db
# pyrefly: ignore [missing-import]
from agrimonitor.db_init import init_database
# pyrefly: ignore [missing-import]
from agrimonitor.db_models import FarmEntity, Plan, SubscriptionPayment, User, WeatherAlertHistoryEntity
# pyrefly: ignore [missing-import]
from agrimonitor.models import DailyForecast, Farm, WeatherReport
# pyrefly: ignore [missing-import]
from agrimonitor.weather_service import WeatherService, WeatherServiceError

logger = logging.getLogger("AgroClima_SaaS_API")

# Inicializa o banco de dados e cria as tabelas padrão (seed) na subida do backend
init_database()

# Criação da aplicação FastAPI com metadados para a documentação Swagger (/docs)
app = FastAPI(
    title="AgroClima SaaS API",
    description="Plataforma SaaS Multi-Tenant de Inteligência e Monitoramento Agroclimático.",
    version="2.0.0",
)

# Configuração de CORS com boas práticas de segurança:
# Em desenvolvimento permite testes locais; em produção pode ser restrito via CORS_ORIGINS
cors_origins_env = os.getenv("CORS_ORIGINS", "")
allowed_origins = [o.strip() for o in cors_origins_env.split(",") if o.strip()] if cors_origins_env else ["*"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

# Caminho da pasta onde ficam os arquivos HTML, CSS e JS da interface
FRONTEND_DIR = Path(__file__).resolve().parent / "frontend"
FRONTEND_DIR.mkdir(exist_ok=True)

# Instância reutilizável com pool de conexões resiliente para a Open-Meteo
weather_service = WeatherService(timeout_seconds=15)


# =====================================================================
# DTOs (Data Transfer Objects) Pydantic
# Definem os formatos dos JSONs recebidos e devolvidos pelas rotas HTTP
# =====================================================================

class RegisterRequestDTO(BaseModel):
    """Dados enviados pelo produtor rural no formulário de cadastro."""
    email: str          # E-mail que servirá de login
    password: str       # Senha escolhida pelo usuário
    full_name: str      # Nome do fazendeiro ou da empresa
    plan_id: str = "free"  # Plano escolhido: 'free' (Start), 'pro' ou 'enterprise'
    farm_name: str | None = None  # Nome da 1ª propriedade rural informado no cadastro


class LoginRequestDTO(BaseModel):
    """Credenciais enviadas no formulário de login."""
    email: str          # E-mail cadastrado
    password: str       # Senha digitada


class TokenResponseDTO(BaseModel):
    """Resposta com o Token digital JWT e dados do cliente para salvar no navegador."""
    access_token: str   # Chave criptográfica JWT que autentica as próximas requisições
    token_type: str = "bearer" # bearer é apenas uma convenção
    user_name: str      # Nome para exibir no cabeçalho da página
    plan_name: str      # Nome do plano (ex: 'Produtor Pro')
    plan_id: str        # Código do plano ('free' ou 'pro')
    max_farms: int      # Cota máxima de propriedades permitidas no plano


class UserProfileDTO(BaseModel):
    """Informações do perfil do usuário e limites de uso do plano contratado."""
    id: str
    email: str
    full_name: str
    phone_number: str | None = None
    plan_id: str
    plan_name: str
    max_farms: int
    allowed_channels: str


class PlanResponseDTO(BaseModel):
    """Dados comerciais de um plano de assinatura para a vitrine."""
    id: str
    name: str
    max_farms: int
    price_cents: int
    price_formatted: str
    description: str
    allowed_channels: str


class CheckoutRequestDTO(BaseModel):
    """Solicitação de pagamento/upgrade de plano pelo cliente."""
    plan_id: str               # 'pro' ou 'enterprise'
    payment_method: str = "pix" # 'pix' ou 'credit_card'
    phone_number: str | None = None # WhatsApp para receber boletins diários


class CheckoutResponseDTO(BaseModel):
    """Resposta com dados de pagamento e código PIX gerado."""
    payment_id: str
    plan_id: str
    plan_name: str
    amount_cents: int
    amount_formatted: str
    payment_method: str
    pix_code: str
    pix_qr_base64: str | None = None
    status: str
    instructions: str


class WebhookPaymentDTO(BaseModel):
    """Payload de webhook flexível para suportar Mercado Pago e gateways REST."""
    event: str | None = None                  # 'payment.succeeded' ou 'payment.failed'
    payment_id: str | None = None             # ID da transação em testes diretos
    action: str | None = None                 # Mercado Pago: 'payment.created', 'payment.updated'
    type: str | None = None                   # Mercado Pago: 'payment'
    data: dict[str, Any] | None = None        # Mercado Pago: {"id": "123456789"}
    customer_email: str | None = None
    status: str | None = None                 # 'paid', 'failed'


class FarmCreateDTO(BaseModel):
    """Dados necessários para cadastrar uma nova propriedade rural."""
    name: str                           # Nome da fazenda ou talhão
    latitude: float                     # Latitude geográfica (-90 a +90)
    longitude: float                    # Longitude geográfica (-180 a +180)
    timezone: str = "America/Sao_Paulo" # Fuso horário
    crop: str = "Geral"                 # Cultura agrícola (ex: Soja, Milho, Café)


class FarmResponseDTO(BaseModel):
    """Dados de uma propriedade rural devolvidos para a tela do usuário."""
    id: str
    name: str
    latitude: float
    longitude: float
    timezone: str
    crop: str
    enabled: bool


class DailyForecastDTO(BaseModel):
    """Previsão meteorológica de um único dia."""
    forecast_date: str          # Data em texto (YYYY-MM-DD)
    temp_min_c: float           # Temperatura mínima (°C)
    temp_max_c: float           # Temperatura máxima (°C)
    rain_probability_pct: int   # Probabilidade de chuva (0 a 100%)
    precipitation_sum_mm: float # Volume total previsto (mm)
    wind_speed_max_kmh: float   # Rajadas de vento (km/h)


class AgronomicAlertDTO(BaseModel):
    """Alerta de risco operacional gerado pelo motor de regras."""
    forecast_date: str          # Data do alerta
    severity: str               # 'INFO', 'ATENÇÃO' ou 'CRÍTICO'
    messages: list[str]         # Lista de explicações (ex: risco de deriva)
    has_alerts: bool            # True se há avisos reais


class WeatherReportDTO(BaseModel):
    """Boletim agroclimático completo devolvido para montar o Dashboard."""
    farm_id: str
    farm_name: str
    latitude: float
    longitude: float
    generated_at_str: str       # Horário de emissão formatado
    forecasts: list[DailyForecastDTO]
    alerts: list[AgronomicAlertDTO]
    formatted_message: str      # Texto pronto formatado para envio


class AlertHistoryItemDTO(BaseModel):
    """Registro individual de alerta persistido no histórico corporativo."""
    id: int
    farm_id: str
    farm_name: str
    forecast_date: str
    severity: str
    messages: list[str]
    alert_fingerprint: str
    dispatched_channels: str
    delivered: bool
    sent_at_str: str



# =====================================================================
# 🔐 Endpoints de Autenticação e Gestão de Usuários
# =====================================================================

@app.post("/api/auth/register", response_model=TokenResponseDTO)
def register_user(dto: RegisterRequestDTO, db: Session = Depends(get_db)) -> TokenResponseDTO:
    """Cadastra um novo cliente no sistema SaaS.

    Passo a passo:
    1. Limpa espaços e converte e-mail para minúsculas.
    2. Checa se o e-mail já existe no banco (evita duplicações).
    3. Criptografa a senha com algoritmo seguro PBKDF2-SHA256.
    4. Cria a conta no banco vinculada ao plano selecionado.
    5. Cria automaticamente uma primeira fazenda padrão para o cliente começar a usar.
    6. Emite e retorna o Token digital JWT para login instantâneo.
    """
    # -----------------------------------------------------------------
    # ETAPA 1: Sanitização do E-mail (Boas práticas de segurança)
    # .strip() -> Remove espaços acidentais antes ou depois do texto (ex: " joao@agro.com " vira "joao@agro.com")
    # .lower() -> Transforma em minúsculas para que "JOAO@agro.com" e "joao@agro.com" sejam tratados como o mesmo e-mail
    # -----------------------------------------------------------------
    clean_email = dto.email.strip().lower()

    # -----------------------------------------------------------------
    # ETAPA 2: Verificação de Duplicidade no Banco de Dados
    # db.query(User) -> Diz ao SQLAlchemy: "Faça uma busca na tabela 'users'"
    # .filter(User.email == clean_email) -> Adiciona a cláusula SQL: WHERE email = '...'
    # .first() -> Retorna o primeiro registro encontrado (ou None se não existir ninguém)
    # Se já existir um usuário com esse e-mail, levantamos um erro HTTP 400 (Bad Request)
    # para avisar ao frontend que o usuário já tem conta e deve apenas fazer login.
    # -----------------------------------------------------------------
    existing = db.query(User).filter(User.email == clean_email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Este e-mail já está cadastrado no AgroClima. Por favor, faça login.",
        )

    # -----------------------------------------------------------------
    # ETAPA 3: Validação e Busca do Plano Solicitado
    # 1. Validação defensiva (Whitelist):
    #    Verifica se o plan_id enviado pelo cliente está entre as opções válidas permitidas:
    #    ("free", "pro", "enterprise"). Se alguém tentar burlar a requisição enviando
    #    um plano inexistente (ex: "super_plano_hacker"), forçamos o padrão seguro "free".
    # 2. Busca na tabela 'plans' do banco:
    #    Consulta o banco de dados para pegar as regras do plano (cota de fazendas, preço, etc).
    # 3. Fallback de Segurança (Se o plano não for achado):
    #    Caso por algum motivo o banco não ache o plano solicitado, garantimos que o usuário
    #    seja vinculado ao plano gratuito "free", impedindo erros ou contas sem plano.
    # -----------------------------------------------------------------
    target_plan_id = dto.plan_id if dto.plan_id in ("free", "pro", "enterprise") else "free"
    plan = db.query(Plan).filter(Plan.id == target_plan_id).first()
    if not plan:
        plan = db.query(Plan).filter(Plan.id == "free").first()

    # -----------------------------------------------------------------
    # ETAPA 4: Criação do Usuário com Senha Criptografada
    # get_password_hash() -> Aplica o algoritmo PBKDF2 com Salt aleatório de 16 bytes.
    # A senha digitada (ex: "senha123") se transforma em um hash ilegível (ex: "a3f1$...").
    # A senha real NUNCA toca o disco do banco de dados!
    # -----------------------------------------------------------------
    new_user = User(
        email=clean_email,
        hashed_password=get_password_hash(dto.password),
        full_name=dto.full_name.strip(),
        plan_id=plan.id,  # Vincula o usuário ao ID do plano obtido na Etapa 3
        is_active=True,   # Conta inicia ativa para uso imediato
    )
    db.add(new_user)      # Prepara o comando SQL INSERT
    db.commit()           # Grava definitivamente no arquivo do banco SQLite
    db.refresh(new_user)  # Recarrega o objeto para obter o ID único gerado automaticamente

    # Define o nome da fazenda inicial: usa o que o usuário digitou ou monta um padrão
    initial_farm_name = (
        dto.farm_name.strip()
        if dto.farm_name and dto.farm_name.strip()
        else f"Propriedade de {new_user.full_name.split()[0]}"
    )

    # Cadastra a 1ª fazenda para o novo fazendeiro
    first_farm = FarmEntity(
        user_id=new_user.id,
        name=initial_farm_name,
        latitude=CONFIG.farm.latitude,
        longitude=CONFIG.farm.longitude,
        timezone=CONFIG.farm.timezone,
        crop=CONFIG.farm.crop,
        enabled=True,
    )
    db.add(first_farm)
    db.commit()

    # Gera o Token JWT contendo a identidade do usuário
    token = create_access_token({"sub": new_user.id, "email": new_user.email})
    return TokenResponseDTO(
        access_token=token,
        user_name=new_user.full_name,
        plan_name=plan.name,
        plan_id=plan.id,
        max_farms=plan.max_farms,
    )


@app.post("/api/auth/login", response_model=TokenResponseDTO)
def login_user(dto: LoginRequestDTO, db: Session = Depends(get_db)) -> TokenResponseDTO:
    """Autentica o produtor rural por e-mail e senha.

    Passo a passo:
    1. Localiza o usuário pelo e-mail no banco de dados.
    2. Compara a senha digitada com o hash criptografado salvo no banco.
    3. Se incorreto, retorna HTTP 401 Unauthorized.
    4. Se correto, gera um novo Token JWT com validade de 7 dias e devolve ao navegador.
    """
    clean_email = dto.email.strip().lower()
    user = db.query(User).filter(User.email == clean_email).first()

    # Verificação de segurança da senha
    if not user or not verify_password(dto.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="E-mail ou senha incorretos. Verifique suas credenciais.",
        )

    # Bloqueio de contas desativadas ou suspensas
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Esta conta está suspensa ou inativa. Entre em contato com o suporte.",
        )

    token = create_access_token({"sub": user.id, "email": user.email})
    return TokenResponseDTO(
        access_token=token,
        user_name=user.full_name,
        plan_name=user.plan.name if user.plan else "Plano Básico",
        plan_id=user.plan_id,
        max_farms=user.plan.max_farms if user.plan else 1,
    )


@app.get("/api/auth/me", response_model=UserProfileDTO)
def get_my_profile(current_user: User = Depends(get_current_user)) -> UserProfileDTO:
    """Retorna os dados do produtor logado, incluindo a cota máxima de fazendas e o plano ativo."""
    return UserProfileDTO(
        id=current_user.id,
        email=current_user.email,
        full_name=current_user.full_name,
        phone_number=current_user.phone_number,
        plan_id=current_user.plan_id,
        plan_name=current_user.plan.name if current_user.plan else "Padrão",
        max_farms=current_user.plan.max_farms if current_user.plan else 1,
        allowed_channels=current_user.plan.allowed_channels if current_user.plan else "web",
    )


# =====================================================================
# 💳 Endpoints de Billing, Assinaturas e Monetização SaaS
# =====================================================================

@app.get("/api/billing/plans", response_model=list[PlanResponseDTO])
def list_available_plans(db: Session = Depends(get_db)) -> list[PlanResponseDTO]:
    """Retorna a vitrine de planos comerciais com preços formatados para exibição."""
    plans = db.query(Plan).all()
    results: list[PlanResponseDTO] = []
    for p in plans:
        price_reais = p.price_cents / 100.0
        formatted = f"R$ {price_reais:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        if p.price_cents == 0:
            formatted = "Grátis"
        else:
            formatted += "/mês"

        results.append(
            PlanResponseDTO(
                id=p.id,
                name=p.name,
                max_farms=p.max_farms,
                price_cents=p.price_cents,
                price_formatted=formatted,
                description=p.description or "",
                allowed_channels=p.allowed_channels,
            )
        )
    return results


@app.post("/api/billing/checkout", response_model=CheckoutResponseDTO)
def create_subscription_checkout(
    dto: CheckoutRequestDTO,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CheckoutResponseDTO:
    """Gera intenção de pagamento / cobrança PIX para upgrade imediato de plano.

    Gera o código 'Pix Copia e Cola' e salva o registro na tabela SubscriptionPayment.
    """
    plan = db.query(Plan).filter(Plan.id == dto.plan_id).first()
    if not plan or plan.id == "free":
        raise HTTPException(status_code=400, detail="Plano comercial inválido para checkout.")

    # Atualiza telefone do produtor se informado
    if dto.phone_number:
        current_user.phone_number = dto.phone_number.strip()
        db.commit()

    # Integração Oficial Mercado Pago (PIX)
    from agrimonitor.mercadopago_service import mercadopago_client

    mp_result = mercadopago_client.create_pix_payment(
        amount_cents=plan.price_cents,
        description=f"Assinatura {plan.name} - AgroClima SaaS",
        payer_email=current_user.email,
        payer_name=current_user.full_name,
    )

    payment_ref = mp_result["external_reference"]
    payment_id = mp_result["payment_id"]
    pix_payload = mp_result["pix_copia_e_cola"]
    gateway_name = "mercadopago_pix" if mp_result.get("is_real_gateway") else "simulated_pix"

    payment = SubscriptionPayment(
        user_id=current_user.id,
        plan_id=plan.id,
        gateway_payment_id=payment_id,
        gateway=gateway_name,
        amount_cents=plan.price_cents,
        status="pending",
        payment_method=dto.payment_method,
        pix_qr_code=pix_payload,
    )
    db.add(payment)
    db.commit()
    db.refresh(payment)

    price_reais = plan.price_cents / 100.0
    amount_str = f"R$ {price_reais:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

    return CheckoutResponseDTO(
        payment_id=payment.id,
        plan_id=plan.id,
        plan_name=plan.name,
        amount_cents=plan.price_cents,
        amount_formatted=amount_str,
        payment_method=dto.payment_method,
        pix_code=pix_payload,
        pix_qr_base64=mp_result.get("qr_code_base64"),
        status=payment.status,
        instructions=(
            f"Efetue o pagamento via Pix de {amount_str} para liberar o acesso ao {plan.name} "
            f"com até {plan.max_farms} fazendas e alertas matinais no WhatsApp."
        ),
    )


@app.post("/api/billing/webhook")
def receive_payment_webhook(dto: WebhookPaymentDTO, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Endpoint oficial para receber notificações de pagamentos dos gateways (Asaas / Stripe / Mercado Pago).

    Quando o pagamento é confirmado (status='paid' ou event='payment.succeeded'),
    a conta do fazendeiro é automaticamente promovida para o plano contratado (ex: 'pro').
    """
    # Identifica o ID da transação: vindo diretamente ou pelo formato Mercado Pago (data.id)
    target_payment_id = dto.payment_id
    if not target_payment_id and dto.data and "id" in dto.data:
        target_payment_id = str(dto.data["id"])

    payment = (
        db.query(SubscriptionPayment)
        .filter(
            (SubscriptionPayment.id == target_payment_id)
            | (SubscriptionPayment.gateway_payment_id == target_payment_id)
        )
        .first()
    )

    if not payment and dto.customer_email:
        user = db.query(User).filter(User.email == dto.customer_email.strip().lower()).first()
        if user:
            payment = (
                db.query(SubscriptionPayment)
                .filter(SubscriptionPayment.user_id == user.id)
                .order_by(SubscriptionPayment.created_at.desc())
                .first()
            )

    if not payment:
        logger.warning("[Webhook Billing] Pagamento com ID %s não encontrado.", target_payment_id)
        raise HTTPException(status_code=404, detail="Transação de pagamento não localizada.")

    from datetime import datetime, timezone
    from agrimonitor.mercadopago_service import mercadopago_client

    # Se vier do Mercado Pago, consulta status real caso necessário
    is_approved = (
        dto.status == "paid"
        or dto.event == "payment.succeeded"
        or (dto.action in ("payment.updated", "payment.created") and mercadopago_client.get_payment_status(str(target_payment_id)).get("status") == "approved")
    )

    if is_approved:
        payment.status = "paid"
        payment.paid_at = datetime.now(timezone.utc)

        # Promove o usuário para o plano adquirido!
        user = db.query(User).filter(User.id == payment.user_id).first()
        if user:
            user.plan_id = payment.plan_id
            logger.info(
                "🎉 [UPGRADE CONCLUÍDO] Produtor %s (%s) promovido com sucesso para o plano '%s'!",
                user.full_name,
                user.email,
                payment.plan_id,
            )

        db.commit()
        return {"status": "success", "message": f"Assinatura ativada no plano {payment.plan_id}."}

    elif dto.status == "failed" or dto.event == "payment.failed":
        payment.status = "failed"
        db.commit()
        return {"status": "failed", "message": "Pagamento não concluído."}

    return {"status": "ignored", "current_status": payment.status}


@app.post("/api/billing/confirm-test-payment/{payment_id}")
def confirm_test_payment_manually(
    payment_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Endpoint de teste rápido para simular o pagamento Pix instantâneo durante demonstrações."""
    payment = (
        db.query(SubscriptionPayment)
        .filter(
            (SubscriptionPayment.id == payment_id) | (SubscriptionPayment.gateway_payment_id == payment_id),
            SubscriptionPayment.user_id == current_user.id,
        )
        .first()
    )
    if not payment:
        raise HTTPException(status_code=404, detail="Cobrança não encontrada para este usuário.")

    from datetime import datetime, timezone
    payment.status = "paid"
    payment.paid_at = datetime.now(timezone.utc)
    current_user.plan_id = payment.plan_id
    db.commit()

    return {
        "success": True,
        "message": f"Pagamento confirmado com sucesso! Seu plano foi atualizado para {payment.plan_id.upper()}.",
        "new_plan_id": payment.plan_id,
    }


# =====================================================================
# ⏰ Rota do Worker de Alertas Matinais (WhatsApp / E-mail / Telegram)
# =====================================================================

@app.post("/api/worker/run-morning-digest")
def trigger_morning_digest(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Dispara o ciclo de boletins matinais do Worker para todos os clientes pagantes."""
    from agrimonitor.worker import morning_worker
    stats = morning_worker.execute_digest_cycle(db=db)
    return {
        "success": True,
        "message": "Ciclo matinal de inteligência agroclimática concluído com sucesso.",
        "stats": stats,
    }


# =====================================================================
# 🌾 Endpoints de Gestão de Fazendas (Isoladas por Produtor)
# =====================================================================

@app.get("/api/farms", response_model=list[FarmResponseDTO])
def list_my_farms(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[FarmResponseDTO]:
    """Retorna SOMENTE as fazendas que pertencem ao usuário autenticado (Isolamento Multi-Tenant)."""
    farms = db.query(FarmEntity).filter(FarmEntity.user_id == current_user.id, FarmEntity.enabled == True).all()
    return [
        FarmResponseDTO(
            id=f.id,
            name=f.name,
            latitude=f.latitude,
            longitude=f.longitude,
            timezone=f.timezone,
            crop=f.crop,
            enabled=f.enabled,
        )
        for f in farms
    ]


@app.post("/api/farms", response_model=FarmResponseDTO)
def create_farm(
    dto: FarmCreateDTO,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FarmResponseDTO:
    """Cadastra uma nova fazenda para o usuário logado com validação de cota do plano.

    Se o usuário estiver no plano Start (1 fazenda) e tentar cadastrar a 2ª,
    o sistema bloqueia com código HTTP 403 Forbidden e orienta o upgrade para o plano Pro.
    """
    # 1. Validação de limites geográficos
    if not (-90.0 <= dto.latitude <= 90.0) or not (-180.0 <= dto.longitude <= 180.0):
        raise HTTPException(status_code=400, detail="Coordenadas de latitude ou longitude inválidas.")

    # 2. Validação da cota do plano
    current_farms_count = (
        db.query(FarmEntity).filter(FarmEntity.user_id == current_user.id, FarmEntity.enabled == True).count()
    )
    max_allowed = current_user.plan.max_farms if current_user.plan else 1

    if current_farms_count >= max_allowed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"Seu plano atual ({current_user.plan.name if current_user.plan else 'Start'}) "
                f"permite no máximo {max_allowed} fazenda(s). Faça upgrade para o Plano Pro para monitorar mais propriedades."
            ),
        )

    # 3. Salva a nova fazenda vinculada ao id do produtor
    new_farm = FarmEntity(
        user_id=current_user.id,
        name=dto.name.strip(),
        latitude=dto.latitude,
        longitude=dto.longitude,
        timezone=dto.timezone,
        crop=dto.crop.strip(),
        enabled=True,
    )
    db.add(new_farm)
    db.commit()
    db.refresh(new_farm)

    return FarmResponseDTO(
        id=new_farm.id,
        name=new_farm.name,
        latitude=new_farm.latitude,
        longitude=new_farm.longitude,
        timezone=new_farm.timezone,
        crop=new_farm.crop,
        enabled=new_farm.enabled,
    )


@app.delete("/api/farms/{farm_id}")
def delete_farm(
    farm_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Exclui uma propriedade rural, garantindo que o usuário só consiga apagar as suas próprias fazendas."""
    farm = db.query(FarmEntity).filter(FarmEntity.id == farm_id, FarmEntity.user_id == current_user.id).first()
    if not farm:
        raise HTTPException(status_code=404, detail="Propriedade rural não encontrada ou não pertence a você.")

    db.delete(farm)
    db.commit()
    return {"message": f"Propriedade '{farm.name}' removida com sucesso."}


# =====================================================================
# ⛅ Endpoint de Previsão e Alertas Agronômicos
# =====================================================================

@app.get("/api/report", response_model=WeatherReportDTO)
def get_farm_report(
    farm_id: str | None = Query(default=None, description="ID da fazenda do usuário"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WeatherReportDTO:
    """Gera a previsão climática e alertas operacionais para a fazenda solicitada.

    Passo a passo:
    1. Localiza a fazenda no banco de dados garantindo que pertença ao usuário logado.
    2. Consulta a API Open-Meteo com tolerância a falhas e retentativas automáticas.
    3. Roda o AgronomicAnalyzer (avaliação de vento para pulverização, chuva para solo e extremos térmicos).
    4. Monta o DTO com dados diários, alertas e gráficos para o Dashboard.
    """
    target_farm: FarmEntity | None = None

    # Se um ID foi enviado na requisição, busca a fazenda no banco
    if farm_id:
        target_farm = (
            db.query(FarmEntity)
            .filter(FarmEntity.id == farm_id, FarmEntity.user_id == current_user.id)
            .first()
        )

    # Se nenhum ID foi enviado, seleciona a primeira fazenda cadastrada do produtor
    if not target_farm:
        target_farm = (
            db.query(FarmEntity)
            .filter(FarmEntity.user_id == current_user.id, FarmEntity.enabled == True)
            .first()
        )

    if not target_farm:
        raise HTTPException(
            status_code=404,
            detail="Nenhuma fazenda cadastrada nesta conta. Adicione uma propriedade para visualizar o clima.",
        )

    # Converte o modelo do banco para o modelo de domínio esperado pelo analisador
    farm_domain = Farm(
        id=target_farm.id,
        name=target_farm.name,
        latitude=target_farm.latitude,
        longitude=target_farm.longitude,
        timezone=target_farm.timezone,
        crop=target_farm.crop,
        enabled=True,
    )

    # Consulta meteorológica
    try:
        forecasts = weather_service.get_3day_forecast(
            latitude=farm_domain.latitude,
            longitude=farm_domain.longitude,
            timezone=farm_domain.timezone,
        )
    except WeatherServiceError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Não foi possível obter dados meteorológicos no momento: {exc}",
        )

    # Análise de regras agronômicas
    report = AgronomicAnalyzer.build_report(forecasts, farm=farm_domain, config=CONFIG)
    formatted_text = AgronomicAnalyzer.format_text_message(report)

    # Persistência inteligente no Histórico de Alertas (weather_alerts_history)
    import json
    for al in report.alerts:
        if al.has_alerts:
            fingerprint = al.alert_fingerprint
            existing_alert = (
                db.query(WeatherAlertHistoryEntity)
                .filter(
                    WeatherAlertHistoryEntity.farm_id == target_farm.id,
                    WeatherAlertHistoryEntity.forecast_date == al.forecast_date.isoformat(),
                    WeatherAlertHistoryEntity.alert_fingerprint == fingerprint,
                )
                .first()
            )
            if not existing_alert:
                new_hist = WeatherAlertHistoryEntity(
                    farm_id=target_farm.id,
                    forecast_date=al.forecast_date.isoformat(),
                    severity=al.severity.value,
                    messages=json.dumps(al.messages, ensure_ascii=False),
                    alert_fingerprint=fingerprint,
                    dispatched_channels=current_user.plan.allowed_channels if current_user.plan else "web",
                    delivered=True,
                )
                db.add(new_hist)
    try:
        db.commit()
    except Exception as exc:
        logger.warning("Falha ao registrar histórico de alertas: %s", exc)
        db.rollback()

    return WeatherReportDTO(
        farm_id=report.farm_id,
        farm_name=report.farm_name,
        latitude=report.latitude,
        longitude=report.longitude,
        generated_at_str=report.generated_at_str,
        forecasts=[
            DailyForecastDTO(
                forecast_date=fc.forecast_date.isoformat(),
                temp_min_c=fc.temp_min_c,
                temp_max_c=fc.temp_max_c,
                rain_probability_pct=fc.rain_probability_pct,
                precipitation_sum_mm=fc.precipitation_sum_mm,
                wind_speed_max_kmh=fc.wind_speed_max_kmh,
            )
            for fc in report.forecasts
        ],
        alerts=[
            AgronomicAlertDTO(
                forecast_date=al.forecast_date.isoformat(),
                severity=al.severity.value,
                messages=al.messages,
                has_alerts=al.has_alerts,
            )
            for al in report.alerts
        ],
        formatted_message=formatted_text,
    )


# =====================================================================
# 📄 Endpoint de Emissão de Laudos e Relatórios Executivos em PDF
# =====================================================================

@app.get("/api/report/pdf")
def download_farm_report_pdf(
    farm_id: str | None = Query(default=None, description="ID da fazenda do usuário"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Gera e devolve o laudo agronômico completo em formato PDF para download.
    
    📄 FINALIDADE E FLUXO DESTA ROTA (EMISSÃO DE RELATÓRIO PDF):
    - Permite ao produtor rural baixar um documento oficial contendo dados climáticos e alertas para:
      1. Comprovação de riscos ou perdas climáticas junto a seguradoras agrícolas (Proagro).
      2. Apresentação a instituições financeiras para concessão de crédito rural.
      3. Apoio às decisões operacionais da equipe de campo (ex.: janelas de dessecação e pulverização).
    
    Passo a passo da rota:
    1. Localiza a fazenda do usuário logado (garante isolamento Multi-Tenant).
    2. Consulta as previsões meteorológicas com tolerância a falhas.
    3. Roda a análise de riscos agronômicos.
    4. Aciona o `PdfReportGenerator` que desenha o documento A4 com tabelas e caixas de alerta.
    5. Retorna o binário com cabeçalho 'application/pdf' e gatilho de download 'attachment'.
    """
    # -----------------------------------------------------------------
    # ETAPA 1: Identificação da Fazenda do Produtor (Isolamento Multi-Tenant)
    # -----------------------------------------------------------------
    target_farm: FarmEntity | None = None

    # Se um ID de fazenda foi enviado na URL (ex: ?farm_id=123), buscamos apenas se for dele
    if farm_id:
        target_farm = (
            db.query(FarmEntity)
            .filter(FarmEntity.id == farm_id, FarmEntity.user_id == current_user.id)
            .first()
        )

    # Se nenhum ID veio na URL, seleciona a primeira fazenda ativa do fazendeiro logado
    if not target_farm:
        target_farm = (
            db.query(FarmEntity)
            .filter(FarmEntity.user_id == current_user.id, FarmEntity.enabled == True)
            .first()
        )

    # Se ele ainda não tiver nenhuma fazenda cadastrada, avisa com erro HTTP 404
    if not target_farm:
        raise HTTPException(
            status_code=404,
            detail="Nenhuma propriedade rural cadastrada para emissão do relatório.",
        )

    # -----------------------------------------------------------------
    # ETAPA 2: Conversão para o Modelo de Domínio (Farm)
    # -----------------------------------------------------------------
    farm_domain = Farm(
        id=target_farm.id,
        name=target_farm.name,
        latitude=target_farm.latitude,
        longitude=target_farm.longitude,
        timezone=target_farm.timezone,
        crop=target_farm.crop,
        enabled=True,
    )

    # -----------------------------------------------------------------
    # ETAPA 3: Coleta dos Dados Meteorológicos de Alta Precisão (Open-Meteo)
    # -----------------------------------------------------------------
    try:
        forecasts = weather_service.get_3day_forecast(
            latitude=farm_domain.latitude,
            longitude=farm_domain.longitude,
            timezone=farm_domain.timezone,
        )
    except WeatherServiceError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Não foi possível obter dados meteorológicos para gerar o laudo: {exc}",
        )

    # -----------------------------------------------------------------
    # ETAPA 4: Motor de Análise Agronômica e Avaliação de Risco Operacional
    # -----------------------------------------------------------------
    report = AgronomicAnalyzer.build_report(forecasts, farm=farm_domain, config=CONFIG)

    # -----------------------------------------------------------------
    # ETAPA 5: Desenho do Arquivo PDF com ReportLab na Memória RAM
    # -----------------------------------------------------------------
    from agrimonitor.pdf_generator import PdfReportGenerator
    pdf_bytes = PdfReportGenerator.generate_pdf_bytes(report, user_name=current_user.full_name)

    # Sanitiza o nome da fazenda para evitar caracteres inválidos no nome do arquivo baixado
    # Ex: 'Fazenda Santa Rita #01' vira 'Laudo_AgroClima_Fazenda_Santa_Rita__01.pdf'
    clean_farm_slug = "".join(c if c.isalnum() else "_" for c in target_farm.name)
    filename = f"Laudo_AgroClima_{clean_farm_slug}.pdf"

    # -----------------------------------------------------------------
    # ETAPA 6: Devolução em Streaming Binário com Cabeçalhos HTTP Oficiais
    # -----------------------------------------------------------------
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-cache",
        },
    )


@app.get("/api/alerts/history", response_model=list[AlertHistoryItemDTO])
def get_alerts_history(
    farm_id: str | None = Query(default=None, description="Filtrar por fazenda específica"),
    limit: int = Query(default=50, ge=1, le=200, description="Quantidade máxima de registros"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AlertHistoryItemDTO]:
    """Retorna o histórico corporativo de alertas emitidos para auditoria do produtor."""
    import json
    # Obtém todas as fazendas pertencentes ao usuário logado (Isolamento Multi-Tenant)
    user_farm_ids = [f.id for f in db.query(FarmEntity.id).filter(FarmEntity.user_id == current_user.id).all()]
    if not user_farm_ids:
        return []

    query = (
        db.query(WeatherAlertHistoryEntity, FarmEntity.name)
        .join(FarmEntity, WeatherAlertHistoryEntity.farm_id == FarmEntity.id)
        .filter(WeatherAlertHistoryEntity.farm_id.in_(user_farm_ids))
    )

    if farm_id and farm_id in user_farm_ids:
        query = query.filter(WeatherAlertHistoryEntity.farm_id == farm_id)

    records = query.order_by(WeatherAlertHistoryEntity.sent_at.desc()).limit(limit).all()

    results: list[AlertHistoryItemDTO] = []
    for hist, farm_name in records:
        try:
            parsed_messages = json.loads(hist.messages) if isinstance(hist.messages, str) else hist.messages
            if not isinstance(parsed_messages, list):
                parsed_messages = [str(parsed_messages)]
        except Exception:
            parsed_messages = [str(hist.messages)]

        sent_time = hist.sent_at.strftime("%d/%m/%Y às %H:%M") if hist.sent_at else "Recente"

        results.append(
            AlertHistoryItemDTO(
                id=hist.id,
                farm_id=hist.farm_id,
                farm_name=farm_name,
                forecast_date=hist.forecast_date,
                severity=hist.severity,
                messages=parsed_messages,
                alert_fingerprint=hist.alert_fingerprint,
                dispatched_channels=hist.dispatched_channels or "web",
                delivered=hist.delivered,
                sent_at_str=sent_time,
            )
        )

    return results



@app.get("/api/config-thresholds")
def get_thresholds() -> dict[str, Any]:
    """Retorna os limiares agronômicos configurados (limites de chuva, vento e temperatura)."""
    t = CONFIG.thresholds
    return {
        "rain_warning_mm": t.rain_warning_mm,
        "rain_critical_mm": t.rain_critical_mm,
        "wind_warning_kmh": t.wind_warning_kmh,
        "wind_critical_kmh": t.wind_critical_kmh,
        "temp_min_warning_c": t.temp_min_warning_c,
        "temp_min_critical_c": t.temp_min_critical_c,
        "temp_max_warning_c": t.temp_max_warning_c,
        "temp_max_critical_c": t.temp_max_critical_c,
    }


# =====================================================================
# Entrega dos Arquivos Estáticos do Frontend (HTML, CSS, JS)
# =====================================================================

import mimetypes

# Garante que as extensões .js e .css sejam mapeadas corretamente no Linux/Render
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")

# Monta o diretório /static
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR), html=False), name="static")


@app.get("/static/style.css")
def get_style_css() -> FileResponse:
    """Entrega o style.css com cabeçalho explícito 'text/css'."""
    css_path = FRONTEND_DIR / "style.css"
    if css_path.is_file():
        return FileResponse(str(css_path), media_type="text/css")
    raise HTTPException(status_code=404, detail="style.css não encontrado")


@app.get("/static/app.js")
def get_app_js() -> FileResponse:
    """Entrega o app.js com cabeçalho explícito 'application/javascript'."""
    js_path = FRONTEND_DIR / "app.js"
    if js_path.is_file():
        return FileResponse(str(js_path), media_type="application/javascript")
    raise HTTPException(status_code=404, detail="app.js não encontrado")


@app.get("/")
def serve_index() -> FileResponse:
    """Entrega a tela principal (index.html) ao acessar a raiz da plataforma."""
    index_path = FRONTEND_DIR / "index.html"
    if index_path.is_file():
        return FileResponse(str(index_path), media_type="text/html")
    raise HTTPException(status_code=404, detail="Frontend index.html não encontrado no servidor.")


# =====================================================================
# Inicialização Direta via Terminal
# =====================================================================
if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PORT", "8000"))
    host = os.getenv("HOST", "0.0.0.0")

    print(f"🌱 AgroClima 2.0 SaaS Backend rodando:")
    print(f"   • Local: http://localhost:{port}")
    print(f"   • Rede/IP: http://192.168.16.215:{port}")
    print(f"   • Documentação Swagger da API: http://localhost:{port}/docs")
    try:
        uvicorn.run("web_api:app", host=host, port=port, reload=True)
    except OSError as e:
        if "10013" in str(e) or "10048" in str(e):
            fallback_port = 8080
            print(f"⚠️ Porta {port} ocupada. Tentando porta alternativa http://192.168.16.215:{fallback_port} ...")
            uvicorn.run("web_api:app", host=host, port=fallback_port, reload=True)
        else:
            raise
