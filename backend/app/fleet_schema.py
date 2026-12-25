TENANT_V3 = """
CREATE TABLE buses (
 id uuid PRIMARY KEY, name text NOT NULL, registration text UNIQUE NOT NULL,
 capacity integer NOT NULL CHECK(capacity BETWEEN 1 AND 200),
 status text NOT NULL CHECK(status IN ('active','maintenance','inactive')),
 created_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE drivers (
 id uuid PRIMARY KEY, name text NOT NULL, phone text NOT NULL DEFAULT '',
 licence_number text UNIQUE NOT NULL, licence_expires_on date NOT NULL,
 active boolean NOT NULL DEFAULT true, created_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE devices (
 id uuid PRIMARY KEY, name text NOT NULL, serial_number text UNIQUE NOT NULL,
 active boolean NOT NULL DEFAULT true, token_hash text UNIQUE, token_expires_at timestamptz,
 activation_hash text, activation_expires_at timestamptz, activation_attempts integer NOT NULL DEFAULT 0,
 last_seen_at timestamptz, battery_percent integer CHECK(battery_percent BETWEEN 0 AND 100),
 gps_enabled boolean, app_version text, created_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE bus_assignments (
 id uuid PRIMARY KEY, bus_id uuid NOT NULL REFERENCES buses(id), driver_id uuid REFERENCES drivers(id),
 device_id uuid REFERENCES devices(id), assigned_by uuid NOT NULL,
 started_at timestamptz NOT NULL DEFAULT now(), ended_at timestamptz,
 CHECK(driver_id IS NOT NULL OR device_id IS NOT NULL));
CREATE UNIQUE INDEX assigned_bus ON bus_assignments(bus_id) WHERE ended_at IS NULL;
CREATE UNIQUE INDEX assigned_driver ON bus_assignments(driver_id) WHERE ended_at IS NULL AND driver_id IS NOT NULL;
CREATE UNIQUE INDEX assigned_device ON bus_assignments(device_id) WHERE ended_at IS NULL AND device_id IS NOT NULL;
CREATE INDEX assignment_history ON bus_assignments(bus_id,started_at DESC);
"""
