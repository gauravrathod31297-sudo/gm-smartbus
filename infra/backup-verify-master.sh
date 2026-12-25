#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
mkdir -p work/backups
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
backup="work/backups/gm_master_${stamp}.dump"
scratch="gm_master_restore_check_${RANDOM}_${RANDOM}"
cleanup(){ docker compose exec -T postgres dropdb -U postgres --if-exists "$scratch" >/dev/null 2>&1 || true; }
trap cleanup EXIT

docker compose exec -T postgres pg_dump -U postgres -Fc gm_master > "$backup"
test -s "$backup"
sha256sum "$backup" > "$backup.sha256"
docker compose exec -T postgres createdb -U postgres "$scratch"
docker compose exec -T postgres pg_restore -U postgres --no-owner --no-acl -d "$scratch" < "$backup"
query="SELECT max(version)||':'||(SELECT count(*) FROM users)||':'||(SELECT count(*) FROM clients)||':'||(SELECT count(*) FROM settings)||':'||(SELECT count(*) FROM mail_outbox)||':'||(SELECT count(*) FROM client_applications) FROM schema_version"
original="$(docker compose exec -T postgres psql -U postgres -d gm_master -At -c "$query")"
restored="$(docker compose exec -T postgres psql -U postgres -d "$scratch" -At -c "$query")"
if [[ "$original" != "$restored" ]]; then
  echo 'Master restore verification failed: schema or row counts differ' >&2
  exit 1
fi
echo "Master backup and scratch restore verified: $backup"
