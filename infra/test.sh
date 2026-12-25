#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
# The disposable suite uses localhost origins even when the live .env points at HTTPS.
export APP_ORIGIN=http://localhost:3000
export COOKIE_SECURE=false
# This named project must only contain disposable integration-test data.
project="gm-smartbus-test"
cleanup() { docker compose -p "$project" --profile setup down -v >/dev/null; }
trap cleanup EXIT
docker compose -p "$project" up -d postgres redis
docker compose -p "$project" --profile setup run --build --rm bootstrap
docker compose -p "$project" --profile setup run --rm bootstrap python -m pytest -q -p no:cacheprovider tests
