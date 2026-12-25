"""Forward-only, transactional per-database migrations. Run before deploying new code."""
import psycopg
from psycopg.rows import dict_row
from .db import master, tenant_dsn
from .fleet_schema import TENANT_V3
from .routes_schema import TENANT_V4,TENANT_V8
from .device_schema import TENANT_V6,TENANT_V7,TENANT_V9,TENANT_V13

COMMON_V2 = """
CREATE TABLE mail_outbox (
 id uuid PRIMARY KEY, recipient text NOT NULL, subject text NOT NULL, body text NOT NULL,
 purpose text NOT NULL, status text NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','sent','failed','expired')),
 attempts integer NOT NULL DEFAULT 0, next_attempt_at timestamptz NOT NULL DEFAULT now(),
 expires_at timestamptz NOT NULL, created_at timestamptz NOT NULL DEFAULT now(), sent_at timestamptz,
 last_error text);
CREATE INDEX mail_outbox_due ON mail_outbox(next_attempt_at) WHERE status='pending';
"""
MASTER_V2 = """
ALTER TABLE clients ADD COLUMN plan text NOT NULL DEFAULT 'Trial';
ALTER TABLE clients ADD COLUMN licence_expires_at timestamptz NOT NULL DEFAULT (now()+interval '30 days');
ALTER TABLE clients ADD COLUMN max_users integer NOT NULL DEFAULT 25 CHECK(max_users>0);
"""
MASTER_V5 = """
CREATE TABLE client_applications (
 id uuid PRIMARY KEY, code text UNIQUE NOT NULL, company_name text NOT NULL,
 contact_name text NOT NULL, contact_email text NOT NULL, contact_phone text NOT NULL,
 notes text NOT NULL DEFAULT '', status text NOT NULL DEFAULT 'pending'
 CHECK(status IN ('pending','approved','rejected')),
 client_id uuid UNIQUE REFERENCES clients(id), reviewed_by uuid REFERENCES users(id),
 reviewed_at timestamptz, created_at timestamptz NOT NULL DEFAULT now());
CREATE INDEX client_applications_status_date ON client_applications(status,created_at DESC);
"""
TENANT_V11 = """
CREATE TABLE device_alert_state (
 device_id uuid PRIMARY KEY REFERENCES devices(id) ON DELETE CASCADE,
 trip_id uuid NOT NULL REFERENCES device_trips(id),
 status text NOT NULL CHECK(status IN ('online','offline')),
 changed_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE device_events (
 id uuid PRIMARY KEY, device_id uuid NOT NULL REFERENCES devices(id),
 trip_id uuid REFERENCES device_trips(id),
 kind text NOT NULL CHECK(kind IN ('offline','recovered')),
 occurred_at timestamptz NOT NULL DEFAULT now());
CREATE INDEX device_events_recent ON device_events(occurred_at DESC,id DESC);
"""
TENANT_V12 = """
CREATE TABLE device_commands (
 id uuid PRIMARY KEY, device_id uuid NOT NULL REFERENCES devices(id),
 kind text NOT NULL CHECK(kind IN ('announcement_test')),
 payload jsonb NOT NULL, status text NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','done','failed')),
 created_at timestamptz NOT NULL DEFAULT now(), expires_at timestamptz NOT NULL,
 handled_at timestamptz, result text);
CREATE INDEX device_commands_pending ON device_commands(device_id,created_at) WHERE status='pending';
"""
TENANT_V14 = """
CREATE TABLE announcement_events (
 id uuid PRIMARY KEY, device_id uuid NOT NULL REFERENCES devices(id),
 trip_id uuid NOT NULL REFERENCES device_trips(id), stop_id uuid NOT NULL REFERENCES stops(id),
 direction text NOT NULL CHECK(direction IN ('up','down')),
 status text NOT NULL CHECK(status IN ('queued','played','failed')),
 languages text[] NOT NULL, eta_seconds numeric(5,1),
 occurred_at timestamptz NOT NULL, reported_at timestamptz NOT NULL DEFAULT now(),
 detail text NOT NULL DEFAULT '', UNIQUE(trip_id,stop_id));
CREATE INDEX announcement_events_trip_time ON announcement_events(trip_id,occurred_at DESC);
"""
TENANT_V15 = """
ALTER TABLE buses ADD COLUMN route_id uuid REFERENCES routes(id);
CREATE INDEX buses_route_id ON buses(route_id) WHERE route_id IS NOT NULL;
"""
TENANT_V16 = """
CREATE UNIQUE INDEX one_bus_per_route ON buses(route_id) WHERE route_id IS NOT NULL;
"""
TENANT_V17 = """
ALTER TABLE devices ADD COLUMN deleted_at timestamptz;
ALTER TABLE devices DROP CONSTRAINT devices_serial_number_key;
CREATE UNIQUE INDEX devices_live_serial ON devices(serial_number) WHERE deleted_at IS NULL;
CREATE INDEX devices_live_list ON devices(created_at DESC,id) WHERE deleted_at IS NULL;
"""
TENANT_V18 = """
ALTER TABLE stops ALTER COLUMN latitude TYPE numeric(14,10), ALTER COLUMN longitude TYPE numeric(14,10);
ALTER TABLE route_stops ALTER COLUMN latitude TYPE numeric(14,10), ALTER COLUMN longitude TYPE numeric(14,10);
"""
TENANT_V19 = """
CREATE TABLE route_services (
 id uuid PRIMARY KEY,
 route_id uuid NOT NULL REFERENCES routes(id) ON DELETE CASCADE,
 direction text NOT NULL CHECK(direction IN ('up','down')),
 departure_from time NOT NULL,
 departure_to time,
 arrival_by time,
 days smallint[] NOT NULL DEFAULT '{0,1,2,3,4,5,6}',
 label text NOT NULL DEFAULT '',
 active boolean NOT NULL DEFAULT true,
 created_at timestamptz NOT NULL DEFAULT now(),
 updated_at timestamptz NOT NULL DEFAULT now(),
 CHECK(departure_to IS NULL OR departure_to>=departure_from),
 CHECK(arrival_by IS NULL OR arrival_by>departure_from),
 CHECK(array_length(days,1) BETWEEN 1 AND 7)
);
CREATE INDEX route_services_route_time ON route_services(route_id,direction,departure_from);
"""
TENANT_V20 = """
ALTER TABLE announcement_events DROP CONSTRAINT IF EXISTS announcement_events_trip_id_stop_id_key;
CREATE INDEX announcement_events_stop_visits ON announcement_events(trip_id,stop_id,occurred_at DESC);
"""
def migrate(conn, platform=False):
    conn.execute('SELECT pg_advisory_xact_lock(2001)')
    applied=conn.execute('SELECT 1 FROM schema_version WHERE version=2').fetchone()
    if not applied:
        conn.execute(COMMON_V2)
        if platform: conn.execute(MASTER_V2)
        conn.execute('INSERT INTO schema_version VALUES(2)')
    if not conn.execute('SELECT 1 FROM schema_version WHERE version=3').fetchone():
        if not platform: conn.execute(TENANT_V3)
        conn.execute('INSERT INTO schema_version VALUES(3)')
    if not conn.execute('SELECT 1 FROM schema_version WHERE version=4').fetchone():
        if not platform: conn.execute(TENANT_V4)
        conn.execute('INSERT INTO schema_version VALUES(4)')
    if not conn.execute('SELECT 1 FROM schema_version WHERE version=5').fetchone():
        if platform: conn.execute(MASTER_V5)
        conn.execute('INSERT INTO schema_version VALUES(5)')
    if not conn.execute('SELECT 1 FROM schema_version WHERE version=6').fetchone():
        if not platform: conn.execute(TENANT_V6)
        conn.execute('INSERT INTO schema_version VALUES(6)')
    if not conn.execute('SELECT 1 FROM schema_version WHERE version=7').fetchone():
        if not platform: conn.execute(TENANT_V7)
        conn.execute('INSERT INTO schema_version VALUES(7)')
    if not conn.execute('SELECT 1 FROM schema_version WHERE version=8').fetchone():
        if not platform: conn.execute(TENANT_V8)
        conn.execute('INSERT INTO schema_version VALUES(8)')
    if not conn.execute('SELECT 1 FROM schema_version WHERE version=9').fetchone():
        if not platform: conn.execute(TENANT_V9)
        conn.execute('INSERT INTO schema_version VALUES(9)')
    if not conn.execute('SELECT 1 FROM schema_version WHERE version=10').fetchone():
        if not platform:
            conn.execute('ALTER TABLE stops ADD COLUMN name_mr text')
            conn.execute('ALTER TABLE route_stops ADD COLUMN name_mr text')
        conn.execute('INSERT INTO schema_version VALUES(10)')
    if not conn.execute('SELECT 1 FROM schema_version WHERE version=11').fetchone():
        if not platform: conn.execute(TENANT_V11)
        conn.execute('INSERT INTO schema_version VALUES(11)')
    if not conn.execute('SELECT 1 FROM schema_version WHERE version=12').fetchone():
        if not platform: conn.execute(TENANT_V12)
        conn.execute('INSERT INTO schema_version VALUES(12)')
    if not conn.execute('SELECT 1 FROM schema_version WHERE version=13').fetchone():
        if not platform: conn.execute(TENANT_V13)
        conn.execute('INSERT INTO schema_version VALUES(13)')
    if not conn.execute('SELECT 1 FROM schema_version WHERE version=14').fetchone():
        if not platform: conn.execute(TENANT_V14)
        conn.execute('INSERT INTO schema_version VALUES(14)')
    if not conn.execute('SELECT 1 FROM schema_version WHERE version=15').fetchone():
        if not platform: conn.execute(TENANT_V15)
        conn.execute('INSERT INTO schema_version VALUES(15)')
    if not conn.execute('SELECT 1 FROM schema_version WHERE version=16').fetchone():
        if not platform: conn.execute(TENANT_V16)
        conn.execute('INSERT INTO schema_version VALUES(16)')
    if not conn.execute('SELECT 1 FROM schema_version WHERE version=17').fetchone():
        if not platform: conn.execute(TENANT_V17)
        conn.execute('INSERT INTO schema_version VALUES(17)')
    if not conn.execute('SELECT 1 FROM schema_version WHERE version=18').fetchone():
        if not platform: conn.execute(TENANT_V18)
        conn.execute('INSERT INTO schema_version VALUES(18)')
    if not conn.execute('SELECT 1 FROM schema_version WHERE version=19').fetchone():
        if not platform: conn.execute(TENANT_V19)
        conn.execute('INSERT INTO schema_version VALUES(19)')
    if not conn.execute('SELECT 1 FROM schema_version WHERE version=20').fetchone():
        if not platform: conn.execute(TENANT_V20)
        conn.execute('INSERT INTO schema_version VALUES(20)')

def main():
    with master() as conn:
        migrate(conn,platform=True)
        clients=conn.execute("SELECT * FROM clients WHERE status IN ('active','suspended')").fetchall()
    for client in clients:
        with psycopg.connect(tenant_dsn(client),row_factory=dict_row) as conn:
            migrate(conn)
    print(f'Migration v20 applied: master + {len(clients)} client databases')
if __name__=='__main__': main()
