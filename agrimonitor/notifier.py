"""Módulo de Notificação e Disparo de Alertas Multi-Canal com suporte a Dry-Run.

Este módulo gerencia o envio das previsões e alertas para diferentes plataformas:
- E-mail via SMTP (com autenticação e TLS)
- WhatsApp via Twilio API
- Telegram via Telegram Bot API

Princípios Arquiteturais:
1. BaseNotifier: Interface comum para todos os canais de disparo.
2. Isolamento de Falhas: Se um canal falhar (ex: Telegram sem internet),
   os demais canais (E-mail e WhatsApp) continuam enviando normalmente.
3. Suporte a DRY-RUN: Quando ativado, simula o disparo em log sem gastar mensagens reais.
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


# =====================================================================
# Interface Base de Notificadores
# =====================================================================

class BaseNotifier(ABC):
    """Classe base abstrata para qualquer canal de notificação."""

    @abstractmethod
    def send(self, message: str, subject: str = "", report: WeatherReport | None = None) -> bool:
        """Envia mensagem pelo canal específico. Retorna True em caso de sucesso e False em falha."""
        pass


# =====================================================================
# Implementações dos Canais de Envio
# =====================================================================

class EmailNotifier(BaseNotifier):
    """Canal de notificação por E-mail utilizando protocolo SMTP e TLS."""

    def __init__(self, config: AppConfig = CONFIG) -> None:
        self.config = config

    def send(self, message: str, subject: str = "", report: WeatherReport | None = None) -> bool:
        cfg = self.config.email
        # Se o canal estiver desativado no .env, encerra silenciosamente
        if not cfg.enabled:
            logger.info("[E-mail] Notificações desabilitadas nas configurações.")
            return False

        # Modo de simulação (Dry-run): Apenas registra o log sem conectar ao SMTP
        if self.config.system.dry_run:
            logger.info("[DRY-RUN] [E-mail] Mensagem simulada com sucesso para: %s | Assunto: %s", cfg.recipients, subject)
            return True

        # Validação de credenciais preenchidas
        if not (cfg.smtp_user and cfg.smtp_password and cfg.recipients):
            logger.warning("[E-mail] Credenciais ou destinatários incompletos. Disparo ignorado.")
            return False

        # Montagem do e-mail com cabeçalhos MIME padrão
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject or "Boletim AgroClima"
        msg["From"] = cfg.smtp_user
        msg["To"] = ", ".join(cfg.recipients)
        msg.attach(MIMEText(message, "plain", "utf-8"))

        try:
            logger.info("[E-mail] Conectando ao servidor SMTP %s:%s...", cfg.smtp_server, cfg.smtp_port)
            with smtplib.SMTP(cfg.smtp_server, cfg.smtp_port, timeout=20) as server:
                server.ehlo()
                server.starttls()   # Inicia criptografia TLS segura
                server.ehlo()
                server.login(cfg.smtp_user, cfg.smtp_password)
                server.sendmail(cfg.smtp_user, cfg.recipients, msg.as_string())
            logger.info("[E-mail] Disparado com sucesso para %s.", cfg.recipients)
            return True
        except Exception as exc:
            logger.error("[E-mail] Falha no disparo via SMTP: %s", exc, exc_info=True)
            return False


class WhatsAppNotifier(BaseNotifier):
    """Canal de envio para WhatsApp utilizando a API oficial da Twilio."""

    def __init__(self, config: AppConfig = CONFIG) -> None:
        self.config = config

    def send(self, message: str, subject: str = "", report: WeatherReport | None = None) -> bool:
        cfg = self.config.whatsapp
        if not cfg.enabled:
            logger.info("[WhatsApp] Notificações desabilitadas nas configurações.")
            return False

        if self.config.system.dry_run:
            logger.info("[DRY-RUN] [WhatsApp] Mensagem simulada para %s.", cfg.recipient)
            return True

        if not (cfg.twilio_sid and cfg.twilio_token and cfg.recipient):
            logger.warning("[WhatsApp] Credenciais Twilio incompletas. Disparo ignorado.")
            return False

        try:
            from twilio.rest import Client

            client = Client(cfg.twilio_sid, cfg.twilio_token)
            # Envia a mensagem com prefixo padrão da Twilio 'whatsapp:'
            sent_msg = client.messages.create(
                body=message,
                from_=f"whatsapp:{cfg.twilio_from}",
                to=f"whatsapp:{cfg.recipient}",
            )
            logger.info("[WhatsApp] Mensagem enviada com sucesso! SID: %s", sent_msg.sid)
            return True
        except Exception as exc:
            logger.error("[WhatsApp] Falha no disparo via Twilio: %s", exc, exc_info=True)
            return False


class TelegramNotifier(BaseNotifier):
    """Canal de envio de mensagens para o Telegram via Bot HTTP API."""

    def __init__(self, config: AppConfig = CONFIG) -> None:
        self.config = config

    def send(self, message: str, subject: str = "", report: WeatherReport | None = None, parse_mode: str = "Markdown") -> bool:
        cfg = self.config.telegram
        if not cfg.enabled:
            logger.info("[Telegram] Notificações desabilitadas nas configurações.")
            return False

        if self.config.system.dry_run:
            logger.info("[DRY-RUN] [Telegram] Mensagem simulada para chat %s.", cfg.chat_id)
            return True

        if not (cfg.bot_token and cfg.chat_id):
            logger.warning("[Telegram] Token do Bot ou Chat ID não configurados. Disparo ignorado.")
            return False

        # Endpoint oficial de envio de mensagens do Telegram Bot API
        url = f"https://api.telegram.org/bot{cfg.bot_token}/sendMessage"
        payload = {
            "chat_id": cfg.chat_id,
            "text": message,
            "parse_mode": parse_mode,
        }

        try:
            response = requests.post(url, json=payload, timeout=20)
            data = response.json()

            # O Telegram retorna status 200 e campo 'ok': True quando a mensagem é entregue
            if response.status_code == 200 and data.get("ok"):
                logger.info("[Telegram] Mensagem enviada com sucesso para o chat %s!", cfg.chat_id)
                return True
            else:
                logger.error(
                    "[Telegram] Falha ao enviar mensagem (status %s): %s",
                    response.status_code,
                    data.get("description", response.text),
                )
                return False
        except Exception as exc:
            logger.error("[Telegram] Erro no envio via Telegram: %s", exc, exc_info=True)
            return False


# =====================================================================
# Fachada Notifier (Agregador de Canais)
# =====================================================================

class Notifier:
    """Gerenciador central de notificações.

    Agrega todos os canais configurados e os executa de forma independente.
    """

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
        """Dispara a mensagem para todos os canais com isolamento total de exceções.

        Retorna um dicionário com o resultado de cada canal:
        ex: {'EmailNotifier': False, 'WhatsAppNotifier': False, 'TelegramNotifier': True}
        """
        results: dict[str, bool] = {}
        for channel in self.channels:
            channel_name = channel.__class__.__name__
            try:
                success = channel.send(message=message, subject=subject, report=report)
                results[channel_name] = success
            except Exception as exc:
                # Registra o erro detalhado e prossegue para os demais canais
                logger.error("Exceção inesperada no canal %s: %s", channel_name, exc, exc_info=True)
                results[channel_name] = False
        return results

    # Métodos estáticos de conveniência retrocompatíveis
    @staticmethod
    def send_email(subject: str, text_content: str, report: WeatherReport | None = None) -> bool:
        return EmailNotifier().send(message=text_content, subject=subject, report=report)

    @staticmethod
    def send_whatsapp(message: str) -> bool:
        return WhatsAppNotifier().send(message=message)

    @staticmethod
    def send_telegram(message: str, parse_mode: str = "Markdown") -> bool:
        return TelegramNotifier().send(message=message, parse_mode=parse_mode)
