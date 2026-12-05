---
title: Build your first simulated device
doc_number: DK1A-01-TUT-(3)
handbook: DKOI SIMULATOR HANDBOOK
part: GETTING STARTED
section: "1"
subsection: "1.3"
subsystem: FIRST DEVICE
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
related:
  - title: Run the bundled device fleet
    type: tutorial
    number: DK1A-01-TUT-(2)
    file: ../quickstart.md
  - title: Build a pump station project
    type: tutorial
    number: DK1A-01-TUT-(4)
    file: pump-station.md
  - title: Model a device
    type: how-to guide
    number: DK1A-02-PROC-(1)
    file: ../how-to/model-a-device.md
  - title: Device schema reference
    type: reference
    number: DK1A-03-REF-(3)
    file: ../reference/device-schema.md
---

## What you will build {#goal}

You will write one device schema for a centrifugal pump, start dkoi with that schema, and read its telemetry and alarm state over REST. You will then change the flow setpoint and watch the flow rate reach the new value. The device has two telemetry fields, one control, and one alarm.

## Before you start {#before}

You need the following:

- dkoi 1.0.0, installed as described in the handbook page Install dkoi.
- A terminal open in the dkoi folder.
- Port 8000 free on this machine.
- curl.

This tutorial creates the schema in a folder named `iot-pump`. The folder can be anywhere on your machine. Commands that read it use the folder name.

## Write the device schema {#schema}

A device schema is one YAML file in a folder. The schema names the device and sets the time between ticks. It also lists the telemetry fields, the controls and the alarms.

1. Create the folder for the schema:

   ```command id=ftd-mkdir norun="creates a folder in the reader's workspace" env="Bash 5.2"
   mkdir iot-pump
   ```

2. Create the file `iot-pump/pump.yaml` with this content:

   ```yaml src=samples/first-device/pump.yaml norun="a device schema; the validate command in the next section reads the same content" env="dkoi 1.0.0"
   ```

The file has four parts:

- `telemetry` lists the fields that the device produces. Each field names a generator. `target_walk` moves a value toward a target at a set speed.
- `controls` lists the values that clients can send. The `flow_setpoint` control sets the target of `flow_rate`, so the flow rate moves toward the value that you send.
- `alarms` lists the conditions that the simulator checks at each tick. The `high_pressure` alarm is active when `pressure_bar` is above 8.5.
- `metadata` holds fixed values that the REST API returns with the device.

The `interval` of `1s` sets the time between ticks. With no `runtime.tick` in a project file, the simulator ticks at the shortest `interval` of its devices.

## Validate the schema {#validate}

The `validate` command checks the schema and prints the number of devices it found. It does not start the simulator.

1. Validate the folder:

   ```command id=ftd-validate run="uv run --quiet dkoi validate samples/first-device" env="Bash 5.2; dkoi 1.0.0"
   uv run dkoi validate iot-pump
   ```

The command prints one line:

```output for=ftd-validate
OK validated 1 device schema(s) (standard, profile=none)
```

## Start the simulator {#serve}

The `serve` command loads the folder and starts the HTTP API on port 8000.

1. Start the simulator on the folder:

   ```command id=ftd-serve norun="runs until stopped; the REST stages below start it on a free port" env="Bash 5.2; dkoi 1.0.0"
   uv run dkoi serve iot-pump
   ```

2. Leave this terminal running and open a second terminal for the next stages.

The startup summary shows one device. Press `Ctrl-C` in the first terminal to stop the simulator when you finish.

## Read the device over REST {#read}

The REST API returns the devices, the alarms and the telemetry of each device. Each command in this stage uses the simulator that you started in the previous stage.

1. List the devices:

   ```command id=ftd-list run="bash ../samples/with-server.sh samples/first-device -- bash -c 'curl -s $DKOI_URL/devices'" env="Bash 5.2; curl"
   curl http://localhost:8000/devices
   ```

   ```output for=ftd-list
   ["pump_01"]
   ```

2. Read the alarm state of the device:

   ```command id=ftd-alarms run="bash ../samples/with-server.sh samples/first-device -- bash -c 'curl -s $DKOI_URL/devices/pump_01/alarms | python3 -m json.tool'" env="Bash 5.2; curl; Python 3.13"
   curl -s http://localhost:8000/devices/pump_01/alarms \
       | python3 -m json.tool
   ```

   ```output for=ftd-alarms
   {
       "high_pressure": {
           "active": false,
           "severity": "warning",
           "condition": "pressure_bar > 8.5",
           "acked": false
       }
   }
   ```

3. Read the flow rate, rounded to a whole number:

   ```command id=ftd-flow run="bash ../samples/with-server.sh samples/first-device -- bash samples/first-device/flow.sh" env="Bash 5.2; curl; awk"
   URL=http://localhost:8000
   curl -s "$URL/devices/pump_01/telemetry/flow_rate" \
       | awk -F'[:,}]' '{printf "%.0f\n", $4}'
   ```

   ```output for=ftd-flow
   98
   ```

The flow rate starts at 98.0, which is the `initial` value of the schema. The alarm is inactive because the pressure is below 8.5.

## Change the flow setpoint {#control}

The `flow_setpoint` control accepts values from 50 to 150. The simulator applies the value as the new target of `flow_rate`.

1. Send the value 120.0 to the control:

   ```command id=ftd-post run="bash ../samples/with-server.sh samples/first-device -- bash samples/first-device/post.sh" env="Bash 5.2; curl; Python 3.13"
   URL=http://localhost:8000/devices/pump_01
   curl -s -X POST "$URL/controls/flow_setpoint" \
       -H "Content-Type: application/json" \
       -d '{"value": 120.0}' | python3 -m json.tool
   ```

   ```output for=ftd-post
   {
       "ok": true,
       "status": "accepted",
       "deviceId": "pump_01",
       "control": "flow_setpoint",
       "value": 120.0
   }
   ```

2. Wait about ten seconds, then read the flow rate again with the command in the previous stage. The flow rate rises by 3.0 each second, so it reaches the target within eight seconds.

   ```command id=ftd-after run="bash ../samples/with-server.sh samples/first-device -- bash samples/first-device/after.sh" env="Bash 5.2; curl; awk"
   URL=http://localhost:8000/devices/pump_01
   sleep 10
   curl -s "$URL/telemetry/flow_rate" \
       | awk -F'[:,}]' '{printf "%.0f\n", $4}'
   ```

   ```output for=ftd-after
   120
   ```

The API refuses a value outside the minimum and maximum of a control. It returns HTTP status 400 and a message. For example, a value of 200 is above the maximum of 150. You can check the status code with `curl -o /dev/null -w "%{http_code}"`.

## Next steps {#next}

- To run several devices from one project file, continue with the tutorial Build a pump station project.
- To change or add telemetry fields in this schema, see the how-to guide Model a device.
- For every key that a device schema accepts, see the device schema reference.
