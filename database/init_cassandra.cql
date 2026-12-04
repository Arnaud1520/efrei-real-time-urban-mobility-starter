CREATE KEYSPACE IF NOT EXISTS urban_mobility
WITH replication = {'class': 'NetworkTopologyStrategy', 'datacenter1': 3};

USE urban_mobility;

-- COUCHE BRONZE : payloads JSON bruts horodatés
CREATE TABLE IF NOT EXISTS bronze_raw_ingestions (
    ingestion_date text,
    ingested_at timestamp,
    source text,
    raw_payload text,
    PRIMARY KEY ((ingestion_date), ingested_at, source)
) WITH CLUSTERING ORDER BY (ingested_at DESC, source ASC);

-- COUCHE SILVER : snapshots historiques des véhicules nettoyés
CREATE TABLE IF NOT EXISTS silver_vehicle_snapshots (
    snapshot_date text,
    ingested_at timestamp,
    bike_id text,
    vehicle_type_id text,
    lat double,
    lon double,
    battery_percent double,
    range_km double,
    is_available boolean,
    battery_status text,
    PRIMARY KEY ((snapshot_date), ingested_at, bike_id)
) WITH CLUSTERING ORDER BY (ingested_at DESC, bike_id ASC);

-- COUCHE GOLD : historique des indicateurs agrégés et météo
CREATE TABLE IF NOT EXISTS gold_kpi_snapshots (
    snapshot_date text,
    ingested_at timestamp,
    total_vehicles int,
    available_vehicles int,
    disabled_vehicles int,
    reserved_vehicles int,
    critical_battery_vehicles int,
    avg_battery_percent double,
    avg_range_km double,
    temperature_c double,
    humidity_percent double,
    precipitation_mm double,
    wind_speed_kmh double,
    PRIMARY KEY ((snapshot_date), ingested_at)
) WITH CLUSTERING ORDER BY (ingested_at DESC);