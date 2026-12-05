#!/usr/bin/env bash
# Start a Mosquitto broker on a free port, run one command, stop the broker.
#   with-broker.sh COMMAND...
# The command sees MQTT_PORT, such as 41235. Needs the mosquitto binary.
# The documentation build uses this script to run MQTT samples.
set -euo pipefail
port=$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')
conf=$(mktemp)
printf 'listener %s 127.0.0.1\nallow_anonymous true\n' "$port" >"$conf"
broker=$(command -v mosquitto || echo /usr/sbin/mosquitto)
"$broker" -c "$conf" >/dev/null 2>&1 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true; rm -f "$conf"' EXIT
for _ in $(seq 1 50); do
    if python3 -c "import socket; socket.create_connection(('127.0.0.1', $port), 0.2)" 2>/dev/null; then
        break
    fi
    sleep 0.1
done
export MQTT_PORT="$port"
"$@"
