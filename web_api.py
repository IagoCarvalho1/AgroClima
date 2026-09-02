"""Servidor Web e API REST para o Frontend do AgroClima 2.0.

Este arquivo funciona como a camada de comunicação HTTP (Backend) entre o motor
de inteligência meteorológica (agrimonitor) e a interface do usuário (Dashboard HTML/JS).
Ele utiliza o FastAPI, um framework moderno e rápido para Python.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

# Importações do FastAPI para criação da API, tratamento de erros e respostas
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
# O Pydantic é usado pelo FastAPI para validação e documentação dos dados de entrada e saída (DTOs)
from pydantic import BaseModel

# Importações das classes do nosso próprio pacote de monitoramento agroclimático
# pyrefly: ignore [missing-import]
from agrimonitor.analyzer import AgronomicAnalyzer
# pyrefly: ignore [missing-import]
from agrimonitor.config import CONFIG, AppConfig
# pyrefly: ignore [missing-import]
from agrimonitor.models import AlertSeverity, DailyForecast, Farm, WeatherReport
# pyrefly: ignore [missing-import]
from agrimonitor.weather_service import WeatherService, WeatherServiceError
# pyrefly: ignore [missing-import]
from main import load_monitored_farms

# Configuração do logger para registrar eventos e acessos no console
logger = logging.getLogger("AgroClima_API")

# Inicialização da aplicação FastAPI com metadados para documentação Swagger automática (/docs)
app = FastAPI(
    title="AgroClima Web API",
    description="API REST desacoplada para consumo do Dashboard AgroClima e integrações SaaS.",
    version="2.0.0",
)

# Configuração de CORS (Cross-Origin Resource Sharing):
# Permite que aplicações web em diferentes portas ou domínios consigam consumir a API sem bloqueio do navegador.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],        # Permite requisições de qualquer origem
    allow_credentials=True,
    allow_methods=["*"],        # Permite todos os métodos HTTP (GET, POST, etc.)
    allow_headers=["*"],        # Permite todos os cabeçalhos HTTP
)

# Caminho absoluto para a pasta onde ficam os arquivos do Frontend (index.html, style.css, app.js)
FRONTEND_DIR = Path(__file__).resolve().parent / "frontend"
FRONTEND_DIR.mkdir(exist_ok=True)

# Instância reutilizável do serviço meteorológico (com pool de conexões HTTP)
weather_service = WeatherService(timeout_seconds=15)


# =====================================================================
# DTOs (Data Transfer Objects) - Modelos de Dados Pydantic
# Definem exatamente a estrutura do JSON retornado aos navegadores e clientes
# =====================================================================

class FarmDTO(BaseModel):
    """Estrutura de dados de uma fazenda devolvida para a lista do frontend."""
    id: str
    name: str
    latitude: float
    longitude: float
    timezone: str
    crop: str
    enabled: bool


class DailyForecastDTO(BaseModel):
    """Estrutura dos dados meteorológicos de um dia específico."""
    forecast_date: str          # Data em formato texto (YYYY-MM-DD)
    temp_min_c: float           # Temperatura mínima prevista em °C
    temp_max_c: float           # Temperatura máxima prevista em °C
    rain_probability_pct: int   # Probabilidade de chuva (0 a 100%)
    precipitation_sum_mm: float # Volume total de precipitação em milímetros
    wind_speed_max_kmh: float   # Velocidade máxima do vento em km/h


class AgronomicAlertDTO(BaseModel):
    """Estrutura de um alerta gerado pelo motor de regras."""
    forecast_date: str          # Data referente ao alerta
    severity: str               # Nível: INFO, ATENÇÃO ou CRÍTICO
    messages: list[str]         # Lista de avisos textuais detalhados
    has_alerts: bool            # Indicador booleano se há avisos operacionais


class WeatherReportDTO(BaseModel):
    """Relatório consolidado enviado para montar todo o dashboard."""
    farm_id: str
    farm_name: str
    latitude: float
    longitude: float
    generated_at_str: str       # Timestamp legível de quando o boletim foi gerado
    forecasts: list[DailyForecastDTO]
    alerts: list[AgronomicAlertDTO]
    formatted_message: str      # Texto pronto formatado para compartilhamento


# =====================================================================
# 🌉 PONTES DE DADOS: Endpoints da API REST (Chamados pelo app.js)
# =====================================================================

@app.get("/api/farms", response_model=list[FarmDTO])
def list_farms() -> list[FarmDTO]:
    """Endpoint que lista todas as propriedades rurais monitoradas pelo sistema.

    🔗 CONEXÃO COM O FRONTEND:
    Este endpoint em Python é chamado DIRETAMENTE pelo JavaScript em:
    👉 frontend/app.js na função `loadFarms()`:
       fetch('/api/farms')
    O Python busca as fazendas no main.py, empacota em JSON e devolve para o
    JavaScript desenhar os botões na barra lateral do HTML!
    """
    farms = load_monitored_farms(CONFIG)
    return [
        FarmDTO(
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


@app.get("/api/report", response_model=WeatherReportDTO)
def get_farm_report(
    farm_id: str | None = Query(default=None, description="ID da fazenda ou usa a padrão"),
    latitude: float | None = Query(default=None, description="Latitude opcional para consulta customizada"),
    longitude: float | None = Query(default=None, description="Longitude opcional para consulta customizada"),
    farm_name: str | None = Query(default=None, description="Nome customizado opcional"),
) -> WeatherReportDTO:
    """Endpoint principal do Dashboard.

    🔗 CONEXÃO COM O FRONTEND:
    Este endpoint em Python é chamado pelo JavaScript em:
    👉 frontend/app.js na função `loadFarmReport(farmId)`:
       fetch(`/api/report?farm_id=${farmId}`)
    Ele roda todo o motor meteorológico em Python (Open-Meteo + regras agronômicas)
    e retorna o JSON completo. O JavaScript pega esse retorno e:
    1. Preenche os cards de vento, chuva e temperatura no HTML.
    2. Desenha os gráficos no <canvas> usando Chart.js.
    3. Exibe os alertas operacionais de risco.
    """
    farms = load_monitored_farms(CONFIG)
    target_farm: Farm | None = None

    # Se um ID foi enviado, localiza a fazenda na lista
    if farm_id:
        target_farm = next((f for f in farms if f.id == farm_id), None)

    # Se a fazenda não for encontrada na lista, cria uma instância temporária com os parâmetros fornecidos
    if not target_farm:
        lat = latitude if latitude is not None else CONFIG.farm.latitude
        lon = longitude if longitude is not None else CONFIG.farm.longitude
        name = farm_name if farm_name else CONFIG.farm.farm_name
        target_farm = Farm(
            id=farm_id or CONFIG.farm.farm_id,
            name=name,
            latitude=lat,
            longitude=lon,
            timezone=CONFIG.farm.timezone,
            crop=CONFIG.farm.crop,
            enabled=True,
        )

    # Coleta a previsão meteorológica com tratamento de erro
    try:
        forecasts = weather_service.get_3day_forecast(
            latitude=target_farm.latitude,
            longitude=target_farm.longitude,
            timezone=target_farm.timezone,
        )
    except WeatherServiceError as exc:
        # Retorna código HTTP 502 (Bad Gateway) se a API externa falhar
        raise HTTPException(
            status_code=502,
            detail=f"Não foi possível obter dados meteorológicos no momento: {exc}",
        )

    # Executa a análise das regras de negócio agronômicas
    report = AgronomicAnalyzer.build_report(forecasts, farm=target_farm, config=CONFIG)
    formatted_text = AgronomicAnalyzer.format_text_message(report)

    # Monta e retorna o DTO esperado pelo frontend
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
    """Retorna os limiares atuais de alerta para que o frontend exiba os limites configurados."""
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
# 🌉 PONTE DE CONEXÃO COM O FRONTEND: Entrega dos Arquivos Estáticos (HTML, CSS, JS)
# =====================================================================

# 1. CONEXÃO COM CSS E JAVASCRIPT:
# O comando app.mount("/static", ...) cria uma rota virtual chamada "/static".
# Quando o navegador lê no index.html as linhas:
#   <link rel="stylesheet" href="/static/style.css">
#   <script src="/static/app.js"></script>
# O FastAPI intercepta a requisição "/static/..." e busca o arquivo real dentro da pasta "frontend/".
# É essa linha abaixo que faz o CSS e o JS funcionarem na tela!
if (FRONTEND_DIR / "index.html").exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


# 2. CONEXÃO COM O HTML (TELA PRINCIPAL):
# Quando você digita no navegador http://localhost:8000/ (ou http://192.168.16.215:8000/),
# o navegador faz uma requisição para a rota raiz "/".
# Esta função abaixo pega o arquivo "frontend/index.html" no disco e devolve para o navegador desenhar a tela!
@app.get("/")
def serve_index() -> FileResponse:
    """Rota raiz que serve o arquivo index.html principal ao abrir no navegador."""
    index_path = FRONTEND_DIR / "index.html"
    if index_path.exists():
        return FileResponse(str(index_path))
    return FileResponse(
        status_code=404,
        path="",
    )


# =====================================================================
# Inicialização Direta via Python
# =====================================================================
if __name__ == "__main__":
    import uvicorn

    # Permite escolher a porta e o host via variável de ambiente (0.0.0.0 escuta em todos os IPs da máquina/rede)
    port = int(os.getenv("PORT", "8000"))
    host = os.getenv("HOST", "0.0.0.0")

    print(f"🌱 Servidor Web AgroClima disponível:")
    print(f"   • Local: http://localhost:{port}")
    print(f"   • Rede/Seu IP: http://192.168.16.215:{port}")
    try:
        # host="0.0.0.0" permite acesso de outros computadores, celulares ou pelo seu próprio IP de rede
        uvicorn.run("web_api:app", host=host, port=port, reload=True)
    except OSError as e:
        # Se a porta 8000 estiver ocupada por outro processo, tenta a porta alternativa 8080 automaticamente
        if "10013" in str(e) or "10048" in str(e):
            fallback_port = 8080
            print(f"⚠️ Porta {port} ocupada. Tentando porta alternativa http://192.168.16.215:{fallback_port} ...")
            uvicorn.run("web_api:app", host=host, port=fallback_port, reload=True)
        else:
            raise
