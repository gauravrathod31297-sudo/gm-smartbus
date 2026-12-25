COMMON = """
CREATE TABLE IF NOT EXISTS schema_version(version integer PRIMARY KEY);
INSERT INTO schema_version VALUES(1) ON CONFLICT DO NOTHING;
CREATE TABLE IF NOT EXISTS roles (
 id uuid PRIMARY KEY, name text UNIQUE NOT NULL, permissions text[] NOT NULL, system boolean NOT NULL DEFAULT false);
CREATE TABLE IF NOT EXISTS users (
 id uuid PRIMARY KEY, email text UNIQUE NOT NULL, name text NOT NULL,
 password_hash text NOT NULL, role_id uuid NOT NULL REFERENCES roles(id), active boolean NOT NULL DEFAULT true,
 created_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS sessions (
 token_hash text PRIMARY KEY, user_id uuid NOT NULL REFERENCES users(id),
 csrf text NOT NULL, expires_at timestamptz NOT NULL, created_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS challenges (
 id uuid PRIMARY KEY, user_id uuid NOT NULL REFERENCES users(id), purpose text NOT NULL,
 token_hash text NOT NULL, attempts int NOT NULL DEFAULT 0, expires_at timestamptz NOT NULL,
 used boolean NOT NULL DEFAULT false);
CREATE TABLE IF NOT EXISTS audit_logs (
 id bigserial PRIMARY KEY, actor uuid, action text NOT NULL, detail jsonb NOT NULL DEFAULT '{}',
 created_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS settings (key text PRIMARY KEY, value jsonb NOT NULL);
CREATE INDEX IF NOT EXISTS sessions_expiry ON sessions(expires_at);
CREATE INDEX IF NOT EXISTS audit_date ON audit_logs(created_at DESC);
"""
MASTER = """
CREATE TABLE IF NOT EXISTS clients (
 id uuid PRIMARY KEY, code text UNIQUE NOT NULL, name text NOT NULL,
 status text NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','active','failed','suspended')),
 db_name text UNIQUE NOT NULL, db_user text UNIQUE NOT NULL, db_password text NOT NULL,
 admin_email text NOT NULL, created_at timestamptz NOT NULL DEFAULT now());
"""
PERMISSIONS = ["dashboard.read", "users.read", "users.write", "roles.read", "roles.write",
 "settings.read", "settings.write", "audit.read", "fleet.read", "fleet.write", "routes.read",
 "routes.write", "trips.read", "trips.write", "tracking.read", "reports.read", "reports.export",
 "announcements.read", "announcements.write", "notifications.read", "licences.read"]
ROLES = {
 "Client Admin": PERMISSIONS,
 "Manager": [p for p in PERMISSIONS if p not in ('roles.write','settings.write','users.write')],
 "Operator": ['dashboard.read','fleet.read','routes.read','trips.read','trips.write','tracking.read','announcements.read','notifications.read'],
 "Viewer": ['dashboard.read','fleet.read','routes.read','trips.read','tracking.read','reports.read'],
}

PLATFORM_PERMISSIONS = PERMISSIONS + ['clients.read', 'clients.write']

def allowed_permissions(code):
    return PLATFORM_PERMISSIONS if code == 'platform' else PERMISSIONS
