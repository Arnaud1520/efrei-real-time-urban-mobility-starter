from __future__ import annotations
import json
import logging
import os
import time
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd
import psycopg2
from psycopg2.extras import execute_values
from cassandra.cluster import Cluster
from cassandra.policies import WhiteListRoundRobinPolicy
from dotenv import load_dotenv

from starter.api.dott_api import get_vehicles, GBFSError
from starter.api.weather_api import get_current_weather, WeatherAPIError
from data_pipeline.bronze import build_bronze_record
from data_pipeline.silver import transform_vehicles_silver, transform_weather_silver
from data_pipeline.gold import build_gold_kpis

load_dotenv()
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def load_postgres_silver_and_gold(df_silver: pd.DataFrame, weather_silver: dict, gold_kpis: dict) -> None:
    """Alimente les tables courantes Silver et Gold dans PostgreSQL."""
    conn = psycopg2.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        user=os.getenv("POSTGRES_USER", "mobility"),
        password=os.getenv("POSTGRES_PASSWORD", "mobility_pass"),
        dbname=os.getenv("POSTGRES_DB", "urban_mobility"),
    )
    try:
        with conn:
            with conn.cursor() as cur:
                # Couche Silver : flotte courante
                cur.execute("TRUNCATE TABLE silver_vehicles_current;")
                if not df_silver.empty:
                    records = [
                        (
                            row.bike_id,
                            row.vehicle_type_id,
                            float(row.lat),
                            float(row.lon),
                            float(row.battery_percent),
                            float(row.range_km),
                            bool(row.is_disabled),
                            bool(row.is_reserved),
                            bool(row.is_available),
                            row.battery_status,
                            None if pd.isna(row.last_reported) else row.last_reported.to_pydatetime(),
                            row.ingested_at,
                        )
                        for row in df_silver.itertuples(index=False)
                    ]
                    execute_values(
                        cur,
                        """
                        INSERT INTO silver_vehicles_current (
                            bike_id, vehicle_type_id, lat, lon, battery_percent,
                            range_km, is_disabled, is_reserved, is_available,
                            battery_status, last_reported, ingested_at
                        ) VALUES %s
                        """,
                        records,
                    )

                # Couche Silver : météo courante
                cur.execute(
                    """
                    INSERT INTO silver_weather_current (
                        id, recorded_at, temperature_c, humidity_percent,
                        precipitation_mm, wind_speed_kmh, ingested_at
                    ) VALUES (1, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (id) DO UPDATE SET
                        recorded_at = EXCLUDED.recorded_at,
                        temperature_c = EXCLUDED.temperature_c,
                        humidity_percent = EXCLUDED.humidity_percent,
                        precipitation_mm = EXCLUDED.precipitation_mm,
                        wind_speed_kmh = EXCLUDED.wind_speed_kmh,
                        ingested_at = EXCLUDED.ingested_at;
                    """,
                    (
                        weather_silver["recorded_at"],
                        weather_silver["temperature_c"],
                        weather_silver["humidity_percent"],
                        weather_silver["precipitation_mm"],
                        weather_silver["wind_speed_kmh"],
                        weather_silver["ingested_at"],
                    ),
                )

                # Couche Gold : KPI courants
                cur.execute(
                    """
                    INSERT INTO gold_kpi_current (
                        id, ingested_at, total_vehicles, available_vehicles,
                        disabled_vehicles, reserved_vehicles, critical_battery_vehicles,
                        avg_battery_percent, avg_range_km
                    ) VALUES (1, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (id) DO UPDATE SET
                        ingested_at = EXCLUDED.ingested_at,
                        total_vehicles = EXCLUDED.total_vehicles,
                        available_vehicles = EXCLUDED.available_vehicles,
                        disabled_vehicles = EXCLUDED.disabled_vehicles,
                        reserved_vehicles = EXCLUDED.reserved_vehicles,
                        critical_battery_vehicles = EXCLUDED.critical_battery_vehicles,
                        avg_battery_percent = EXCLUDED.avg_battery_percent,
                        avg_range_km = EXCLUDED.avg_range_km;
                    """,
                    (
                        gold_kpis["ingested_at"],
                        gold_kpis["total_vehicles"],
                        gold_kpis["available_vehicles"],
                        gold_kpis["disabled_vehicles"],
                        gold_kpis["reserved_vehicles"],
                        gold_kpis["critical_battery_vehicles"],
                        gold_kpis["avg_battery_percent"],
                        gold_kpis["avg_range_km"],
                    ),
                )
        logger.info("PostgreSQL (Silver + Gold) mis à jour avec %d véhicules.", len(df_silver))
    finally:
        conn.close()


def load_cassandra_medallion(bronze_records: list[dict], df_silver: pd.DataFrame, gold_kpis: dict) -> None:
    """Historise les trois couches (Bronze, Silver, Gold) dans Cassandra."""
    hosts = os.getenv("CASSANDRA_HOSTS", "localhost").split(",")
    port = int(os.getenv("CASSANDRA_PORT", "9042"))
    keyspace = os.getenv("CASSANDRA_KEYSPACE", "urban_mobility")

    cluster = Cluster(
        hosts,
        port=port,
        load_balancing_policy=WhiteListRoundRobinPolicy(hosts),
    )
    session = cluster.connect(keyspace)
    try:
        # 1. Couche Bronze (payloads bruts)
        bronze_stmt = session.prepare(
            """
            INSERT INTO bronze_raw_ingestions (ingestion_date, ingested_at, source, raw_payload)
            VALUES (?, ?, ?, ?)
            """
        )
        for rec in bronze_records:
            session.execute(
                bronze_stmt,
                (rec["ingestion_date"], rec["ingested_at"], rec["source"], rec["raw_payload"]),
            )

        # 2. Couche Gold (snapshot KPI + météo)
        session.execute(
            """
            INSERT INTO gold_kpi_snapshots (
                snapshot_date, ingested_at, total_vehicles, available_vehicles,
                disabled_vehicles, reserved_vehicles, critical_battery_vehicles,
                avg_battery_percent, avg_range_km, temperature_c,
                humidity_percent, precipitation_mm, wind_speed_kmh
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                gold_kpis["snapshot_date"],
                gold_kpis["ingested_at"],
                gold_kpis["total_vehicles"],
                gold_kpis["available_vehicles"],
                gold_kpis["disabled_vehicles"],
                gold_kpis["reserved_vehicles"],
                gold_kpis["critical_battery_vehicles"],
                gold_kpis["avg_battery_percent"],
                gold_kpis["avg_range_km"],
                gold_kpis["temperature_c"],
                gold_kpis["humidity_percent"],
                gold_kpis["precipitation_mm"],
                gold_kpis["wind_speed_kmh"],
            ),
        )

        # 3. Couche Silver (snapshot véhicules)
        if not df_silver.empty:
            silver_stmt = session.prepare(
                """
                INSERT INTO silver_vehicle_snapshots (
                    snapshot_date, ingested_at, bike_id, vehicle_type_id,
                    lat, lon, battery_percent, range_km, is_available, battery_status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """
            )
            snapshot_date = gold_kpis["snapshot_date"]
            ingested_at = gold_kpis["ingested_at"]
            for row in df_silver.itertuples(index=False):
                session.execute(
                    silver_stmt,
                    (
                        snapshot_date,
                        ingested_at,
                        row.bike_id,
                        row.vehicle_type_id,
                        float(row.lat),
                        float(row.lon),
                        float(row.battery_percent),
                        float(row.range_km),
                        bool(row.is_available),
                        row.battery_status,
                    ),
                )
        logger.info("Cassandra (Bronze + Silver + Gold) mis à jour pour %s.", gold_kpis["ingested_at"].isoformat())
    finally:
        cluster.shutdown()


def save_to_lake(
    raw_vehicles: list[dict],
    raw_weather: dict,
    df_silver: pd.DataFrame,
    gold_kpis: dict,
    ingested_at: datetime,
) -> None:
    """Archive les trois couches (Bronze, Silver, Gold) dans le Data Lake local."""
    base_dir = Path(os.getenv("PARQUET_LAKE_DIR", "data/lake"))
    date_part = ingested_at.strftime("%Y-%m-%d")
    time_part = ingested_at.strftime("%H%M%S")

    # 1. Dossier BRONZE (données brutes JSON)
    bronze_dir = base_dir / "bronze" / f"date={date_part}"
    bronze_dir.mkdir(parents=True, exist_ok=True)
    with open(bronze_dir / f"dott_{time_part}.json", "w", encoding="utf-8") as f:
        json.dump(raw_vehicles, f, ensure_ascii=False)
    with open(bronze_dir / f"weather_{time_part}.json", "w", encoding="utf-8") as f:
        json.dump(raw_weather, f, ensure_ascii=False)

    # 2. Dossier SILVER (données nettoyées en Parquet)
    if not df_silver.empty:
        silver_dir = base_dir / "silver" / f"date={date_part}"
        silver_dir.mkdir(parents=True, exist_ok=True)
        df_silver.to_parquet(silver_dir / f"vehicles_{time_part}.parquet", index=False)

    # 3. Dossier GOLD (indicateurs agrégés en Parquet)
    gold_dir = base_dir / "gold" / f"date={date_part}"
    gold_dir.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([gold_kpis]).to_parquet(gold_dir / f"kpis_{time_part}.parquet", index=False)

    logger.info("Data Lake local (bronze/silver/gold) mis à jour dans %s.", base_dir)


def run_once() -> None:
    """Exécute un cycle complet Bronze -> Silver -> Gold."""
    ingested_at = datetime.now(timezone.utc)
    logger.info("Démarrage de la collecte Médaillon...")

    try:
        raw_vehicles = get_vehicles()
        raw_weather = get_current_weather(
            latitude=float(os.getenv("WEATHER_LATITUDE", "48.8566")),
            longitude=float(os.getenv("WEATHER_LONGITUDE", "2.3522")),
        )
    except (GBFSError, WeatherAPIError) as exc:
        logger.error("Erreur lors de la récupération des API externes : %s", exc)
        return

    # Bronze
    bronze_records = [
        build_bronze_record("dott_gbfs", raw_vehicles, ingested_at),
        build_bronze_record("open_meteo", raw_weather, ingested_at),
    ]

    # Silver
    df_silver = transform_vehicles_silver(raw_vehicles, ingested_at)
    weather_silver = transform_weather_silver(raw_weather, ingested_at)

    # Gold
    gold_kpis = build_gold_kpis(df_silver, weather_silver, ingested_at)

    # Chargement des bases + Data Lake local
    load_postgres_silver_and_gold(df_silver, weather_silver, gold_kpis)
    load_cassandra_medallion(bronze_records, df_silver, gold_kpis)
    save_to_lake(raw_vehicles, raw_weather, df_silver, gold_kpis, ingested_at)
    logger.info("Cycle Médaillon terminé (%d véhicules traités).", len(df_silver))


if __name__ == "__main__":
    interval = int(os.getenv("ETL_INTERVAL_SECONDS", "0"))
    if interval > 0:
        while True:
            run_once()
            time.sleep(interval)
    else:
        run_once()