"""Ponto de entrada do pacote agrimonitor.

Este arquivo __init__.py transforma a pasta 'agrimonitor' em um pacote Python oficial.
Ele tem duas funções principais:
1. Exportar de forma limpa e centralizada as principais classes, funções e modelos
   para que qualquer script (como main.py, web_api.py ou a suíte de testes) possa importar
   diretamente com:
       from agrimonitor import WeatherService, AgronomicAnalyzer, Farm, CONFIG
2. Definir a constante __version__ para controle semântico de versão do sistema.
"""

from __future__ import annotations

# Importação dos modelos de dados (DataClasses e Enums)
from agrimonitor.models import (
    AlertSeverity,     # Enumeração dos níveis de severidade (INFO, ATENÇÃO, CRÍTICO)
    DailyForecast,     # Dataclass que guarda a previsão de um dia (chuva, vento, temperaturas)
    AgronomicAlert,    # Dataclass que guarda o resultado da avaliação com mensagens e fingerprint
    WeatherReport,     # Relatório consolidado unindo dados da fazenda, previsões e alertas
    Farm,              # Dataclass que representa uma propriedade rural (ID, nome, coordenadas)
)

# Importação dos gerenciadores de configuração
from agrimonitor.config import (
    CONFIG,              # Instância singleton global pronta para uso com valores do .env
    AppConfig,           # Classe estruturada com todas as seções de configuração
    ConfigurationError,  # Exceção disparada caso falte alguma variável essencial
)

# Importação do cliente HTTP da API meteorológica e suas exceções de domínio
from agrimonitor.weather_service import (
    WeatherService,                 # Classe responsável por consultar a Open-Meteo
    WeatherServiceError,            # Exceção base de falha meteorológica
    WeatherServiceConnectionError,  # Exceção para queda de rede ou timeout
    WeatherServicePayloadError,     # Exceção para JSON inválido ou inesperado
)

# Importação do motor de análise agronômica e regras individuais (Pattern Strategy)
from agrimonitor.analyzer import (
    AgronomicAnalyzer,       # Analisador que executa o conjunto de regras sobre as previsões
    AgronomicRule,           # Interface abstrata base para criação de novas regras
    RainRule,                # Regra que avalia chuva acumulada e risco à trafegabilidade de máquinas
    WindRule,                # Regra que avalia rajadas de vento e risco de deriva em pulverizações
    TemperatureRule,         # Regra que avalia extremos de frio (geada) ou calor (estresse térmico)
    AgronomicAnalysisError,  # Exceção para falhas durante a execução das regras
)

# Importação dos canais de notificação e alertas
from agrimonitor.notifier import (
    Notifier,            # Fachada agregadora que dispara em todos os canais de forma isolada
    BaseNotifier,        # Interface base abstrata para novos canais de notificação
    EmailNotifier,       # Notificador via E-mail (servidor SMTP com TLS)
    WhatsAppNotifier,    # Notificador via WhatsApp (API oficial Twilio)
    TelegramNotifier,    # Notificador via Telegram Bot API
    NotificationError,   # Exceção para erros de envio
)

# Importação do mecanismo de persistência e deduplicação anti-spam
from agrimonitor.alert_store import (
    AlertDeduplicator,   # Gerenciador que salva e compara hashes dos alertas em JSON local
)

# Lista pública explícita de símbolos exportados pelo pacote quando usado 'from agrimonitor import *'
__all__ = [
    # Modelos de Dados
    "AlertSeverity",
    "DailyForecast",
    "AgronomicAlert",
    "WeatherReport",
    "Farm",
    # Configuração
    "CONFIG",
    "AppConfig",
    "ConfigurationError",
    # Serviço Meteorológico
    "WeatherService",
    "WeatherServiceError",
    "WeatherServiceConnectionError",
    "WeatherServicePayloadError",
    # Motor de Regras Agronômicas
    "AgronomicAnalyzer",
    "AgronomicRule",
    "RainRule",
    "WindRule",
    "TemperatureRule",
    "AgronomicAnalysisError",
    # Notificadores
    "Notifier",
    "BaseNotifier",
    "EmailNotifier",
    "WhatsAppNotifier",
    "TelegramNotifier",
    "NotificationError",
    # Deduplicação de Alertas
    "AlertDeduplicator",
]

# Versão atual da aplicação (AgroClima 2.0 Pro)
__version__ = "2.0.0"
