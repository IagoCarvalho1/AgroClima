"""Gerenciador de Estado e Deduplicação Inteligente de Alertas (Anti-Spam).

💡 O QUE É ESTE ARQUIVO? (EXPLICAÇÃO PARA LEIGOS)
Pense neste arquivo como o 'Filtro Anti-Spam' do WhatsApp do produtor rural.

O PROBLEMA QUE ELE RESOLVE:
- Imagine que o nosso robô roda a cada 1 hora para vigiar as fazendas.
- Se às 08:00 ele avisou que vai chover 40mm, e às 09:00 a previsão continuar a mesma,
  o fazendeiro receberia a MESMA mensagem no celular 24 vezes no dia!
- O cliente ficaria irritado com tantas notificações repetidas e cancelaria a assinatura.

A SOLUÇÃO INTELIGENTE (FINGERPRINT):
- Toda vez que um alerta nasce, tiramos a 'impressão digital' dele (um código único).
- Guardamos essa impressão digital em um arquivo no disco.
- Na hora seguinte:
  1. Se a previsão for idêntica: o robô fica em silêncio (não manda mensagem repetida).
  2. Se o clima piorar (ex: o vento subiu de 15 para 35 km/h): a impressão digital muda!
     O robô percebe a novidade na hora e dispara o alerta urgente para o produtor!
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
    """Controlador que memoriza os alertas já enviados para evitar mensagens repetidas."""

    def __init__(self, cache_file: str | Path = "logs/sent_alerts.json") -> None:
        self.cache_file = Path(cache_file)
        # Garante que a pasta 'logs' e o arquivo JSON existam antes de começar
        self._ensure_storage()

    def _ensure_storage(self) -> None:
        """Cria a pasta e o arquivo JSON vazio no primeiro uso caso ainda não existam."""
        self.cache_file.parent.mkdir(parents=True, exist_ok=True)
        if not self.cache_file.exists():
            self._save_cache({})

    def _load_cache(self) -> dict[str, str]:
        """Abre e lê a lista de alertas já memorizados no disco."""
        try:
            with open(self.cache_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, dict) else {}
        except Exception as exc:
            logger.warning("Falha ao ler cache de alertas (%s). Recriando lista vazia...", exc)
            return {}

    def _save_cache(self, data: dict[str, str]) -> None:
        """Salva a lista atualizada de impressões digitais no arquivo JSON."""
        try:
            with open(self.cache_file, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        except Exception as exc:
            logger.error("Falha ao salvar cache de alertas no disco (%s): %s", self.cache_file, exc)

    def filter_new_alerts(self, farm_id: str, alerts: list[AgronomicAlert]) -> list[AgronomicAlert]:
        """Compara os alertas gerados agora com o histórico e retorna APENAS o que for novidade!

        Formato da chave guardada: 'id_da_fazenda:data_do_alerta'
        Exemplo: 'fazenda-pad-df:2026-10-02' -> 'a8f4c910...'
        """
        cache = self._load_cache()
        new_alerts: list[AgronomicAlert] = []

        for alert in alerts:
            # Dias sem alerta (tudo favorável) não precisam de envio nem de deduplicação
            if not alert.has_alerts:
                continue

            key = f"{farm_id}:{alert.forecast_date.isoformat()}"
            existing_fp = cache.get(key)

            # Se a impressão digital mudou (ou nunca foi enviada), é um alerta novo!
            if existing_fp != alert.alert_fingerprint:
                new_alerts.append(alert)
            else:
                logger.debug("Alerta suprimido pelo filtro anti-spam (já enviado anteriormente): %s", key)

        return new_alerts

    def mark_alerts_sent(self, farm_id: str, alerts: list[AgronomicAlert]) -> None:
        """Carimba e grava no disco que esses alertas acabaram de ser enviados com sucesso."""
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
            logger.debug("Cache anti-spam atualizado com sucesso no disco.")
