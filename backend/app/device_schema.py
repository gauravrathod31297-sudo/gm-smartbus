TENANT_V6 = """
ALTER TABLE devices ADD COLUMN platform text NOT NULL DEFAULT 'android'
  CHECK(platform IN ('android','linux'));
"""
TENANT_V7 = """
CREATE TABLE device_locations (
 id uuid PRIMARY KEY, device_id uuid NOT NULL REFERENCES devices(id),
 sequence bigint NOT NULL CHECK(sequence>0), recorded_at timestamptz NOT NULL,
 latitude numeric(9,6) NOT NULL CHECK(latitude BETWEEN -90 AND 90),
 longitude numeric(9,6) NOT NULL CHECK(longitude BETWEEN -180 AND 180),
 accuracy_m numeric(8,2) NOT NULL CHECK(accuracy_m BETWEEN 0 AND 500),
 speed_mps numeric(8,2) NOT NULL CHECK(speed_mps BETWEEN 0 AND 100),
 location geometry(Point,4326) NOT NULL,
 received_at timestamptz NOT NULL DEFAULT now(), UNIQUE(device_id,sequence));
CREATE INDEX device_locations_latest ON device_locations(device_id,recorded_at DESC);
CREATE INDEX device_locations_geo ON device_locations USING gist(location);
"""
TENANT_V9 = """
CREATE TABLE device_trips (
 id uuid PRIMARY KEY, device_id uuid NOT NULL REFERENCES devices(id), bus_id uuid NOT NULL REFERENCES buses(id),
 route_id uuid NOT NULL REFERENCES routes(id), route_version_id uuid NOT NULL REFERENCES route_versions(id),
 direction text NOT NULL CHECK(direction IN ('up','down')),
 started_at timestamptz NOT NULL, ended_at timestamptz,
 received_at timestamptz NOT NULL DEFAULT now(),
 CHECK(ended_at IS NULL OR ended_at>=started_at));
CREATE UNIQUE INDEX device_trips_one_open ON device_trips(device_id) WHERE ended_at IS NULL;
CREATE INDEX device_trips_history ON device_trips(started_at DESC,id);
ALTER TABLE device_locations ADD COLUMN trip_id uuid REFERENCES device_trips(id);
CREATE INDEX device_locations_trip ON device_locations(trip_id,recorded_at);
"""
TENANT_V13 = """
ALTER TABLE devices DROP CONSTRAINT devices_platform_check;
ALTER TABLE devices ADD CONSTRAINT devices_platform_check CHECK(platform IN ('android','linux','iphone_web'));
"""
