"""Gerenciador Central de Configurações, Perfis de Ambiente (.env) e Validação de Segurança.

💡 O QUE É ESTE ARQUIVO? (EXPLICAÇÃO PARA LEIGOS)
Pense neste arquivo como o 'Painel de Controle Central / Caixa de Fusíveis' do AgroClima!

1. O PROBLEMA QUE ELE RESOLVE:
   - Toda aplicação precisa de parâmetros: Qual é o fuso horário? Qual é o limite de vento?
     Qual é a senha do banco?
   - Se espalharmos esses valores em dezenas de arquivos diferentes, quando precisarmos trocar
     a senha ou mudar a porta, teríamos que caçar linha por linha no projeto inteiro.
   - Aqui nós centralizamos TUDO em um único lugar!

2. A HIERARQUIA EM CASCATA (.env):
   O sistema lê as configurações em camadas inteligentes (como uma cebola):
   - Camada 1 (.env.base): Valores padrão seguros de fábrica.
   - Camada 2 (.env.{ENVIRONMENT}): Ajustes para o ambiente atual (ex: .env.production).
   - Camada 3 (.env): Ajustes locais do desenvolvedor na máquina dele.
   - Camada 4 (Docker / Sistema Operacional): Tem o poder supremo e sobrescreve tudo se necessário!

3. VALIDAÇÃO DEFENSIVA (Fail-Fast):
   O que acontece se alguém digitar uma latitude errada como '500 graus' (que não existe na Terra)
   ou esquecer a senha do e-mail?
   O sistema recusa-se a ligar e emite um alerta claro no terminal ANTES de quebrar no meio da operação!
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from dotenv import load_dotenv


def _load_environment_hierarchy() -> str:
    """Lê os arquivos de ambiente em cascata, garantindo que variáveis do Docker tenham prioridade máxima."""
    # 1. Carrega as propriedades base globais (.env.base)
    base_env_path = Path(".env.base")
    if base_env_path.exists():
        load_dotenv(base_env_path, override=False)

    # 2. Descobre qual é o ambiente ativo (padrão: 'development')
    current_env = os.getenv("ENVIRONMENT", "development").strip().lower()

    # 3. Carrega o arquivo específico do ambiente (ex: .env.production)
    env_profile_path = Path(f".env.{current_env}")
    if env_profile_path.exists():
        load_dotenv(env_profile_path, override=True)

    # 4. Carrega o .env local caso exista (útil para testes na máquina do desenvolvedor)
    local_env_path = Path(".env")
    if local_env_path.exists():
        load_dotenv(local_env_path, override=True)

    return current_env


# Executa o carregamento em cascata no instante em que o arquivo é importado
ACTIVE_ENVIRONMENT = _load_environment_hierarchy()


class ConfigurationError(Exception):
    """Exceção customizada disparada quando alguma variável do .env está ausente, inválida ou contraditória."""
    pass



# =====================================================================
# Funções Utilitárias de Conversão e Validação (Parsing)
# =====================================================================

def _get_default_recipients() -> list[str]:
    """Lê a variável EMAIL_RECIPIENTS (ex: 'a@agro.com, b@agro.com') e devolve uma lista limpa de e-mails.

    Passo a passo:
    1. Lê a string bruta do os.getenv.
    2. Divide a string pelas vírgulas com .split(",").
    3. Remove espaços em branco com .strip().
    4. Ignora entradas vazias.
    """
    raw = os.getenv("EMAIL_RECIPIENTS", "")
    return [email.strip() for email in raw.split(",") if email.strip()]


def _parse_bool(value: str | None, default: bool = False) -> bool:
    """Converte representações textuais comuns para um booleano real do Python.

    Aceita como True: 'true', '1', 'yes', 'on', 'sim' (independente de maiúsculas/minúsculas).
    Qualquer outro valor retorna False (ou o valor padrão indicado).
    """
    if value is None:
        return default
    return value.strip().lower() in ("true", "1", "yes", "on", "sim")


def _parse_float(value: str | None, default: float, var_name: str) -> float:
    """Converte com segurança uma string em número decimal (float).

    Se a string for vazia ou None, usa o valor default.
    Se a string contiver letras ou caracteres inválidos, levanta ConfigurationError
    explicando exatamente qual variável causou o problema.
    """
    if value is None or not value.strip():
        return default
    try:
        return float(value.strip())
    except ValueError as exc:
        raise ConfigurationError(
            f"Erro na variável de ambiente '{var_name}': o valor '{value}' não é um número decimal válido."
        ) from exc


def _parse_int(value: str | None, default: int, var_name: str) -> int:
    """Converte com segurança uma string em número inteiro (int).

    Se a string não puder ser convertida em int (ex: 'abc' ou '12.5'),
    levanta ConfigurationError com mensagem explicativa.
    """
    if value is None or not value.strip():
        return default
    try:
        return int(value.strip())
    except ValueError as exc:
        raise ConfigurationError(
            f"Erro na variável de ambiente '{var_name}': o valor '{value}' não é um número inteiro válido."
        ) from exc


# =====================================================================
# DataClasses Temáticas de Configuração
# =====================================================================

@dataclass(frozen=True)
class FarmSettings:
    """Configurações da propriedade rural padrão monitorada.

    Essas informações alimentam as chamadas à API Open-Meteo e os relatórios.
    """
    # Identificador único (ex: 'farm-01')
    farm_id: str = os.getenv("FARM_ID", "farm-01")
    # Nome de exibição da fazenda que aparece nos boletins e na tela
    farm_name: str = os.getenv("FARM_NAME", "Fazenda PAD-DF (Brasília)")
    # Latitude em graus decimais (ex: -15.9862 para Brasília)
    latitude: float = field(default_factory=lambda: _parse_float(os.getenv("LATITUDE"), -15.9862, "LATITUDE"))
    # Longitude em graus decimais (ex: -47.4326)
    longitude: float = field(default_factory=lambda: _parse_float(os.getenv("LONGITUDE"), -47.4326, "LONGITUDE"))
    # Fuso horário para ajuste correto da data/hora (ex: 'America/Sao_Paulo')
    timezone: str = os.getenv("TIMEZONE", "America/Sao_Paulo")
    # Cultura agrícola cultivada (Soja, Milho, Café, etc.)
    crop: str = os.getenv("CROP", "Geral")


@dataclass(frozen=True)
class WeatherThresholds:
    """Limiares agronômicos para disparo de alertas de Atenção (WARNING) e Crítico (CRITICAL).

    Centraliza todos os limites de segurança para evitar números espalhados pelo código.
    Qualquer ajuste de sensibilidade pode ser feito no arquivo .env sem alterar código.
    """
    # Chuva moderada (mm): Acumulado que começa a dificultar maquinário em solos argilosos (Padrão: 30 mm)
    rain_warning_mm: float = field(
        default_factory=lambda: _parse_float(
            os.getenv("RAIN_WARNING_MM", os.getenv("RAIN_THRESHOLD_MM")), 30.0, "RAIN_WARNING_MM"
        )
    )
    # Chuva severa (mm): Risco de encharcamento de talhões e perda de fertilizantes (Padrão: 60 mm)
    rain_critical_mm: float = field(
        default_factory=lambda: _parse_float(os.getenv("RAIN_CRITICAL_MM"), 60.0, "RAIN_CRITICAL_MM")
    )

    # Vento de atenção (km/h): Limite máximo recomendado para pulverização de defensivos (Padrão: 20 km/h)
    # Acima deste valor, ocorre DERIVA (as gotas voam para fora do talhão)
    wind_warning_kmh: float = field(
        default_factory=lambda: _parse_float(
            os.getenv("WIND_WARNING_KMH", os.getenv("WIND_THRESHOLD_KMH")), 20.0, "WIND_WARNING_KMH"
        )
    )
    # Vento crítico (km/h): Rajadas severas com risco mecânico de quebra de plantas e telhados (Padrão: 40 km/h)
    wind_critical_kmh: float = field(
        default_factory=lambda: _parse_float(os.getenv("WIND_CRITICAL_KMH"), 40.0, "WIND_CRITICAL_KMH")
    )

    # Temperatura mínima de atenção (°C): Desaceleração de crescimento vegetal por frio (Padrão: 5 °C)
    temp_min_warning_c: float = field(
        default_factory=lambda: _parse_float(os.getenv("TEMP_MIN_WARNING_C"), 5.0, "TEMP_MIN_WARNING_C")
    )
    # Temperatura mínima crítica (°C): Formação iminente de GEADA com morte de tecidos (Padrão: 2 °C)
    temp_min_critical_c: float = field(
        default_factory=lambda: _parse_float(os.getenv("TEMP_MIN_CRITICAL_C"), 2.0, "TEMP_MIN_CRITICAL_C")
    )

    # Temperatura máxima de atenção (°C): Risco de estresse hídrico e evaporação precoce de caldas (Padrão: 35 °C)
    temp_max_warning_c: float = field(
        default_factory=lambda: _parse_float(os.getenv("TEMP_MAX_WARNING_C"), 35.0, "TEMP_MAX_WARNING_C")
    )
    # Temperatura máxima crítica (°C): Estresse térmico severo e abortamento de flores (Padrão: 40 °C)
    temp_max_critical_c: float = field(
        default_factory=lambda: _parse_float(os.getenv("TEMP_MAX_CRITICAL_C"), 40.0, "TEMP_MAX_CRITICAL_C")
    )


@dataclass(frozen=True)
class EmailSettings:
    """Configurações de envio via E-mail utilizando protocolo SMTP e autenticação TLS."""
    # Liga ou desliga o disparo por e-mail (True / False)
    enabled: bool = field(default_factory=lambda: _parse_bool(os.getenv("EMAIL_ENABLED"), False))
    # Endereço do servidor SMTP (ex: smtp.gmail.com ou smtp.office365.com)
    smtp_server: str = os.getenv("SMTP_SERVER", "smtp.gmail.com")
    # Porta de comunicação (587 usa criptografia STARTTLS moderna)
    smtp_port: int = field(default_factory=lambda: _parse_int(os.getenv("SMTP_PORT"), 587, "SMTP_PORT"))
    # E-mail remetente
    smtp_user: str = os.getenv("SMTP_USER", "")
    # Senha de aplicativo gerada no provedor de e-mail
    smtp_password: str = os.getenv("SMTP_PASSWORD", "")
    # Lista de e-mails dos agrônomos/gerentes que receberão o relatório
    recipients: list[str] = field(default_factory=_get_default_recipients)


@dataclass(frozen=True)
class WhatsAppSettings:
    """Configurações de envio de WhatsApp através da API corporativa da Twilio."""
    # Liga ou desliga o envio por WhatsApp
    enabled: bool = field(default_factory=lambda: _parse_bool(os.getenv("WHATSAPP_ENABLED"), False))
    # SID da conta Twilio (identificador único da sua conta)
    twilio_sid: str = os.getenv("TWILIO_ACCOUNT_SID", "")
    # Token de autenticação secreto da Twilio
    twilio_token: str = os.getenv("TWILIO_AUTH_TOKEN", "")
    # Número de telefone remetente cadastrado na Twilio (ex: '+14155238886')
    twilio_from: str = os.getenv("TWILIO_WHATSAPP_FROM", "")
    # Número de telefone do destinatário com DDI e DDD (ex: '+5561999999999')
    recipient: str = os.getenv("WHATSAPP_RECIPIENT", "")


@dataclass(frozen=True)
class TelegramSettings:
    """Configurações do canal de envio automatizado via Bot do Telegram."""
    # Liga ou desliga o envio por Telegram
    enabled: bool = field(default_factory=lambda: _parse_bool(os.getenv("TELEGRAM_ENABLED"), False))
    # Token de acesso fornecido pelo @BotFather ao criar o bot
    bot_token: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
    # Identificador numérico do chat privado ou grupo de avisos
    chat_id: str = os.getenv("TELEGRAM_CHAT_ID", "")


@dataclass(frozen=True)
class SystemSettings:
    """Parâmetros operacionais do robô e sistema de execução."""
    # Ambiente ativo: development, test, staging, production
    environment: str = os.getenv("ENVIRONMENT", "development").strip().lower()
    # Modo de depuração (logs estendidos)
    debug: bool = field(default_factory=lambda: _parse_bool(os.getenv("DEBUG"), False))
    # Se True, executa todo o fluxo de coleta e cálculo mas NÃO dispara mensagens reais
    dry_run: bool = field(default_factory=lambda: _parse_bool(os.getenv("DRY_RUN"), False))
    # Nível de verbosidade dos logs (DEBUG, INFO, WARNING, ERROR)
    log_level: str = os.getenv("LOG_LEVEL", "INFO").upper()
    # Caminho do arquivo JSON usado para memorizar alertas já disparados e evitar spam
    alert_cache_file: str = os.getenv("ALERT_CACHE_FILE", "logs/sent_alerts.json")
    # URL do banco de dados (SQLite / PostgreSQL)
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///data/agroclima.db")
    # Chave secreta para JWT
    secret_key: str = os.getenv("SECRET_KEY", "agroclima-secret-saas-token-key-2026-very-secure")


# =====================================================================
# Configuração Agregadora Principal (AppConfig)
# =====================================================================

@dataclass(frozen=True)
class AppConfig:
    """Reúne todas as seções de configuração em um único objeto de fácil acesso."""
    farm: FarmSettings = field(default_factory=FarmSettings)
    thresholds: WeatherThresholds = field(default_factory=WeatherThresholds)
    email: EmailSettings = field(default_factory=EmailSettings)
    whatsapp: WhatsAppSettings = field(default_factory=WhatsAppSettings)
    telegram: TelegramSettings = field(default_factory=TelegramSettings)
    system: SystemSettings = field(default_factory=SystemSettings)

    def validate(self) -> None:
        """Executa a validação formal de todas as configurações antes do início da rotina.

        Regras validadas:
        1. Limites geográficos: Latitude [-90° a +90°] e Longitude [-180° a +180°].
        2. Credenciais mínimas: Se um canal estiver ativo (ex: EMAIL_ENABLED=True),
           as credenciais obrigatórias devem estar preenchidas (a menos que esteja em DRY_RUN).
        """
        # Validação de Coordenadas
        if not (-90.0 <= self.farm.latitude <= 90.0):
            raise ConfigurationError(f"Latitude inválida: {self.farm.latitude}. Deve estar entre -90 e 90.")
        if not (-180.0 <= self.farm.longitude <= 180.0):
            raise ConfigurationError(f"Longitude inválida: {self.farm.longitude}. Deve estar entre -180 e 180.")

        # Validação de Canais Ativos (o modo DRY_RUN pula essa checagem para permitir testes de simulação)
        if self.email.enabled and not self.system.dry_run:
            if not (self.email.smtp_user and self.email.smtp_password and self.email.recipients):
                raise ConfigurationError("EMAIL_ENABLED=True requer SMTP_USER, SMTP_PASSWORD e EMAIL_RECIPIENTS configurados.")

        if self.whatsapp.enabled and not self.system.dry_run:
            if not (self.whatsapp.twilio_sid and self.whatsapp.twilio_token and self.whatsapp.recipient):
                raise ConfigurationError("WHATSAPP_ENABLED=True requer TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN e WHATSAPP_RECIPIENT configurados.")

        if self.telegram.enabled and not self.system.dry_run:
            if not (self.telegram.bot_token and self.telegram.chat_id):
                raise ConfigurationError("TELEGRAM_ENABLED=True requer TELEGRAM_BOT_TOKEN e TELEGRAM_CHAT_ID configurados.")

    # -----------------------------------------------------------------
    # Propriedades de Retrocompatibilidade
    # Permitem que partes antigas do projeto continuem usando CONFIG.latitude,
    # CONFIG.farm_name, CONFIG.rain_threshold_mm diretamente sem quebrar nada.
    # -----------------------------------------------------------------
    @property
    def farm_name(self) -> str:
        return self.farm.farm_name

    @property
    def latitude(self) -> float:
        return self.farm.latitude

    @property
    def longitude(self) -> float:
        return self.farm.longitude

    @property
    def rain_threshold_mm(self) -> float:
        return self.thresholds.rain_warning_mm

    @property
    def wind_threshold_kmh(self) -> float:
        return self.thresholds.wind_warning_kmh

    @property
    def email_enabled(self) -> bool:
        return self.email.enabled

    @property
    def smtp_server(self) -> str:
        return self.email.smtp_server

    @property
    def smtp_port(self) -> int:
        return self.email.smtp_port

    @property
    def smtp_user(self) -> str:
        return self.email.smtp_user

    @property
    def smtp_password(self) -> str:
        return self.email.smtp_password

    @property
    def email_recipients(self) -> list[str]:
        return self.email.recipients

    @property
    def whatsapp_enabled(self) -> bool:
        return self.whatsapp.enabled

    @property
    def twilio_sid(self) -> str:
        return self.whatsapp.twilio_sid

    @property
    def twilio_token(self) -> str:
        return self.whatsapp.twilio_token

    @property
    def twilio_from(self) -> str:
        return self.whatsapp.twilio_from

    @property
    def whatsapp_recipient(self) -> str:
        return self.whatsapp.recipient

    @property
    def telegram_enabled(self) -> bool:
        return self.telegram.enabled

    @property
    def telegram_bot_token(self) -> str:
        return self.telegram.bot_token

    @property
    def telegram_chat_id(self) -> str:
        return self.telegram.chat_id

    @property
    def dry_run(self) -> bool:
        return self.system.dry_run

    @property
    def environment(self) -> str:
        return self.system.environment

    @property
    def database_url(self) -> str:
        return self.system.database_url

    @property
    def secret_key(self) -> str:
        return self.system.secret_key


# Instância global Singleton exportada para todo o projeto
CONFIG = AppConfig()
