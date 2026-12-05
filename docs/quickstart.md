---
title: Run the bundled device fleet
doc_number: DK1A-01-TUT-(2)
handbook: DKOI SIMULATOR HANDBOOK
part: GETTING STARTED
section: "1"
subsection: "1.2"
subsystem: BUNDLED DEVICE FLEET
prefix: DKS
doc_type: tutorial
profile: software
mode: standard
basic_date: 2026-11-01
change_date: 2026-11-01
applies_to: dkoi 1.0.0
allow_terms:
  - term: dkoi
    reason: product name
  - term: WebSocket
    reason: protocol name
related:
  - title: Install dkoi
    type: installation
    number: DK1A-01-INST-(1)
    file: installation.md
  - title: Build your first simulated device
    type: tutorial
    number: DK1A-01-TUT-(3)
    file: tutorials/first-device.md
  - title: Publish telemetry and take controls over MQTT
    type: tutorial
    number: DK1A-01-TUT-(5)
    file: tutorials/mqtt-telemetry.md
  - title: Stream telemetry over WebSocket
    type: how-to guide
    number: DK1A-02-PROC-(8)
    file: how-to/use-websocket.md
  - title: dkoi command reference
    type: reference
    number: DK1A-03-REF-(1)
    file: reference/cli.md
---

## What you will build {#goal}

You will start dkoi with the six example device schemas in the `schemas` folder. Then you will read telemetry over REST, change a setpoint on one pump, and watch the event stream over WebSocket. The steps take about five minutes and need no MQTT broker.

## Before you start {#before}

You need the following:

- dkoi 1.0.0, installed as described in the handbook page Install dkoi.
- A terminal open in the dkoi folder.
- Port 8000 free on this machine.
- curl. The Python steps use the `websockets` package, which the dkoi environment already contains.

## Start the simulator {#start}

The `serve` command loads every device schema in the folder and starts the HTTP API.

1. Start the simulator from the dkoi folder:

   ```command id=qs-serve norun="runs until stopped; the stages below start the same command on a free port" env="Bash 5.2; dkoi 1.0.0"
   uv run dkoi serve schemas
   ```

2. Leave this terminal running and open a second terminal for the next stages.

The simulator prints a summary with the six devices and then `Uvicorn running on http://0.0.0.0:8000`. The API is now available on port 8000 on every network interface of this machine.

## Read telemetry over REST {#rest}

The REST API lists the devices and returns the latest values of each device.

1. List the devices:

   ```command id=qs-devices run="bash samples/with-server.sh ../schemas -- bash -c 'curl -s $DKOI_URL/devices | python3 -m json.tool'" env="Bash 5.2; curl; Python 3.13"
   curl -s http://localhost:8000/devices | python3 -m json.tool
   ```

The list holds the six device IDs:

```output for=qs-devices
[
    "fleet_vehicle_01",
    "rooftop_hvac_01",
    "manufacturing_line_01",
    "industrial_pump_01",
    "solar_inverter_01",
    "warehouse_env_01"
]
```

2. Read the telemetry of the pump:

   ```command id=qs-telemetry run="bash samples/with-server.sh ../schemas -- bash samples/quickstart/telemetry.sh" env="Bash 5.2; curl; grep"
   URL=http://localhost:8000
   curl -s "$URL/devices/industrial_pump_01/telemetry" \
       | grep -o '"[a-z_]*":'
   ```

The command prints one line for each field in the telemetry, starting with `ts`:

```output for=qs-telemetry
"ts":
"seq":
"discharge_pressure":
"flow":
"motor_current":
"bearing_vibration_rms":
"status":
```

The `ts` field holds the time of the last tick as seconds since the Unix epoch. The other fields change at each tick, so the values you see differ from the ones in this guide.

## Change a setpoint {#control}

The pump has a control named `flow_setpoint`. A control sets the target of one telemetry field. This control targets `flow`.

1. Send the value 60.0 to the control:

   ```command id=qs-control run="bash samples/with-server.sh ../schemas -- bash samples/quickstart/post-control.sh" env="Bash 5.2; curl; Python 3.13"
   URL=http://localhost:8000/devices/industrial_pump_01
   curl -s -X POST "$URL/controls/flow_setpoint" \
       -H "Content-Type: application/json" \
       -d '{"value": 60.0}' | python3 -m json.tool
   ```

The API accepts the value and returns this response:

```output for=qs-control
{
    "ok": true,
    "status": "accepted",
    "deviceId": "industrial_pump_01",
    "control": "flow_setpoint",
    "value": 60.0
}
```

2. Read `flow` again after a few seconds. Its value falls from 80.0 by about 2 each second until it reaches 60.0, and `motor_current` falls with it. Use the telemetry command in the REST stage to read the field.

## Stream events over WebSocket {#websocket}

The `/events` endpoint sends one event per device at each tick. Each event has the fields `type`, `version`, `ts`, `deviceId` and `payload`. The payload of a telemetry event holds the device telemetry.

1. Connect to `/events` and print the type, version and device of the first event. The sample script uses the `DKOI_URL` address that the run sets:

   ```python src=samples/quickstart/events.py id=qs-events run="bash samples/with-server.sh ../schemas -- uv run --quiet python samples/quickstart/events.py" env="uv 0.11; websockets 16.0"
   ```

   ```output for=qs-events
   device.telemetry.updated 1 fleet_vehicle_01
   ```

The endpoint `/devices/{id}/stream` sends the telemetry of one device as plain JSON, without the event envelope. Use it when a client needs one device only.

## Next steps {#next}

- To define your own device, continue with the tutorial Build your first simulated device.
- To publish telemetry and take controls over MQTT, continue with the tutorial Publish telemetry and take controls over MQTT.
- For each option of the `serve` command, see the dkoi command reference.
