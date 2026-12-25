#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source_db="${1:-}"
if [[ ! "$source_db" =~ ^gm_[a-f0-9]{32}$ ]]; then
  echo 'Usage: infra/backup-verify-tenant.sh gm_<32-hex-character-client-db>' >&2
  exit 2
fi
umask 077
mkdir -p work/backups
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
backup="work/backups/${source_db}_${stamp}.dump"
scratch="gm_restore_check_${RANDOM}_${RANDOM}"
cleanup(){ docker compose exec -T postgres dropdb -U postgres --if-exists "$scratch" >/dev/null 2>&1 || true; }
trap cleanup EXIT

docker compose exec -T postgres pg_dump -U postgres -Fc "$source_db" > "$backup"
test -s "$backup"
sha256sum "$backup" > "$backup.sha256"
docker compose exec -T postgres createdb -U postgres "$scratch"
docker compose exec -T postgres pg_restore -U postgres --no-owner --no-acl -d "$scratch" < "$backup"
query="SELECT max(version)||':'||(SELECT count(*) FROM users)||':'||(SELECT count(*) FROM routes)||':'||(SELECT count(*) FROM stops)||':'||(SELECT count(*) FROM device_locations)||':'||(SELECT count(*) FROM device_trips)||':'||(SELECT count(*) FROM device_locations WHERE trip_id IS NOT NULL) FROM schema_version"
original="$(docker compose exec -T postgres psql -U postgres -d "$source_db" -At -c "$query")"
restored="$(docker compose exec -T postgres psql -U postgres -d "$scratch" -At -c "$query")"
if [[ "$original" != "$restored" ]]; then
  echo 'Restore verification failed: schema or row counts differ' >&2
  exit 1
fi
echo "Tenant backup and scratch restore verified: $backup"
