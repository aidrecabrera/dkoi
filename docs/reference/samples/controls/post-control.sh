#!/usr/bin/env bash
set -euo pipefail
curl -s -X POST -H 'Content-Type: application/json' -d '{"value": 75.0}' \
    "$DKOI_URL/devices/pump_station_01/controls/set_flow" | python3 -m json.tool
curl -s -o /dev/null -w '%{http_code}\n' -X POST -H 'Content-Type: application/json' \
    -d '{"value": 150}' "$DKOI_URL/devices/pump_station_01/controls/set_flow"
