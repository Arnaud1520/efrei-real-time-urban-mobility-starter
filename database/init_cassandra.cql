-- En local, SimpleStrategy avec RF=1 (sur Kubernetes, on passera à RF=3 sur 3 nœuds)
CREATE KEYSPACE IF NOT EXISTS urban_mobility
WITH replication = {'class': 'SimpleStrategy', 'replication_factor': 1};

USE urban_mobility;

CREATE TABLE IF NOT EXISTS kpi_snapshots (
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

CREATE TABLE IF NOT EXISTS vehicle_snapshots (
    snapshot_date text,
    ingested_at timestamp,
    bike_id text,
    vehicle_type_id text,
    lat double,
    lon double,
    battery_percent double,
    range_km double,
    is_available boolean,
    PRIMARY KEY ((snapshot_date), ingested_at, bike_id)
) WITH CLUSTERING ORDER BY (ingested_at DESC, bike_id ASC);