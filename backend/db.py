from __future__ import annotations
import os
from typing import Any, Optional
import psycopg2
from psycopg2.extras import RealDictCursor
from cassandra.cluster import Cluster
from cassandra.policies import WhiteListRoundRobinPolicy
from dotenv import load_dotenv

load_dotenv()


def get_postgres_connection():
    """Ouvre une connexion vers la base PostgreSQL."""
    return psycopg2.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        user=os.getenv("POSTGRES_USER", "mobility"),
        password=os.getenv("POSTGRES_PASSWORD", "mobility_pass"),
        dbname=os.getenv("POSTGRES_DB", "urban_mobility"),
        cursor_factory=RealDictCursor,
    )


def fetch_current_kpis() -> dict[str, Any]:
    """Récupère les KPI Gold courants et la météo Silver courante dans PostgreSQL."""
    conn = get_postgres_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM gold_kpi_current WHERE id = 1;")
            kpi = cur.fetchone() or {}
            cur.execute("SELECT * FROM silver_weather_current WHERE id = 1;")
            weather = cur.fetchone() or {}
        return {"kpis": dict(kpi), "weather": dict(weather)}
    finally:
        conn.close()


def fetch_current_vehicles(
    max_battery: Optional[float] = None,
    min_battery: Optional[float] = None,
    min_range_km: Optional[float] = None,
    available_only: Optional[bool] = None,
    vehicle_type: Optional[str] = None,
    limit: int = 5000,
) -> list[dict[str, Any]]:
    """Récupère la flotte courante filtrée depuis PostgreSQL."""
    conn = get_postgres_connection()
    try:
        conditions = []
        params: list[Any] = []

        if max_battery is not None:
            conditions.append("battery_percent <= %s")
            params.append(max_battery)
        if min_battery is not None:
            conditions.append("battery_percent >= %s")
            params.append(min_battery)
        if min_range_km is not None:
            conditions.append("range_km >= %s")
            params.append(min_range_km)
        if available_only is True:
            conditions.append("is_available = TRUE")
        elif available_only is False:
            conditions.append("is_available = FALSE")
        if vehicle_type:
            conditions.append("vehicle_type_id = %s")
            params.append(vehicle_type)

        where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        query = f"""
            SELECT bike_id, vehicle_type_id, lat, lon, battery_percent,
                   range_km, is_disabled, is_reserved, is_available,
                   battery_status, last_reported, ingested_at
            FROM silver_vehicles_current
            {where_clause}
            ORDER BY battery_percent ASC
            LIMIT %s;
        """
        params.append(limit)

        with conn.cursor() as cur:
            cur.execute(query, params)
            rows = cur.fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def fetch_kpi_history(snapshot_date: str, limit: int = 100) -> list[dict[str, Any]]:
    """Récupère l'historique des snapshots KPI Gold depuis Cassandra pour une date donnée."""
    hosts = os.getenv("CASSANDRA_HOSTS", "localhost").split(",")
    port = int(os.getenv("CASSANDRA_PORT", "9042"))
    keyspace = os.getenv("CASSANDRA_KEYSPACE", "urban_mobility")

    cluster = Cluster(
        hosts,
        port=port,
        load_balancing_policy=WhiteListRoundRobinPolicy(hosts),
    )
    session = cluster.connect()
    try:
        query = f"""
            SELECT snapshot_date, ingested_at, total_vehicles, available_vehicles,
                   disabled_vehicles, reserved_vehicles, critical_battery_vehicles,
                   avg_battery_percent, avg_range_km, temperature_c,
                   humidity_percent, precipitation_mm, wind_speed_kmh
            FROM {keyspace}.gold_kpi_snapshots
            WHERE snapshot_date = %s
            LIMIT %s;
        """
        rows = session.execute(query, (snapshot_date, limit))
        return [
            {
                "snapshot_date": r.snapshot_date,
                "ingested_at": r.ingested_at.isoformat() if r.ingested_at else None,
                "total_vehicles": r.total_vehicles,
                "available_vehicles": r.available_vehicles,
                "disabled_vehicles": r.disabled_vehicles,
                "reserved_vehicles": r.reserved_vehicles,
                "critical_battery_vehicles": r.critical_battery_vehicles,
                "avg_battery_percent": r.avg_battery_percent,
                "avg_range_km": r.avg_range_km,
                "temperature_c": r.temperature_c,
                "humidity_percent": r.humidity_percent,
                "precipitation_mm": r.precipitation_mm,
                "wind_speed_kmh": r.wind_speed_kmh,
            }
            for r in rows
        ]
    finally:
        cluster.shutdown()