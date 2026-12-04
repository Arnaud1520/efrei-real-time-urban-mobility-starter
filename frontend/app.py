from __future__ import annotations
import os
import pandas as pd
import plotly.express as px
import requests
import streamlit as st
import folium
from streamlit_folium import st_folium

API_URL = os.getenv("BACKEND_API_URL", "http://localhost:8000")

st.set_page_config(
    page_title="Supervision Mobilité Urbaine — Paris",
    page_icon="🚲",
    layout="wide",
)

st.title("🚲 Supervision Temps Réel de la Flotte — Paris")
st.caption("Données Dott GBFS & Météo Open-Meteo • Architecture Médaillon (PostgreSQL & Cassandra)")


@st.cache_data(ttl=30)
def load_kpis() -> dict:
    resp = requests.get(f"{API_URL}/kpis", timeout=10)
    resp.raise_for_status()
    return resp.json()


@st.cache_data(ttl=30)
def load_vehicles(
    max_battery: float,
    min_range_km: float,
    available_only: bool,
    vehicle_type: str,
) -> list[dict]:
    params = {
        "max_battery": max_battery,
        "min_range_km": min_range_km,
        "limit": 5000,
    }
    if available_only:
        params["available_only"] = True
    if vehicle_type != "Tous":
        params["vehicle_type"] = vehicle_type

    resp = requests.get(f"{API_URL}/vehicles", params=params, timeout=15)
    resp.raise_for_status()
    return resp.json().get("vehicles", [])


@st.cache_data(ttl=60)
def load_history() -> list[dict]:
    resp = requests.get(f"{API_URL}/history", params={"limit": 100}, timeout=10)
    resp.raise_for_status()
    return resp.json().get("snapshots", [])


# --- Barre latérale : Filtres interactifs ---
st.sidebar.header("Filtres opérationnels")

critical_mode = st.sidebar.toggle(
    "🚨 Alerte maintenance : batterie < 20 %",
    value=False,
    help="Affiche uniquement les véhicules nécessitant une intervention prioritaire.",
)

if critical_mode:
    max_battery = 20.0
    st.sidebar.info("Mode critique actif : batterie ≤ 20 %")
else:
    max_battery = st.sidebar.slider("Batterie maximale (%)", 0, 100, 100)

min_range_km = st.sidebar.slider("Autonomie minimale (km)", 0.0, 50.0, 0.0, step=1.0)
available_only = st.sidebar.checkbox("Véhicules disponibles uniquement", value=False)
vehicle_type = st.sidebar.selectbox("Type de véhicule", ["Tous", "dott_bicycle", "dott_scooter"])

if st.sidebar.button("🔄 Rafraîchir les données"):
    st.cache_data.clear()
    st.rerun()

# --- Chargement des données depuis l'API FastAPI ---
try:
    kpi_data = load_kpis()
    kpis = kpi_data.get("kpis", {})
    weather = kpi_data.get("weather", {})
    vehicles = load_vehicles(max_battery, min_range_km, available_only, vehicle_type)
    history = load_history()
except Exception as exc:
    st.error(f"Impossible de joindre l'API Backend ({API_URL}) : {exc}")
    st.stop()

# --- Bandeau 1 : KPI Flotte & Météo ---
col1, col2, col3, col4, col5, col6 = st.columns(6)
col1.metric("Total flotte", kpis.get("total_vehicles", 0))
col2.metric("Disponibles", kpis.get("available_vehicles", 0))
col3.metric("Batterie critique (<20%)", kpis.get("critical_battery_vehicles", 0))
col4.metric("Batterie moyenne", f"{kpis.get('avg_battery_percent', 0)} %")
col5.metric("Autonomie moyenne", f"{kpis.get('avg_range_km', 0)} km")
temp = weather.get("temperature_c")
wind = weather.get("wind_speed_kmh")
col6.metric("Météo Paris", f"{temp} °C" if temp is not None else "N/A", f"Vent : {wind} km/h" if wind else None)

if kpis.get("ingested_at"):
    st.caption(f"Dernière collecte : {kpis['ingested_at']} | Véhicules affichés après filtres : **{len(vehicles)}**")

st.divider()

# --- Bandeau 2 : Carte interactive & Répartition ---
left_col, right_col = st.columns([3, 2])

with left_col:
    st.subheader("📍 Localisation des véhicules")
    df_veh = pd.DataFrame(vehicles)

    m = folium.Map(location=[48.8566, 2.3522], zoom_start=12, tiles="CartoDB positron")

    if not df_veh.empty:
        # Limitation à 800 marqueurs sur la carte pour garder une navigation fluide
        sample_df = df_veh.head(800)
        color_map = {"critical": "red", "low": "orange", "good": "green"}

        for row in sample_df.itertuples(index=False):
            color = color_map.get(row.battery_status, "blue")
            popup_txt = (
                f"<b>ID :</b> {row.bike_id}<br>"
                f"<b>Batterie :</b> {row.battery_percent} % ({row.battery_status})<br>"
                f"<b>Autonomie :</b> {row.range_km} km<br>"
                f"<b>Disponible :</b> {'Oui' if row.is_available else 'Non'}"
            )
            folium.CircleMarker(
                location=[row.lat, row.lon],
                radius=4,
                color=color,
                fill=True,
                fill_opacity=0.75,
                popup=folium.Popup(popup_txt, max_width=220),
            ).add_to(m)

    st_folium(m, width=None, height=460, returned_objects=[])

with right_col:
    st.subheader("📊 État des batteries (filtré)")
    if not df_veh.empty:
        fig_hist = px.histogram(
            df_veh,
            x="battery_percent",
            color="battery_status",
            nbins=20,
            color_discrete_map={"critical": "#e74c3c", "low": "#f39c12", "good": "#2ecc71"},
            labels={"battery_percent": "Niveau de batterie (%)", "count": "Nombre de véhicules"},
        )
        fig_hist.update_layout(height=220, margin=dict(l=10, r=10, t=20, b=10), showlegend=True)
        st.plotly_chart(fig_hist, use_container_width=True)

        status_counts = df_veh["battery_status"].value_counts().reset_index()
        status_counts.columns = ["Statut", "Nombre"]
        fig_pie = px.pie(
            status_counts,
            names="Statut",
            values="Nombre",
            color="Statut",
            color_discrete_map={"critical": "#e74c3c", "low": "#f39c12", "good": "#2ecc71"},
            hole=0.45,
        )
        fig_pie.update_layout(height=220, margin=dict(l=10, r=10, t=20, b=10))
        st.plotly_chart(fig_pie, use_container_width=True)
    else:
        st.info("Aucun véhicule ne correspond aux filtres sélectionnés.")

st.divider()

# --- Bandeau 3 : Évolution historique (Cassandra) ---
st.subheader("📈 Évolution temporelle de la flotte (Historique Cassandra)")
if history:
    df_hist = pd.DataFrame(history).sort_values("ingested_at")
    hist_c1, hist_c2 = st.columns(2)

    with hist_c1:
        fig_bat = px.line(
            df_hist,
            x="ingested_at",
            y="avg_battery_percent",
            markers=True,
            title="Batterie moyenne de la flotte (%)",
            labels={"ingested_at": "Horodatage", "avg_battery_percent": "Batterie moyenne (%)"},
        )
        fig_bat.update_layout(height=280, margin=dict(l=10, r=10, t=40, b=10))
        st.plotly_chart(fig_bat, use_container_width=True)

    with hist_c2:
        fig_crit = px.line(
            df_hist,
            x="ingested_at",
            y="critical_battery_vehicles",
            markers=True,
            title="Véhicules en batterie critique (< 20 %)",
            labels={"ingested_at": "Horodatage", "critical_battery_vehicles": "Nombre critique"},
        )
        fig_crit.update_traces(line_color="#e74c3c")
        fig_crit.update_layout(height=280, margin=dict(l=10, r=10, t=40, b=10))
        st.plotly_chart(fig_crit, use_container_width=True)
else:
    st.info("Pas encore assez de snapshots enregistrés dans Cassandra pour afficher l'historique.")