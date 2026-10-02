"""Worker Agendado de Inteligência e Disparos Agroclimáticos (Passo 2).

🚜 ANALOGIA DO ENTREGADOR DE JORNAL DA MANHÃ (EXPLICAÇÃO PARA LEIGOS):
1. O QUE É ESTE ARQUIVO?
   Imagine que você contratou um agrônomo pessoal para acordar todos os dias às 05h30 da manhã,
   olhar as imagens de radar e satélite da sua fazenda, calcular a velocidade do vento e
   deixar um bilhete no seu WhatsApp antes do café da manhã dizendo:
   "Bom dia, seu João! Hoje o vento vai passar de 25 km/h às 10h. Não aplique o veneno na soja hoje!"

2. COMO ELE OPERA NO NOSSO SAAS?
   - Ele é o robô que entrega o verdadeiro valor do plano pago ('Pro' ou 'Enterprise').
   - Roda em segundo plano (como uma tarefa agendada / cron job).
   - Consulta o banco de dados para achar todos os fazendeiros pagantes.
   - Para cada fazenda, consulta a previsão do tempo na Open-Meteo.
   - Passa os dados pelo motor de regras do AgronomicAnalyzer.
   - Se houver alertas operacionais (chuva forte, geada, vento perigoso), envia a mensagem
     formatada diretamente no WhatsApp do produtor!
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
        # Permite injetar um serviço meteorológico específico ou cria um padrão com timeout de 15s
        self.weather_service = weather_service or WeatherService(timeout_seconds=15)

    def execute_digest_cycle(self, db: Session | None = None) -> dict[str, Any]:
        """Varre todas as contas ativas com plano Pro/Enterprise e dispara as notificações.
        
        PASSO A PASSO DA ROTINA:
        1. Abre uma conexão com o banco de dados caso não tenha recebido uma pronta.
        2. Faz um INNER JOIN entre as tabelas 'users' e 'plans'.
        3. Filtra apenas usuários ativos com plano 'pro' ou 'enterprise'.
        4. Para cada fazenda desses usuários, gera a previsão e dispara o WhatsApp.
        5. Devolve um relatório estatístico com quantos fazendeiros e propriedades foram atendidos.
        """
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
            # Seleciona usuários ativos que tenham contratado os planos pagos
            subscribed_users = (
                db.query(User)
                .join(Plan)
                .filter(User.is_active == True, User.plan_id.in_(["pro", "enterprise"]))
                .all()
            )

            logger.info("Iniciando ciclo matinal para %d produtores Pro/Enterprise...", len(subscribed_users))

            # Itera sobre cada cliente da base
            for user in subscribed_users:
                stats["users_processed"] += 1
                # Busca apenas as fazendas ativas (enabled == True) pertencentes a este usuário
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
            # Fecha a conexão do banco de dados com segurança para não travar o pool
            if should_close:
                db.close()

    def _process_farm_alert(self, user: User, farm_entity: FarmEntity) -> None:
        """Gera boletim da fazenda e dispara no WhatsApp ou canal correspondente.
        
        ETAPAS DE PROCESSAMENTO:
        a) Converte o FarmEntity do banco no modelo de domínio imutável Farm.
        b) Consulta a previsão dos próximos 3 dias no Open-Meteo.
        c) Executa os cálculos agronômicos (chuva, vento, calor, frio).
        d) Transforma o boletim em uma mensagem de texto elegante com emojis.
        e) Dispara via WhatsAppNotifier (Meta / Twilio API).
        """
        farm_domain = Farm(
            id=farm_entity.id,
            name=farm_entity.name,
            latitude=farm_entity.latitude,
            longitude=farm_entity.longitude,
            timezone=farm_entity.timezone,
            crop=farm_entity.crop,
            enabled=True,
        )

        # Consulta meteorológica resiliente com cache
        forecasts = self.weather_service.get_3day_forecast(
            latitude=farm_domain.latitude,
            longitude=farm_domain.longitude,
            timezone=farm_domain.timezone,
        )

        # Análise agronômica automatizada
        report = AgronomicAnalyzer.build_report(forecasts, farm=farm_domain, config=CONFIG)
        message_body = AgronomicAnalyzer.format_text_message(report)

        # Destinatário do WhatsApp: telefone do usuário ou o configurado globalmente nas variáveis
        target_phone = user.phone_number or CONFIG.whatsapp.recipient

        logger.info(
            "📱 [ALERTA MATINAL] Disparando boletim da fazenda '%s' para %s (%s)",
            farm_entity.name,
            user.full_name,
            target_phone or user.email,
        )

        # Se WhatsApp estiver configurado com credenciais válidas e não estiver em dry-run,
        # o WhatsAppNotifier faz o disparo real via Twilio/Meta API
        wa_notifier = WhatsAppNotifier(config=CONFIG)
        wa_notifier.send(message_body, subject=f"Alerta AgroClima - {farm_entity.name}")


# Instância global reutilizável
morning_worker = MorningDigestWorker()
