"""Testes unitários e de integração para a API Web (web_api.py).

Objetivo deste arquivo de teste:
Garantir que a camada HTTP REST desenvolvida com FastAPI funcione perfeitamente:
1. Valida se a rota GET /api/farms lista as fazendas cadastradas.
2. Valida se a rota GET /api/config-thresholds devolve os limiares de alerta.
3. Valida se a rota GET /api/report integra corretamente com os dados e regras agronômicas.

Utiliza TestClient da biblioteca FastAPI/Starlette, que simula requisições HTTP
diretamente na memória sem precisar subir o servidor uvicorn na rede.
"""

from datetime import date
from unittest.mock import patch
import pytest
from fastapi.testclient import TestClient

from agrimonitor.models import DailyForecast
from web_api import app

# Instância do cliente de teste que enviará requisições para a aplicação FastAPI
client = TestClient(app)


def test_list_farms_endpoint():
    """Testa se a rota /api/farms lista corretamente as propriedades rurais monitoradas.

    O que é verificado:
    - Status HTTP 200 (OK).
    - O retorno é uma lista JSON.
    - Contém pelo menos 1 fazenda configurada.
    - Cada item da lista possui as chaves essenciais ('name' e 'latitude').
    """
    response = client.get("/api/farms")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) >= 1
    assert "name" in data[0]
    assert "latitude" in data[0]


def test_get_thresholds_endpoint():
    """Testa se a rota /api/config-thresholds devolve os limiares agronômicos atuais.

    O que é verificado:
    - Status HTTP 200 (OK).
    - Presença das chaves 'rain_warning_mm' e 'wind_warning_kmh' no JSON retornado.
    """
    response = client.get("/api/config-thresholds")
    assert response.status_code == 200
    data = response.json()
    assert "rain_warning_mm" in data
    assert "wind_warning_kmh" in data


def test_get_farm_report_endpoint_with_mock():
    """Testa o endpoint principal /api/report com dados meteorológicos simulados (Mock).

    Por que usar Mock aqui?
    - Para que o teste seja 100% rápido e não dependa de internet ou da API Open-Meteo.
    - Injetamos um dia com vento forte (24 km/h) para comprovar que o endpoint
      calcula e devolve a severidade 'ATENÇÃO' e o aviso de deriva de pulverização.
    """
    # Cria uma previsão simulada de teste com vento acima do limiar (24 km/h > 20 km/h)
    mock_forecasts = [
        DailyForecast(
            forecast_date=date(2026, 9, 10),
            temp_min_c=18.0,
            temp_max_c=31.0,
            rain_probability_pct=25,
            precipitation_sum_mm=10.0,
            wind_speed_max_kmh=24.0,  # Deve disparar regra de vento (WARNING / ATENÇÃO)
        )
    ]

    # Substitui temporariamente a chamada real da Open-Meteo pelo retorno da nossa lista simulada
    with patch("web_api.weather_service.get_3day_forecast", return_value=mock_forecasts):
        response = client.get("/api/report")
        assert response.status_code == 200
        data = response.json()

        # Validações do payload JSON
        assert data["farm_name"] != ""
        assert len(data["forecasts"]) == 1
        assert len(data["alerts"]) == 1
        # Comprova que a regra de negócio gerou status de ATENÇÃO devido ao vento
        assert data["alerts"][0]["severity"] == "ATENÇÃO"
        # Comprova que a mensagem explica o risco de pulverização
        assert any("pulverização" in msg.lower() for msg in data["alerts"][0]["messages"])
