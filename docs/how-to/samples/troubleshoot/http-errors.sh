#!/usr/bin/env bash
# Send requests that fail, and print the status and the detail of each one.
# Needs DKOI_URL, which with-server.sh sets.
show() {
    local label=$1
    shift
    local body code
    body=$(mktemp)
    code=$(curl -s -o "$body" -w '%{http_code}' "$@")
    echo "$label: $code $(sed -n 's/.*"detail":"\([^"]*\)".*/\1/p' "$body")"
    rm -f "$body"
}

show "unknown device" "$DKOI_URL/devices/nope"
show "unknown field" "$DKOI_URL/devices/pump_01/telemetry/nope"
show "unknown control" -X POST -H 'Content-Type: application/json' \
    -d '{"value": 1}' "$DKOI_URL/devices/pump_01/controls/set_flow"
show "above maximum" -X POST -H 'Content-Type: application/json' \
    -d '{"value": 99}' "$DKOI_URL/devices/pump_01/controls/set_pressure"
show "invalid value" -X POST -H 'Content-Type: application/json' \
    -d '{"value": "MAYBE"}' "$DKOI_URL/devices/pump_01/controls/set_compressor"
show "unknown scenario" -X POST "$DKOI_URL/scenarios/nope/start"
