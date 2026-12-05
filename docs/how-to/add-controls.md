---
title: Add a control
doc_number: DK1A-02-PROC-(3)
handbook: DKOI SIMULATOR HANDBOOK
part: PROCEDURES
section: "2"
subsection: "2.3"
subsystem: DEVICE CONTROLS
prefix: DKH
doc_type: configuration
profile: software
mode: standard
basic_date: 2026-11-01
change_date: 2026-11-01
applies_to: dkoi 1.0.0
allow_terms:
  - term: dkoi
    reason: product name
related:
  - title: Model a device
    type: how-to guide
    number: DK1A-02-PROC-(1)
    file: model-a-device.md
  - title: Add a telemetry field
    type: how-to guide
    number: DK1A-02-PROC-(2)
    file: add-telemetry.md
  - title: Publish telemetry and take controls over MQTT
    type: tutorial
    number: DK1A-01-TUT-(5)
    file: ../tutorials/mqtt-telemetry.md
  - title: Control reference
    type: reference
    number: DK1A-03-REF-(6)
    file: ../reference/controls.md
---

## Before you start {#before}

A control changes the state of a telemetry field while the simulator runs. Each control belongs to the `controls` section of a device schema. The procedure adds controls to a device file that already has the telemetry fields that the controls change. You need the following:

- A device schema file with telemetry fields, as described in the how-to guide Model a device.
- dkoi 1.0.0, installed as described in the handbook page Install dkoi.

This procedure uses the sample file `pump.yaml`. Its telemetry has `room_temperature`, `fan_vibration`, `operating_mode` and `status`.

## Set a target {#target}

A control with `targets` sets one attribute of a telemetry field. The target has the form `field.attribute`. The attribute of a generator tells dkoi what to change:

- `target` sets the goal of a `target_walk` generator.
- `active` turns a `sine_wave` generator with `active_only` on or off.
- `current` sets the value directly. The next tick can overwrite the value.
- `step` changes the increment of a `counter`.
- `period` changes the cycle of a `sawtooth`.
- `trigger` starts a `spike`, and `drop` starts a `dropout`.

The `target` and `targets` keys are synonyms. Use one of them, not both with different values.

1. Add a setpoint control to the `controls` section:

   ```yaml src=samples/add-controls/pump.yaml region=setpoint norun="the setpoint control of the sample; the verification section reads the whole file" env="dkoi 1.0.0"
   ```

The `temperature_setpoint` control sets the target of `room_temperature`, so the value drifts toward the sent value at the `speed` of that field.

## Switch a field on and off {#switch}

A control with `allowed` accepts only the listed values. The sample turns the fan vibration on and off with the values `ON` and `OFF`.

1. Add the switch control to the `controls` section:

   ```yaml src=samples/add-controls/pump.yaml region=fan norun="the switch control of the sample; the verification section reads the whole file" env="dkoi 1.0.0"
   ```

2. Add the mode control, which accepts four values:

   ```yaml src=samples/add-controls/pump.yaml region=mode norun="the mode control of the sample; the verification section reads the whole file" env="dkoi 1.0.0"
   ```

dkoi compares the `allowed` values as text. Write `OFF` in quotes. YAML reads an unquoted `OFF` as the boolean value false.

## Set several fields at once {#effects}

A control with `effects` applies a fixed value to each listed field. The value `$value` in an effect stands for the value that the client sent. The sample stops the fan and sets the status to FAULT when the client sends the value `ON`.

1. Add the multi-field control:

   ```yaml src=samples/add-controls/pump.yaml region=effects norun="the effects control of the sample; the verification section reads the whole file" env="dkoi 1.0.0"
   ```

A control needs either `targets` or `effects`. Validation rejects a control that has neither.

## Verify the configuration {#verify}

Validation checks the file. Then start the simulator and send a value to the setpoint.

1. Validate the device folder:

   ```command id=acon-validate run="uv run --quiet dkoi validate samples/add-controls" env="Bash 5.2; dkoi 1.0.0"
   uv run dkoi validate devices
   ```

   ```output for=acon-validate
   OK validated 1 device schema(s) (standard, profile=none)
   ```

2. Start the simulator, then send the value 35.0 to the setpoint:

   ```command id=acon-post run="bash ../samples/with-server.sh samples/add-controls -- bash samples/add-controls-checks/post.sh" env="Bash 5.2; curl; Python 3.13"
   URL=http://localhost:8000/devices/pump_01
   curl -s -X POST "$URL/controls/temperature_setpoint" \
       -H "Content-Type: application/json" \
       -d '{"value": 35.0}' | python3 -m json.tool
   ```

The API accepts the value and returns this response:

```output for=acon-post
{
    "ok": true,
    "status": "accepted",
    "deviceId": "pump_01",
    "control": "temperature_setpoint",
    "value": 35.0
}
```

3. Wait ten seconds and read `room_temperature`, rounded to a whole number. The field starts at 22.0 and rises by 0.5 each second:

   ```command id=acon-read run="bash ../samples/with-server.sh samples/add-controls -- bash samples/add-controls-checks/read-after.sh" env="Bash 5.2; curl; awk"
   sleep 10
   URL=http://localhost:8000/devices/pump_01
   curl -s "$URL/telemetry/room_temperature" \
       | awk -F'[:,}]' '{printf "%.0f\n", $4}'
   ```

The command prints the value that the field reaches:

```output for=acon-read
27
```

## Error messages {#errors}

The control endpoint returns status 400 and a message when it refuses a value. [](#tab-errors) lists the messages.

::: table {#tab-errors kind=errors}
Control error messages
| Message | Cause | Effect | Fix |
|---|---|---|---|
| `Value '99' is above maximum for control 'temperature_setpoint'` | The value is above the `max` of the control | The REST endpoint returns status 400 and the field does not change | Send a value at or below `max` |
| `Invalid value 'BOGUS' for control 'mode'` | The value is not in the `allowed` list | The REST endpoint returns status 400 and the field does not change | Send one of the `allowed` values |
| `Unknown control 'nope'` | The name in the URL is not a control of the device | The REST endpoint returns status 400 | Correct the control name |
| `control must define a target or effects` | The control has neither `targets` nor `effects` | Validation fails | Add `targets` or `effects` to the control |
:::

dkoi ignores an MQTT control message that it refuses, and it sends no reply. The field keeps its value. Read the telemetry to confirm that a control took effect.
