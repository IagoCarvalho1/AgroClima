"""Motor de Regras de Negócio e Análise de Risco Agronômico.

🌾 FUNCIONAMENTO TÉCNICO (MOTOR DE REGRAS AGRONÔMICAS):
Este módulo avalia as séries temporais de previsão meteorológica contra limites agronômicos operacionais:
- Recebe dados quantitativos de precipitação (mm), velocidade e rajadas de vento (km/h) e temperaturas extremas (°C).
- Identifica janelas operacionais seguras ou impeditivas para manejo de lavoura:
  * Risco de deriva em aplicações defensivas por rajadas de vento.
  * Condições de saturação hídrica e inviabilidade de tráfego de maquinário pesado por chuvas intensas.
  * Riscos biológicos causados por geadas severas ou temperaturas críticas.
- Gera instâncias de `AgronomicAlert` com severidade categorizada (INFO, WARNING, CRITICAL) e recomendações práticas.

🏗️ PADRÃO DE PROJETO (STRATEGY PATTERN):
Cada categoria de risco é implementada como uma classe de regra especializada derivada de `RiskRule`:
- RainRule: Avalia precipitação acumulada e riscos de alagamento/atolamento.
- WindRule: Avalia velocidade contínua e rajadas de vento para segurança de pulverização.
- TemperatureRule: Avalia eventos de frio extremo (geada) e calor estressante para a cultura.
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


# ==============================================================================
# 1. CLASSE BASE ABSTRATA DAS REGRAS (O CONTRATO)
# ==============================================================================
class AgronomicRule(ABC):
    """Classe 'mãe' de todas as regras agronômicas.

    Garante que qualquer regra nova (ex: 'RiscoDePragas' ou 'SecaProlongada')
    tenha obrigatoriamente a função 'evaluate', recebendo a previsão do dia e devolvendo:
    - O nível de perigo: INFO (normal), ATENÇÃO (cuidado) ou CRÍTICO (perigo grave).
    - As mensagens explicando o porquê daquele perigo.
    """

    @abstractmethod
    def evaluate(self, forecast: DailyForecast, config: AppConfig) -> tuple[AlertSeverity, list[str]]:
        pass


# ==============================================================================
# 2. REGRA 1: CHUVA E TRAFEGABILIDADE DO SOLO (RainRule)
# ==============================================================================
class RainRule(AgronomicRule):
    """Avaliação de chuva intensa e acumulada.

    💡 O que significa para o produtor rural:
    - Chuva moderada (>= 30mm): O solo fica barrento. Tratores pesados podem patinar ou atolar.
    - Chuva torrencial (>= 60mm): Risco de erosão, enxurrada e perda dos adubos aplicados.
    """

    def evaluate(self, forecast: DailyForecast, config: AppConfig) -> tuple[AlertSeverity, list[str]]:
        t = config.thresholds
        messages: list[str] = []
        severity = AlertSeverity.INFO

        # Nível Crítico: Chuva torrencial
        if forecast.precipitation_sum_mm >= t.rain_critical_mm:
            severity = AlertSeverity.CRITICAL
            messages.append(
                f"🌧️ CHUVA MUITO INTENSA: Acumulado de {forecast.precipitation_sum_mm:.1f} mm "
                f"(Limite Crítico: {t.rain_critical_mm:.1f} mm). "
                "Condição meteorológica significativamente adversa com risco severo de encharcamento e paralisação de maquinário."
            )
        # Nível de Atenção: Solo barrento
        elif forecast.precipitation_sum_mm >= t.rain_warning_mm:
            severity = AlertSeverity.WARNING
            messages.append(
                f"🌧️ ALERTA DE CHUVA: Acumulado previsto de {forecast.precipitation_sum_mm:.1f} mm "
                f"(Limite Atenção: {t.rain_warning_mm:.1f} mm). "
                "Condição potencialmente desfavorável para trafegabilidade de máquinas pesadas em talhões argilosos."
            )

        return severity, messages


# ==============================================================================
# 3. REGRA 2: VENTO E DERIVA EM PULVERIZAÇÕES (WindRule)
# ==============================================================================
class WindRule(AgronomicRule):
    """Avaliação de rajadas de vento e janela de aplicação de defensivos.

    💡 O que significa para o produtor rural:
    - O defensivo agrícola custa caro. Se o vento estiver acima de 20 km/h, o veneno
      não cai na planta: ele vira uma névoa que vai embora para a fazenda vizinha (deriva).
    - Acima de 40 km/h: Vento perigoso que pode quebrar galhos e tombar plantas adultas.
    """

    def evaluate(self, forecast: DailyForecast, config: AppConfig) -> tuple[AlertSeverity, list[str]]:
        t = config.thresholds
        messages: list[str] = []
        severity = AlertSeverity.INFO

        # Vento Crítico: Rajadas violentas
        if forecast.wind_speed_max_kmh >= t.wind_critical_kmh:
            severity = AlertSeverity.CRITICAL
            messages.append(
                f"💨 VENTO MUITO FORTE: Rajadas de até {forecast.wind_speed_max_kmh:.1f} km/h "
                f"(Limite Crítico: {t.wind_critical_kmh:.1f} km/h). "
                "Condição meteorológica severa; alto risco de arraste mecânico e deriva extrema."
            )
        # Vento de Atenção: Não pulverize agora!
        elif forecast.wind_speed_max_kmh >= t.wind_warning_kmh:
            severity = AlertSeverity.WARNING
            messages.append(
                f"💨 ALERTA DE VENTO: Rajadas de até {forecast.wind_speed_max_kmh:.1f} km/h "
                f"(Limite Atenção: {t.wind_warning_kmh:.1f} km/h). "
                "Condição potencialmente desfavorável para pulverização de defensivos agrícolas devido ao risco de deriva."
            )

        return severity, messages


# ==============================================================================
# 4. REGRA 3: TEMPERATURAS EXTREMAS, GEADA E CALOR (TemperatureRule)
# ==============================================================================
class TemperatureRule(AgronomicRule):
    """Avaliação de extremos de frio (geada) e calor (estresse térmico).

    💡 O que significa para o produtor rural:
    - Frio <= 2°C: Risco de formação de gelo nas folhas (geada). Pode queimar a lavoura inteira em uma noite.
    - Calor >= 35°C: A planta fecha os poros para não desidratar e para de crescer; as gotas de defensivo
      evaporam no ar antes de tocar na folha.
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


# Lista de regras ativas padrão que o sistema executa por padrão
DEFAULT_RULES: list[AgronomicRule] = [
    RainRule(),
    WindRule(),
    TemperatureRule(),
]


# ==============================================================================
# 5. O ANALISADOR MAESTRO (AgronomicAnalyzer)
# ==============================================================================
class AgronomicAnalyzer:
    """Orquestrador que junta todas as regras e gera o relatório final."""

    def __init__(self, rules: Sequence[AgronomicRule] | None = None, config: AppConfig = CONFIG) -> None:
        self.rules = list(rules) if rules is not None else list(DEFAULT_RULES)
        self.config = config

    @staticmethod
    def _combine_severities(s1: AlertSeverity, s2: AlertSeverity) -> AlertSeverity:
        """Pondera a gravidade: se um dia tiver vento 'ATENÇÃO' e geada 'CRÍTICO',
        o dia é carimbado como 'CRÍTICO' (a prioridade mais severa sempre vence)."""
        priority = {
            AlertSeverity.INFO: 0,
            AlertSeverity.WARNING: 1,
            AlertSeverity.CRITICAL: 2,
        }
        return s1 if priority[s1] >= priority[s2] else s2

    def analyze_forecast(self, forecasts: list[DailyForecast]) -> list[AgronomicAlert]:
        """Varre dia por dia da previsão (ex: hoje, amanhã e depois) aplicando todas as regras."""
        alerts: list[AgronomicAlert] = []

        for item in forecasts:
            day_severity = AlertSeverity.INFO
            day_messages: list[str] = []

            for rule in self.rules:
                try:
                    severity, messages = rule.evaluate(item, self.config)
                    if messages:
                        day_messages.extend(messages)
                        day_severity = self._combine_severities(day_severity, severity)
                except Exception as exc:
                    logger.error("Erro na execução da regra %s: %s", rule.__class__.__name__, exc)
                    raise AgronomicAnalysisError(f"Falha na regra {rule.__class__.__name__}: {exc}") from exc

            day_alert = AgronomicAlert(
                forecast_date=item.forecast_date,
                severity=day_severity,
                messages=day_messages,
            )
            alerts.append(day_alert)

        return alerts

    @classmethod
    def analyze(cls, forecasts: list[DailyForecast]) -> list[AgronomicAlert]:
        """Atalho prático para rodar a análise direto."""
        analyzer = cls()
        return analyzer.analyze_forecast(forecasts)

    @classmethod
    def build_report(
        cls,
        forecasts: list[DailyForecast],
        farm: Farm | None = None,
        config: AppConfig = CONFIG,
    ) -> WeatherReport:
        """Monta o pacote completo (WeatherReport) com os dados da fazenda e da previsão."""
        analyzer = cls(config=config)
        alerts = analyzer.analyze_forecast(forecasts)
        now_str = datetime.now().strftime("%d/%m/%Y às %H:%M")

        farm_name = farm.name if farm else config.farm.farm_name
        lat = farm.latitude if farm else config.farm.latitude
        lon = farm.longitude if farm else config.farm.longitude
        farm_id = farm.id if farm else config.farm.farm_id
        crop = farm.crop if farm else config.farm.crop

        return WeatherReport(
            farm_name=farm_name,
            latitude=lat,
            longitude=lon,
            forecasts=forecasts,
            alerts=alerts,
            generated_at_str=now_str,
            farm_id=farm_id,
            crop=crop,
        )

    @staticmethod
    def format_text_message(report: WeatherReport) -> str:
        """Monta o texto bonitinho com emojis para mandar no WhatsApp ou Telegram do produtor!"""
        lines: list[str] = [
            "🌾 *BOLETIM AGROCLIMÁTICO DIÁRIO* 🌾",
            f"📍 *Local:* {report.farm_name}",
            f"🕒 *Emitido em:* {report.generated_at_str}\n",
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
        ]

        for fc, al in zip(report.forecasts, report.alerts):
            date_fmt = fc.forecast_date.strftime("%d/%m")
            lines.append(f"\n📅 *Previsão para {date_fmt}:*")
            lines.append(f"  🌡️ Temp: Min {fc.temp_min_c:.1f}°C | Máx {fc.temp_max_c:.1f}°C")
            lines.append(f"  🌧️ Precipitação: {fc.precipitation_sum_mm:.1f} mm (Prob: {fc.rain_probability_pct}%)")
            lines.append(f"  💨 Vento Máx: {fc.wind_speed_max_kmh:.1f} km/h")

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
