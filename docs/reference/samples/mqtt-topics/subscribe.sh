#!/usr/bin/env bash
set -euo pipefail
timeout 5 mosquitto_sub -p "$MQTT_PORT" -t 'dkoi/#' -C 1 -v | cut -d' ' -f1
