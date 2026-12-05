#!/usr/bin/env bash
curl -s -X POST "$DKOI_URL/devices/pump_01/controls/temperature_setpoint" \
    -H "Content-Type: application/json" -d '{"value": 35.0}' | python3 -m json.tool
