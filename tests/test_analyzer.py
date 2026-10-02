"""Testes unitários para o analisador agronômico e motor de regras (agrimonitor/analyzer.py).

Objetivo deste arquivo de teste:
Garantir que as regras de negócio agronômicas classifiquem corretamente os riscos:
1. Condições climáticas normais -> Severidade INFO (sem alertas).
2. Chuva moderada (>= 30mm) -> ATENÇÃO (WARNING).
3. Chuva torrencial (>= 60mm) -> CRÍTICO (CRITICAL).
4. Vento moderado (>= 20km/h) -> ATENÇÃO para risco de deriva de defensivos.
5. Vento muito forte (>= 40km/h) -> CRÍTICO.
6. Frio extremo (<= 2°C) -> CRÍTICO para risco de geada severa.
7. Múltiplas condições concomitantes -> Compõe todas as mensagens mantendo a maior severidade.
8. Geração correta do relatório WeatherReport e formatação de texto com emojis.
"""

from datetime import date
from agrimonitor.analyzer import AgronomicAnalyzer, RainRule, WindRule, TemperatureRule
from agrimonitor.config import AppConfig, WeatherThresholds
from agrimonitor.models import AlertSeverity, DailyForecast, Farm


def make_forecast(
    rain_mm: float = 0.0,
    wind_kmh: float = 10.0,
    temp_min: float = 18.0,
    temp_max: float = 28.0,
) -> DailyForecast:
    """Função auxiliar para criar rapidamente uma previsão diária com valores padrão favoráveis."""
    return DailyForecast(
        forecast_date=date(2026, 9, 15),
        temp_min_c=temp_min,
        temp_max_c=temp_max,
        rain_probability_pct=20,
        precipitation_sum_mm=rain_mm,
        wind_speed_max_kmh=wind_kmh,
    )


def test_normal_conditions_no_alerts():
    """Condições normais (chuva fraca, vento calmo) devem gerar severidade INFO e lista de mensagens vazia."""
    analyzer = AgronomicAnalyzer()
    fc = make_forecast(rain_mm=5.0, wind_kmh=12.0, temp_min=16.0, temp_max=27.0)
    alerts = analyzer.analyze_forecast([fc])

    assert len(alerts) == 1
    assert alerts[0].severity == AlertSeverity.INFO
    assert not alerts[0].has_alerts
    assert len(alerts[0].messages) == 0


def test_rain_warning():
    """Chuva no limiar de aviso (>= 30mm) deve gerar severidade WARNING."""
    analyzer = AgronomicAnalyzer()
    fc = make_forecast(rain_mm=35.0)
    alerts = analyzer.analyze_forecast([fc])

    assert alerts[0].severity == AlertSeverity.WARNING
    assert alerts[0].has_alerts
    assert any("ALERTA DE CHUVA" in msg for msg in alerts[0].messages)


def test_rain_critical():
    """Chuva torrencial (>= 60mm) deve gerar severidade CRÍTICA de encharcamento de solo."""
    analyzer = AgronomicAnalyzer()
    fc = make_forecast(rain_mm=75.0)
    alerts = analyzer.analyze_forecast([fc])

    assert alerts[0].severity == AlertSeverity.CRITICAL
    assert alerts[0].has_alerts
    assert any("CHUVA MUITO INTENSA" in msg for msg in alerts[0].messages)


def test_wind_warning():
    """Vento >= 20km/h deve gerar severidade WARNING alertando sobre risco de deriva na pulverização."""
    analyzer = AgronomicAnalyzer()
    fc = make_forecast(wind_kmh=25.0)
    alerts = analyzer.analyze_forecast([fc])

    assert alerts[0].severity == AlertSeverity.WARNING
    assert alerts[0].has_alerts
    assert any("pulverização" in msg.lower() for msg in alerts[0].messages)


def test_wind_critical():
    """Vento >= 40km/h deve gerar severidade CRÍTICA."""
    analyzer = AgronomicAnalyzer()
    fc = make_forecast(wind_kmh=45.0)
    alerts = analyzer.analyze_forecast([fc])

    assert alerts[0].severity == AlertSeverity.CRITICAL
    assert alerts[0].has_alerts
    assert any("VENTO MUITO FORTE" in msg for msg in alerts[0].messages)


def test_cold_critical_frost():
    """Temperatura mínima <= 2°C deve gerar severidade CRÍTICA alertando sobre risco de geada."""
    analyzer = AgronomicAnalyzer()
    fc = make_forecast(temp_min=1.0)
    alerts = analyzer.analyze_forecast([fc])

    assert alerts[0].severity == AlertSeverity.CRITICAL
    assert any("geada" in msg.lower() for msg in alerts[0].messages)


def test_multiple_simultaneous_conditions():
    """Quando ocorrem múltiplos fatores adversos no mesmo dia, o sistema deve compor todas as mensagens.

    Exemplo: chuva forte + rajadas severas de vento + calor extremo.
    A severidade final deve ser a máxima (CRITICAL).
    """
    analyzer = AgronomicAnalyzer()
    fc = make_forecast(rain_mm=35.0, wind_kmh=42.0, temp_max=41.0)
    alerts = analyzer.analyze_forecast([fc])

    assert alerts[0].severity == AlertSeverity.CRITICAL
    assert len(alerts[0].messages) >= 3


def test_build_report_and_format_message():
    """Testa a construção do relatório WeatherReport e a formatação textual pronta para envio."""
    farm = Farm(
        id="f-01",
        name="Fazenda Santa Rita",
        latitude=-16.12,
        longitude=-48.23,
    )
    fc = make_forecast(rain_mm=40.0, wind_kmh=22.0)
    report = AgronomicAnalyzer.build_report([fc], farm=farm)

    assert report.farm_name == "Fazenda Santa Rita"
    assert len(report.forecasts) == 1
    assert len(report.alerts) == 1

    formatted = AgronomicAnalyzer.format_text_message(report)
    assert "Fazenda Santa Rita" in formatted
    assert "BOLETIM AGROCLIMÁTICO" in formatted
