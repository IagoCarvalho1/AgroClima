"""Gerenciador central de configurações e variáveis de ambiente."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
# pyrefly: ignore [missing-import]
from dotenv import load_dotenv

# Carrega arquivo .env se presente
load_dotenv()


def _get_default_recipients() -> list[str]:
    raw = os.getenv("EMAIL_RECIPIENTS", "")
    return [email.strip() for email in raw.split(",") if email.strip()]


@dataclass(frozen=True)
class AppConfig:
    # Parâmetros de Localização
    farm_name: str = os.getenv("FARM_NAME", "Fazenda PAD-DF (Brasília)")
    latitude: float = float(os.getenv("LATITUDE", "-15.9862"))
    longitude: float = float(os.getenv("LONGITUDE", "-47.4326"))

    # Regras de Negócio Agro (Limiares)
    rain_threshold_mm: float = float(os.getenv("RAIN_THRESHOLD_MM", "30.0"))
    wind_threshold_kmh: float = float(os.getenv("WIND_THRESHOLD_KMH", "20.0"))

    # Configuração de E-mail
    email_enabled: bool = os.getenv("EMAIL_ENABLED", "False").lower() in ("true", "1", "yes")
    smtp_server: str = os.getenv("SMTP_SERVER", "smtp.gmail.com")
    smtp_port: int = int(os.getenv("SMTP_PORT", "587"))
    smtp_user: str = os.getenv("SMTP_USER", "")
    smtp_password: str = os.getenv("SMTP_PASSWORD", "")
    email_recipients: list[str] = field(default_factory=_get_default_recipients)

    # Configuração de WhatsApp (Twilio)
    whatsapp_enabled: bool = os.getenv("WHATSAPP_ENABLED", "False").lower() in ("true", "1", "yes")
    twilio_sid: str = os.getenv("TWILIO_ACCOUNT_SID", "")
    twilio_token: str = os.getenv("TWILIO_AUTH_TOKEN", "")
    twilio_from: str = os.getenv("TWILIO_WHATSAPP_FROM", "")
    whatsapp_recipient: str = os.getenv("WHATSAPP_RECIPIENT", "")

    # Configuração de Telegram
    telegram_enabled: bool = os.getenv("TELEGRAM_ENABLED", "False").lower() in ("true", "1", "yes")
    telegram_bot_token: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
    telegram_chat_id: str = os.getenv("TELEGRAM_CHAT_ID", "")


CONFIG = AppConfig()
