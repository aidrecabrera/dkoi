#!/usr/bin/env bash
# Runs one MQTT check. Run it under with-broker.sh, which sets MQTT_PORT.
#   with-broker.sh checks.sh subscribe|control|off|prefix
set -euo pipefail
host=127.0.0.1
sim=(samples/mqtt-telemetry --mqtt-host "$host" --mqtt-port "$MQTT_PORT")

publish() { mosquitto_pub -h "$host" -p "$MQTT_PORT" -t "$1" -m "$2"; }
first_keys() {
    timeout 10 mosquitto_sub -h "$host" -p "$MQTT_PORT" -t 'dkoi/+/telemetry' -C 1 | grep -o '"[a-z_]*":'
}
pressure() {
    timeout 10 mosquitto_sub -h "$host" -p "$MQTT_PORT" -t 'dkoi/compressor-01/telemetry' -C 1 \
        | python3 -c 'import json, sys; print(round(json.load(sys.stdin)["pressure_bar"]))'
}
vibration() {
    timeout 10 mosquitto_sub -h "$host" -p "$MQTT_PORT" -t 'dkoi/compressor-01/telemetry' -C 1 \
        | python3 -c 'import json, sys; print(round(json.load(sys.stdin)["vibration_rms"]))'
}
prefix_topic() {
    timeout 10 mosquitto_sub -h "$host" -p "$MQTT_PORT" -t 'myplant/+/telemetry' -C 1 -v | cut -d' ' -f1
}
export -f publish first_keys pressure vibration prefix_topic
export host

case "$1" in
    subscribe)
        bash ../samples/with-server.sh "${sim[@]}" -- first_keys ;;
    control)
        bash ../samples/with-server.sh "${sim[@]}" -- bash -c \
            'publish dkoi/compressor-01/controls/pressure_setpoint/set "{\"value\": 12.0}"; sleep 8; pressure' ;;
    off)
        bash ../samples/with-server.sh "${sim[@]}" -- bash -c \
            'publish dkoi/compressor-01/controls/compressor_state/set "{\"value\": \"OFF\"}"; sleep 2; vibration' ;;
    prefix)
        bash ../samples/with-server.sh "${sim[@]}" --mqtt-topic-prefix myplant -- prefix_topic ;;
    *) echo "unknown check: $1" >&2; exit 2 ;;
esac
