"""Modelos de Dados Tipados em Memória (Domain Entities) para o AgroClima.

💡 O QUE É ESTE ARQUIVO? (EXPLICAÇÃO PARA LEIGOS)
Pense neste arquivo como os 'Moldes de Peças de Lego' do sistema.
Quando buscamos a previsão do satélite ou lemos os dados de uma fazenda, o computador
precisa de um molde padronizado para organizar essas informações na memória RAM.

🛠️ POR QUE USAR @dataclass(frozen=True)?
- 'frozen=True' significa CONGELADO / IMUTÁVEL.
- Quando o satélite nos diz que vai fazer '28°C', esse dado vira uma verdade imutável.
  Nenhuma outra parte do código pode acidentalmente alterar esse valor no meio do caminho.
  Isso evita bugs difíceis de rastrear e garante 100% de integridade nos cálculos!
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import date
from enum import Enum


# ==============================================================================
# 1. ENUM: NÍVEIS DE RISCO AGROCLIMÁTICO
# ==============================================================================
class AlertSeverity(str, Enum):
    """Classificação padronizada de gravidade dos alertas de campo.

    - INFO: Condições ideais. Pode trabalhar tranquilamente.
    - WARNING (ATENÇÃO): Sinal amarelo. Exige cautela operacional (ex: vento quase no limite de deriva).
    - CRITICAL (CRÍTICO): Sinal vermelho. Risco iminente de perda (geada, granizo, vento destrutivo).
    """
    INFO = "INFO"           # Condição normal / favorável
    WARNING = "ATENÇÃO"     # Condição que exige atenção do gerente
    CRITICAL = "CRÍTICO"    # Evento severo de alto risco


# ==============================================================================
# 2. MOLDE DA PROPRIEDADE RURAL (Farm)
# ==============================================================================
@dataclass(frozen=True)
class Farm:
    """Molde de uma fazenda ou talhão na memória do computador.

    Permite que o sistema seja 'Multi-Fazenda': o mesmo código consegue calcular
    o clima para uma fazenda de Soja em Goiás e, logo em seguida, para uma fazenda
    de Café em Minas Gerais sem misturar as coordenadas!
    """
    id: str                             # Código único (ex: 'fazenda-pad-df')
    name: str                           # Nome da fazenda (ex: 'Fazenda Santa Rita')
    latitude: float                     # Ponto Norte/Sul no mapa para o satélite mirar
    longitude: float                    # Ponto Leste/Oeste no mapa para o satélite mirar
    timezone: str = "America/Sao_Paulo" # Fuso horário local para acertar o relógio
    crop: str = "Geral"                 # O que está plantado (Soja, Milho, Café, etc.)
    enabled: bool = True                # Se o monitoramento diário está ativo


# ==============================================================================
# 3. MOLDE DA PREVISÃO DO TEMPO DE UM DIA (DailyForecast)
# ==============================================================================
@dataclass(frozen=True)
class DailyForecast:
    """Dados meteorológicos consolidados de um único dia específico."""
    forecast_date: date             # O dia do calendário (ex: 15/10/2026)
    temp_min_c: float               # A menor temperatura registrada no dia (°C)
    temp_max_c: float               # A maior temperatura registrada no dia (°C)
    rain_probability_pct: int       # A chance de chover (de 0% a 100%)
    precipitation_sum_mm: float     # Quantos milímetros de água devem cair (mm)
    wind_speed_max_kmh: float       # A velocidade máxima das rajadas de vento (km/h)


# ==============================================================================
# 4. MOLDE DO ALERTA AGRONÔMICO (AgronomicAlert)
# ==============================================================================
@dataclass
class AgronomicAlert:
    """Alerta operacional gerado pelo motor de regras."""
    forecast_date: date             # Para qual dia este aviso serve
    severity: AlertSeverity         # Nível do semáforo: INFO, ATENÇÃO ou CRÍTICO
    messages: list[str] = field(default_factory=list) # As frases explicativas para o produtor

    @property
    def has_alerts(self) -> bool:
        """Retorna True se há pelo menos um aviso importante para o produtor."""
        return len(self.messages) > 0

    @property
    def alert_fingerprint(self) -> str:
        """Gera uma 'impressão digital' única do alerta usando criptografia SHA-256.

        💡 Por que isso é genial:
        - Se o robô rodar de manhã e depois rodar à tarde, e as previsões forem iguais,
          a impressão digital será 100% IDÊNTICA.
        - O sistema usa essa chave para NÃO mandar mensagem repetida no WhatsApp do produtor!
        """
        unique_content = f"{self.forecast_date.isoformat()}|{self.severity.value}|{'|'.join(sorted(self.messages))}"
        return hashlib.sha256(unique_content.encode("utf-8")).hexdigest()[:16]


# ==============================================================================
# 5. O BOLETIM COMPLETO CONSOLIDADO (WeatherReport)
# ==============================================================================
@dataclass
class WeatherReport:
    """O documento final consolidado contendo os 3 dias de previsão e os alertas.
    
    É este objeto que é entregue tanto para a tela do Dashboard (em JSON)
    quanto para o robô de envio de mensagens do WhatsApp e Telegram!
    """
    farm_name: str                  # Nome da fazenda
    latitude: float                 # Latitude da fazenda
    longitude: float                # Longitude da fazenda
    forecasts: list[DailyForecast]  # Lista com os dias de previsão
    alerts: list[AgronomicAlert]    # Lista com os alertas correspondentes a cada dia
    generated_at_str: str           # Data e hora em que o boletim foi emitido
    farm_id: str = "default"        # Identificador da fazenda
    crop: str = "Geral"             # Cultura agrícola da fazenda (ex: Soja, Milho, Café)
