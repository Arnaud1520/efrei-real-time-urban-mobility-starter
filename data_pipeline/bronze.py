from __future__ import annotations
import json
from datetime import datetime
from typing import Any


def build_bronze_record(source: str, payload: Any, ingested_at: datetime) -> dict[str, Any]:
    """Formate la donnée brute reçue d'une API pour archivage sans altération."""
    return {
        "ingestion_date": ingested_at.strftime("%Y-%m-%d"),
        "ingested_at": ingested_at,
        "source": source,
        "raw_payload": json.dumps(payload, ensure_ascii=False),
    }