#!/usr/bin/env bash
# The stage above sends the setpoint in its own run, so this run sends it first.
URL="$DKOI_URL/devices/pump_01"
curl -s -o /dev/null -X POST "$URL/controls/flow_setpoint" \
    -H "Content-Type: application/json" -d '{"value": 120.0}'
sleep 10
curl -s "$URL/telemetry/flow_rate" | awk -F'[:,}]' '{printf "%.0f\n", $4}'
