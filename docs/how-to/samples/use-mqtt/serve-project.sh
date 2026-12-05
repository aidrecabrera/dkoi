#!/usr/bin/env bash
# Copy the sample project, point it at the test broker, serve it and print one topic.
set -euo pipefail
rm -rf build/mqtt-project
mkdir -p build
cp -r samples/use-mqtt/project build/mqtt-project
sed -i "s/1883/$MQTT_PORT/" build/mqtt-project/dkoi.yaml
bash ../samples/with-server.sh build/mqtt-project -- bash samples/use-mqtt/topics.sh 'factory1/#' 1
