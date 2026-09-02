"""Modelos de dados tipados para a previsão do tempo, fazendas e alertas agro.

Este módulo define as estruturas de dados fundamentais (Entidades de Domínio)
usando Dataclasses e Enums nativos do Python.

Vantagens:
- Imutabilidade (frozen=True) quando os dados não devem ser alterados após a criação.
- Tipagem estrita (Type Hints) para autocompletar no editor e prevenir bugs.
- Hash determinístico para deduplicação inteligente de alertas.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import date
from enum import Enum


# =====================================================================
# Enumeração de Severidade dos Alertas
# =====================================================================

class AlertSeverity(str, Enum):
    """Classificação padronizada de risco agroclimático.

    Herda de str e Enum para que possa ser facilmente serializado em JSON
    e comparado diretamente com textos.
    """
    INFO = "INFO"           # Condição normal/favorável, sem risco operacional
    WARNING = "ATENÇÃO"     # Condição que exige cautela (ex: vento moderado para pulverização)
    CRITICAL = "CRÍTICO"    # Evento severo (ex: chuva torrencial, geada, estresse calórico)


# =====================================================================
# Modelos de Propriedade Rural (Farm)
# =====================================================================

@dataclass(frozen=True)
class Farm:
    """Representação de uma propriedade rural monitorada.

    Permite que o sistema seja 'multi-fazenda', ou seja, o mesmo código pode
    monitorar várias propriedades com diferentes culturas e fusos horários.
    """
    id: str                         # Identificador único (ex: 'farm-01')
    name: str                       # Nome amigável (ex: 'Fazenda Santa Rita')
    latitude: float                 # Coordenada de latitude
    longitude: float                # Coordenada de longitude
    timezone: str = "America/Sao_Paulo" # Fuso horário local
    crop: str = "Geral"             # Cultura predominante (ex: Soja, Milho, Café)
    enabled: bool = True            # Se o monitoramento está ativo ou pausado


# =====================================================================
# Modelos Meteorológicos
# =====================================================================

@dataclass(frozen=True)
class DailyForecast:
    """Dados meteorológicos consolidados de um único dia.

    Os dados são extraídos da Open-Meteo e convertidos para este modelo imutável.
    """
    forecast_date: date             # Data referente à previsão (objeto datetime.date)
    temp_min_c: float               # Temperatura mínima do dia em °C
    temp_max_c: float               # Temperatura máxima do dia em °C
    rain_probability_pct: int       # Probabilidade máxima de precipitação (0 a 100%)
    precipitation_sum_mm: float     # Acumulado previsto de chuva em mm
    wind_speed_max_kmh: float       # Velocidade máxima das rajadas de vento em km/h


# =====================================================================
# Modelos de Alertas e Relatórios Agronômicos
# =====================================================================

@dataclass
class AgronomicAlert:
    """Representação de um alerta agroclimático gerado pelo motor de regras."""
    forecast_date: date             # Data afetada pelo alerta
    severity: AlertSeverity         # Nível de severidade (INFO, ATENÇÃO, CRÍTICO)
    messages: list[str] = field(default_factory=list) # Lista com os avisos gerados pelas regras

    @property
    def has_alerts(self) -> bool:
        """Indica se há avisos reais para o gerente de campo naquele dia."""
        return len(self.messages) > 0

    @property
    def alert_fingerprint(self) -> str:
        """Gera uma 'impressão digital' (hash SHA-256) única deste alerta.

        Como funciona:
        - Junta a data, o nível de severidade e as mensagens ordenadas.
        - Calcula o hash criptográfico SHA-256 e extrai os primeiros 16 caracteres.
        - Se o sistema rodar várias vezes no mesmo dia e o conteúdo do alerta não mudou,
          o hash será IDÊNTICO. O AlertDeduplicator usa isso para evitar envio de spam.
        """
        unique_content = f"{self.forecast_date.isoformat()}|{self.severity.value}|{'|'.join(sorted(self.messages))}"
        return hashlib.sha256(unique_content.encode("utf-8")).hexdigest()[:16]


@dataclass
class WeatherReport:
    """Boletim consolidado com previsão diária e alertas para envio ou exibição na web."""
    farm_name: str                  # Nome da fazenda
    latitude: float                 # Latitude da fazenda
    longitude: float                # Longitude da fazenda
    forecasts: list[DailyForecast]  # Lista de previsões (geralmente 3 dias)
    alerts: list[AgronomicAlert]    # Lista de alertas correspondentes a cada dia
    generated_at_str: str           # String formatada da hora de emissão (ex: '02/09/2026 às 16:30')
    farm_id: str = "default"        # ID da fazenda
