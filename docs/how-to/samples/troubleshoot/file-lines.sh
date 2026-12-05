#!/usr/bin/env bash
# Record two seconds of telemetry with the file transport, then print the
# tick number and the device of the first two lines of the recording.
out=$(mktemp -d)
bash ../samples/with-server.sh samples/troubleshoot/devices \
    --file-output "$out/recording.jsonl" -- sleep 2
head -n 2 "$out/recording.jsonl" | jq -c "{seq, device}"
rm -rf "$out"
