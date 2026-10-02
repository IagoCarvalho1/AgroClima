"""Módulo de Notificação e Disparo de Alertas Multi-Canal (E-mail, WhatsApp e Telegram).

💡 O QUE É ESTE ARQUIVO? (EXPLICAÇÃO PARA LEIGOS)
Pense neste arquivo como a 'Central Telefônica e Carteiro' do AgroClima.
- Depois que o satélite entregou a previsão e o analisador calculou os riscos de geada ou chuva,
  alguém precisa levar essa mensagem até a mão do fazendeiro.
- Este arquivo sabe falar a língua de 3 canais de comunicação diferentes:
  1. E-mail: Conecta no servidor SMTP seguro com criptografia TLS.
  2. WhatsApp: Conecta na API oficial corporativa da Twilio para enviar mensagens no celular.
  3. Telegram: Conversa diretamente com o bot oficial do Telegram via API HTTP.

🛡️ PRINCÍPIO DE ISOLAMENTO DE FALHAS (RESILIÊNCIA):
Se a operadora do WhatsApp estiver fora do ar ou o Telegram der erro, o sistema NÃO trava!
Ele registra o problema em log e continua a entrega pelos outros canais que estiverem funcionando.

🧪 SUPORTE A DRY-RUN (MODO SEGURO):
Durante testes locais ou de desenvolvimento, o sistema finge que enviou a mensagem e apenas
anota no log. Isso evita que você gaste créditos em dólares da Twilio à toa enquanto desenvolve!
"""

from __future__ import annotations

import logging
import smtplib
from abc import ABC, abstractmethod
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Sequence

import requests

from .config import CONFIG, AppConfig
from .models import WeatherReport

logger = logging.getLogger(__name__)


class NotificationError(Exception):
    """Exceção base para erros ocorridos durante o envio de notificações."""
    pass


# ==============================================================================
# 1. CLASSE BASE DOS CANAIS (O CONTRATO UNIVERSAL)
# ==============================================================================
class BaseNotifier(ABC):
    """Interface padrão: qualquer canal novo (ex: SMS, Discord, Slack)
    só precisa herdar desta classe e implementar a função 'send'."""

    @abstractmethod
    def send(self, message: str, subject: str = "", report: WeatherReport | None = None) -> bool:
        pass


# ==============================================================================
# 2. CANAL 1: E-MAIL CORPORATIVO (SMTP COM TLS)
# ==============================================================================
class EmailNotifier(BaseNotifier):
    """Envia o boletim meteorológico formatado diretamente na caixa de entrada do produtor."""

    def __init__(self, config: AppConfig = CONFIG) -> None:
        self.config = config

    def send(self, message: str, subject: str = "", report: WeatherReport | None = None) -> bool:
        cfg = self.config.email
        # Se estiver desligado no .env, encerra sem dar erro
        if not cfg.enabled:
            logger.info("[E-mail] Notificações por e-mail desabilitadas no arquivo de configuração.")
            return False

        # Modo de simulação: apenas anota no log sem gastar conexão de rede
        if self.config.system.dry_run:
            logger.info("[DRY-RUN] [E-mail] Mensagem simulada com sucesso para: %s | Assunto: %s", cfg.recipients, subject)
            return True

        # Validação preventiva de credenciais
        if not (cfg.smtp_user and cfg.smtp_password and cfg.recipients):
            logger.warning("[E-mail] E-mail remetente ou destinatários vazios. Envio cancelado.")
            return False

        # Montagem da carta digital (padrão MIME Multipart com suporte a caracteres acentuados utf-8)
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject or "Boletim AgroClima"
        msg["From"] = cfg.smtp_user
        msg["To"] = ", ".join(cfg.recipients)
        msg.attach(MIMEText(message, "plain", "utf-8"))

        try:
            logger.info("[E-mail] Conectando ao servidor SMTP %s:%s...", cfg.smtp_server, cfg.smtp_port)
            with smtplib.SMTP(cfg.smtp_server, cfg.smtp_port, timeout=20) as server:
                server.ehlo()
                server.starttls()   # Liga a criptografia TLS para que ninguém intercepte a mensagem
                server.ehlo()
                server.login(cfg.smtp_user, cfg.smtp_password)
                server.sendmail(cfg.smtp_user, cfg.recipients, msg.as_string())
            logger.info("[E-mail] E-mail entregue com sucesso para %s.", cfg.recipients)
            return True
        except Exception as exc:
            logger.error("[E-mail] Falha no disparo via SMTP: %s", exc, exc_info=True)
            return False


# ==============================================================================
# 3. CANAL 2: WHATSAPP (TWILIO BUSINESS API)
# ==============================================================================
class WhatsAppNotifier(BaseNotifier):
    """Envia os alertas matinais no WhatsApp do fazendeiro."""

    def __init__(self, config: AppConfig = CONFIG) -> None:
        self.config = config

    def send(self, message: str, subject: str = "", report: WeatherReport | None = None) -> bool:
        cfg = self.config.whatsapp
        if not cfg.enabled:
            logger.info("[WhatsApp] Notificações por WhatsApp desabilitadas nas configurações.")
            return False

        if self.config.system.dry_run:
            logger.info("[DRY-RUN] [WhatsApp] Alerta simulado com sucesso para o número %s.", cfg.recipient)
            return True

        if not (cfg.twilio_sid and cfg.twilio_token and cfg.recipient):
            logger.warning("[WhatsApp] Credenciais da Twilio incompletas. Envio ignorado.")
            return False

        try:
            from twilio.rest import Client

            client = Client(cfg.twilio_sid, cfg.twilio_token)
            # A API da Twilio exige o prefixo 'whatsapp:' no número de telefone
            sent_msg = client.messages.create(
                body=message,
                from_=f"whatsapp:{cfg.twilio_from}",
                to=f"whatsapp:{cfg.recipient}",
            )
            logger.info("[WhatsApp] Mensagem entregue com sucesso! Código SID: %s", sent_msg.sid)
            return True
        except Exception as exc:
            logger.error("[WhatsApp] Falha no envio pelo WhatsApp Twilio: %s", exc, exc_info=True)
            return False


# ==============================================================================
# 4. CANAL 3: TELEGRAM BOT (HTTP API)
# ==============================================================================
class TelegramNotifier(BaseNotifier):
    """Envia o boletim para um grupo ou canal privado no Telegram usando um Bot oficial."""

    def __init__(self, config: AppConfig = CONFIG) -> None:
        self.config = config

    def send(self, message: str, subject: str = "", report: WeatherReport | None = None, parse_mode: str = "Markdown") -> bool:
        cfg = self.config.telegram
        if not cfg.enabled:
            logger.info("[Telegram] Notificações do Telegram desabilitadas nas configurações.")
            return False

        if self.config.system.dry_run:
            logger.info("[DRY-RUN] [Telegram] Mensagem simulada com sucesso para o chat %s.", cfg.chat_id)
            return True

        if not (cfg.bot_token and cfg.chat_id):
            logger.warning("[Telegram] Token do Bot ou Chat ID não preenchidos. Envio ignorado.")
            return False

        # Endpoint público oficial de envio de mensagens do Telegram
        url = f"https://api.telegram.org/bot{cfg.bot_token}/sendMessage"
        payload = {
            "chat_id": cfg.chat_id,
            "text": message,
            "parse_mode": parse_mode,
        }

        try:
            response = requests.post(url, json=payload, timeout=20)
            data = response.json()

            # O Telegram retorna status 200 e 'ok': True quando o bot entrega o texto
            if response.status_code == 200 and data.get("ok"):
                logger.info("[Telegram] Mensagem entregue com sucesso para o chat %s!", cfg.chat_id)
                return True
            else:
                logger.error(
                    "[Telegram] Falha ao enviar para o Telegram (status %s): %s",
                    response.status_code,
                    data.get("description", response.text),
                )
                return False
        except Exception as exc:
            logger.error("[Telegram] Erro de rede ao comunicar com o Telegram: %s", exc, exc_info=True)
            return False


# ==============================================================================
# 5. A FACHADA GERENCIAL (Notifier)
# ==============================================================================
class Notifier:
    """Gerente central que dispara mensagens para todos os canais ativos em uma única chamada."""

    def __init__(
        self,
        channels: Sequence[BaseNotifier] | None = None,
        config: AppConfig = CONFIG,
    ) -> None:
        self.config = config
        self.channels: list[BaseNotifier] = (
            list(channels)
            if channels is not None
            else [
                EmailNotifier(config=config),
                WhatsAppNotifier(config=config),
                TelegramNotifier(config=config),
            ]
        )

    def dispatch_all(self, message: str, subject: str = "", report: WeatherReport | None = None) -> dict[str, bool]:
        """Dispara a mesma mensagem para todos os canais ativos de forma independente.

        Retorna o relatório de entrega:
        exemplo: {'EmailNotifier': True, 'WhatsAppNotifier': True, 'TelegramNotifier': False}
        """
        results: dict[str, bool] = {}
        for channel in self.channels:
            channel_name = channel.__class__.__name__
            try:
                success = channel.send(message=message, subject=subject, report=report)
                results[channel_name] = success
            except Exception as exc:
                logger.error("Falha inesperada no canal %s: %s", channel_name, exc, exc_info=True)
                results[channel_name] = False
        return results

    # Atalhos rápidos de conveniência
    @staticmethod
    def send_email(subject: str, text_content: str, report: WeatherReport | None = None) -> bool:
        return EmailNotifier().send(message=text_content, subject=subject, report=report)

    @staticmethod
    def send_whatsapp(message: str) -> bool:
        return WhatsAppNotifier().send(message=message)

    @staticmethod
    def send_telegram(message: str, parse_mode: str = "Markdown") -> bool:
        return TelegramNotifier().send(message=message, parse_mode=parse_mode)
