"""Testes unitários e de integração para a API Web (web_api.py).

Garante que a camada HTTP REST funcione perfeitamente tanto nas rotas públicas
quanto nas rotas protegidas por autenticação Bearer JWT.
"""

from datetime import date
from unittest.mock import patch
import pytest
from fastapi.testclient import TestClient

from agrimonitor.models import DailyForecast
from web_api import app

client = TestClient(app)


@pytest.fixture
def auth_headers():
    """Autentica com o usuário de demonstração e devolve o cabeçalho Authorization pronto."""
    login_res = client.post("/api/auth/login", json={"email": "demo@agroclima.com", "password": "senha123"})
    token = login_res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_list_farms_endpoint(auth_headers):
    """Testa se a rota /api/farms lista as fazendas do usuário autenticado."""
    response = client.get("/api/farms", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) >= 1
    assert "name" in data[0]
    assert "latitude" in data[0]


def test_get_thresholds_endpoint():
    """Testa se a rota pública /api/config-thresholds devolve os limiares agronômicos."""
    response = client.get("/api/config-thresholds")
    assert response.status_code == 200
    data = response.json()
    assert "rain_warning_mm" in data
    assert "wind_warning_kmh" in data


def test_get_farm_report_endpoint_with_mock(auth_headers):
    """Testa o endpoint principal /api/report com dados meteorológicos simulados (Mock)."""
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

    with patch("web_api.weather_service.get_3day_forecast", return_value=mock_forecasts):
        response = client.get("/api/report", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()

        assert data["farm_name"] != ""
        assert len(data["forecasts"]) == 1
        assert len(data["alerts"]) == 1
        assert data["alerts"][0]["severity"] == "ATENÇÃO"
        assert any("pulverização" in msg.lower() for msg in data["alerts"][0]["messages"])

    # Valida que o alerta gerado foi salvo no histórico do banco e é retornado por /api/alerts/history
    hist_response = client.get("/api/alerts/history", headers=auth_headers)
    assert hist_response.status_code == 200
    hist_data = hist_response.json()
    assert isinstance(hist_data, list)
    assert len(hist_data) >= 1
    assert hist_data[0]["severity"] == "ATENÇÃO"
    assert "pulverização" in str(hist_data[0]["messages"]).lower()

