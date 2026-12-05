#!/usr/bin/env bash
# Sends the setpoint first, because each run starts a new simulator.
URL="$DKOI_URL/devices/booster-pump-01"
curl -s -o /dev/null -X POST "$URL/controls/speed_setpoint" \
    -H "Content-Type: application/json" -d '{"value": 2000.0}'
sleep 5
curl -s "$URL/telemetry/rpm" | awk -F'[:,}]' '{printf "%.0f\n", $4}'
