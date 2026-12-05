#!/usr/bin/env bash
curl -s -X POST "$DKOI_URL/scenarios/pump_fault/start" \
    | grep -oE '"(active|assertionsPassed)":[^,]*'
