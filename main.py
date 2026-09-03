"""Script Principal e Orquestrador de Execução do AgroClima 2.0.

Este arquivo é o ponto de entrada (Entrypoint) do robô RPA e rotinas periódicas.
Ele orquestra o fluxo sequencial completo:
1. Valida configurações (.env) e credenciais.
2. Carrega as propriedades rurais monitoradas (multi-fazendas).
3. Coleta os dados climáticos da Open-Meteo para cada fazenda.
4. Executa a análise agronômica de riscos.
5. Verifica se o alerta já foi enviado (deduplicação inteligente anti-spam).
6. Dispara as mensagens nos canais ativados (E-mail, WhatsApp, Telegram).
7. Registra métricas de tempo e logs de auditoria em UTF-8.
"""

from __future__ import annotations

import logging
import sys
import time
from pathlib import Path

# Importação dos módulos do agrimonitor
# pyrefly: ignore [missing-import]
from agrimonitor.alert_store import AlertDeduplicator
# pyrefly: ignore [missing-import]
from agrimonitor.analyzer import AgronomicAnalyzer
# pyrefly: ignore [missing-import]
from agrimonitor.config import CONFIG, AppConfig, ConfigurationError
# pyrefly: ignore [missing-import]
from agrimonitor.models import AlertSeverity, Farm
# pyrefly: ignore [missing-import]
from agrimonitor.notifier import Notifier
# pyrefly: ignore [missing-import]
from agrimonitor.weather_service import WeatherService, WeatherServiceError

# =====================================================================
# Configuração de Logging com Suporte a UTF-8 (compatível com Windows)
# =====================================================================
LOG_DIR = Path("logs")
LOG_DIR.mkdir(exist_ok=True)

# Garante que emojis (🌾, 🌧️, 🚨) não quebrem no console do Windows
stream_handler = logging.StreamHandler(sys.stdout)
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

logging.basicConfig(
    level=getattr(logging, CONFIG.system.log_level, logging.INFO),
    format="%(asctime)s [%(levelname)s] (%(name)s) %(message)s",
    handlers=[
        # Grava o log formatado em arquivo de disco com codificação UTF-8
        logging.FileHandler(LOG_DIR / "rpa_agroclima.log", encoding="utf-8"),
        stream_handler,
    ],
)
logger = logging.getLogger("AgroClima")


# =====================================================================
# Funções do Pipeline
# =====================================================================

def load_monitored_farms(config: AppConfig = CONFIG) -> list[Farm]:
    """Carrega as fazendas ativas para monitoramento.

    A arquitetura está preparada para retornar dezenas de propriedades rurais
    (vindo de um banco de dados ou lista). Atualmente carrega a fazenda padrão do .env.
    """
    primary_farm = Farm(
        id=config.farm.farm_id,
        name=config.farm.farm_name,
        latitude=config.farm.latitude,
        longitude=config.farm.longitude,
        timezone=config.farm.timezone,
        crop=config.farm.crop,
        enabled=True,
    )
    return [primary_farm]


def process_farm(
    farm: Farm,
    weather_service: WeatherService,
    deduplicator: AlertDeduplicator,
    notifier: Notifier,
    config: AppConfig = CONFIG,
) -> bool:
    """Executa o ciclo completo de monitoramento para uma única propriedade rural.

    Retorna True se o processamento foi bem-sucedido ou False em caso de falha.
    """
    logger.info("--- Monitorando Propriedade: %s (ID: %s | Lat: %.4f, Lon: %.4f) ---", farm.name, farm.id, farm.latitude, farm.longitude)

    # 1. Extração dos dados meteorológicos
    try:
        forecasts = weather_service.get_3day_forecast(
            latitude=farm.latitude,
            longitude=farm.longitude,
            timezone=farm.timezone,
        )
    except WeatherServiceError as exc:
        logger.error("Falha meteorológica para fazenda %s: %s", farm.name, exc)
        return False

    # 2. Análise agronômica e construção do boletim
    report = AgronomicAnalyzer.build_report(forecasts, farm=farm, config=config)
    formatted_message = AgronomicAnalyzer.format_text_message(report)

    logger.info("Resumo do Boletim gerado para %s:\n%s", farm.name, formatted_message)

    # 3. Deduplicação de alertas (Prevenção de spam repetido)
    critical_or_warning_alerts = [al for al in report.alerts if al.has_alerts]
    new_alerts = deduplicator.filter_new_alerts(farm.id, critical_or_warning_alerts)

    # Se havia alertas calculados, mas todos já haviam sido notificados hoje, não repete
    if critical_or_warning_alerts and not new_alerts:
        logger.info("Alertas já foram notificados anteriormente para %s. Disparo ignorado para evitar spam.", farm.name)
        return True

    # 4. Disparo de Notificações Multi-Canal
    has_critical = any(al.severity == AlertSeverity.CRITICAL for al in report.alerts)
    has_warning = any(al.severity == AlertSeverity.WARNING for al in report.alerts)

    if has_critical:
        subject_prefix = "🚨 [CRÍTICO - AÇÃO IMEDIATA]"
    elif has_warning:
        subject_prefix = "⚠️ [ATENÇÃO - ALERTA METEOROLÓGICO]"
    else:
        subject_prefix = "🌤️ [INFORMATIVO CLIMÁTICO]"

    subject = f"{subject_prefix} Previsão & Alertas - {farm.name}"

    # Dispara nos canais configurados de forma isolada (falha em um não trava os outros)
    dispatch_results = notifier.dispatch_all(
        message=formatted_message,
        subject=subject,
        report=report,
    )

    logger.info("Resultado das notificações para %s: %s", farm.name, dispatch_results)

    # Atualiza o cache local com os alertas que foram disparados nesta rodada
    if new_alerts:
        deduplicator.mark_alerts_sent(farm.id, new_alerts)

    return True


def run_pipeline() -> int:
    """Orquestrador principal que itera sobre todas as fazendas e mede o tempo de execução."""
    start_time = time.perf_counter()
    logger.info("=== INICIALIZANDO AGROCLIMA 2.0 (MODO: %s) ===", "DRY-RUN (SIMULAÇÃO)" if CONFIG.system.dry_run else "PRODUÇÃO")

    # Valida parâmetros obrigatórios e configurações geográficas
    try:
        CONFIG.validate()
    except ConfigurationError as exc:
        logger.critical("Erro de validação de configuração: %s", exc)
        return 1

    # Carrega fazendas ativas
    farms = [f for f in load_monitored_farms(CONFIG) if f.enabled]
    logger.info("Fazendas ativas carregadas: %d", len(farms))

    # Instancia os componentes de infraestrutura
    weather_service = WeatherService()
    deduplicator = AlertDeduplicator(cache_file=CONFIG.system.alert_cache_file)
    notifier = Notifier(config=CONFIG)

    # Processa cada propriedade de forma independente
    success_count = 0
    for farm in farms:
        ok = process_farm(
            farm=farm,
            weather_service=weather_service,
            deduplicator=deduplicator,
            notifier=notifier,
            config=CONFIG,
        )
        if ok:
            success_count += 1

    duration = time.perf_counter() - start_time
    logger.info(
        "=== AGROCLIMA 2.0 FINALIZADO EM %.2fs: %d/%d PROPRIEDADES PROCESSADAS COM SUCESSO ===",
        duration,
        success_count,
        len(farms),
    )
    # Retorna 0 (sucesso) se todas as fazendas foram processadas corretamente, ou 1 se houve falhas
    return 0 if success_count == len(farms) else 1


def main() -> None:
    """Ponto de entrada de linha de comando (CLI)."""
    exit_code = run_pipeline()
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
