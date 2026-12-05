#!/usr/bin/env bash
# Print the topics of the first COUNT messages under PATTERN on the test broker.
#   topics.sh PATTERN COUNT
mosquitto_sub -p "$MQTT_PORT" -t "$1" -C "$2" -v -W 10 | cut -d' ' -f1 | sort
