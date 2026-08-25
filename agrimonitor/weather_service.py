"""Serviço de extração e consumo da API Open-Meteo."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any
import requests
from requests.adapters import HTTPAdapter
# pyrefly: ignore [missing-import]
from urllib3.util.retry import Retry

# pyrefly: ignore [missing-import]
from .models import DailyForecast

logger = logging.getLogger(__name__)


class WeatherService:
    BASE_URL: str = "https://api.open-meteo.com/v1/forecast"

    def __init__(self, timeout_seconds: int = 15) -> None:
        self.timeout = timeout_seconds
        self.session = self._create_resilient_session()

    @staticmethod
    def _create_resilient_session() -> requests.Session:
        """Cria sessão HTTP com retentativas automáticas e backoff exponencial."""
        session = requests.Session()
        retries = Retry(
            total=3,
            backoff_factor=1.5,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["GET"],
        )
        adapter = HTTPAdapter(max_retries=retries)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        return session

    def get_3day_forecast(self, latitude: float, longitude: float) -> list[DailyForecast]:
        """Extrai a previsão diária para os próximos 3 dias."""
        params: dict[str, Any] = {
            "latitude": latitude,
            "longitude": longitude,
            "daily": [
                "temperature_2m_max",
                "temperature_2m_min",
                "precipitation_probability_max",
                "precipitation_sum",
                "wind_speed_10m_max",
            ],
            "forecast_days": 3,
            "timezone": "America/Sao_Paulo",
        }

        logger.info("Requisitando dados climáticos de Open-Meteo (Lat: %s, Lon: %s)...", latitude, longitude)

        try:
            response = self.session.get(self.BASE_URL, params=params, timeout=self.timeout)
            response.raise_for_status()
            data = response.json()
        except requests.exceptions.RequestException as e:
            logger.error("Falha irrecuperável na comunicação com Open-Meteo: %s", e)
            raise ConnectionError(f"Erro na extração climática: {e}") from e

        daily_data = data.get("daily", {})
        forecast_list: list[DailyForecast] = []

        try:
            for idx in range(len(daily_data.get("time", []))):
                forecast_date = datetime.strptime(daily_data["time"][idx], "%Y-%m-%d").date()
                forecast = DailyForecast(
                    forecast_date=forecast_date,
                    temp_min_c=float(daily_data["temperature_2m_min"][idx]),
                    temp_max_c=float(daily_data["temperature_2m_max"][idx]),
                    rain_probability_pct=int(daily_data["precipitation_probability_max"][idx] or 0),
                    precipitation_sum_mm=float(daily_data["precipitation_sum"][idx] or 0.0),
                    wind_speed_max_kmh=float(daily_data["wind_speed_10m_max"][idx] or 0.0),
                )
                forecast_list.append(forecast)

        except (KeyError, IndexError, TypeError) as e:
            logger.error("Inconsistência no payload da API Open-Meteo: %s", e)
            raise ValueError(f"Payload inválido retornado pela API: {e}") from e

        return forecast_list
