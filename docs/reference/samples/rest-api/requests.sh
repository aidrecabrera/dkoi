#!/usr/bin/env bash
set -euo pipefail
curl -s "$DKOI_URL/devices"
echo
curl -s "$DKOI_URL/scenarios/status" | python3 -m json.tool
curl -s -o /dev/null -w '%{http_code}\n' "$DKOI_URL/devices/unknown_device"
