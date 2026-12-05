---
title: Build a pump station project
doc_number: DK1A-01-TUT-(4)
handbook: DKOI SIMULATOR HANDBOOK
part: GETTING STARTED
section: "1"
subsection: "1.4"
subsystem: PUMP STATION PROJECT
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
  - term: Grundfos
    reason: manufacturer name in the device metadata
  - term: KSB
    reason: manufacturer name in the device metadata
  - term: Sensirion
    reason: manufacturer name in the device metadata
related:
  - title: Build your first simulated device
    type: tutorial
    number: DK1A-01-TUT-(3)
    file: first-device.md
  - title: Project file reference
    type: reference
    number: DK1A-03-REF-(2)
    file: ../reference/project-schema.md
  - title: Publish telemetry and take controls over MQTT
    type: tutorial
    number: DK1A-01-TUT-(5)
    file: mqtt-telemetry.md
---

## What you will build {#goal}

You will build a project for a small pump station. The project has a project file, three device schemas and file output. The project file sets the tick and the file transport, and dkoi loads every device schema in the `devices` folder.

## Before you start {#before}

You need the following:

- dkoi 1.0.0, installed as described in the handbook page Install dkoi.
- A terminal open in the dkoi folder.
- Port 8000 free on this machine.
- curl.

This tutorial creates the project in a folder named `pump-station`. The simulator writes the file output to that folder while the project runs.

## Create the project file {#project}

The project file names the project, sets the time between ticks, and points to the device folder.

1. Create the project and device folders:

   ```command id=psp-mkdir norun="creates folders in the reader's workspace" env="Bash 5.2"
   mkdir -p pump-station/devices
   ```

2. Create the file `pump-station/dkoi.yaml` with this content:

   ```yaml src=samples/pump-station/dkoi.yaml norun="a project file; the validate command in a later section reads the folder that holds it" env="dkoi 1.0.0"
   ```

The `runtime.tick` value sets the time between ticks for every device in the project. The `file` transport appends one JSON line for each device at each tick. The `include_metadata` setting adds the device metadata to every line.

## Add the device schemas {#devices}

Each device has its own schema file in the `devices` folder. The three devices are two pumps and an environmental monitor. The monitor shows that one project can mix device kinds.

1. Create `pump-station/devices/transfer-pump.yaml`. This pump has a flow rate, a motor temperature, a flow setpoint and an alarm for the motor temperature:

   ```yaml src=samples/pump-station/devices/transfer-pump.yaml norun="a device schema; the validate command in a later section reads it" env="dkoi 1.0.0"
   ```

2. Create `pump-station/devices/booster-pump.yaml`. This pump has a discharge pressure, a shaft speed and a speed setpoint:

   ```yaml src=samples/pump-station/devices/booster-pump.yaml norun="a device schema; the validate command in a later section reads it" env="dkoi 1.0.0"
   ```

3. Create `pump-station/devices/monitor.yaml`. This sensor has an ambient temperature and a humidity, and it has no controls:

   ```yaml src=samples/pump-station/devices/monitor.yaml norun="a device schema; the validate command in a later section reads it" env="dkoi 1.0.0"
   ```

The `interval` field of each device is `1s`, the same as the project tick. The simulator uses the tick from the project file for every device. A device uses its own `interval` only for the frequency of its WebSocket stream.

## Validate the project {#validate}

The `validate` command accepts the project folder. It checks the project file and every device schema in the `devices` folder.

1. Validate the project folder:

   ```command id=psp-validate run="uv run --quiet dkoi validate samples/pump-station" env="Bash 5.2; dkoi 1.0.0"
   uv run dkoi validate pump-station
   ```

The command prints one line for the three devices:

```output for=psp-validate
OK validated 3 device schema(s) (standard, profile=personal)
```

## Start the project {#serve}

The `serve` command starts the project folder. The project file sets the tick and the file output.

1. Start the project:

   ```command id=psp-serve norun="runs until stopped; the stages below start it on a free port and write the file output to the build folder" env="Bash 5.2; dkoi 1.0.0"
   uv run dkoi serve pump-station
   ```

2. Leave this terminal running and open a second terminal for the next stages.

The startup summary lists the three devices and the file output path, `pump-station/pump-station-telemetry.jsonl`. Press `Ctrl-C` in the first terminal to stop the project.

## Query the devices {#query}

The REST API lists the three devices. The example commands below use the project from the previous stage.

1. List the devices:

   ```command id=psp-list run="bash ../samples/with-server.sh samples/pump-station --file-output build/pump-station-telemetry.jsonl -- bash -c 'curl -s $DKOI_URL/devices'" env="Bash 5.2; curl"
   curl http://localhost:8000/devices
   ```

   ```output for=psp-list
   ["booster-pump-01","env-monitor-01","transfer-pump-01"]
   ```

2. Send a speed setpoint of 2000 rpm to the booster pump:

   ```command id=psp-post run="bash ../samples/with-server.sh samples/pump-station --file-output build/pump-station-telemetry.jsonl -- bash samples/pump-station-checks/post.sh" env="Bash 5.2; curl; Python 3.13"
   URL=http://localhost:8000/devices/booster-pump-01
   curl -s -X POST "$URL/controls/speed_setpoint" \
       -H "Content-Type: application/json" \
       -d '{"value": 2000.0}' | python3 -m json.tool
   ```

   ```output for=psp-post
   {
       "ok": true,
       "status": "accepted",
       "deviceId": "booster-pump-01",
       "control": "speed_setpoint",
       "value": 2000.0
   }
   ```

3. Wait a few seconds and read the shaft speed, rounded to a whole number:

   ```command id=psp-rpm run="bash ../samples/with-server.sh samples/pump-station --file-output build/pump-station-telemetry.jsonl -- bash samples/pump-station-checks/rpm.sh" env="Bash 5.2; curl; awk"
   sleep 5
   curl -s "$URL/telemetry/rpm" \
       | awk -F'[:,}]' '{printf "%.0f\n", $4}'
   ```

   ```output for=psp-rpm
   2000
   ```

The shaft speed starts at 1750 rpm. It moves toward the new setpoint by 200 rpm each second.

## Read the file output {#file}

The file output is a JSON Lines file. Each line holds one device at one tick, and the simulator writes the lines of a tick in device order. The file grows while the project runs.

1. Print the device name of the first three lines:

   ```command id=psp-file run="bash ../samples/with-server.sh samples/pump-station --file-output build/pump-station-telemetry.jsonl -- bash samples/pump-station-checks/file.sh" env="Bash 5.2; grep"
   head -n 3 pump-station/pump-station-telemetry.jsonl \
       | grep -o '"device":"[^"]*"'
   ```

   ```output for=psp-file
   "device":"booster-pump-01"
   "device":"env-monitor-01"
   "device":"transfer-pump-01"
   ```

The first line of the file holds the timestamp, the device name, the telemetry and the metadata of one device. The `metadata` object appears because the project sets `include_metadata: true`.

## Next steps {#next}

- To connect the project to an MQTT broker, continue with the tutorial Publish telemetry and take controls over MQTT.
- For every key in the project file, see the project file reference.
- To add a scripted fault to a device, see the tutorial Script a pump failure with assertions.
