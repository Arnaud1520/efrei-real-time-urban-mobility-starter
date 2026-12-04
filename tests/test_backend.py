from __future__ import annotations
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient

from backend.main import app
from backend.db import fetch_current_kpis, fetch_current_vehicles, fetch_kpi_history

client = TestClient(app)


@patch("backend.main.get_postgres_connection")
def test_health_ok_and_error(mock_conn):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "database": "connected"}

    mock_conn.side_effect = RuntimeError("DB down")
    resp_err = client.get("/health")
    assert resp_err.status_code == 503


@patch("backend.main.fetch_current_kpis")
def test_get_kpis_ok_and_error(mock_kpis):
    mock_kpis.return_value = {
        "kpis": {"total_vehicles": 5000, "critical_battery_vehicles": 120},
        "weather": {"temperature_c": 14.0},
    }
    resp = client.get("/kpis")
    assert resp.status_code == 200
    assert resp.json()["kpis"]["total_vehicles"] == 5000

    mock_kpis.side_effect = RuntimeError("Query error")
    assert client.get("/kpis").status_code == 500


@patch("backend.main.fetch_current_vehicles")
def test_get_vehicles_filtered_and_error(mock_vehicles):
    mock_vehicles.return_value = [
        {"bike_id": "v1", "battery_percent": 12.0, "battery_status": "critical", "is_available": True}
    ]
    resp = client.get("/vehicles?max_battery=20&available_only=true")
    assert resp.status_code == 200
    data = resp.json()
    assert data["count"] == 1
    assert data["vehicles"][0]["bike_id"] == "v1"

    mock_vehicles.side_effect = RuntimeError("Query error")
    assert client.get("/vehicles").status_code == 500


@patch("backend.main.fetch_kpi_history")
def test_get_history_ok_and_error(mock_history):
    mock_history.return_value = [
        {"snapshot_date": "2026-12-04", "avg_battery_percent": 68.5, "critical_battery_vehicles": 110}
    ]
    resp = client.get("/history?snapshot_date=2026-12-04")
    assert resp.status_code == 200
    assert resp.json()["count"] == 1

    mock_history.side_effect = RuntimeError("Cassandra error")
    assert client.get("/history").status_code == 500


@patch("backend.db.get_postgres_connection")
def test_db_fetch_current_kpis_and_vehicles(mock_conn):
    mock_cur = MagicMock()
    mock_cur.fetchone.side_effect = [{"total_vehicles": 100}, {"temperature_c": 15.0}]
    mock_cur.fetchall.return_value = [{"bike_id": "b1", "battery_percent": 15.0}]
    mock_conn.return_value.cursor.return_value.__enter__.return_value = mock_cur

    res_kpis = fetch_current_kpis()
    assert res_kpis["kpis"]["total_vehicles"] == 100

    res_veh = fetch_current_vehicles(
        max_battery=20.0,
        min_battery=5.0,
        min_range_km=1.0,
        available_only=False,
        vehicle_type="dott_bicycle",
    )
    assert len(res_veh) == 1
    assert res_veh[0]["bike_id"] == "b1"


@patch("backend.db.Cluster")
def test_db_fetch_kpi_history(mock_cluster):
    row = SimpleNamespace(
        snapshot_date="2026-12-04",
        ingested_at=datetime(2026, 12, 4, 10, 0, tzinfo=timezone.utc),
        total_vehicles=5000,
        available_vehicles=4800,
        disabled_vehicles=100,
        reserved_vehicles=100,
        critical_battery_vehicles=150,
        avg_battery_percent=70.0,
        avg_range_km=18.0,
        temperature_c=13.0,
        humidity_percent=75,
        precipitation_mm=0.0,
        wind_speed_kmh=12.0,
    )
    mock_cluster.return_value.connect.return_value.execute.return_value = [row]

    history = fetch_kpi_history("2026-12-04")
    assert len(history) == 1
    assert history[0]["total_vehicles"] == 5000