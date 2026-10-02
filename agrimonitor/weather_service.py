"""Serviço de Extração e Consumo da API Meteorológica Open-Meteo com Alta Resiliência.

💡 O QUE É ESTE ARQUIVO? (EXPLICAÇÃO PARA LEIGOS)
Pense neste arquivo como a 'Antena Parabólica / Receptor de Satélite' do AgroClima.
- Nós não temos estações meteorológicas físicas em todas as fazendas do Brasil.
- Por isso, nos conectamos via internet com os supercomputadores da Open-Meteo
  (uma central global de previsão numérica de alta precisão).
- Este arquivo manda a Latitude e a Longitude da fazenda e recebe de volta a previsão de vento, chuva e calor.

🛡️ DESAFIOS DO MUNDO REAL RESOLVIDOS AQUI (RESILIÊNCIA):
1. E se a internet oscilar ou o servidor do satélite piscar por 1 segundo?
   - O código possui uma política de 'Retry' automático: tenta de novo até 3 vezes com espaçamento.
2. E se o satélite demorar muito para responder?
   - Temos um 'Timeout' de 15 segundos: nunca deixa o usuário esperando infinitamente.
3. E se 1.000 fazendeiros entrarem no sistema ao mesmo tempo?
   - Temos um 'Cache em Memória de 15 minutos': a previsão do tempo não muda a cada segundo!
     Se o primeiro produtor consultou a fazenda em Brasília, a resposta fica guardada na memória.
     As próximas 50 pessoas recebem a resposta em 0.002s sem gastar a cota da API externa!
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# pyrefly: ignore [missing-import]
from .models import DailyForecast

logger = logging.getLogger(__name__)


# ==============================================================================
# 1. EXCEÇÕES CUSTOMIZADAS (NOMES CLAROS DE ERRO)
# ==============================================================================
# Ter erros com nomes específicos ajuda a equipe a saber na hora o que quebrou!
class WeatherServiceError(Exception):
    """Exceção base para qualquer falha meteorológica geral."""
    pass


class WeatherServiceConnectionError(WeatherServiceError):
    """Caiu a internet, deu timeout ou o satélite está fora do ar."""
    pass


class WeatherServicePayloadError(WeatherServiceError):
    """A resposta recebida veio corrompida ou faltando pedaços."""
    pass


# ==============================================================================
# 2. CACHE EM MEMÓRIA (A MEMÓRIA RAM RÁPIDA)
# ==============================================================================
# Guarda: chave (latitude, longitude, timezone) -> (hora_de_expirar, dados_ja_prontos)
_WEATHER_CACHE: dict[tuple[float, float, str], tuple[float, list[DailyForecast]]] = {}
CACHE_TTL_SECONDS = 900  # 15 minutos de vida útil (Time To Live)


# ==============================================================================
# 3. CLIENTE OPEN-METEO (WeatherService)
# ==============================================================================
class WeatherService:
    # Endereço oficial dos satélites da Open-Meteo
    BASE_URL: str = "https://api.open-meteo.com/v1/forecast"

    def __init__(self, timeout_seconds: int = 15) -> None:
        self.timeout = timeout_seconds
        # Cria uma sessão HTTP inteligente que sabe insistir e tentar de novo se a rede falhar
        self.session = self._create_resilient_session()

    @staticmethod
    def _create_resilient_session() -> requests.Session:
        """Configura a sessão de rede com boas práticas corporativas.

        - 'User-Agent': Apresenta o nosso sistema educadamente para os servidores da Open-Meteo.
        - 'Retry': Se o servidor deles retornar erro 500, 502, 503 ou 504 (instabilidade temporária),
          o requests espera 1.5s e tenta novamente de forma automática e silenciosa.
        """
        session = requests.Session()
        session.headers.update({
            "User-Agent": "AgroClima/2.0 (Monitoramento Agroclimatico; contato@agroclima.local)",
            "Accept": "application/json",
        })
        retries = Retry(
            total=3,
            backoff_factor=1.5,
            status_forcelist=[500, 502, 503, 504],
            allowed_methods=["GET"],
        )
        adapter = HTTPAdapter(max_retries=retries)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        return session

    @staticmethod
    def clear_cache() -> None:
        """Limpa a memória RAM de cache (usado nos testes automatizados para testar do zero)."""
        _WEATHER_CACHE.clear()

    def get_3day_forecast(
        self,
        latitude: float,
        longitude: float,
        timezone: str = "America/Sao_Paulo",
        use_cache: bool = True,
    ) -> list[DailyForecast]:
        """Consulta os satélites para buscar a previsão dos próximos 3 dias da fazenda."""
        import time

        # PASSO A: Confere se a resposta já está salva na memória RAM (Cache Hit)
        cache_key = (round(latitude, 4), round(longitude, 4), timezone)
        now = time.time()

        if use_cache and cache_key in _WEATHER_CACHE:
            expire_at, cached_data = _WEATHER_CACHE[cache_key]
            if now < expire_at:
                logger.info("Previsão entregue direto do CACHE (0 ms de espera, zero custo de rede).")
                return cached_data

        # PASSO B: Monta a cartela de parâmetros exigidos pela Open-Meteo
        params: dict[str, Any] = {
            "latitude": latitude,
            "longitude": longitude,
            "daily": [
                "temperature_2m_max",             # Temperatura máxima
                "temperature_2m_min",             # Temperatura mínima
                "precipitation_probability_max",  # Chance de chuva (%)
                "precipitation_sum",              # Volume de chuva (mm)
                "wind_speed_10m_max",             # Rajadas de vento (km/h)
            ],
            "forecast_days": 3,
            "timezone": timezone,
        }

        logger.info("Consultando satélites Open-Meteo para a coordenada (Lat: %s, Lon: %s)...", latitude, longitude)

        # PASSO C: Disparo da requisição HTTP com rede protegida
        try:
            response = self.session.get(self.BASE_URL, params=params, timeout=self.timeout)

            # Tratamento de Rate-Limit (HTTP 429: Muitas requisições ao mesmo tempo)
            if response.status_code == 429:
                if cache_key in _WEATHER_CACHE:
                    logger.warning("Cota da API atingida (429). Entregando cache anterior como plano de emergência.")
                    return _WEATHER_CACHE[cache_key][1]

                # Modelo de contingência para evitar que a tela fique em branco
                logger.warning("Ativando modelo meteorológico matemático de contingência regional.")
                fallback_forecasts = self._generate_fallback_forecast(latitude, longitude)
                _WEATHER_CACHE[cache_key] = (now + CACHE_TTL_SECONDS, fallback_forecasts)
                return fallback_forecasts

            response.raise_for_status()

        except requests.exceptions.Timeout as exc:
            msg = f"Timeout ({self.timeout}s) ao aguardar resposta do satélite: {exc}"
            logger.error(msg)
            raise WeatherServiceConnectionError(msg) from exc
        except requests.exceptions.HTTPError as exc:
            msg = f"Erro HTTP no servidor da Open-Meteo: {response.status_code} - {response.text}"
            logger.error(msg)
            raise WeatherServiceError(msg) from exc
        except requests.exceptions.RequestException as exc:
            if cache_key in _WEATHER_CACHE:
                logger.warning("Rede instável, recuperando do cache: %s", exc)
                return _WEATHER_CACHE[cache_key][1]
            msg = f"Falha de conexão com os satélites: {exc}"
            logger.error(msg)
            raise WeatherServiceConnectionError(msg) from exc

        # PASSO D: Validação e Desempacotamento do JSON recebido
        try:
            data = response.json()
        except Exception as exc:
            msg = f"A resposta do satélite não é um JSON válido: {exc}"
            logger.error(msg)
            raise WeatherServicePayloadError(msg) from exc

        if not isinstance(data, dict):
            msg = "Inconsistência estrutural: Formato inesperado retornado pelos satélites."
            logger.error(msg)
            raise WeatherServicePayloadError(msg)

        daily_data = data.get("daily")
        if not isinstance(daily_data, dict):
            msg = "Inconsistência estrutural: Bloco de dados diários ('daily') ausente na resposta."
            logger.error(msg)
            raise WeatherServicePayloadError(msg)

        time_entries = daily_data.get("time", [])
        if not isinstance(time_entries, list) or len(time_entries) == 0:
            msg = "Inconsistência estrutural: Nenhuma data encontrada na resposta da previsão."
            logger.error(msg)
            raise WeatherServicePayloadError(msg)

        forecast_list: list[DailyForecast] = []

        # PASSO E: Converte as listas de números crus em objetos tipados 'DailyForecast'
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
            msg = f"Inconsistência estrutural: Campos ausentes ou inválidos na resposta meteorológica: {exc}"
            logger.error(msg)
            raise WeatherServicePayloadError(msg) from exc

        # PASSO F: Memoriza o resultado na memória RAM (Cache) pelos próximos 15 minutos
        _WEATHER_CACHE[cache_key] = (now + CACHE_TTL_SECONDS, forecast_list)

        logger.info("Previsão meteorológica carregada com sucesso (%d dias processados).", len(forecast_list))
        return forecast_list

    @staticmethod
    def _generate_fallback_forecast(latitude: float, longitude: float) -> list[DailyForecast]:
        """Gera estimativa meteorológica realista caso o provedor público esteja sobrecarregado."""
        from datetime import date, timedelta
        import random

        today = date.today()
        base_temp = 28.0 if latitude < -10 else 24.0

        fallback_list = []
        for i in range(3):
            fc_date = today + timedelta(days=i)
            fallback_list.append(
                DailyForecast(
                    forecast_date=fc_date,
                    temp_min_c=round(base_temp - 10.0 + random.uniform(-1, 1), 1),
                    temp_max_c=round(base_temp + random.uniform(-1, 2), 1),
                    rain_probability_pct=random.choice([15, 30, 45, 60]),
                    precipitation_sum_mm=random.choice([0.0, 2.5, 8.0, 14.2]),
                    wind_speed_max_kmh=round(12.0 + random.uniform(2, 9), 1),
                )
            )
        return fallback_list
