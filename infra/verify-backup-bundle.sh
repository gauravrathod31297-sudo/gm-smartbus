#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
bundle="${1:-}"
if [[ -z "$bundle" || ! -d "$bundle" ]]; then
  echo 'Usage: infra/verify-backup-bundle.sh work/backups/<bundle>' >&2
  exit 2
fi
bundle="$(realpath "$bundle")"
if [[ ! -s "$bundle/gm_master.dump" || ! -s "$bundle/roles.sql" || ! -s "$bundle/environment.private" || ! -s "$bundle/SHA256SUMS" ]]; then
  echo 'Backup bundle is missing required files' >&2
  exit 1
fi
(cd "$bundle" && sha256sum --check --status SHA256SUMS)
scratch="gm_restore_drill_${RANDOM}_${RANDOM}"
cleanup(){ docker compose exec -T postgres dropdb -U postgres --if-exists "$scratch" >/dev/null 2>&1 || true; }
trap cleanup EXIT
shopt -s nullglob
files=("$bundle"/gm_master.dump "$bundle"/gm_[0-9a-f]*.dump)
tenant_count=0
for dump in "${files[@]}"; do
  database="$(basename "$dump" .dump)"
  if [[ "$database" != 'gm_master' && ! "$database" =~ ^gm_[0-9a-f]{32}$ ]]; then
    echo 'Unexpected database dump name' >&2
    exit 1
  fi
  cleanup
  docker compose exec -T postgres createdb -U postgres "$scratch"
  docker compose exec -T postgres pg_restore -U postgres --no-owner --no-acl -d "$scratch" < "$dump"
  if [[ "$database" == 'gm_master' ]]; then
    query="SELECT max(version)||':'||(SELECT count(*) FROM users)||':'||(SELECT count(*) FROM clients)||':'||(SELECT count(*) FROM settings)||':'||(SELECT count(*) FROM mail_outbox) FROM schema_version"
  else
    query="SELECT max(version)||':'||(SELECT count(*) FROM users)||':'||(SELECT count(*) FROM buses)||':'||(SELECT count(*) FROM routes)||':'||(SELECT count(*) FROM stops)||':'||(SELECT count(*) FROM device_locations)||':'||(SELECT count(*) FROM device_trips) FROM schema_version"
    ((tenant_count+=1))
  fi
  original="$(docker compose exec -T postgres psql -U postgres -d "$database" -At -c "$query")"
  restored="$(docker compose exec -T postgres psql -U postgres -d "$scratch" -At -c "$query")"
  if [[ "$original" != "$restored" ]]; then
    echo "Restore row-count verification failed for $database" >&2
    exit 1
  fi
done
echo "Backup checksums and scratch restore verified: master and $tenant_count tenant database(s)"
