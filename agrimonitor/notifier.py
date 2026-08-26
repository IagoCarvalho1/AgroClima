"""Módulo de Notificação e Disparo de Alertas."""

from __future__ import annotations

import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import requests

# pyrefly: ignore [missing-import]
from .config import CONFIG
# pyrefly: ignore [missing-import]
from .models import WeatherReport

logger = logging.getLogger(__name__)


class Notifier:
    @staticmethod
    def send_email(subject: str, text_content: str, report: WeatherReport) -> bool:
        """Dispara e-mail via SMTP com tratamento completo."""
        if not CONFIG.email_enabled:
            logger.info("Disparo de e-mail desabilitado nas configurações.")
            return False

        if not (CONFIG.smtp_user and CONFIG.smtp_password and CONFIG.email_recipients):
            logger.warning("Credenciais de e-mail ou destinatários incompletos. E-mail não enviado.")
            return False

        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = CONFIG.smtp_user
        msg["To"] = ", ".join(CONFIG.email_recipients)

        # Montagem do corpo
        msg.attach(MIMEText(text_content, "plain", "utf-8"))

        try:
            logger.info("Conectando ao servidor SMTP %s:%s...", CONFIG.smtp_server, CONFIG.smtp_port)
            with smtplib.SMTP(CONFIG.smtp_server, CONFIG.smtp_port, timeout=20) as server:
                server.ehlo()
                server.starttls()
                server.ehlo()
                server.login(CONFIG.smtp_user, CONFIG.smtp_password)
                server.sendmail(CONFIG.smtp_user, CONFIG.email_recipients, msg.as_string())
            logger.info("E-mail enviado com sucesso para %s.", CONFIG.email_recipients)
            return True
        except Exception as e:
            logger.error("Erro durante o envio de e-mail: %s", e, exc_info=True)
            return False

    @staticmethod
    def send_whatsapp(message: str) -> bool:
        """Dispara mensagem via API do Twilio WhatsApp."""
        if not CONFIG.whatsapp_enabled:
            logger.info("Disparo de WhatsApp desabilitado nas configurações.")
            return False

        if not (CONFIG.twilio_sid and CONFIG.twilio_token and CONFIG.whatsapp_recipient):
            logger.warning("Credenciais Twilio incompletas. WhatsApp não enviado.")
            return False

        try:
            # pyrefly: ignore [missing-import]
            from twilio.rest import Client

            client = Client(CONFIG.twilio_sid, CONFIG.twilio_token)
            sent_msg = client.messages.create(
                body=message,
                from_=f"whatsapp:{CONFIG.twilio_from}",
                to=f"whatsapp:{CONFIG.whatsapp_recipient}",
            )
            logger.info("WhatsApp enviado com sucesso! SID: %s", sent_msg.sid)
            return True
        except Exception as e:
            logger.error("Erro no envio do WhatsApp via Twilio: %s", e, exc_info=True)
            return False

    @staticmethod
    def send_telegram(message: str, parse_mode: str = "Markdown") -> bool:
        """Dispara mensagem para um usuário ou grupo do Telegram via Bot API."""
        if not CONFIG.telegram_enabled:
            logger.info("Disparo de Telegram desabilitado nas configurações.")
            return False

        if not (CONFIG.telegram_bot_token and CONFIG.telegram_chat_id):
            logger.warning("Token do Bot ou Chat ID do Telegram não configurados. Telegram não enviado.")
            return False

        url = f"https://api.telegram.org/bot{CONFIG.telegram_bot_token}/sendMessage"
        payload = {
            "chat_id": CONFIG.telegram_chat_id,
            "text": message,
            "parse_mode": parse_mode,
        }

        try:
            response = requests.post(url, json=payload, timeout=20)
            data = response.json()

            if response.status_code == 200 and data.get("ok"):
                logger.info("Telegram enviado com sucesso para chat %s!", CONFIG.telegram_chat_id)
                return True
            else:
                logger.error(
                    "Falha ao enviar mensagem no Telegram (status %s): %s",
                    response.status_code,
                    data.get("description", response.text),
                )
                return False
        except Exception as e:
            logger.error("Erro no envio de mensagem via Telegram: %s", e, exc_info=True)
            return False
