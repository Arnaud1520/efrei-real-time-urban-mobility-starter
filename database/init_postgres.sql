-- COUCHE SILVER : état courant nettoyé des véhicules et de la météo
CREATE TABLE IF NOT EXISTS silver_vehicles_current (
    bike_id VARCHAR(100) PRIMARY KEY,
    vehicle_type_id VARCHAR(50) NOT NULL,
    lat DOUBLE PRECISION NOT NULL,
    lon DOUBLE PRECISION NOT NULL,
    battery_percent DOUBLE PRECISION NOT NULL,
    range_km DOUBLE PRECISION NOT NULL,
    is_disabled BOOLEAN NOT NULL,
    is_reserved BOOLEAN NOT NULL,
    is_available BOOLEAN NOT NULL,
    battery_status VARCHAR(20) NOT NULL,
    last_reported TIMESTAMP WITH TIME ZONE,
    ingested_at TIMESTAMP WITH TIME ZONE NOT NULL
);

CREATE TABLE IF NOT EXISTS silver_weather_current (
    id INTEGER PRIMARY KEY DEFAULT 1,
    recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
    temperature_c DOUBLE PRECISION,
    humidity_percent DOUBLE PRECISION,
    precipitation_mm DOUBLE PRECISION,
    wind_speed_kmh DOUBLE PRECISION,
    ingested_at TIMESTAMP WITH TIME ZONE NOT NULL
);

-- COUCHE GOLD : indicateurs agrégés courants pour le dashboard
CREATE TABLE IF NOT EXISTS gold_kpi_current (
    id INTEGER PRIMARY KEY DEFAULT 1,
    ingested_at TIMESTAMP WITH TIME ZONE NOT NULL,
    total_vehicles INTEGER NOT NULL,
    available_vehicles INTEGER NOT NULL,
    disabled_vehicles INTEGER NOT NULL,
    reserved_vehicles INTEGER NOT NULL,
    critical_battery_vehicles INTEGER NOT NULL,
    avg_battery_percent DOUBLE PRECISION NOT NULL,
    avg_range_km DOUBLE PRECISION NOT NULL
);