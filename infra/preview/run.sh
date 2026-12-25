#!/usr/bin/env bash
# The preview stack. Never uses the live .env, containers or databases.
#   run.sh up     start the servers with test data services
#   run.sh stop   stop them, keep the test data
#   run.sh ...    anything else goes to docker compose for this project only
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
export PREVIEW_HOME=${PREVIEW_HOME:-$HOME/.local/share/gm-smartbus-preview} UID_GID="$(id -u):$(id -g)"
umask 077
mkdir -p "$PREVIEW_HOME/mail"
secrets="$PREVIEW_HOME/env"
if [ ! -f "$secrets" ]; then
  python3 - > "$secrets" <<'P'
import base64, os, secrets
print('POSTGRES_PASSWORD=' + secrets.token_urlsafe(30))
print('MASTER_PASSWORD=' + secrets.token_urlsafe(30))
print('ENCRYPTION_KEY=' + base64.urlsafe_b64encode(os.urandom(32)).decode())
print('PREVIEW_PASSWORD=' + secrets.token_urlsafe(18))
P
fi
dc() { docker compose -p gm-smartbus-preview --env-file "$secrets" -f "$here/compose.yaml" "$@"; }
case "${1:-up}" in
  up) dc up -d --build postgres redis mailbox
      dc --profile setup run --rm bootstrap
      dc up -d --build api mail-worker operations-worker provision-worker ;;
  stop) dc stop ;;
  *) dc "$@" ;;
esac
