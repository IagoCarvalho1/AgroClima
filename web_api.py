"""Servidor Web e API REST Multi-Tenant para o SaaS AgroClima 2.0.

COMO ESTE BACKEND FUNCIONA NO MODELO SAAS:
1. Autenticação e Gestão de Contas:
   - `POST /api/auth/register`: Cadastro de novos produtores rurais.
   - `POST /api/auth/login`: Autenticação e emissão de token JWT.
   - `GET /api/auth/me`: Retorna os dados do cliente logado e o plano assinado.

2. Gestão de Fazendas por Tenant (Isolamento de Dados):
   - `GET /api/farms`: Devolve APENAS as fazendas cadastradas pelo usuário logado.
   - `POST /api/farms`: Cadastra uma nova fazenda validando o limite máximo do plano.
   - `DELETE /api/farms/{farm_id}`: Remove uma propriedade rural do produtor.

3. Inteligência Meteorológica e Regras de Negócio:
   - `GET /api/report`: Obtém a previsão da Open-Meteo, roda o motor agronômico
     (vento para pulverização, chuva para solo, extremos de temperatura) e retorna o boletim.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Query, status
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
from agrimonitor.db_models import FarmEntity, Plan, User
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

# Configuração de CORS: Permite conexões de qualquer dispositivo ou IP local na rede
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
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
    plan_id: str
    plan_name: str
    max_farms: int
    allowed_channels: str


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
        plan_id=current_user.plan_id,
        plan_name=current_user.plan.name if current_user.plan else "Padrão",
        max_farms=current_user.plan.max_farms if current_user.plan else 1,
        allowed_channels=current_user.plan.allowed_channels if current_user.plan else "web",
    )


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
