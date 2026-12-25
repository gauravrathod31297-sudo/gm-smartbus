#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
bundle="${1:-}"
if [[ -z "$bundle" || ! -d "$bundle" ]]; then
  echo 'Usage: infra/restore-backup-bundle.sh <extracted-backup-directory>' >&2
  exit 2
fi
bundle="$(realpath "$bundle")"
required=(gm_master.dump roles.sql environment.private SHA256SUMS)
for file in "${required[@]}"; do
  [[ -s "$bundle/$file" ]] || { echo "Missing backup file: $file" >&2; exit 1; }
done
(cd "$bundle" && sha256sum --check SHA256SUMS)
[[ -s .env ]] || { echo 'Restore the protected environment.private as .env first (chmod 600).' >&2; exit 1; }
if ! cmp -s .env "$bundle/environment.private"; then
  echo 'The active .env differs from this backup. Review and merge secrets manually before restoring.' >&2
  exit 1
fi
docker compose up -d postgres
for attempt in $(seq 1 60); do
  if docker compose exec -T postgres pg_isready -U postgres >/dev/null 2>&1; then break; fi
  [[ "$attempt" -lt 60 ]] || { echo 'PostgreSQL did not become ready.' >&2; exit 1; }
  sleep 2
done

tables="$(docker compose exec -T postgres psql -X -U postgres -d gm_master -Atc "SELECT count(*) FROM pg_tables WHERE schemaname='public'")"
[[ "$tables" == 0 ]] || { echo 'Refusing to overwrite a non-empty gm_master. Restore only into a fresh installation.' >&2; exit 1; }
existing="$(docker compose exec -T postgres psql -X -U postgres -d postgres -Atc "SELECT count(*) FROM pg_database WHERE datname ~ '^gm_[0-9a-f]{32}$'")"
[[ "$existing" == 0 ]] || { echo 'Refusing to overwrite existing client databases. Restore only into a fresh installation.' >&2; exit 1; }

echo 'Restoring database roles and master database...'
docker compose exec -T postgres psql -X -v ON_ERROR_STOP=1 -U postgres -d postgres < "$bundle/roles.sql"
docker compose exec -T postgres pg_restore -U postgres --exit-on-error -d gm_master < "$bundle/gm_master.dump"

shopt -s nullglob
tenant_dumps=("$bundle"/gm_[0-9a-f]*.dump)
if ((${#tenant_dumps[@]})); then
  clients="$(docker compose exec -T postgres psql -X -U postgres -d gm_master -At -F $'\t' -c "SELECT db_name,db_user FROM clients WHERE db_name ~ '^gm_[0-9a-f]{32}$' ORDER BY db_name")"
  while IFS=$'\t' read -r db_name db_user; do
    [[ -n "$db_name" ]] || continue
    [[ "$db_name" =~ ^gm_[0-9a-f]{32}$ && "$db_user" =~ ^gm_[0-9a-f]{32}$ ]] || { echo 'Unexpected tenant database name or owner in master backup.' >&2; exit 1; }
    dump="$bundle/$db_name.dump"
    [[ -s "$dump" ]] || continue # Pending/failed clients may not have a provisioned database.
    echo "Restoring client database $db_name..."
    docker compose exec -T postgres createdb -U postgres --owner="$db_user" "$db_name"
    docker compose exec -T postgres pg_restore -U postgres --exit-on-error -d "$db_name" < "$dump"
  done <<< "$clients"
fi

echo 'Restore complete. Verify checksums/restore counts, then start application services with docker compose up -d --build.'
