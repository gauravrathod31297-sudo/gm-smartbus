#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
destination="work/backups/pre-public-${stamp}"
mkdir -m 700 -p "$destination"

docker compose exec -T postgres pg_dumpall -U postgres --globals-only > "$destination/roles.sql"
docker compose exec -T postgres pg_dump -U postgres -Fc gm_master > "$destination/gm_master.dump"
mapfile -t databases < <(docker compose exec -T postgres psql -U postgres -Atc "SELECT datname FROM pg_database WHERE datname ~ '^gm_[0-9a-f]{32}$' ORDER BY datname")
for database in "${databases[@]}"; do
  [[ "$database" =~ ^gm_[0-9a-f]{32}$ ]] || exit 1
  docker compose exec -T postgres pg_dump -U postgres -Fc "$database" > "$destination/$database.dump"
done
cp -- .env "$destination/environment.private"
(cd "$destination" && sha256sum -- *.dump roles.sql environment.private > SHA256SUMS)
printf 'Protected backup created: %s (master, %s tenants, roles, environment)\n' "$destination" "${#databases[@]}"
