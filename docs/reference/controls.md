---
title: Control reference
doc_number: DK1A-03-REF-(6)
handbook: DKOI SIMULATOR HANDBOOK
part: REFERENCE
section: "3"
subsection: "3.6"
subsystem: CONTROLS
prefix: DKR
doc_type: config-reference
profile: software
mode: standard
basic_date: 2026-11-01
change_date: 2026-11-01
applies_to: dkoi 1.0.0
allow_terms:
  - term: dkoi
    reason: product name
  - term: MQTT
    reason: transport name
  - term: WebSocket
    reason: transport name
related:
  - title: Device schema reference
    type: reference
    number: DK1A-03-REF-(3)
    file: device-schema.md
  - title: Telemetry generator reference
    type: reference
    number: DK1A-03-REF-(5)
    file: telemetry-generators.md
  - title: REST API reference
    type: reference
    number: DK1A-03-REF-(9)
    file: rest-api.md
  - title: Add a control
    type: how-to guide
    number: DK1A-02-PROC-(3)
    file: ../how-to/add-controls.md
  - title: Connect dkoi to an MQTT broker
    type: how-to guide
    number: DK1A-02-PROC-(7)
    file: ../how-to/use-mqtt.md
---

## Overview {#overview}

A control writes a value into a device. Declare each control under `controls` in a device file. [](#tab-keys) lists the keys that a write uses, and the device schema reference lists the rest. This page describes what a write does, how the device checks it, and how a client sends it.

## Targets {#targets}

A control writes to a target. A target is a telemetry field name, optionally followed by a dot and an attribute name, such as `flow_rate` or `flow_rate.target`. The first part must name a telemetry field of the device. Without an attribute, the write sets the `current` attribute.

::: table {#tab-keys kind=config}
Control keys that a write uses
| Setting | Type | Default | Range | Description | Source |
|---|---|---|---|---|---|
| `controls.NAME.targets` | text | none | a telemetry field path | Target of the write. The device ignores it when `effects` holds entries. | ../../src/dkoi/core/schema.py:158 |
| `controls.NAME.effects` | map | none | telemetry field paths | Targets and values of the write. | ../../src/dkoi/core/schema.py:161 |
| `controls.NAME.allowed` | list | none | text values | Values that the write accepts. | ../../src/dkoi/core/schema.py:160 |
| `controls.NAME.min` | number | none | at most `max` | Lowest accepted value. | ../../src/dkoi/core/schema.py:163 |
| `controls.NAME.max` | number | none | at least `min` | Highest accepted value. | ../../src/dkoi/core/schema.py:164 |
:::

[](#tab-attributes) lists the attributes that the built-in generators accept. Each generator declares its set; `dkoi validate` lists it in the warning for a target outside it.

::: table {#tab-attributes kind=data}
Writable attributes
| Parameter | Value |
|---|---|
| `current` | The current value of every generator except `sine_wave`. A `random_walk` continues from the written value. A formula field cannot take this write, because the formula recomputes it on the next tick. |
| `target` | The target of a `target_walk` generator. The field moves toward the new value. |
| `value` | The value of a `constant` generator, the same as `current`. |
| `drop` | Starts a `dropout` generator's dropout at once. |
| `step` | The step of a `counter` generator. |
| `period` | The period of a `sawtooth` generator, in seconds. The period must stay above 0. |
| `active` | The active flag of a `sine_wave` generator. Accepts `ON` or `OFF` text, or a boolean. |
| `trigger` | Starts a `spike` generator's spike at once. |
| `current` of a `state_machine` | Moves the machine to the named state. dkoi refuses a name that is not a state. |
:::

A target that names an unknown field stops the write with the error `Unknown telemetry field`. Since 1.1, dkoi refuses a write to an attribute that the generator does not accept, with the error `has no writable attribute`. 1.0 reported success and changed nothing. `dkoi validate` warns about such a target, `dkoi validate --strict` fails on it, and `dkoi serve` prints the warning when it starts. A `constant` or `state_machine` field still accepts a write to any attribute name, as in 1.0, and `dkoi validate` warns about names outside its set.

## Effects {#effects}

A control can have `effects` in place of `targets`. The `effects` map holds a target as its key and a value as its entry. When a control has effects, the control writes each effect value to its target, and it ignores `targets`. A write with `effects` changes several fields at once.

The entry `$value` passes the value of the write to the target. Any other entry writes its value unchanged. The example in [](#example) has one control that sets a flow to zero and one that writes its value to a target.

Each write runs the same checks, whichever of `targets` or `effects` the control uses. The checks are in [](#validation).

## Validation {#validation}

A write runs the checks in this order. The first check that fails stops the write, and no target changes. [](#tab-errors) lists the messages.

::: table {#tab-errors kind=errors}
Control write messages
| Message | Cause | Effect | Fix |
|---|---|---|---|
| `Unknown control 'NAME'` | No control of that name exists on the device | Refuses the write | Use a name from the device schema |
| `Invalid value 'VALUE' for control 'NAME'` | The control has `allowed` and the value is not in the list | Refuses the write | Send one of the allowed values |
| `Value 'VALUE' for control 'NAME' must be a number` | The control has a numeric type, `min` or `max`, and the value is not a number, such as `null` or `"high"` | Refuses the write | Send a number, or text that holds one, such as `"42"` |
| `Value 'VALUE' for control 'NAME' must be a finite number` | The value is `NaN`, an infinity or a boolean | Refuses the write | Send a finite number |
| `Value 'VALUE' is below minimum for control 'NAME'` | The value is less than `min` | Refuses the write | Send a value at or above `min` |
| `Value 'VALUE' is above maximum for control 'NAME'` | The value is more than `max` | Refuses the write | Send a value at or below `max` |
| `Unknown telemetry field 'NAME'` | A target names a field that the device does not have | Refuses the write | Correct the target in the device schema |
| `Control 'NAME' has no target or effects` | The control declares neither | Refuses the write | Add `targets` or `effects` to the control |
| `GENERATOR has no writable attribute 'ATTR'; writable attributes: LIST` | A target names an attribute that the generator does not accept | Refuses the write | Use an attribute from the list |
| `unknown state 'NAME'; states: LIST` | A write to a `state_machine` names a state it does not have | Refuses the write | Send one of the states |
:::

The limits `min` and `max` refuse a value. They do not clamp it. The check for `allowed` compares the text form of the value with the list, so the value `75` does not match `75.0`.

## Sending a control over REST {#rest}

Send a control with `POST /devices/{device_id}/controls/{name}` and a JSON body that holds the value in `value`. The server answers 200 with a JSON object when the write succeeds. It answers 400 with a problem details body, whose `detail` holds the message of [](#tab-errors), when a check fails. It answers 404 for an unknown device.

The command below starts a server with the device of the device schema reference. It sends a valid value, which succeeds, and then a value above the maximum, which the server refuses with status 400:

```command id=code-rest run="bash ../samples/with-server.sh samples/device-schema --seed 42 -- bash samples/controls/post-control.sh" env="Bash 5.2; dkoi 1.0.0"
curl -X POST -H 'Content-Type: application/json' \
    -d '{"value": 75.0}' \
    http://localhost:8000/devices/pump_station_01/controls/set_flow
curl -X POST -H 'Content-Type: application/json' \
    -d '{"value": 150}' \
    http://localhost:8000/devices/pump_station_01/controls/set_flow
```

```output for=code-rest
{
    "ok": true,
    "status": "accepted",
    "deviceId": "pump_station_01",
    "control": "set_flow",
    "value": 75.0
}
400
```

## Sending a control over MQTT {#mqtt}

A server with MQTT enabled subscribes to `{prefix}/+/controls/+/set`, where `prefix` is the topic prefix of the MQTT transport. A client writes a control by publishing to `{prefix}/{device_id}/controls/{name}/set`. The payload is either a JSON object with a `value` key, such as `{"value": 75.0}`, or the plain value, such as `75.0`.

The device drops a payload that fails the checks of [](#validation), or that is not valid JSON, without a reply. A client that needs the result reads the state of the device through the REST API.

The publish command below needs a running broker and server. The MQTT topic reference shows the complete flow:

```command norun="needs a running MQTT broker and a server with MQTT enabled" env="Bash 5.2; dkoi 1.0.0"
mosquitto_pub -h localhost -p 1883 \
    -t dkoi/pump_station_01/controls/set_flow/set -m '{"value": 75.0}'
```

## Sending a control over WebSocket {#websocket}

The WebSocket endpoint `/events` sends telemetry, alarms and scenario status. It accepts only a ping message from the client. A client cannot send a control over WebSocket.

## Writes from scenarios {#scenarios}

A scenario changes a device with its `set`, `ramp`, `spike` and `dropout` steps. Each step writes to a target with the same rules as an attribute write, and it skips the checks of [](#validation). A scenario can therefore set a value above the limits of a control. The scenario reference describes the steps.

## Example {#example}

The device file below has a `flow_rate` field that moves toward its target. The `emergency_stop` control sets the flow to zero. The `set_flow` control writes its value to the target of the flow:

```yaml src=samples/controls-demo/effects.yaml norun="a device file; the command below checks it and runs it" id=code-effects env="YAML 1.2; dkoi 1.0.0"
```

Validate the folder and run two ticks:

```command id=code-check run="uv run --quiet dkoi validate samples/controls-demo && uv run --quiet dkoi step samples/controls-demo --ticks 2 --seed 42" env="Bash 5.2; dkoi 1.0.0"
dkoi validate samples/controls-demo
dkoi step samples/controls-demo --ticks 2 --seed 42
```

```output for=code-check
OK validated 1 device schema(s) (standard, profile=none)
OK ran 2 tick(s), elapsed=2s
```
