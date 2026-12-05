#!/usr/bin/env bash
URL="$DKOI_URL/devices/booster-pump-01"
curl -s -X POST "$URL/controls/speed_setpoint" \
    -H "Content-Type: application/json" \
    -d '{"value": 2000.0}' | python3 -m json.tool
