#!/usr/bin/env bash
sleep 3
head -n 3 build/pump-station-telemetry.jsonl | grep -o '"device":"[^"]*"'
