"""Serviço de extração e consumo da API Open-Meteo com tratamento de erros robusto.

Responsabilidades deste módulo:
1. Comunicação HTTP com os endpoints públicos de previsão meteorológica da Open-Meteo.
2. Resiliência: Configuração de sessão com retentativas automáticas (Retry) e backoff exponencial
   para tolerar intermitências de rede e sobrecarga temporária (ex: HTTP 503).
3. Identificação: Envio de cabeçalho 'User-Agent' profissional para evitar bloqueios por firewall.
4. Parsing e Conversão: Validação do JSON recebido e transformação nas instâncias de DailyForecast.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from .models import DailyForecast

logger = logging.getLogger(__name__)


# =====================================================================
# Exceções Customizadas do Domínio Meteorológico
# =====================================================================

class WeatherServiceError(Exception):
    """Exceção base para falhas gerais no serviço meteorológico."""
    pass


class WeatherServiceConnectionError(WeatherServiceError):
    """Falha de conexão, timeout ou indisponibilidade de rede ao contactar a Open-Meteo."""
    pass


class WeatherServicePayloadError(WeatherServiceError):
    """Payload recebido da API meteorológica é inválido, corrompido ou incompleto."""
    pass


# =====================================================================
# Cliente de Consumo Open-Meteo
# =====================================================================

class WeatherService:
    # URL base da API Open-Meteo para previsões numéricas globais
    BASE_URL: str = "https://api.open-meteo.com/v1/forecast"

    def __init__(self, timeout_seconds: int = 15) -> None:
        self.timeout = timeout_seconds
        # Cria uma sessão HTTP resiliente com retentativas configuradas
        self.session = self._create_resilient_session()

    @staticmethod
    def _create_resilient_session() -> requests.Session:
        """Cria e configura a sessão HTTP do requests com boas práticas:
        - Headers com identificação da aplicação e aceitação de JSON.
        - Pool de conexões reutilizável (evita reabrir handshake SSL a cada requisição).
        - Backoff exponencial com retentativas automáticas para status 429, 500, 502, 503, 504.
        """
        session = requests.Session()
        session.headers.update({
            "User-Agent": "AgroClima/2.0 (Monitoramento Agroclimatico; contato@agroclima.local)",
            "Accept": "application/json",
        })
        # Configura até 4 retentativas com pausas progressivas de 2s, 4s, 8s...
        retries = Retry(
            total=4,
            backoff_factor=2.0,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["GET"],
        )
        adapter = HTTPAdapter(max_retries=retries)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        return session

    def get_3day_forecast(
        self, latitude: float, longitude: float, timezone: str = "America/Sao_Paulo"
    ) -> list[DailyForecast]:
        """Extrai a previsão diária para os próximos 3 dias com validação robusta.

        Parâmetros solicitados à Open-Meteo:
        - temperature_2m_max: Temperatura máxima prevista a 2m do solo (°C).
        - temperature_2m_min: Temperatura mínima prevista a 2m do solo (°C).
        - precipitation_probability_max: Probabilidade máxima de chuva no dia (%).
        - precipitation_sum: Acumulado total de precipitação esperado (mm).
        - wind_speed_10m_max: Velocidade máxima do vento a 10m de altura (km/h).
        """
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
            "timezone": timezone,
        }

        logger.info("Requisitando dados climáticos de Open-Meteo (Lat: %s, Lon: %s)...", latitude, longitude)

        # 1. Execução da Requisição HTTP com captura detalhada de exceções
        try:
            response = self.session.get(self.BASE_URL, params=params, timeout=self.timeout)
            response.raise_for_status()
        except requests.exceptions.Timeout as exc:
            msg = f"Timeout ({self.timeout}s) ao comunicar com a API Open-Meteo: {exc}"
            logger.error(msg)
            raise WeatherServiceConnectionError(msg) from exc
        except requests.exceptions.HTTPError as exc:
            msg = f"Erro HTTP ao consultar Open-Meteo: {response.status_code} - {response.text}"
            logger.error(msg)
            raise WeatherServiceError(msg) from exc
        except requests.exceptions.RequestException as exc:
            msg = f"Falha de rede/conexão na comunicação com Open-Meteo: {exc}"
            logger.error(msg)
            raise WeatherServiceConnectionError(msg) from exc

        # 2. Parsing do Payload JSON recebido
        try:
            data = response.json()
        except Exception as exc:
            msg = f"Resposta da API Open-Meteo não é um JSON válido: {exc}"
            logger.error(msg)
            raise WeatherServicePayloadError(msg) from exc

        if not isinstance(data, dict):
            msg = f"Formato inesperado retornado pela API: esperado objeto dict, obtido {type(data)}"
            logger.error(msg)
            raise WeatherServicePayloadError(msg)

        # 3. Validação estrutural do bloco 'daily'
        daily_data = data.get("daily")
        if not isinstance(daily_data, dict):
            msg = "Campo 'daily' ausente ou inválido no payload retornado pela API."
            logger.error(msg)
            raise WeatherServicePayloadError(msg)

        time_entries = daily_data.get("time", [])
        if not isinstance(time_entries, list) or len(time_entries) == 0:
            msg = "Nenhum dado temporal encontrado no campo 'daily.time'."
            logger.error(msg)
            raise WeatherServicePayloadError(msg)

        forecast_list: list[DailyForecast] = []

        # 4. Conversão dos vetores diários para objetos tipados DailyForecast
        try:
            for idx in range(len(time_entries)):
                raw_date = time_entries[idx]
                forecast_date = datetime.strptime(raw_date, "%Y-%m-%d").date()
                forecast = DailyForecast(
                    forecast_date=forecast_date,
                    temp_min_c=float(daily_data["temperature_2m_min"][idx]),
                    temp_max_c=float(daily_data["temperature_2m_max"][idx]),
                    rain_probability_pct=int(daily_data["precipitation_probability_max"][idx] or 0),
                    precipitation_sum_mm=float(daily_data["precipitation_sum"][idx] or 0.0),
                    wind_speed_max_kmh=float(daily_data["wind_speed_10m_max"][idx] or 0.0),
                )
                forecast_list.append(forecast)

        except (KeyError, IndexError, TypeError, ValueError) as exc:
            msg = f"Inconsistência estrutural no payload da API Open-Meteo: {exc}"
            logger.error(msg)
            raise WeatherServicePayloadError(msg) from exc

        logger.info("Previsão meteorológica obtida com sucesso (%d dias processados).", len(forecast_list))
        return forecast_list
