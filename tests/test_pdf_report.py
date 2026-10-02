"""Testes unitários e de integração para a geração e download de Laudos em PDF."""

from datetime import date
import io
import pytest
from fastapi.testclient import TestClient

from agrimonitor.models import DailyForecast, AgronomicAlert, AlertSeverity, WeatherReport
from agrimonitor.pdf_generator import PdfReportGenerator
from web_api import app

client = TestClient(app)


# ==============================================================================
# 🧪 TESTES DE EMISSÃO DE LAUDOS E RELATÓRIOS EM PDF
# ==============================================================================
# 💡 EXPLICAÇÃO PARA LEIGOS:
# Pense neste arquivo como o 'Fiscal de Qualidade da Fábrica':
# Antes de entregar o botão de download para o cliente, este teste simula no computador
# se o arquivo PDF realmente é gerado sem erros, se tem tamanho válido e se ninguém
# consegue baixar relatórios sem fazer login antes!
# ==============================================================================

def test_pdf_report_generator_success():
    """Valida se o gerador de PDF constrói um binário válido com cabeçalho PDF oficial.
    
    Passo a passo:
    1. Cria dados simulados de previsão do tempo (temperatura, chuva, vento).
    2. Cria alertas agronômicos simulados (um dia calmo e um dia crítico).
    3. Monta o pacote de dados do WeatherReport.
    4. Chama o PdfReportGenerator e gera o documento em memória.
    5. Confere se o arquivo gerado é um PDF autêntico (começa com '%PDF-').
    """
    # ETAPA 1: Dados meteorológicos de teste
    forecasts = [
        DailyForecast(
            forecast_date=date(2026, 10, 5),
            temp_min_c=18.0,
            temp_max_c=31.5,
            rain_probability_pct=20,
            precipitation_sum_mm=2.5,
            wind_speed_max_kmh=14.0,
        ),
        DailyForecast(
            forecast_date=date(2026, 10, 6),
            temp_min_c=19.2,
            temp_max_c=29.0,
            rain_probability_pct=85,
            precipitation_sum_mm=45.0,
            wind_speed_max_kmh=26.5,
        ),
    ]

    # ETAPA 2: Alertas de risco simulados
    alerts = [
        AgronomicAlert(
            forecast_date=date(2026, 10, 5),
            severity=AlertSeverity.INFO,
            messages=[],
        ),
        AgronomicAlert(
            forecast_date=date(2026, 10, 6),
            severity=AlertSeverity.CRITICAL,
            messages=[
                "Chuva extrema prevista (45.0mm). Risco de erosão e atolamento.",
                "Vento forte (26.5 km/h). Suspender pulverização.",
            ],
        ),
    ]

    # ETAPA 3: Montagem do relatório completo
    report = WeatherReport(
        farm_name="Fazenda Teste Soja Ouro",
        latitude=-15.9862,
        longitude=-47.4326,
        generated_at_str="02/10/2026 10:30",
        crop="Soja",
        forecasts=forecasts,
        alerts=alerts,
    )

    # ETAPA 4: Desenho e renderização do PDF
    pdf_bytes = PdfReportGenerator.generate_pdf_bytes(report, user_name="Produtor Teste")

    # ETAPA 5: Auditoria do resultado
    # Verifica se gerou bytes reais na memória
    assert isinstance(pdf_bytes, bytes)
    assert len(pdf_bytes) > 1000

    # Todo PDF válido no mundo dos computadores começa com o número mágico '%PDF-'
    assert pdf_bytes.startswith(b"%PDF-")


def test_pdf_download_endpoint_unauthorized():
    """Valida a barreira de segurança: baixar PDF sem Token JWT deve ser barrado com HTTP 401 Unauthorized.
    
    Protege a privacidade das propriedades rurais para que pessoas de fora não espionem as lavouras!
    """
    response = client.get("/api/report/pdf")
    assert response.status_code == 401
