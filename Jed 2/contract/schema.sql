-- Heimdall canonical schema — PostgreSQL + PostGIS
-- This is the single source of truth for the data model. Change it here first.

CREATE EXTENSION IF NOT EXISTS postgis;

-- ---------------------------------------------------------------------------
-- sensors: one row per deployed phone
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS sensors (
    sensor_id     VARCHAR(64) PRIMARY KEY,          -- unique, client-generated device id
    device_model  VARCHAR(100),
    label         VARCHAR(100),                     -- human name, e.g. "Phone_Sensor_Alpha"
    last_seen     TIMESTAMPTZ,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------------
-- signal_logs: every discovered signal (Wi-Fi / BLE / Cell / Drone)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS signal_logs (
    log_id          BIGSERIAL PRIMARY KEY,
    sensor_id       VARCHAR(64) NOT NULL REFERENCES sensors(sensor_id) ON DELETE CASCADE,
    captured_at     TIMESTAMPTZ NOT NULL,
    phone_location  GEOMETRY(Point, 4326) NOT NULL,   -- GPS of the phone at capture
    location_accuracy_m NUMERIC(7,2),                 -- horizontal accuracy in meters
    signal_type     VARCHAR(10) NOT NULL
                    CHECK (signal_type IN ('WIFI','BLE','CELL','DRONE','CAMERA')),
    hardware_mac    VARCHAR(64),                      -- BSSID / MAC / Cell ID
    entity_name     VARCHAR(128),                     -- SSID / broadcast name
    rssi            INT,                              -- signal strength (dBm)
    frequency_mhz   INT,                              -- Wi-Fi/cell channel frequency
    raw_payload     JSONB,                            -- catch-all metadata
    ingested_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------------
-- drone_telemetry: decoded OpenDroneID / Remote ID payload for DRONE logs
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS drone_telemetry (
    telemetry_id     BIGSERIAL PRIMARY KEY,
    log_id           BIGINT NOT NULL REFERENCES signal_logs(log_id) ON DELETE CASCADE,
    drone_serial     VARCHAR(128) NOT NULL,            -- Remote ID / serial
    drone_location   GEOMETRY(Point, 4326) NOT NULL,
    altitude_m       NUMERIC(7,2),
    pilot_location   GEOMETRY(Point, 4326),            -- NULL if not broadcast
    speed_mps        NUMERIC(6,2),                     -- horizontal speed, m/s
    heading_deg      NUMERIC(5,2),
    ua_type          VARCHAR(48),                      -- OpenDroneID UA type, e.g. "Helicopter/Multirotor"
    height_m         NUMERIC(7,2),                     -- drone-broadcast height (above ground OR takeoff)
    height_agl       BOOLEAN                           -- true = height is Above Ground Level; false = above takeoff
);

-- ---------------------------------------------------------------------------
-- Indexes: spatial (GIST) for bbox queries, temporal (BRIN) for time windows
-- ---------------------------------------------------------------------------
CREATE INDEX IF NOT EXISTS idx_signal_logs_phone_geo   ON signal_logs USING GIST (phone_location);
CREATE INDEX IF NOT EXISTS idx_signal_logs_captured    ON signal_logs USING BRIN (captured_at);
CREATE INDEX IF NOT EXISTS idx_signal_logs_type        ON signal_logs (signal_type);
CREATE INDEX IF NOT EXISTS idx_signal_logs_sensor      ON signal_logs (sensor_id);
CREATE INDEX IF NOT EXISTS idx_signal_logs_mac         ON signal_logs (hardware_mac);
CREATE INDEX IF NOT EXISTS idx_drone_tel_geo           ON drone_telemetry USING GIST (drone_location);
CREATE INDEX IF NOT EXISTS idx_drone_tel_pilot_geo     ON drone_telemetry USING GIST (pilot_location);
CREATE INDEX IF NOT EXISTS idx_drone_tel_serial        ON drone_telemetry (drone_serial);
CREATE INDEX IF NOT EXISTS idx_drone_tel_log           ON drone_telemetry (log_id);

-- ---------------------------------------------------------------------------
-- Users: dashboard/app access accounts. Auth is HTTP Basic against these rows;
-- passwords are stored only as pbkdf2-sha256 hashes. Drone data itself is global
-- (every authenticated user sees the same pool) — these rows gate access, not data.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS users (
    username      VARCHAR(64) PRIMARY KEY,
    password_hash TEXT        NOT NULL,      -- pbkdf2_sha256$iterations$salt_hex$hash_hex
    is_admin      BOOLEAN     NOT NULL DEFAULT FALSE,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Which Jed user account's phone captured each detection. Nullable: rows ingested
-- before accounts existed keep NULL (legacy) and are never dropped. Added via
-- idempotent ALTER so existing signal_logs data is preserved on upgrade.
ALTER TABLE signal_logs ADD COLUMN IF NOT EXISTS uploaded_by VARCHAR(64);
CREATE INDEX IF NOT EXISTS idx_signal_logs_uploaded_by ON signal_logs (uploaded_by);
