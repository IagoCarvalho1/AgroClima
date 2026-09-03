"""Testes unitários para o deduplicador de alertas (agrimonitor/alert_store.py).

Objetivo deste arquivo de teste:
Garantir que a persistência em arquivo JSON controle os disparos repetidos:
1. Alerta inédito para a fazenda -> Considerado novo e retornado na lista de disparo.
2. Mesma fazenda e mesmo teor climático -> Filtrado (não reenvia para evitar spam).
3. Mudança nas condições (ex: severidade subiu de ATENÇÃO para CRÍTICO) -> Gera novo hash e reenvia.

Utiliza a fixture nativa 'tmp_path' do pytest para criar um arquivo temporário no disco,
garantindo que o teste não polua a pasta real de logs do projeto.
"""

import json
from datetime import date
# pyrefly: ignore [missing-import]
from agrimonitor.alert_store import AlertDeduplicator
# pyrefly: ignore [missing-import]
from agrimonitor.models import AgronomicAlert, AlertSeverity


def test_alert_deduplication(tmp_path):
    """Testa o ciclo completo de deduplicação e detecção de alterações climáticas."""
    # Cria um caminho temporário exclusivo para este teste
    cache_file = tmp_path / "test_alerts.json"
    deduplicator = AlertDeduplicator(cache_file=cache_file)

    # 1. Cria um alerta de chuva forte para o dia 20/09
    alert_day1 = AgronomicAlert(
        forecast_date=date(2026, 9, 20),
        severity=AlertSeverity.WARNING,
        messages=["Chuva forte prevista: 35.0 mm"],
    )

    # Primeira verificação: o alerta nunca foi enviado antes, então DEVE ser considerado novo
    new_alerts = deduplicator.filter_new_alerts("farm-1", [alert_day1])
    assert len(new_alerts) == 1

    # Registra no cache que o alerta foi disparado com sucesso
    deduplicator.mark_alerts_sent("farm-1", new_alerts)

    # Segunda verificação imediata: se os dados continuam os mesmos, NÃO deve reenviar (filtra 0 novos)
    repeat_alerts = deduplicator.filter_new_alerts("farm-1", [alert_day1])
    assert len(repeat_alerts) == 0

    # 3. Cenário de mudança climática: a chuva aumentou e o alerta subiu para CRÍTICO
    alert_day1_updated = AgronomicAlert(
        forecast_date=date(2026, 9, 20),
        severity=AlertSeverity.CRITICAL,
        messages=["Chuva muito intensa: 70.0 mm"],
    )
    # Como o hash SHA-256 é diferente, o sistema reconhece a alteração e libera o novo envio
    changed_alerts = deduplicator.filter_new_alerts("farm-1", [alert_day1_updated])
    assert len(changed_alerts) == 1
