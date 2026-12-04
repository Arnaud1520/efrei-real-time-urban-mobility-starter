from __future__ import annotations
from datetime import datetime
from typing import Any
import pandas as pd


def build_gold_kpis(df_silver: pd.DataFrame, weather_silver: dict[str, Any], ingested_at: datetime) -> dict[str, Any]:
    """Calcule les indicateurs métier agrégés à partir des données Silver."""
    total = int(len(df_silver))
    base = {
        "snapshot_date": ingested_at.strftime("%Y-%m-%d"),
        "ingested_at": ingested_at,
        "temperature_c": weather_silver.get("temperature_c"),
        "humidity_percent": weather_silver.get("humidity_percent"),
        "precipitation_mm": weather_silver.get("precipitation_mm"),
        "wind_speed_kmh": weather_silver.get("wind_speed_kmh"),
    }

    if total == 0:
        return {
            **base,
            "total_vehicles": 0,
            "available_vehicles": 0,
            "disabled_vehicles": 0,
            "reserved_vehicles": 0,
            "critical_battery_vehicles": 0,
            "avg_battery_percent": 0.0,
            "avg_range_km": 0.0,
        }

    return {
        **base,
        "total_vehicles": total,
        "available_vehicles": int(df_silver["is_available"].sum()),
        "disabled_vehicles": int(df_silver["is_disabled"].sum()),
        "reserved_vehicles": int(df_silver["is_reserved"].sum()),
        "critical_battery_vehicles": int((df_silver["battery_percent"] < 20.0).sum()),
        "avg_battery_percent": round(float(df_silver["battery_percent"].mean()), 2),
        "avg_range_km": round(float(df_silver["range_km"].mean()), 2),
    }