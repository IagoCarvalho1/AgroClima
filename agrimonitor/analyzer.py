"""Motor de Regras de Negócio e Análise de Risco Agronômico.

Este módulo implementa a inteligência do AgroClima:
1. Padrão Strategy: cada risco agronômico (chuva, vento, temperatura) é uma regra independente (AgronomicRule).
2. Avaliação de Riscos Operacionais: identifica condições desfavoráveis para pulverização (deriva de vento),
   risco de encharcamento/atolamento de máquinas e extremos de temperatura (geada ou calor).
3. Formatação do Boletim: formata os relatórios tanto em texto com emojis (para Telegram/WhatsApp)
   quanto em estruturas de dados para a API Web.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Sequence

# Importações de configuração e entidades de dados
from .config import CONFIG, AppConfig
from .models import AgronomicAlert, AlertSeverity, DailyForecast, Farm, WeatherReport

logger = logging.getLogger(__name__)


class AgronomicAnalysisError(Exception):
    """Exceção levantada se houver falha durante a execução de uma regra agronômica."""
    pass


# =====================================================================
# Interface Base para Regras Agronômicas (Design Pattern: Strategy)
# =====================================================================

class AgronomicRule(ABC):
    """Classe base abstrata para todas as regras de avaliação agronômica.

    Para criar uma nova regra (ex: Risco de Pragas, Déficit Hídrico), basta criar
    uma nova classe herdando de AgronomicRule e implementar o método evaluate().
    """

    @abstractmethod
    def evaluate(self, forecast: DailyForecast, config: AppConfig) -> tuple[AlertSeverity, list[str]]:
        """Avalia a previsão meteorológica de um dia e retorna:
        - AlertSeverity: nível de risco (INFO, ATENÇÃO, CRÍTICO).
        - list[str]: lista com as mensagens explicativas do alerta.
        """
        pass


# =====================================================================
# Implementações Concretas das Regras
# =====================================================================

class RainRule(AgronomicRule):
    """Avaliação de chuva intensa e acumulada.

    Impactos práticos no campo:
    - Acumulados médios/altos afetam a trafegabilidade de tratores e colheitadeiras pesadas.
    - Acumulados críticos causam encharcamento severo e perda de adubo por lixiviação.
    """

    def evaluate(self, forecast: DailyForecast, config: AppConfig) -> tuple[AlertSeverity, list[str]]:
        t = config.thresholds
        messages: list[str] = []
        severity = AlertSeverity.INFO

        # Nível Crítico: chuva torrencial acima do limiar crítico (padrão: 60mm)
        if forecast.precipitation_sum_mm >= t.rain_critical_mm:
            severity = AlertSeverity.CRITICAL
            messages.append(
                f"🌧️ CHUVA MUITO INTENSA: Acumulado de {forecast.precipitation_sum_mm:.1f} mm "
                f"(Limite Crítico: {t.rain_critical_mm:.1f} mm). "
                "Condição meteorológica significativamente adversa com risco severo de encharcamento e paralisação de maquinário."
            )
        # Nível de Atenção: chuva moderada a forte acima do limiar de aviso (padrão: 30mm)
        elif forecast.precipitation_sum_mm >= t.rain_warning_mm:
            severity = AlertSeverity.WARNING
            messages.append(
                f"🌧️ ALERTA DE CHUVA: Acumulado previsto de {forecast.precipitation_sum_mm:.1f} mm "
                f"(Limite Atenção: {t.rain_warning_mm:.1f} mm). "
                "Condição potencialmente desfavorável para trafegabilidade de máquinas pesadas em talhões argilosos."
            )

        return severity, messages


class WindRule(AgronomicRule):
    """Avaliação de rajadas de vento e risco de deriva operacional.

    Impactos práticos no campo:
    - Vento acima de 20 km/h: as gotas de pulverização de defensivos são arrastadas para fora do talhão (deriva).
      Isso causa contaminação de áreas vizinhas e desperdício de defensivos agrícolas caros.
    - Vento crítico (acima de 40 km/h): risco mecânico de quebra de plantas e danos estruturais.
    """

    def evaluate(self, forecast: DailyForecast, config: AppConfig) -> tuple[AlertSeverity, list[str]]:
        t = config.thresholds
        messages: list[str] = []
        severity = AlertSeverity.INFO

        # Vento Crítico
        if forecast.wind_speed_max_kmh >= t.wind_critical_kmh:
            severity = AlertSeverity.CRITICAL
            messages.append(
                f"💨 VENTO MUITO FORTE: Rajadas de até {forecast.wind_speed_max_kmh:.1f} km/h "
                f"(Limite Crítico: {t.wind_critical_kmh:.1f} km/h). "
                "Condição meteorológica severa; alto risco de arraste mecânico e deriva extrema."
            )
        # Vento de Atenção (Janela de Pulverização Inadequada)
        elif forecast.wind_speed_max_kmh >= t.wind_warning_kmh:
            severity = AlertSeverity.WARNING
            messages.append(
                f"💨 ALERTA DE VENTO: Rajadas de até {forecast.wind_speed_max_kmh:.1f} km/h "
                f"(Limite Atenção: {t.wind_warning_kmh:.1f} km/h). "
                "Condição potencialmente desfavorável para pulverização de defensivos agrícolas devido ao risco de deriva."
            )

        return severity, messages


class TemperatureRule(AgronomicRule):
    """Avaliação de extremos térmicos (risco de frio/geada ou estresse calórico).

    Impactos práticos no campo:
    - Frio severo (<= 2°C): risco altíssimo de geada em culturas como café, milho safrinha e hortaliças.
    - Calor extremo (>= 35°C ou 40°C): estresse hídrico/térmico e evaporação imediata de gotas na pulverização.
    """

    def evaluate(self, forecast: DailyForecast, config: AppConfig) -> tuple[AlertSeverity, list[str]]:
        t = config.thresholds
        messages: list[str] = []
        severity = AlertSeverity.INFO

        # 1. Risco de Geada e Frio Intenso
        if forecast.temp_min_c <= t.temp_min_critical_c:
            severity = AlertSeverity.CRITICAL
            messages.append(
                f"❄️ TEMPERATURA CRITICAMENTE BAIXA: Mínima prevista de {forecast.temp_min_c:.1f}°C "
                f"(Limite Crítico: {t.temp_min_critical_c:.1f}°C). "
                "Condição meteorológica propícia a formação de geada severa."
            )
        elif forecast.temp_min_c <= t.temp_min_warning_c:
            severity = AlertSeverity.WARNING
            messages.append(
                f"❄️ ALERTA DE BAIXA TEMPERATURA: Mínima prevista de {forecast.temp_min_c:.1f}°C "
                f"(Limite Atenção: {t.temp_min_warning_c:.1f}°C). "
                "Atenção para risco de desaceleração do metabolismo vegetal e estresse por frio."
            )

        # 2. Risco de Calor Extremo
        if forecast.temp_max_c >= t.temp_max_critical_c:
            severity = AlertSeverity.CRITICAL
            messages.append(
                f"🔥 CALOR EXTREMO: Máxima prevista de {forecast.temp_max_c:.1f}°C "
                f"(Limite Crítico: {t.temp_max_critical_c:.1f}°C). "
                "Taxa de evapotranspiração muito alta e estresse térmico severo."
            )
        elif forecast.temp_max_c >= t.temp_max_warning_c:
            if severity != AlertSeverity.CRITICAL:
                severity = AlertSeverity.WARNING
            messages.append(
                f"☀️ ALERTA DE ALTA TEMPERATURA: Máxima prevista de {forecast.temp_max_c:.1f}°C "
                f"(Limite Atenção: {t.temp_max_warning_c:.1f}°C). "
                "Condição potencialmente desfavorável para pulverização em horários de pico solar."
            )

        return severity, messages


# Lista de regras ativas padrão que o analisador executa
DEFAULT_RULES: list[AgronomicRule] = [
    RainRule(),
    WindRule(),
    TemperatureRule(),
]


# =====================================================================
# Analisador Orquestrador de Regras
# =====================================================================

class AgronomicAnalyzer:
    """Analisador de riscos meteorológicos para suporte à decisão do produtor rural."""

    def __init__(self, rules: Sequence[AgronomicRule] | None = None, config: AppConfig = CONFIG) -> None:
        # Se nenhuma lista de regras for passada, utiliza as regras padrão
        self.rules = list(rules) if rules is not None else list(DEFAULT_RULES)
        self.config = config

    @staticmethod
    def _combine_severities(s1: AlertSeverity, s2: AlertSeverity) -> AlertSeverity:
        """Compara dois níveis de alerta e mantém sempre o mais grave.

        Ordem de prioridade: CRITICAL (2) > WARNING (1) > INFO (0).
        Se um dia tiver vento WARNING e chuva CRITICAL, a classificação final do dia será CRITICAL.
        """
        priority = {
            AlertSeverity.INFO: 0,
            AlertSeverity.WARNING: 1,
            AlertSeverity.CRITICAL: 2,
        }
        return s1 if priority[s1] >= priority[s2] else s2

    def analyze_forecast(self, forecasts: list[DailyForecast]) -> list[AgronomicAlert]:
        """Aplica todas as regras cadastradas para cada dia da previsão meteorológica."""
        alerts: list[AgronomicAlert] = []

        for item in forecasts:
            day_severity = AlertSeverity.INFO
            day_messages: list[str] = []

            # Itera sobre cada regra cadastrada (chuva, vento, temperatura)
            for rule in self.rules:
                try:
                    severity, messages = rule.evaluate(item, self.config)
                    if messages:
                        day_messages.extend(messages)
                        day_severity = self._combine_severities(day_severity, severity)
                except Exception as exc:
                    logger.error("Erro na execução da regra %s: %s", rule.__class__.__name__, exc)
                    raise AgronomicAnalysisError(f"Falha na regra {rule.__class__.__name__}: {exc}") from exc

            # Cria o alerta consolidado daquele dia
            day_alert = AgronomicAlert(
                forecast_date=item.forecast_date,
                severity=day_severity,
                messages=day_messages,
            )
            alerts.append(day_alert)

        return alerts

    @classmethod
    def analyze(cls, forecasts: list[DailyForecast]) -> list[AgronomicAlert]:
        """Método de classe conveniente e retrocompatível."""
        analyzer = cls()
        return analyzer.analyze_forecast(forecasts)

    @classmethod
    def build_report(
        cls,
        forecasts: list[DailyForecast],
        farm: Farm | None = None,
        config: AppConfig = CONFIG,
    ) -> WeatherReport:
        """Executa a análise e empacota tudo dentro de um objeto WeatherReport consolidado."""
        analyzer = cls(config=config)
        alerts = analyzer.analyze_forecast(forecasts)
        now_str = datetime.now().strftime("%d/%m/%Y às %H:%M")

        # Define os dados da fazenda alvo
        farm_name = farm.name if farm else config.farm.farm_name
        lat = farm.latitude if farm else config.farm.latitude
        lon = farm.longitude if farm else config.farm.longitude
        farm_id = farm.id if farm else config.farm.farm_id

        return WeatherReport(
            farm_name=farm_name,
            latitude=lat,
            longitude=lon,
            forecasts=forecasts,
            alerts=alerts,
            generated_at_str=now_str,
            farm_id=farm_id,
        )

    @staticmethod
    def format_text_message(report: WeatherReport) -> str:
        """Formata o relatório com layout amigável e emojis para envio via Telegram, WhatsApp ou E-mail."""
        lines: list[str] = [
            "🌾 *BOLETIM AGROCLIMÁTICO DIÁRIO* 🌾",
            f"📍 *Local:* {report.farm_name}",
            f"🕒 *Emitido em:* {report.generated_at_str}\n",
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
        ]

        # Itera dia a dia emparelhando a previsão meteorológica com o respectivo alerta
        for fc, al in zip(report.forecasts, report.alerts):
            date_fmt = fc.forecast_date.strftime("%d/%m")
            lines.append(f"\n📅 *Previsão para {date_fmt}:*")
            lines.append(f"  🌡️ Temp: Min {fc.temp_min_c:.1f}°C | Máx {fc.temp_max_c:.1f}°C")
            lines.append(f"  🌧️ Precipitação: {fc.precipitation_sum_mm:.1f} mm (Prob: {fc.rain_probability_pct}%)")
            lines.append(f"  💨 Vento Máx: {fc.wind_speed_max_kmh:.1f} km/h")

            # Se houver alertas gerados para o dia, lista os avisos ao gerente
            if al.has_alerts:
                header_icon = "🚨" if al.severity == AlertSeverity.CRITICAL else "⚠️"
                lines.append(f"\n  {header_icon} *AVISOS AO GERENTE DE CAMPO [{al.severity.value}]:*")
                for msg in al.messages:
                    lines.append(f"   • {msg}")
            else:
                lines.append("  ✅ *Condições operacionais favoráveis.*")

        lines.append("\n━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
        lines.append("🤖 _RPA AgroClima - Sistema Automatizado de Decisão de Campo_")
        return "\n".join(lines)
