"""Script Principal do Robô de Monitoramento Agroclimático."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

# pyrefly: ignore [missing-import]
from agrimonitor.config import CONFIG
# pyrefly: ignore [missing-import]
from agrimonitor.weather_service import WeatherService
# pyrefly: ignore [missing-import]
from agrimonitor.analyzer import AgronomicAnalyzer
# pyrefly: ignore [missing-import]
from agrimonitor.notifier import Notifier

# Configuração de Logging com suporte a UTF-8 no Windows
LOG_DIR = Path("logs")
LOG_DIR.mkdir(exist_ok=True)

stream_handler = logging.StreamHandler(sys.stdout)
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] (%(name)s) %(message)s",
    handlers=[
        logging.FileHandler(LOG_DIR / "rpa_agroclima.log", encoding="utf-8"),
        stream_handler,
    ],
)
logger = logging.getLogger("RPA_AgroClima")


def run_pipeline() -> int:
    """Executa o ciclo completo de RPA: Extração -> Análise -> Notificação."""
    logger.info("=== INICIALIZANDO MONITORAMENTO AGROCLIMÁTICO DIÁRIO ===")

    try:
        # 1. Extração dos dados
        weather_service = WeatherService()
        forecasts = weather_service.get_3day_forecast(CONFIG.latitude, CONFIG.longitude)

        # 2. Análise e geração do boletim
        report = AgronomicAnalyzer.build_report(forecasts)
        formatted_message = AgronomicAnalyzer.format_text_message(report)

        logger.info("\n--- RESUMO DO BOLETIM GERADO ---\n%s\n", formatted_message)

        # 3. Disparo de Notificações
        has_critical_alerts = any(al.has_alerts for al in report.alerts)
        subject_prefix = "🚨 [ATENÇÃO - ALERTA CRÍTICO]" if has_critical_alerts else "🌤️ [INFORMATIVO]"
        subject = f"{subject_prefix} Previsão do Tempo & Alertas - {CONFIG.farm_name}"

        # Envio E-mail
        Notifier.send_email(subject, formatted_message, report)

        # Envio WhatsApp
        Notifier.send_whatsapp(formatted_message)

        # Envio Telegram
        Notifier.send_telegram(formatted_message)

        logger.info("=== PROCESSO RPA FINALIZADO COM SUCESSO ===")
        return 0

    except Exception as exc:
        logger.critical("EXECUÇÃO DO RPA FALHOU: %s", exc, exc_info=True)
        return 1


if __name__ == "__main__":
    sys.exit(run_pipeline())
