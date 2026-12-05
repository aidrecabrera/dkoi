#!/usr/bin/env bash
curl -s -X POST "$DKOI_URL/devices/pump_01/controls/temperature_setpoint" \
    -H "Content-Type: application/json" -d '{"value": 99}' -w "\n%{http_code}\n"
