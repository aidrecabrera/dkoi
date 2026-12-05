#!/usr/bin/env bash
# Serve the sample project with a command-line broker option, then print
# the topic of the first MQTT message. MQTT_PORT comes from with-broker.sh.
bash ../samples/with-server.sh samples/troubleshoot/project \
    --mqtt-host 127.0.0.1 --mqtt-port "$MQTT_PORT" \
    -- mosquitto_sub -p "$MQTT_PORT" -t '#' -C 1 -v -W 10 | cut -d' ' -f1
