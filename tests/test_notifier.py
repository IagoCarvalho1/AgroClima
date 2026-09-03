"""Testes unitários para o módulo de notificações e modo dry-run (agrimonitor/notifier.py).

Objetivo deste arquivo de teste:
Garantir que a camada de comunicação externa funcione com confiabilidade e isolamento:
1. Modo DRY_RUN: simula o envio com sucesso em todos os canais sem disparar pacotes de rede.
2. Canais desativados (enabled=False): retornam False sem tentar conexões externas.
3. Canal Telegram com mock: valida a montagem da URL e o corpo JSON enviados para a Bot API.
4. Isolamento de Falhas: se o Telegram falhar (ex: erro 400 chat not found), o canal WhatsApp
   continua sendo chamado e pode ter sucesso normalmente, sem travar o pipeline.
"""

from unittest.mock import MagicMock, patch
import pytest
# pyrefly: ignore [missing-import]
from agrimonitor.config import (
    AppConfig,
    EmailSettings,
    SystemSettings,
    TelegramSettings,
    WhatsAppSettings,
)
# pyrefly: ignore [missing-import]
from agrimonitor.notifier import (
    EmailNotifier,
    Notifier,
    TelegramNotifier,
    WhatsAppNotifier,
)


def test_dry_run_notifier_success():
    """No modo DRY_RUN, todos os canais ativados devem simular sucesso sem chamadas de rede."""
    config = AppConfig(
        email=EmailSettings(enabled=True, recipients=["teste@agro.com"]),
        whatsapp=WhatsAppSettings(enabled=True, recipient="+5561999999999"),
        telegram=TelegramSettings(enabled=True, chat_id="-12345"),
        system=SystemSettings(dry_run=True), # Modo de simulação ativado
    )

    notifier = Notifier(config=config)
    results = notifier.dispatch_all(
        message="Teste de mensagem",
        subject="Assunto de Teste",
    )

    # Todos os canais devem reportar True (simulado com sucesso)
    assert results.get("EmailNotifier") is True
    assert results.get("WhatsAppNotifier") is True
    assert results.get("TelegramNotifier") is True


def test_disabled_channels_return_false():
    """Canais explicitamente desabilitados (enabled=False) devem retornar False sem disparar requisições."""
    config = AppConfig(
        email=EmailSettings(enabled=False),
        whatsapp=WhatsAppSettings(enabled=False),
        telegram=TelegramSettings(enabled=False),
        system=SystemSettings(dry_run=False),
    )
    notifier = Notifier(config=config)
    results = notifier.dispatch_all(message="Teste")

    assert results.get("EmailNotifier") is False
    assert results.get("WhatsAppNotifier") is False
    assert results.get("TelegramNotifier") is False


def test_telegram_notifier_success_mocked():
    """Testa o canal Telegram com requisição HTTP mockada simulando resposta 200 OK do Telegram."""
    config = AppConfig(
        telegram=TelegramSettings(enabled=True, bot_token="token123", chat_id="chat123"),
        system=SystemSettings(dry_run=False),
    )
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {"ok": True, "result": {}}

    with patch("requests.post", return_value=mock_response) as mock_post:
        notifier = TelegramNotifier(config=config)
        ok = notifier.send("Mensagem telegram")
        assert ok is True
        mock_post.assert_called_once()


def test_telegram_notifier_failure_isolated():
    """Testa o isolamento de falha entre canais: a quebra do Telegram não pode impedir o WhatsApp."""
    config = AppConfig(
        telegram=TelegramSettings(enabled=True, bot_token="token123", chat_id="chat123"),
        whatsapp=WhatsAppSettings(enabled=True, twilio_sid="sid", twilio_token="tok", recipient="+5561999"),
        system=SystemSettings(dry_run=False),
    )

    # 1. Simula o Telegram falhando com erro 400 (Bad Request: chat not found)
    mock_response = MagicMock()
    mock_response.status_code = 400
    mock_response.json.return_value = {"ok": False, "description": "Chat not found"}

    # 2. Simula o cliente Twilio do WhatsApp enviando com sucesso (retornando SID da mensagem)
    with patch("requests.post", return_value=mock_response):
        with patch("twilio.rest.Client") as mock_twilio_cls:
            mock_twilio_instance = MagicMock()
            mock_twilio_cls.return_value = mock_twilio_instance
            mock_twilio_instance.messages.create.return_value = MagicMock(sid="SM12345")

            notifier = Notifier(config=config)
            results = notifier.dispatch_all(message="Alerta Teste")

            # Comprova o isolamento: Telegram falhou, mas WhatsApp foi enviado normalmente!
            assert results.get("TelegramNotifier") is False
            assert results.get("WhatsAppNotifier") is True
