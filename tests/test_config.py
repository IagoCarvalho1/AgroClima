"""Testes unitários para o módulo de configurações (agrimonitor/config.py).

Objetivo deste arquivo de teste:
Garantir que:
1. As configurações padrão sejam carregadas sem erros a partir das variáveis de ambiente.
2. A validação barre latitudes e longitudes fora dos limites geográficos do planeta.
3. Se um canal (E-mail, WhatsApp ou Telegram) for ativado em produção sem credenciais,
   o sistema levante a exceção ConfigurationError para alertar o operador antes de quebrar.
4. No modo DRY_RUN (simulação), o sistema permita rodar mesmo sem credenciais reais preenchidas.
"""

import os
import pytest
from agrimonitor.config import (
    AppConfig,
    ConfigurationError,
    FarmSettings,
    WeatherThresholds,
    EmailSettings,
    WhatsAppSettings,
    TelegramSettings,
    SystemSettings,
)


def test_default_config_loading():
    """Testa se a instância padrão do AppConfig carrega valores válidos sem levantar exceções."""
    config = AppConfig()
    
    # Verifica valores da fazenda padrão
    assert config.farm.farm_name != ""
    assert config.farm.latitude != 0.0
    
    # Verifica se os limiares agronômicos são números positivos
    assert config.thresholds.rain_warning_mm > 0
    assert config.thresholds.wind_warning_kmh > 0
    
    # Valida o funcionamento dos atalhos de retrocompatibilidade (CONFIG.farm_name == CONFIG.farm.farm_name)
    assert config.farm_name == config.farm.farm_name
    assert config.latitude == config.farm.latitude
    assert config.rain_threshold_mm == config.thresholds.rain_warning_mm


def test_invalid_latitude():
    """Testa se latitudes inválidas (fora do intervalo -90 a +90) disparam ConfigurationError."""
    # Latitude 120.0 não existe no globo terrestre
    config = AppConfig(farm=FarmSettings(latitude=120.0, longitude=-47.0))
    with pytest.raises(ConfigurationError, match="Latitude inválida"):
        config.validate()


def test_invalid_longitude():
    """Testa se longitudes inválidas (fora do intervalo -180 a +180) disparam ConfigurationError."""
    # Longitude -200.0 não existe no globo terrestre
    config = AppConfig(farm=FarmSettings(latitude=-15.0, longitude=-200.0))
    with pytest.raises(ConfigurationError, match="Longitude inválida"):
        config.validate()


def test_missing_credentials_when_channel_enabled():
    """Testa se canais ativados sem suas credenciais mínimas disparam ConfigurationError em modo normal."""
    
    # 1. Caso E-mail ativado (EMAIL_ENABLED=True) mas sem usuário/senha SMTP
    config_email = AppConfig(
        email=EmailSettings(enabled=True, smtp_user="", smtp_password="", recipients=[]),
        system=SystemSettings(dry_run=False),
    )
    with pytest.raises(ConfigurationError, match="EMAIL_ENABLED=True requer"):
        config_email.validate()

    # 2. Caso WhatsApp ativado (WHATSAPP_ENABLED=True) mas sem Account SID do Twilio
    config_wa = AppConfig(
        whatsapp=WhatsAppSettings(enabled=True, twilio_sid="", twilio_token=""),
        system=SystemSettings(dry_run=False),
    )
    with pytest.raises(ConfigurationError, match="WHATSAPP_ENABLED=True requer"):
        config_wa.validate()

    # 3. Caso Telegram ativado (TELEGRAM_ENABLED=True) mas sem Token do Bot
    config_tg = AppConfig(
        telegram=TelegramSettings(enabled=True, bot_token=""),
        system=SystemSettings(dry_run=False),
    )
    with pytest.raises(ConfigurationError, match="TELEGRAM_ENABLED=True requer"):
        config_tg.validate()


def test_dry_run_bypasses_missing_channel_credentials():
    """Garante que no modo de simulação (DRY_RUN=True), a ausência de credenciais não barra a execução."""
    config = AppConfig(
        email=EmailSettings(enabled=True, smtp_user="", smtp_password="", recipients=[]),
        system=SystemSettings(dry_run=True), # Modo simulação ativo
    )
    # A validação deve passar sem levantar exceção
    config.validate()
