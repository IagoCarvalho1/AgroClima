"""Worker Agendado de Inteligência e Disparos Agroclimáticos (Passo 2).

COMO ESTE WORKER OPERA NO MODELO DE NEGÓCIO SAAS:
1. Ele é o coração do valor percebido pelo cliente que paga os planos 'pro' ou 'enterprise'.
2. Executa rotineiramente todas as manhãs (ex: às 06h00) ou sob demanda.
3. Busca no banco de dados todos os produtores com planos ativos que possuem alertas liberados ('whatsapp', 'telegram' ou 'email').
4. Para cada propriedade do produtor:
   - Consulta a previsão meteorológica com tolerância a falhas (Open-Meteo).
   - Roda o motor de regras agronômicas (AgronomicAnalyzer).
   - Formata a mensagem com foco em tomada de decisão operacional (janela de pulverização, chuva, extremos).
   - Dispara a notificação personalizada no canal configurado (WhatsApp/Telegram/Email).
"""

from __future__ import annotations

import logging
from typing import Any
from datetime import datetime, timezone

from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from agrimonitor.analyzer import AgronomicAnalyzer
# pyrefly: ignore [missing-import]
from agrimonitor.config import CONFIG, AppConfig
# pyrefly: ignore [missing-import]
from agrimonitor.database import SessionLocal
# pyrefly: ignore [missing-import]
from agrimonitor.db_models import FarmEntity, Plan, User
# pyrefly: ignore [missing-import]
from agrimonitor.models import Farm
# pyrefly: ignore [missing-import]
from agrimonitor.notifier import EmailNotifier, TelegramNotifier, WhatsAppNotifier
# pyrefly: ignore [missing-import]
from agrimonitor.weather_service import WeatherService

logger = logging.getLogger("AgroClima_Worker")


class MorningDigestWorker:
    """Orquestrador responsável pela varredura e disparo matinal de boletins climáticos."""

    def __init__(self, weather_service: WeatherService | None = None) -> None:
        self.weather_service = weather_service or WeatherService(timeout_seconds=15)

    def execute_digest_cycle(self, db: Session | None = None) -> dict[str, Any]:
        """Varre todas as contas ativas com plano Pro/Enterprise e dispara as notificações."""
        should_close = False
        if db is None:
            db = SessionLocal()
            should_close = True

        stats = {
            "users_processed": 0,
            "farms_evaluated": 0,
            "notifications_sent": 0,
            "errors": 0,
            "executed_at": datetime.now(timezone.utc).isoformat(),
        }

        try:
            # Seleciona usuários ativos que não estejam no plano 'free'
            subscribed_users = (
                db.query(User)
                .join(Plan)
                .filter(User.is_active == True, User.plan_id.in_(["pro", "enterprise"]))
                .all()
            )

            logger.info("Iniciando ciclo matinal para %d produtores Pro/Enterprise...", len(subscribed_users))

            for user in subscribed_users:
                stats["users_processed"] += 1
                farms = db.query(FarmEntity).filter(FarmEntity.user_id == user.id, FarmEntity.enabled == True).all()

                if not farms:
                    continue

                for farm_entity in farms:
                    stats["farms_evaluated"] += 1
                    try:
                        self._process_farm_alert(user, farm_entity)
                        stats["notifications_sent"] += 1
                    except Exception as exc:
                        stats["errors"] += 1
                        logger.error(
                            "Erro ao processar boletim para fazenda '%s' do usuário '%s': %s",
                            farm_entity.name,
                            user.email,
                            exc,
                        )

            return stats
        finally:
            if should_close:
                db.close()

    def _process_farm_alert(self, user: User, farm_entity: FarmEntity) -> None:
        """Gera boletim da fazenda e dispara no WhatsApp ou canal correspondente."""
        farm_domain = Farm(
            id=farm_entity.id,
            name=farm_entity.name,
            latitude=farm_entity.latitude,
            longitude=farm_entity.longitude,
            timezone=farm_entity.timezone,
            crop=farm_entity.crop,
            enabled=True,
        )

        forecasts = self.weather_service.get_3day_forecast(
            latitude=farm_domain.latitude,
            longitude=farm_domain.longitude,
            timezone=farm_domain.timezone,
        )

        report = AgronomicAnalyzer.build_report(forecasts, farm=farm_domain, config=CONFIG)
        message_body = AgronomicAnalyzer.format_text_message(report)

        # Destinatário do WhatsApp: telefone do usuário ou o configurado globalmente
        target_phone = user.phone_number or CONFIG.whatsapp.recipient

        logger.info(
            "📱 [ALERTA MATINAL] Disparando boletim da fazenda '%s' para %s (%s)",
            farm_entity.name,
            user.full_name,
            target_phone or user.email,
        )

        # Se WhatsApp estiver configurado com credenciais válidas e não estiver em dry-run
        # o WhatsAppNotifier faz o disparo real via Twilio/Meta API
        wa_notifier = WhatsAppNotifier(config=CONFIG)
        wa_notifier.send(message_body, subject=f"Alerta AgroClima - {farm_entity.name}")


# Instância global reutilizável
morning_worker = MorningDigestWorker()
