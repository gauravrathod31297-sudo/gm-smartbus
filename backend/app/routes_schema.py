TENANT_V4 = """
CREATE TABLE stops (
 id uuid PRIMARY KEY, name text NOT NULL, name_hi text, name_gu text,
 latitude numeric(9,6) NOT NULL CHECK(latitude BETWEEN -90 AND 90),
 longitude numeric(9,6) NOT NULL CHECK(longitude BETWEEN -180 AND 180),
 location geometry(Point,4326) NOT NULL, address text NOT NULL DEFAULT '', landmark text NOT NULL DEFAULT '',
 active boolean NOT NULL DEFAULT true, created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now());
CREATE INDEX stops_location_gix ON stops USING gist(location);
CREATE TABLE routes (
 id uuid PRIMARY KEY, name text NOT NULL, code text UNIQUE NOT NULL, status text NOT NULL DEFAULT 'active' CHECK(status IN ('active','inactive')),
 created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE route_versions (
 id uuid PRIMARY KEY, route_id uuid NOT NULL REFERENCES routes(id), version integer NOT NULL CHECK(version>0), active boolean NOT NULL DEFAULT true,
 shape geometry(LineString,4326), distance_m numeric(12,2) NOT NULL DEFAULT 0 CHECK(distance_m>=0),
 created_by uuid NOT NULL, created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(route_id,version));
CREATE UNIQUE INDEX route_active_version ON route_versions(route_id) WHERE active;
CREATE TABLE route_stops (
 id uuid PRIMARY KEY, route_version_id uuid NOT NULL REFERENCES route_versions(id) ON DELETE CASCADE,
 stop_id uuid NOT NULL REFERENCES stops(id), direction text NOT NULL CHECK(direction IN ('up','down')),
 sequence integer NOT NULL CHECK(sequence>0), created_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(route_version_id,direction,sequence), UNIQUE(route_version_id,direction,stop_id));
CREATE INDEX route_stops_order ON route_stops(route_version_id,direction,sequence);
"""

TENANT_V8 = """
ALTER TABLE route_stops ADD COLUMN name text;
ALTER TABLE route_stops ADD COLUMN name_hi text;
ALTER TABLE route_stops ADD COLUMN name_gu text;
ALTER TABLE route_stops ADD COLUMN latitude numeric(9,6);
ALTER TABLE route_stops ADD COLUMN longitude numeric(9,6);
ALTER TABLE route_stops ADD COLUMN location geometry(Point,4326);
ALTER TABLE route_stops ADD COLUMN address text;
ALTER TABLE route_stops ADD COLUMN landmark text;
ALTER TABLE route_stops ADD COLUMN stop_active boolean;
UPDATE route_stops rs SET name=s.name,name_hi=s.name_hi,name_gu=s.name_gu,
 latitude=s.latitude,longitude=s.longitude,location=s.location,address=s.address,
 landmark=s.landmark,stop_active=s.active FROM stops s WHERE s.id=rs.stop_id;
ALTER TABLE route_stops ALTER COLUMN name SET NOT NULL;
ALTER TABLE route_stops ALTER COLUMN latitude SET NOT NULL;
ALTER TABLE route_stops ALTER COLUMN longitude SET NOT NULL;
ALTER TABLE route_stops ALTER COLUMN location SET NOT NULL;
ALTER TABLE route_stops ALTER COLUMN address SET NOT NULL;
ALTER TABLE route_stops ALTER COLUMN landmark SET NOT NULL;
ALTER TABLE route_stops ALTER COLUMN stop_active SET NOT NULL;
ALTER TABLE route_versions ADD COLUMN up_shape geometry(LineString,4326);
ALTER TABLE route_versions ADD COLUMN down_shape geometry(LineString,4326);
ALTER TABLE route_versions ADD COLUMN up_distance_m numeric(12,2) NOT NULL DEFAULT 0;
ALTER TABLE route_versions ADD COLUMN down_distance_m numeric(12,2) NOT NULL DEFAULT 0;
WITH shapes AS (
 SELECT route_version_id,
 CASE WHEN count(*) FILTER (WHERE direction='up') >= 2
   THEN ST_MakeLine(location ORDER BY sequence) FILTER (WHERE direction='up') END AS up_shape,
 CASE WHEN count(*) FILTER (WHERE direction='down') >= 2
   THEN ST_MakeLine(location ORDER BY sequence) FILTER (WHERE direction='down') END AS down_shape
 FROM route_stops GROUP BY route_version_id)
UPDATE route_versions v SET up_shape=shapes.up_shape,down_shape=shapes.down_shape,
 up_distance_m=COALESCE(ST_Length(shapes.up_shape::geography),0),
 down_distance_m=COALESCE(ST_Length(shapes.down_shape::geography),0),
 distance_m=COALESCE(ST_Length(shapes.up_shape::geography),0)+COALESCE(ST_Length(shapes.down_shape::geography),0),
 shape=COALESCE(shapes.up_shape,shapes.down_shape)
FROM shapes WHERE v.id=shapes.route_version_id;
"""
