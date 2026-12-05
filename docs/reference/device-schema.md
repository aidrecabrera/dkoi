---
title: Device schema reference
doc_number: DK1A-03-REF-(3)
handbook: DKOI SIMULATOR HANDBOOK
part: REFERENCE
section: "3"
subsection: "3.3"
subsystem: DEVICE SCHEMA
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
related:
  - title: Model a device
    type: how-to guide
    number: DK1A-02-PROC-(1)
    file: ../how-to/model-a-device.md
  - title: Add a telemetry field
    type: how-to guide
    number: DK1A-02-PROC-(2)
    file: ../how-to/add-telemetry.md
  - title: Add a control
    type: how-to guide
    number: DK1A-02-PROC-(3)
    file: ../how-to/add-controls.md
  - title: Telemetry generator reference
    type: reference
    number: DK1A-03-REF-(5)
    file: telemetry-generators.md
  - title: Control reference
    type: reference
    number: DK1A-03-REF-(6)
    file: controls.md
  - title: Project file reference
    type: reference
    number: DK1A-03-REF-(2)
    file: project-schema.md
---

## Overview {#overview}

A device file defines one simulated device. It sets the identity and the telemetry fields. It also sets the controls, the alarms and the metadata. dkoi loads each `*.yaml` file in the device folder as one device, and it skips a file that holds `schema: dkoi.project/v1`. The example in [](#example) shows a complete file.

Since 1.3, the `jsonschema` folder of the source tree holds a JSON Schema for each v1 file kind, which editors use for completion and checks. With the YAML language server, put this line at the top of a device file:

```text env="YAML 1.2; any editor with the YAML language server" illustrative nolint="a one-line YAML comment" placeholders="SCHEMA_URL"
# yaml-language-server: $schema=SCHEMA_URL
```

Replace `SCHEMA_URL` with the address of [the device schema file](https://raw.githubusercontent.com/aidrecabrera/dkoi/main/jsonschema/dkoi.device.v1.json), or with the path of `jsonschema/dkoi.device.v1.json` in a copy of the source tree.

`dkoi export json-schema device` prints the same schema.

## Identity and timing {#identity}

[](#tab-device) lists the top-level keys of a device file. Unknown keys stop the load with an error.

::: table {#tab-device kind=config}
Top-level device keys
| Setting | Type | Default | Range | Description | Source |
|---|---|---|---|---|---|
| `schema` | literal | none | `dkoi.device/v1` | Schema version of the file. The key is optional. | ../../src/dkoi/core/schema.py:179 |
| `device` | text | none | any text | Deprecated since 1.6: use `id`. An alias of `id`, and `validate` warns when a file sets it. | ../../src/dkoi/core/schema.py:181 |
| `id` | text | none | any text | Device id. Required, unless the file sets the deprecated `device`. | ../../src/dkoi/core/schema.py:180 |
| `kind` | text | none | any text | Device kind. The MQTT topic template reads it as `{kind}`. | ../../src/dkoi/core/schema.py:182 |
| `site` | text | none | any text | Site. The MQTT topic template reads it as `{site}`. | ../../src/dkoi/core/schema.py:183 |
| `area` | text | none | any text | Area. The MQTT topic template reads it as `{area}`. | ../../src/dkoi/core/schema.py:184 |
| `line` | text | none | any text | Production line. The MQTT topic template reads it as `{line}`. | ../../src/dkoi/core/schema.py:185 |
| `interval` | duration | required | greater than 0 | Time between telemetry updates, in seconds. | ../../src/dkoi/core/schema.py:186 |
| `telemetry` | map | required | at least one field | Telemetry fields, keyed by field name. | ../../src/dkoi/core/schema.py:187 |
| `controls` | map | empty | any number of controls | Controls, keyed by control name. | ../../src/dkoi/core/schema.py:188 |
| `alarms` | map | empty | any number of alarms | Alarms, keyed by alarm name. | ../../src/dkoi/core/schema.py:189 |
| `metadata` | map | empty | any values | Device metadata. | ../../src/dkoi/core/schema.py:190 |
| `tags` | list | empty | text items | Tags. The AsyncAPI document lists them. | ../../src/dkoi/core/schema.py:191 |
| `relationships` | map | empty | any values | Deprecated since 1.3: it has no effect, and `validate` warns when a file sets it. | ../../src/dkoi/core/schema.py:192 |
:::

A device needs an id. Set `id`. Files written for 1.5 or earlier may set `device` instead, or both with the same value; since 1.6 `validate` prints a deprecation warning for `device`. Two different values stop the load with the error `device and id must match when both are provided`. No value stops the load with the error `device id is required; set 'id'`.

Without a project file, the smallest `interval` sets the step of the simulation. A project file sets the step with `runtime.tick`, which defaults to 1 second. In a project, `interval` does not change the rate of a device. The project file reference lists the other settings that a project does not apply.

## Telemetry fields {#telemetry}

Each key under `telemetry` names one field. The field name appears in the device state, in the REST responses and in the MQTT telemetry payload. [](#tab-field) lists the keys of a field.

::: table {#tab-field kind=config}
Telemetry field keys
| Setting | Type | Default | Range | Description | Source |
|---|---|---|---|---|---|
| `telemetry.NAME.type` | text | required | any text | Data type of the field. The loader does not check the value against a list. | ../../src/dkoi/core/schema.py:116 |
| `telemetry.NAME.generator` | text | required | a registered generator name | Generator that produces the values of the field. | ../../src/dkoi/core/schema.py:117 |
| `telemetry.NAME.initial` | any | none | a value of the field type | Value the generator starts from. | ../../src/dkoi/core/schema.py:118 |
| `telemetry.NAME.unit` | text | none | any text | Unit of measurement. | ../../src/dkoi/core/schema.py:119 |
| `telemetry.NAME.on_missing` | literal | `null` | `null`, `hold` or `omit` | Since 1.3. What a gap publishes, such as the no-value phase of a `dropout` generator: `null`, the last value, or no field. The contracts follow it. A `null` field of a generator that can gap is nullable, and the contracts do not require an `omit` field. | ../../src/dkoi/core/schema.py:120 |
| `telemetry.NAME.bindings` | map | none | a `modbus` map | Since 1.3. Protocol bindings of the field. [](#tab-modbus-binding) lists the keys. | ../../src/dkoi/core/schema.py:121 |
| `telemetry.NAME.vary` | map | none | parameter names to percents | Since 1.6. Under `runtime.scale`, each replica draws each listed number within plus or minus the percent. A listed number is `initial` or a generator parameter. The replica's id seeds the draw, so the replicas differ and repeat from run to run. dkoi does not vary a single device. | ../../src/dkoi/core/schema.py:122 |
:::

The `generator` value must name a registered generator. The telemetry generator reference lists the generators and their parameters. The generator receives every other key under a field as one of its parameters. The loader checks the parameters of the `state_machine`, `formula`, `replay_csv` and `replay_jsonl` generators only.

The loader accepts any text as `type`. The AsyncAPI document maps `float` to a number, `int` to an integer and `bool` to a boolean. It maps `enum`, `str` and `string` to a string. Any other value becomes a string with an `x-dkoi-type` annotation that keeps the text.

## Controls {#controls}

Each key under `controls` names one control. The control reference describes how a control applies its value. [](#tab-control) lists the keys of a control.

::: table {#tab-control kind=config}
Control keys
| Setting | Type | Default | Range | Description | Source |
|---|---|---|---|---|---|
| `controls.NAME.type` | text | required | any text | Data type of the control. | ../../src/dkoi/core/schema.py:157 |
| `controls.NAME.targets` | text | none | a telemetry field path | Field that the control writes. | ../../src/dkoi/core/schema.py:158 |
| `controls.NAME.target` | text | none | the same path as `targets` | Alias of `targets`. | ../../src/dkoi/core/schema.py:159 |
| `controls.NAME.allowed` | list | none | text values | Values that an enum control accepts. | ../../src/dkoi/core/schema.py:160 |
| `controls.NAME.effects` | map | none | telemetry field paths | Writes that the control makes, keyed by field path. | ../../src/dkoi/core/schema.py:161 |
| `controls.NAME.event` | text | none | any text | Deprecated since 1.3: it has no effect, and `validate` warns when a file sets it. Use `effects` to write a fixed value. | ../../src/dkoi/core/schema.py:162 |
| `controls.NAME.min` | number | none | at most `max` | Lowest accepted value. | ../../src/dkoi/core/schema.py:163 |
| `controls.NAME.max` | number | none | at least `min` | Highest accepted value. | ../../src/dkoi/core/schema.py:164 |
| `controls.NAME.bindings` | map | none | a `modbus` map | Since 1.3. Protocol bindings of the control, with the keys of [](#tab-modbus-binding). | ../../src/dkoi/core/schema.py:121 |
:::

A control needs `targets`, or `target`, or `effects`. When the file sets both `targets` and `target`, they must hold the same path. The first part of each path must name a telemetry field, so the path `flow_rate.target` requires a field named `flow_rate`.

## Protocol bindings {#bindings}

Since 1.3, `bindings.modbus` on a field or a control sets where and how the Modbus server serves it. Every key is optional.

Without the key, the server encodes a field as 1.0 did. It encodes a float as a float32 with the high word first, an integer as a clamped int16 and a boolean as one bit. The server encodes a text field only with a `type`, such as `uint16` with an `enum` table or `string` with a `length`. [](#tab-modbus-binding) lists the keys.

<!-- lint-ok LIST: the Range column enumerates the accepted values, which a sentence cannot split -->
::: table {#tab-modbus-binding kind=config}
Modbus binding keys
| Setting | Type | Default | Range | Description | Source |
|---|---|---|---|---|---|
| `bindings.modbus.unit` | integer | the device's unit | 1 to 247 | Unit id of the field. Applies with `transports.modbus.units: per_device`. | ../../src/dkoi/core/schema.py:52 |
| `bindings.modbus.table` | literal | from the field type | `input`, `discrete`, `holding` or `coil` | Table of the field. Telemetry uses `input` or `discrete`, and a control `holding` or `coil`. | ../../src/dkoi/core/schema.py:53 |
| `bindings.modbus.address` | integer | allocated | 0 to 65535 | 0-based protocol address. Two pinned fields that overlap fail `dkoi validate`. | ../../src/dkoi/core/schema.py:56 |
| `bindings.modbus.type` | literal | from the field type | `int16`, `uint16`, `int32`, `uint32`, `int64`, `uint64`, `float32`, `float64`, `string` or `bitfield` | Encoding of the value. A 32-bit type takes 2 registers and a 64-bit type 4. | ../../src/dkoi/core/schema.py:57 |
| `bindings.modbus.word_order` | literal | `ABCD` | `ABCD`, `CDAB`, `BADC` or `DCBA` | Order of the bytes, with A the most significant. `CDAB` reverses the registers, `BADC` swaps the bytes in each register, and `DCBA` does both. | ../../src/dkoi/core/schema.py:61 |
| `bindings.modbus.scale` | number | 1 | any number but 0 | The value is register value x `scale` + `offset`. | ../../src/dkoi/core/schema.py:62 |
| `bindings.modbus.offset` | number | 0 | any number | See `scale`. | ../../src/dkoi/core/schema.py:63 |
| `bindings.modbus.length` | integer | none | 1 to 123 | Registers of a `string`, two UTF-8 bytes each, padded with zero bytes. | ../../src/dkoi/core/schema.py:64 |
| `bindings.modbus.missing` | literal | `zero` | `zero`, `hold`, `nan` or `sentinel` | What a gap serves: zeros as in 1.0, the last value served, NaN for a float, or `sentinel`. | ../../src/dkoi/core/schema.py:65 |
| `bindings.modbus.sentinel` | number | none | a value of the type | Register value of a gap under `missing: sentinel`, such as 32768. | ../../src/dkoi/core/schema.py:66 |
| `bindings.modbus.enum` | map | none | text to integer | Register value of each text value, for an integer type. A write of a number that is not in the map answers exception 3. | ../../src/dkoi/core/schema.py:67 |
| `bindings.modbus.overflow` | literal | `clamp` | `clamp` or `wrap` | `clamp` holds a value outside the type's range at the nearest limit. `wrap` wraps it, so a `uint16` counter goes from 65535 to 0. | ../../src/dkoi/core/schema.py:68 |
:::

Since 1.5, `bindings.opcua` on a telemetry field or a control sets the type of its OPC UA variable, as [](#tab-opcua-binding) lists. The node id does not change.

<!-- lint-ok LIST: the Range column enumerates the accepted values, which a sentence cannot split -->
::: table {#tab-opcua-binding kind=config}
OPC UA binding keys
| Setting | Type | Default | Range | Description | Source |
|---|---|---|---|---|---|
| `bindings.opcua.type` | literal | none | `AnalogItemType`, `TwoStateDiscreteType` or `MultiStateDiscreteType` | Type definition of the variable, with its properties. | ../../src/dkoi/core/schema.py:57 |
| `bindings.opcua.data_type` | literal | from the field type | `Double`, `Float`, `Int16`, `Int32`, `Int64`, `UInt16`, `UInt32`, `UInt64`, `Boolean` or `String` | Data type of the variable. | ../../src/dkoi/core/schema.py:91 |
| `bindings.opcua.eu_range` | list | the field's `min` and `max` | `[low, high]` | `EURange` of an `AnalogItemType`. Its `EngineeringUnits` show the field's `unit`. | ../../src/dkoi/core/schema.py:94 |
| `bindings.opcua.true_state`, `false_state` | text | `true`, `false` | any text | State names of a `TwoStateDiscreteType`. | ../../src/dkoi/core/schema.py:95 |
| `bindings.opcua.states` | list | a `state_machine`'s states | text values | `EnumStrings` of a `MultiStateDiscreteType`, whose value is the index of the state. | ../../src/dkoi/core/schema.py:97 |
:::

## Alarms {#alarms}

Each key under `alarms` names one alarm. [](#tab-alarm) lists the keys of an alarm.

::: table {#tab-alarm kind=config}
Alarm keys
| Setting | Type | Default | Range | Description | Source |
|---|---|---|---|---|---|
| `alarms.NAME.condition` | text | required | `FIELD OPERATOR VALUE` | Condition that activates the alarm. | ../../src/dkoi/core/schema.py:128 |
| `alarms.NAME.severity` | text | required | any text | Severity label, such as `critical`, `warning` or `info`. | ../../src/dkoi/core/schema.py:129 |
| `alarms.NAME.deadband` | number | none | 0 or more | Since 1.5. An active ordering alarm clears only this far past its limit: `pressure > 8` with 0.5 clears below 7.5. | ../../src/dkoi/core/schema.py:130 |
| `alarms.NAME.on_delay` | duration | none | 0 or more | Since 1.5. Simulated time the condition must hold before the alarm activates. | ../../src/dkoi/core/schema.py:131 |
| `alarms.NAME.off_delay` | duration | none | 0 or more | Since 1.5. Simulated time the condition must stay cleared before the alarm clears. | ../../src/dkoi/core/schema.py:132 |
| `alarms.NAME.latch` | boolean | false | `true` or `false` | Since 1.5. The alarm stays active after its condition clears, until a client acknowledges it. | ../../src/dkoi/core/schema.py:133 |
| `alarms.NAME.priority` | integer | none | 1 to 1000 | Since 1.5. Numeric priority, higher is more urgent. The alarm state and its events carry it. | ../../src/dkoi/core/schema.py:134 |
:::

The condition names one telemetry field, one operator and one value. The field must be a telemetry field of the device. [](#tab-operators) lists the operators.

::: table {#tab-operators kind=data}
Condition operators
| Parameter | Value |
|---|---|
| `==` and `!=` | Equal and not equal. Any value type. |
| `>`, `>=`, `<` and `<=` | Greater than, greater than or equal, less than and less than or equal. Both values must be numbers. |
:::

The loader reads the value as follows. Text in double or single quotes is text. `true` and `false` are booleans. A whole number is an integer, and a number with a decimal point is a float. Any other value counts as text.

::: warning
Do not compare a text field with `>`, `>=`, `<` or `<=`. Such an alarm is never active, and `dkoi validate` warns about it.
:::

Since 1.5, each alarm state also holds `acked`, and `priority` when the alarm sets it. The delays count simulated time, so they move with the ticks. `POST /devices/{device_id}/alarms/{name}/ack` acknowledges an alarm. A latched alarm clears when a client acknowledges it after its condition has cleared. Each change of state, `raised`, `cleared` or `acked`, goes out as an event with the `ts` and `seq` of the tick that follows it.

The simulation evaluates the alarm state at every tick and after every control change. The endpoint `GET /devices/{device_id}/alarms` returns the state of each alarm, with the fields `active`, `severity` and `condition`.

## Metadata and tags {#metadata}

Each key under `metadata` holds a value that the REST API returns with the device. A text value that starts with `faker:` names a Faker method, such as `faker:uuid4`. The loader calls the method without arguments once, when the device loads. The value then stays the same for the run. With a seed, each device gets the same value on every run. Other values stay as written.

Each item under `tags` is a text label. The AsyncAPI document lists the tags of each device. The loader accepts the `relationships` map, but nothing reads it, so `validate` prints a deprecation warning for it.

## Example {#example}

The following device file defines a pump station with three telemetry fields, one control, two alarms and metadata:

```yaml src=samples/device-schema/pump_station.yaml norun="a device file; the commands below load it" id=code-device env="YAML 1.2; dkoi 1.0.0"
```

Validate the folder that holds the file:

```command id=code-validate run="uv run --quiet dkoi validate samples/device-schema" env="Bash 5.2; dkoi 1.0.0"
dkoi validate samples/device-schema
```

```output for=code-validate
OK validated 1 device schema(s) (standard, profile=none)
```

Read the alarm state from a running server with the seed 42:

```command id=code-alarms run="bash ../samples/with-server.sh samples/device-schema --seed 42 -- bash -c 'curl -s $DKOI_URL/devices/pump_station_01/alarms | python3 -m json.tool'" env="Bash 5.2; dkoi 1.0.0"
curl -s http://localhost:8000/devices/pump_station_01/alarms \
    | python3 -m json.tool
```

```output for=code-alarms
{
    "high_pressure": {
        "active": false,
        "severity": "critical",
        "condition": "pressure > 95",
        "acked": false
    },
    "low_flow": {
        "active": false,
        "severity": "warning",
        "condition": "flow_rate < 10",
        "acked": false
    }
}
```

## Validation errors {#errors}

`dkoi validate` prints each problem with the file and the key that holds it. [](#tab-errors) lists the messages for the device file.

::: table {#tab-errors kind=errors}
Device file messages
| Message | Cause | Effect | Fix |
|---|---|---|---|
| `unknown generator 'NAME'` | The `generator` value is not a registered generator | The file does not load | Use a name from the telemetry generator reference |
| `unsupported alarm condition` | The condition does not hold a field, an operator and a value | The file does not load | Write the condition as `FIELD OPERATOR VALUE` |
| `unknown telemetry target 'NAME'` | An alarm or control names a field that the device does not have | The file does not load | Use the name of a telemetry field |
| `control must define a target or effects` | A control has neither `targets` nor `effects` | The file does not load | Add `targets` or `effects` to the control |
| `minimum cannot be greater than maximum` | A control has `min` above `max` | The file does not load | Swap the two values |
| `device id is required; set 'id'` | Neither `id` nor `device` has a value | The file does not load | Set `id` |
| `device and id must match when both are provided` | `device` and `id` hold different values | The file does not load | Remove `device` |
:::

The loader does not check the `type` of a field, the operands of an alarm, or the parameters of most generators. A value that breaks one of these rules stops the run at the first tick that uses it.
