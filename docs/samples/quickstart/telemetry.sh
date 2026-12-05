#!/usr/bin/env bash
curl -s "$DKOI_URL/devices/industrial_pump_01/telemetry" | grep -o '"[a-z_]*":'
