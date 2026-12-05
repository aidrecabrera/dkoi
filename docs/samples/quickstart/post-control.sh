#!/usr/bin/env bash
curl -s -X POST "$DKOI_URL/devices/industrial_pump_01/controls/flow_setpoint" \
    -H "Content-Type: application/json" -d '{"value": 60.0}' | python3 -m json.tool
