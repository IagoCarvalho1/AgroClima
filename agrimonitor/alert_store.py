"""Gerenciador de estado local para deduplicação e controle de envio de alertas.

Problema resolvido:
Se o robô RPA ou o cron rodar a cada hora ou várias vezes ao dia, os produtores
receberiam a mesma mensagem de alerta repetidamente (Spam).

Solução:
Este módulo armazena uma 'impressão digital' (fingerprint) do alerta gerado em um
arquivo JSON local (`logs/sent_alerts.json`). Na execução seguinte:
- Se os dados meteorológicos e mensagens forem idênticos ao já enviado, o envio é suprimido.
- Se as condições meteorológicas mudarem (ex: chuva aumentou ou risco subiu para CRÍTICO),
  o novo hash será diferente e um novo alerta será enviado imediatamente.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
# pyrefly: ignore [missing-import]
from .models import AgronomicAlert

logger = logging.getLogger(__name__)


class AlertDeduplicator:
    """Controlador de deduplicação persistente em arquivo JSON."""

    def __init__(self, cache_file: str | Path = "logs/sent_alerts.json") -> None:
        self.cache_file = Path(cache_file)
        self._ensure_storage()

    def _ensure_storage(self) -> None:
        """Garante que a pasta 'logs' e o arquivo JSON existam antes do primeiro uso."""
        self.cache_file.parent.mkdir(parents=True, exist_ok=True)
        if not self.cache_file.exists():
            self._save_cache({})

    def _load_cache(self) -> dict[str, str]:
        """Lê o dicionário de fingerprints salvo no disco."""
        try:
            with open(self.cache_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, dict) else {}
        except Exception as exc:
            logger.warning("Não foi possível carregar cache de alertas (%s). Recriando...", exc)
            return {}

    def _save_cache(self, data: dict[str, str]) -> None:
        """Escreve o dicionário atualizado de alertas enviados no arquivo JSON."""
        try:
            with open(self.cache_file, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        except Exception as exc:
            logger.error("Falha ao salvar cache de alertas em %s: %s", self.cache_file, exc)

    def filter_new_alerts(self, farm_id: str, alerts: list[AgronomicAlert]) -> list[AgronomicAlert]:
        """Filtra e retorna APENAS os alertas inéditos ou que tiveram mudança de severidade.

        Chave no cache: '<farm_id>:<data_iso>' (ex: 'farm-01:2026-09-02').
        Valor no cache: fingerprint SHA-256 do conteúdo do alerta.
        """
        cache = self._load_cache()
        new_alerts: list[AgronomicAlert] = []

        for alert in alerts:
            # Alertas que não possuem mensagens (INFO favorável) não precisam de deduplicação
            if not alert.has_alerts:
                continue

            key = f"{farm_id}:{alert.forecast_date.isoformat()}"
            existing_fp = cache.get(key)

            # Se o hash atual for diferente do que estava guardado no cache, o alerta é novidade
            if existing_fp != alert.alert_fingerprint:
                new_alerts.append(alert)
            else:
                logger.debug("Alerta ignorado por deduplicação: chave %s (fingerprint %s)", key, existing_fp)

        return new_alerts

    def mark_alerts_sent(self, farm_id: str, alerts: list[AgronomicAlert]) -> None:
        """Atualiza o arquivo de cache com os hashes dos alertas recém-enviados."""
        cache = self._load_cache()
        updated = False

        for alert in alerts:
            if not alert.has_alerts:
                continue

            key = f"{farm_id}:{alert.forecast_date.isoformat()}"
            cache[key] = alert.alert_fingerprint
            updated = True

        if updated:
            self._save_cache(cache)
            logger.debug("Cache de alertas atualizado com sucesso no disco.")
