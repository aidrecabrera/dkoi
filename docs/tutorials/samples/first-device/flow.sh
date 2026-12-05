#!/usr/bin/env bash
curl -s "$DKOI_URL/devices/pump_01/telemetry/flow_rate" | awk -F'[:,}]' '{printf "%.0f\n", $4}'
