#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p work/road-router
data="$PWD/work/road-router"
image='ghcr.io/project-osrm/osrm-backend:v5.27.1'
source='https://download.openstreetmap.fr/extracts/asia/india/gujarat-latest.osm.pbf'
if [[ ! -s "$data/gujarat-latest.osm.pbf" ]]; then
  curl --fail --location --retry 3 --silent --show-error --output "$data/gujarat-latest.osm.pbf.part" "$source"
  mv "$data/gujarat-latest.osm.pbf.part" "$data/gujarat-latest.osm.pbf"
fi
if [[ ! -s "$data/gujarat-latest.osrm.datasource_names" ]]; then
  docker run --rm -v "$data:/data" "$image" osrm-extract -p /opt/car.lua /data/gujarat-latest.osm.pbf
fi
if [[ ! -s "$data/gujarat-latest.osrm.partition" ]]; then
  docker run --rm -v "$data:/data" "$image" osrm-partition /data/gujarat-latest.osrm
fi
docker run --rm -v "$data:/data" "$image" osrm-customize /data/gujarat-latest.osrm
docker compose --profile routing up -d road-router
echo 'Road router is running for the Gujarat OSM extract. Set ROAD_ROUTER_URL=http://road-router:5000 and restart api.'
