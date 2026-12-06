from __future__ import annotations
from datetime import datetime, timezone
from typing import Optional
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator

from backend.db import (
    fetch_current_kpis,
    fetch_current_vehicles,
    fetch_kpi_history,
    get_postgres_connection,
)

app = FastAPI(
    title="API Mobilité Urbaine Paris",
    description="API REST exposant les données courantes (PostgreSQL) et historiques (Cassandra).",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

Instrumentator().instrument(app).expose(app)


@app.get("/health", tags=["Système"])
def health_check():
    """Vérifie l'état de l'API et la connexion à PostgreSQL."""
    try:
        conn = get_postgres_connection()
        conn.close()
        return {"status": "ok", "database": "connected"}
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Base de données indisponible : {exc}") from exc


@app.get("/kpis", tags=["Indicateurs"])
def get_kpis():
    """Retourne les KPI globaux actuels et les conditions météo."""
    try:
        return fetch_current_kpis()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Erreur lors de la lecture des KPI : {exc}") from exc


@app.get("/vehicles", tags=["Flotte"])
def get_vehicles_list(
    max_battery: Optional[float] = Query(None, ge=0, le=100, description="Batterie maximale (%)"),
    min_battery: Optional[float] = Query(None, ge=0, le=100, description="Batterie minimale (%)"),
    min_range_km: Optional[float] = Query(None, ge=0, description="Autonomie minimale (km)"),
    available_only: Optional[bool] = Query(None, description="Filtrer uniquement les véhicules disponibles"),
    vehicle_type: Optional[str] = Query(None, description="Type de véhicule (ex: dott_bicycle)"),
    limit: int = Query(5000, ge=1, le=10000, description="Nombre maximum de véhicules retournés"),
):
    """Retourne la liste des véhicules filtrée selon les critères du tableau de bord."""
    try:
        vehicles = fetch_current_vehicles(
            max_battery=max_battery,
            min_battery=min_battery,
            min_range_km=min_range_km,
            available_only=available_only,
            vehicle_type=vehicle_type,
            limit=limit,
        )
        return {"count": len(vehicles), "vehicles": vehicles}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Erreur lors de la récupération des véhicules : {exc}") from exc


@app.get("/history", tags=["Historique"])
def get_history(
    snapshot_date: Optional[str] = Query(
        None,
        description="Date au format YYYY-MM-DD (par défaut : aujourd'hui UTC)",
    ),
    limit: int = Query(100, ge=1, le=1000),
):
    """Retourne l'évolution temporelle des KPI depuis Cassandra."""
    target_date = snapshot_date or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    try:
        snapshots = fetch_kpi_history(snapshot_date=target_date, limit=limit)
        return {"date": target_date, "count": len(snapshots), "snapshots": snapshots}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Erreur lors de la lecture de l'historique : {exc}") from exc