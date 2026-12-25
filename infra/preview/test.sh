#!/usr/bin/env bash
# Backend tests on databases that are made for this run and removed after it. Never the live or preview ones.
#   test.sh                 every test, in three parts side by side, each with its own databases
#   test.sh tests/test_x.py only these
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd)
random() { python3 -c 'import secrets; print(secrets.token_urlsafe(30))'; }

run() { ( # name, tests...
  project="gm-smartbus-preview-test-$1"; shift
  PREVIEW_HOME=$(mktemp -d); mkdir "$PREVIEW_HOME/mail"
  UID_GID="$(id -u):$(id -g)" POSTGRES_PASSWORD=$(random) MASTER_PASSWORD=$(random) PREVIEW_PASSWORD=$(random)
  ENCRYPTION_KEY=$(python3 -c 'import base64,os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())')
  # the same settings as infra/test.sh
  PREVIEW_ORIGIN=http://localhost:3000 PREVIEW_SMTP= PREVIEW_SMTP_TLS=true PREVIEW_SMTP_PLAIN=false
  export PREVIEW_HOME UID_GID POSTGRES_PASSWORD MASTER_PASSWORD PREVIEW_PASSWORD ENCRYPTION_KEY PREVIEW_ORIGIN PREVIEW_SMTP PREVIEW_SMTP_TLS PREVIEW_SMTP_PLAIN
  dc() { docker compose -p "$project" -f "$here/compose.yaml" --profile setup "$@"; }
  trap 'dc down -v >/dev/null 2>&1; rm -rf "$PREVIEW_HOME"' EXIT
  dc build -q bootstrap
  dc up -d --wait postgres redis >/dev/null 2>&1
  dc run --rm bootstrap >/dev/null
  dc run --rm bootstrap python -m pytest -q -p no:cacheprovider --durations=5 "$@"
) }

if [ $# -gt 0 ]; then run one "$@"; exit; fi
out=$(mktemp -d); trap 'rm -rf "$out"' EXIT
cd "$root/backend"
slow=(tests/test_routes.py tests/test_fleet.py)
mapfile -t rest < <(ls tests/test_*.py | grep -vxF "$(printf '%s\n' "${slow[@]}")")
run routes "${slow[0]}" >"$out/a" 2>&1 & a=$!
run fleet "${slow[1]}" >"$out/b" 2>&1 & b=$!
run rest "${rest[@]}" >"$out/c" 2>&1 & c=$!
code=0; for job in $a $b $c; do wait "$job" || code=1; done
cat "$out"/?
exit $code
