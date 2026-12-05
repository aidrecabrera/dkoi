#!/usr/bin/env bash
URL="$DKOI_URL/devices/pump_01"
curl -s -X POST "$URL/controls/flow_setpoint" \
    -H "Content-Type: application/json" \
    -d '{"value": 120.0}' | python3 -m json.tool
