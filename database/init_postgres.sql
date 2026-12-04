CREATE TABLE IF NOT EXISTS vehicles_current (
    bike_id VARCHAR(100) PRIMARY KEY,
    vehicle_type_id VARCHAR(50) NOT NULL,
    lat DOUBLE PRECISION NOT NULL,
    lon DOUBLE PRECISION NOT NULL,
    battery_percent DOUBLE PRECISION NOT NULL,
    range_km DOUBLE PRECISION NOT NULL,
    is_disabled BOOLEAN NOT NULL,
    is_reserved BOOLEAN NOT NULL,
    is_available BOOLEAN NOT NULL,
    battery_status VARCHAR(20) NOT NULL, -- 'critical', 'low', 'good'
    last_reported TIMESTAMP WITH TIME ZONE,
    ingested_at TIMESTAMP WITH TIME ZONE NOT NULL
);

CREATE TABLE IF NOT EXISTS weather_current (
    id INTEGER PRIMARY KEY DEFAULT 1,
    recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
    temperature_c DOUBLE PRECISION,
    humidity_percent DOUBLE PRECISION,
    precipitation_mm DOUBLE PRECISION,
    wind_speed_kmh DOUBLE PRECISION,
    ingested_at TIMESTAMP WITH TIME ZONE NOT NULL
);