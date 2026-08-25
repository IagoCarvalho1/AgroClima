"""Motor de Regras de Negócio e Análise de Risco Agronômico."""

from __future__ import annotations

import logging
from datetime import datetime
from .config import CONFIG
from .models import AgronomicAlert, AlertSeverity, DailyForecast, WeatherReport

logger = logging.getLogger(__name__)


class AgronomicAnalyzer:
    @staticmethod
    def analyze(forecasts: list[DailyForecast]) -> list[AgronomicAlert]:
        """Aplica as regras agronômicas para cada dia da previsão."""
        alerts: list[AgronomicAlert] = []

        for item in forecasts:
            day_alert = AgronomicAlert(
                forecast_date=item.forecast_date,
                severity=AlertSeverity.INFO,
            )

            # Regra 1: Precipitação >= 30 mm (Risco de maquinário atolar / impedir trafegabilidade)
            if item.precipitation_sum_mm >= CONFIG.rain_threshold_mm:
                day_alert.severity = AlertSeverity.WARNING
                day_alert.messages.append(
                    f"🌧️ ALERTA DE CHUVA FORTE: Acumulado de {item.precipitation_sum_mm:.1f} mm "
                    f"(Limite: {CONFIG.rain_threshold_mm:.1f} mm). "
                    "Risco crítico de impedimento de maquinário e trafegabilidade em campo."
                )

            # Regra 2: Vento >= 20 km/h (Risco de deriva na pulverização)
            if item.wind_speed_max_kmh >= CONFIG.wind_threshold_kmh:
                day_alert.severity = AlertSeverity.WARNING
                day_alert.messages.append(
                    f"💨 ALERTA DE DERIVA DE VENTO: Rajadas de até {item.wind_speed_max_kmh:.1f} km/h "
                    f"(Limite: {CONFIG.wind_threshold_kmh:.1f} km/h). "
                    "Inadequado para pulverização de defensivos agrícolas (risco de deriva)."
                )

            alerts.append(day_alert)

        return alerts

    @classmethod
    def build_report(cls, forecasts: list[DailyForecast]) -> WeatherReport:
        alerts = cls.analyze(forecasts)
        now_str = datetime.now().strftime("%d/%m/%Y às %H:%M")
        return WeatherReport(
            farm_name=CONFIG.farm_name,
            latitude=CONFIG.latitude,
            longitude=CONFIG.longitude,
            forecasts=forecasts,
            alerts=alerts,
            generated_at_str=now_str,
        )

    @staticmethod
    def format_text_message(report: WeatherReport) -> str:
        """Formata o relatório em texto puro para WhatsApp/E-mail simples."""
        lines: list[str] = [
            "🌾 *BOLETIM AGROCLIMÁTICO DIÁRIO* 🌾",
            f"📍 *Local:* {report.farm_name}",
            f"🕒 *Emitido em:* {report.generated_at_str}\n",
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
        ]

        for fc, al in zip(report.forecasts, report.alerts):
            date_fmt = fc.forecast_date.strftime("%d/%m (%A)")
            lines.append(f"\n📅 *Previsão para {date_fmt}:*")
            lines.append(f"  🌡️ Temp: Min {fc.temp_min_c:.1f}°C | Máx {fc.temp_max_c:.1f}°C")
            lines.append(f"  🌧️ Precipitação: {fc.precipitation_sum_mm:.1f} mm (Prob: {fc.rain_probability_pct}%)")
            lines.append(f"  💨 Vento Máx: {fc.wind_speed_max_kmh:.1f} km/h")

            if al.has_alerts:
                lines.append("\n  🚨 *AVISOS AO GERENTE DE CAMPO:*")
                for msg in al.messages:
                    lines.append(f"   • {msg}")
            else:
                lines.append("  ✅ *Condições operacionais favoráveis.*")

        lines.append("\n━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
        lines.append("🤖 _RPA AgroClima - Sistema Automatizado de Decisão de Campo_")
        return "\n".join(lines)
