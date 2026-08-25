"""Modelos de dados tipados para a previsão do tempo e alertas agro."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from enum import Enum


class AlertSeverity(str, Enum):
    INFO = "INFO"
    WARNING = "ATENÇÃO"
    CRITICAL = "CRÍTICO"


@dataclass(frozen=True)
class DailyForecast:
    """Dados meteorológicos diários de interesse agronômico."""

    forecast_date: date
    temp_min_c: float
    temp_max_c: float
    rain_probability_pct: int
    precipitation_sum_mm: float
    wind_speed_max_kmh: float


@dataclass
class AgronomicAlert:
    """Representação de um alerta agroclimático gerado."""

    forecast_date: date
    severity: AlertSeverity
    messages: list[str] = field(default_factory=list)

    @property
    def has_alerts(self) -> bool:
        return len(self.messages) > 0


@dataclass
class WeatherReport:
    """Relatório consolidado pronto para envio."""

    farm_name: str
    latitude: float
    longitude: float
    forecasts: list[DailyForecast]
    alerts: list[AgronomicAlert]
    generated_at_str: str
