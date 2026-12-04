from __future__ import annotations
from datetime import datetime, timezone
from typing import Any
import pandas as pd


def classify_battery(battery_percent: float) -> str:
    """Classe le niveau de batterie selon les seuils métier définis."""
    if battery_percent < 20.0:
        return "critical"
    if battery_percent < 40.0:
        return "low"
    return "good"


def transform_vehicles_silver(raw_vehicles: list[dict[str, Any]], ingested_at: datetime) -> pd.DataFrame:
    """Nettoie, valide et normalise la liste brute des véhicules Dott GBFS."""
    if not raw_vehicles:
        return pd.DataFrame()

    df = pd.DataFrame(raw_vehicles)

    required = ["bike_id", "lat", "lon", "current_fuel_percent", "current_range_meters"]
    for col in required:
        if col not in df.columns:
            df[col] = None

    # Suppression des entrées incomplètes et dédoublonnage par identifiant
    df = df.dropna(subset=["bike_id", "lat", "lon", "current_fuel_percent"]).copy()
    df["bike_id"] = df["bike_id"].astype(str)
    df = df.drop_duplicates(subset=["bike_id"], keep="last")

    # Filtrage géographique (zone Île-de-France)
    df = df[(df["lat"].between(48.5, 49.1)) & (df["lon"].between(2.0, 2.7))]

    # Normalisation de la batterie en pourcentage (0 à 100 %)
    df["battery_percent"] = pd.to_numeric(df["current_fuel_percent"], errors="coerce")
    df = df.dropna(subset=["battery_percent"])
    df["battery_percent"] = df["battery_percent"].apply(
        lambda x: round(x * 100.0, 2) if x <= 1.0 else round(float(x), 2)
    )
    df = df[df["battery_percent"].between(0.0, 100.0)]

    # Conversion de l'autonomie en kilomètres
    range_m = pd.to_numeric(df["current_range_meters"], errors="coerce").fillna(0.0)
    df["range_km"] = (range_m.clip(lower=0.0) / 1000.0).round(2)

    # Statuts et estimation de disponibilité
    for bool_col in ("is_disabled", "is_reserved"):
        if bool_col not in df.columns:
            df[bool_col] = False
        else:
            df[bool_col] = df[bool_col].fillna(False).astype(bool)

    df["is_available"] = (~df["is_disabled"]) & (~df["is_reserved"])

    if "vehicle_type_id" not in df.columns:
        df["vehicle_type_id"] = "unknown"
    else:
        df["vehicle_type_id"] = df["vehicle_type_id"].fillna("unknown").astype(str)

    df["battery_status"] = df["battery_percent"].apply(classify_battery)

    if "last_reported" in df.columns:
        df["last_reported"] = pd.to_datetime(df["last_reported"], unit="s", utc=True, errors="coerce")
    else:
        df["last_reported"] = pd.NaT

    df["ingested_at"] = ingested_at

    cols = [
        "bike_id", "vehicle_type_id", "lat", "lon", "battery_percent",
        "range_km", "is_disabled", "is_reserved", "is_available",
        "battery_status", "last_reported", "ingested_at"
    ]
    return df[cols]


def transform_weather_silver(raw_weather: dict[str, Any], ingested_at: datetime) -> dict[str, Any]:
    """Extrait et normalise les relevés météorologiques Open-Meteo."""
    current = raw_weather.get("current", {})
    recorded_str = current.get("time")
    try:
        recorded_at = datetime.fromisoformat(recorded_str).replace(tzinfo=timezone.utc) if recorded_str else ingested_at
    except ValueError:
        recorded_at = ingested_at

    return {
        "recorded_at": recorded_at,
        "temperature_c": current.get("temperature_2m"),
        "humidity_percent": current.get("relative_humidity_2m"),
        "precipitation_mm": current.get("precipitation"),
        "wind_speed_kmh": current.get("wind_speed_10m"),
        "ingested_at": ingested_at,
    }