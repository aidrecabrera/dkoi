#!/usr/bin/env bash
set -euo pipefail
bash ../samples/with-server.sh samples/device-schema --mqtt-host 127.0.0.1 --mqtt-port "$MQTT_PORT" -- bash samples/mqtt-topics/subscribe.sh
