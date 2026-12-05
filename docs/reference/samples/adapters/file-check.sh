#!/usr/bin/env bash
set -euo pipefail
sleep 3
test -s build/telemetry.jsonl && echo written
tail -1 build/telemetry.jsonl | python3 -c \
    'import json,sys; print(sorted(json.load(sys.stdin)))'
