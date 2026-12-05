#!/usr/bin/env bash
# Serve the example schemas against the test broker and print the first six topics.
bash ../samples/with-server.sh ../../schemas --seed 42 --mqtt-host 127.0.0.1 \
    --mqtt-port "$MQTT_PORT" -- bash samples/use-mqtt/topics.sh 'dkoi/+/telemetry' 6
