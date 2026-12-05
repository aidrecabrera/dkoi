#!/usr/bin/env bash
# Start a dkoi server on a free port, run one command against it, stop the server.
#   with-server.sh TARGET [SERVE_OPTIONS...] -- COMMAND...
# The command sees DKOI_URL, such as http://127.0.0.1:41234.
# The documentation build uses this script to run REST and WebSocket samples.
set -euo pipefail
target=$1
shift
serve_args=()
while [ "$#" -gt 0 ] && [ "$1" != "--" ]; do
    serve_args+=("$1")
    shift
done
[ "${1:-}" = "--" ] && shift
port=$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')
log=$(mktemp)
uv run --quiet dkoi serve "$target" --port "$port" "${serve_args[@]}" >"$log" 2>&1 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true; rm -f "$log"' EXIT
for _ in $(seq 1 100); do
    if curl -sf "http://127.0.0.1:$port/devices" >/dev/null 2>&1; then
        break
    fi
    sleep 0.1
done
export DKOI_URL="http://127.0.0.1:$port"
"$@"
