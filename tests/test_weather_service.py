"""Testes unitários para o cliente meteorológico (agrimonitor/weather_service.py).

Objetivo deste arquivo de teste:
Garantir que o WeatherService trate todas as situações de rede possíveis usando Mocks:
1. Resposta normal (200 OK): converte o JSON da Open-Meteo em objetos DailyForecast com precisão.
2. Timeout na conexão: levanta WeatherServiceConnectionError informando o tempo esgotado.
3. Erro HTTP (500 ou 400): levanta WeatherServiceError contendo status e texto da resposta.
4. Resposta corrompida (JSON inválido): levanta WeatherServicePayloadError.
5. Resposta com campos faltando: levanta WeatherServicePayloadError.

Utilizamos mocks (unittest.mock) para que os testes rodem em milissegundos sem depender da API real.
"""

from datetime import date
from unittest.mock import MagicMock, patch
import pytest
import requests

from agrimonitor.weather_service import (
    WeatherService,
    WeatherServiceConnectionError,
    WeatherServiceError,
    WeatherServicePayloadError,
)


@pytest.fixture
def mock_weather_service():
    """Fixture do pytest que instancia o WeatherService com timeout curto de 5s para os testes."""
    return WeatherService(timeout_seconds=5)


def test_valid_weather_response(mock_weather_service):
    """Garante parsing correto quando a API Open-Meteo retorna 200 OK com payload padrão."""
    # Payload simulado imitando a resposta real da Open-Meteo
    mock_payload = {
        "daily": {
            "time": ["2026-09-10", "2026-09-11", "2026-09-12"],
            "temperature_2m_min": [15.2, 16.0, 14.8],
            "temperature_2m_max": [28.5, 30.1, 27.0],
            "precipitation_probability_max": [10, 80, 40],
            "precipitation_sum": [0.0, 35.4, 8.2],
            "wind_speed_10m_max": [14.0, 25.5, 18.0],
        }
    }

    # Mock do objeto de resposta HTTP
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = mock_payload

    # Substitui a chamada requests.Session.get pela nossa resposta simulada
    with patch.object(mock_weather_service.session, "get", return_value=mock_response):
        forecasts = mock_weather_service.get_3day_forecast(-15.98, -47.43)

    # Verificações
    assert len(forecasts) == 3
    assert forecasts[0].forecast_date == date(2026, 9, 10)
    assert forecasts[0].temp_min_c == 15.2
    assert forecasts[1].precipitation_sum_mm == 35.4
    assert forecasts[1].wind_speed_max_kmh == 25.5


def test_weather_service_timeout(mock_weather_service):
    """Timeout na requisição deve ser capturado e convertido em WeatherServiceConnectionError."""
    with patch.object(mock_weather_service.session, "get", side_effect=requests.exceptions.Timeout("Read timeout")):
        with pytest.raises(WeatherServiceConnectionError, match="Timeout"):
            mock_weather_service.get_3day_forecast(-15.98, -47.43, use_cache=False)


def test_weather_service_http_error(mock_weather_service):
    """Erro HTTP (ex: 500 Internal Server Error) deve disparar WeatherServiceError com a mensagem."""
    mock_response = MagicMock()
    mock_response.status_code = 500
    mock_response.text = "Internal Server Error"
    mock_response.raise_for_status.side_effect = requests.exceptions.HTTPError(response=mock_response)

    with patch.object(mock_weather_service.session, "get", return_value=mock_response):
        with pytest.raises(WeatherServiceError, match="Erro HTTP"):
            mock_weather_service.get_3day_forecast(-15.98, -47.43, use_cache=False)


def test_weather_service_invalid_json(mock_weather_service):
    """Resposta com corpo que não seja um JSON válido deve disparar WeatherServicePayloadError."""
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.side_effect = ValueError("Invalid JSON syntax")

    with patch.object(mock_weather_service.session, "get", return_value=mock_response):
        with pytest.raises(WeatherServicePayloadError, match="não é um JSON válido"):
            mock_weather_service.get_3day_forecast(-15.98, -47.43, use_cache=False)


def test_weather_service_missing_fields(mock_weather_service):
    """Payload incompleto (faltando arrays de temperatura ou precipitação) deve disparar WeatherServicePayloadError."""
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {"daily": {"time": ["2026-09-10"]}}

    with patch.object(mock_weather_service.session, "get", return_value=mock_response):
        with pytest.raises(WeatherServicePayloadError, match="Inconsistência estrutural"):
            mock_weather_service.get_3day_forecast(-15.98, -47.43, use_cache=False)
