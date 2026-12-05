#!/usr/bin/env bash
# Each run starts a new simulator, so this sends the setpoint, waits, and reads the field.
curl -s -o /dev/null -X POST "$DKOI_URL/devices/pump_01/controls/temperature_setpoint" \
    -H "Content-Type: application/json" -d '{"value": 35.0}'
sleep 10
curl -s "$DKOI_URL/devices/pump_01/telemetry/room_temperature" | awk -F'[:,}]' '{printf "%.0f\n", $4}'
