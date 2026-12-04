from __future__ import annotations
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch
import pandas as pd
import pytest

from data_pipeline.bronze import build_bronze_record
from data_pipeline.silver import (
    classify_battery,
    transform_vehicles_silver,
    transform_weather_silver,
)
from data_pipeline.gold import build_gold_kpis
from data_pipeline.etl import (
    load_cassandra_medallion,
    load_postgres_silver_and_gold,
    run_once,
    save_to_lake,
)
from starter.api.dott_api import GBFSError


def test_build_bronze_record():
    now = datetime(2026, 12, 4, 10, 0, 0, tzinfo=timezone.utc)
    rec = build_bronze_record("dott_gbfs", [{"bike_id": "b1"}], now)
    assert rec["ingestion_date"] == "2026-12-04"
    assert rec["source"] == "dott_gbfs"
    assert '"bike_id": "b1"' in rec["raw_payload"]


@pytest.mark.parametrize(
    "battery,expected",
    [
        (10.0, "critical"),
        (19.9, "critical"),
        (20.0, "low"),
        (39.9, "low"),
        (40.0, "good"),
        (95.0, "good"),
    ],
)
def test_classify_battery(battery, expected):
    assert classify_battery(battery) == expected


def test_transform_vehicles_silver_cleaning_and_deduplication():
    now = datetime(2026, 12, 4, 10, 0, 0, tzinfo=timezone.utc)
    raw = [
        {
            "bike_id": "bike-1",
            "vehicle_type_id": "dott_bicycle",
            "lat": 48.8566,
            "lon": 2.3522,
            "current_fuel_percent": 0.15,
            "current_range_meters": 5000,
            "is_disabled": False,
            "is_reserved": False,
            "last_reported": 1700000000,
        },
        {
            "bike_id": "bike-1",
            "vehicle_type_id": "dott_bicycle",
            "lat": 48.8566,
            "lon": 2.3522,
            "current_fuel_percent": 85.0,
            "current_range_meters": 25000,
            "is_disabled": False,
            "is_reserved": False,
            "last_reported": 1700000100,
        },
        {
            "bike_id": "bike-lyon",
            "lat": 45.7640,
            "lon": 4.8357,
            "current_fuel_percent": 0.80,
            "current_range_meters": 20000,
        },
        {
            "bike_id": "bike-broken",
            "lat": None,
            "lon": 2.35,
            "current_fuel_percent": 0.50,
            "current_range_meters": 10000,
        },
    ]

    df = transform_vehicles_silver(raw, now)
    assert len(df) == 1
    row = df.iloc[0]
    assert row["bike_id"] == "bike-1"
    assert row["battery_percent"] == 85.0
    assert row["range_km"] == 25.0
    assert row["battery_status"] == "good"
    assert bool(row["is_available"]) is True


def test_transform_vehicles_silver_empty():
    now = datetime(2026, 12, 4, 10, 0, 0, tzinfo=timezone.utc)
    assert transform_vehicles_silver([], now).empty


def test_transform_weather_and_build_gold_kpis():
    now = datetime(2026, 12, 4, 10, 0, 0, tzinfo=timezone.utc)
    raw_weather = {
        "current": {
            "time": "2026-12-04T10:00",
            "temperature_2m": 12.5,
            "relative_humidity_2m": 78,
            "precipitation": 0.0,
            "wind_speed_10m": 14.2,
        }
    }
    weather = transform_weather_silver(raw_weather, now)
    assert weather["temperature_c"] == 12.5

    df_silver = pd.DataFrame(
        [
            {"is_available": True, "is_disabled": False, "is_reserved": False, "battery_percent": 15.0, "range_km": 4.0},
            {"is_available": False, "is_disabled": True, "is_reserved": False, "battery_percent": 65.0, "range_km": 20.0},
        ]
    )
    kpis = build_gold_kpis(df_silver, weather, now)
    assert kpis["total_vehicles"] == 2
    assert kpis["available_vehicles"] == 1
    assert kpis["disabled_vehicles"] == 1
    assert kpis["critical_battery_vehicles"] == 1
    assert kpis["avg_battery_percent"] == 40.0
    assert kpis["avg_range_km"] == 12.0


def test_build_gold_kpis_empty():
    now = datetime(2026, 12, 4, 10, 0, 0, tzinfo=timezone.utc)
    kpis = build_gold_kpis(pd.DataFrame(), {"temperature_c": 10.0}, now)
    assert kpis["total_vehicles"] == 0
    assert kpis["avg_battery_percent"] == 0.0


@patch("data_pipeline.etl.execute_values")
@patch("data_pipeline.etl.psycopg2.connect")
def test_load_postgres_silver_and_gold(mock_connect, mock_exec_values):
    now = datetime(2026, 12, 4, 10, 0, 0, tzinfo=timezone.utc)
    df_silver = pd.DataFrame(
        [
            {
                "bike_id": "b1",
                "vehicle_type_id": "dott_bicycle",
                "lat": 48.85,
                "lon": 2.35,
                "battery_percent": 80.0,
                "range_km": 20.0,
                "is_disabled": False,
                "is_reserved": False,
                "is_available": True,
                "battery_status": "good",
                "last_reported": pd.NaT,
                "ingested_at": now,
            }
        ]
    )
    weather = {
        "recorded_at": now,
        "temperature_c": 12.0,
        "humidity_percent": 70,
        "precipitation_mm": 0.0,
        "wind_speed_kmh": 10.0,
        "ingested_at": now,
    }
    kpis = build_gold_kpis(df_silver, weather, now)

    load_postgres_silver_and_gold(df_silver, weather, kpis)
    assert mock_connect.called
    assert mock_exec_values.called


@patch("data_pipeline.etl.Cluster")
def test_load_cassandra_medallion(mock_cluster):
    now = datetime(2026, 12, 4, 10, 0, 0, tzinfo=timezone.utc)
    mock_session = MagicMock()
    mock_cluster.return_value.connect.return_value = mock_session

    bronze = [build_bronze_record("dott_gbfs", [], now)]
    df_silver = pd.DataFrame(
        [
            {
                "bike_id": "b1",
                "vehicle_type_id": "dott_bicycle",
                "lat": 48.85,
                "lon": 2.35,
                "battery_percent": 80.0,
                "range_km": 20.0,
                "is_disabled": False,
                "is_reserved": False,
                "is_available": True,
                "battery_status": "good",
            }
        ]
    )
    kpis = build_gold_kpis(
        df_silver,
        {"temperature_c": 12.0, "humidity_percent": 70, "precipitation_mm": 0.0, "wind_speed_kmh": 10.0},
        now,
    )

    load_cassandra_medallion(bronze, df_silver, kpis)
    assert mock_session.execute.called
    assert mock_cluster.return_value.shutdown.called


def test_save_to_lake(tmp_path, monkeypatch):
    monkeypatch.setenv("PARQUET_LAKE_DIR", str(tmp_path))
    now = datetime(2026, 12, 4, 10, 0, 0, tzinfo=timezone.utc)
    df_silver = pd.DataFrame([{"bike_id": "b1", "battery_percent": 50.0}])
    kpis = {"snapshot_date": "2026-12-04", "total_vehicles": 1}

    save_to_lake([{"bike_id": "b1"}], {"current": {}}, df_silver, kpis, now)
    assert (tmp_path / "bronze" / "date=2026-12-04" / "dott_100000.json").exists()
    assert (tmp_path / "silver" / "date=2026-12-04" / "vehicles_100000.parquet").exists()
    assert (tmp_path / "gold" / "date=2026-12-04" / "kpis_100000.parquet").exists()


@patch("data_pipeline.etl.save_to_lake")
@patch("data_pipeline.etl.load_cassandra_medallion")
@patch("data_pipeline.etl.load_postgres_silver_and_gold")
@patch("data_pipeline.etl.get_current_weather")
@patch("data_pipeline.etl.get_vehicles")
def test_run_once_success_and_api_error(mock_veh, mock_weather, mock_pg, mock_cass, mock_lake):
    mock_veh.return_value = [
        {"bike_id": "b1", "lat": 48.85, "lon": 2.35, "current_fuel_percent": 0.7, "current_range_meters": 15000}
    ]
    mock_weather.return_value = {"current": {"temperature_2m": 15.0}}

    run_once()
    assert mock_pg.called
    assert mock_cass.called
    assert mock_lake.called

    mock_veh.side_effect = GBFSError("API down")
    run_once()  # Doit gérer l'erreur proprement sans lever d'exception