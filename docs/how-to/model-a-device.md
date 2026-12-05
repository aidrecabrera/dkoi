---
title: Model a device
doc_number: DK1A-02-PROC-(1)
handbook: DKOI SIMULATOR HANDBOOK
part: PROCEDURES
section: "2"
subsection: "2.1"
subsystem: DEVICE MODEL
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
  - title: Install dkoi
    type: installation
    number: DK1A-01-INST-(1)
    file: ../installation.md
  - title: Add a telemetry field
    type: how-to guide
    number: DK1A-02-PROC-(2)
    file: add-telemetry.md
  - title: Add a control
    type: how-to guide
    number: DK1A-02-PROC-(3)
    file: add-controls.md
  - title: Write a scenario
    type: how-to guide
    number: DK1A-02-PROC-(4)
    file: write-a-scenario.md
  - title: Device schema reference
    type: reference
    number: DK1A-03-REF-(3)
    file: ../reference/device-schema.md
---

## Before you start {#before}

A device schema is one YAML file. The simulator reads every `.yaml` file in a device folder, and each file defines one device. You need the following:

- dkoi 1.0.0, installed as described in the handbook page Install dkoi.
- A folder for the device schemas, such as `devices`. The examples in this procedure use the sample file `pump.yaml`.

The procedure writes one file. Each part of the device has its own section. The complete file is the sample file, and each section shows the lines of one part.

## Set the device identity {#identity}

The identity names the device and sets the time between ticks.

1. Create the file `devices/pump.yaml` and add the identity lines:

   ```yaml src=samples/model-a-device/pump.yaml region=identity norun="the identity lines of the sample; the validate command in the verification section reads the whole file" env="dkoi 1.0.0"
   ```

The `id` key is the device ID. Set it in every file. Files from 1.5 and earlier may use the key `device`, which still loads; since 1.6 `dkoi validate` prints a deprecation warning that names `id`. The `interval` key takes a duration such as `1s`, `500ms`, `2m` or `1h`. The value must be greater than zero.

The optional keys describe the device without changing its behavior:

- `kind`, `site`, `area` and `line` label the device.
- `tags` is a list of free-form labels.
- `metadata` holds static key and value pairs.

The simulator makes a fake value at each start for a metadata value that starts with `faker:`. The value `faker:ean13` gives a 13-digit number. Without a seed, the number changes at each start. With a seed, it stays the same.

## Declare the telemetry {#telemetry}

Each telemetry field is a generator with its settings. The generator produces the value at each tick. The `unit` key is an optional label.

1. Add the telemetry fields to the `telemetry` section:

   ```yaml src=samples/model-a-device/pump.yaml region=telemetry norun="the telemetry lines of the sample; the validate command in the verification section reads the whole file" env="dkoi 1.0.0"
   ```

The sample uses three generators with different behavior.

The `random_walk` generator drifts within its minimum and maximum by `step` at each tick. The `target_walk` generator moves toward a target by `speed` at each tick. The `state_machine` generator moves between the states with the probabilities of its transitions.

The full list of generators is in the telemetry generator reference.

## Add the controls {#controls}

A control sets a value from a client. A control either sets the target of a telemetry field, or it applies a set of effects to one or more fields.

1. Add the controls to the `controls` section:

   ```yaml src=samples/model-a-device/pump.yaml region=controls norun="the control lines of the sample; the validate command in the verification section reads the whole file" env="dkoi 1.0.0"
   ```

The `speed_setpoint` control has a `targets` key, which names the field `flow_rate`. A write sets the value of the field, and the random walk continues from it. Its `min` and `max` keys reject values outside the range. The `emergency_stop` control has an `effects` key. Each effect sets a field to a fixed value. The value `$value` in an effect stands for the value that the client sent.

Each control needs either `targets` or `effects`. Validation rejects a control that has neither.

## Add the alarms {#alarms}

An alarm is a condition on one telemetry field. The simulator checks each alarm at each tick and reports whether it is active.

1. Add the alarms to the `alarms` section:

   ```yaml src=samples/model-a-device/pump.yaml region=alarms norun="the alarm lines of the sample; the validate command in the verification section reads the whole file" env="dkoi 1.0.0"
   ```

A condition has the form `field operator value`. A condition uses one of these operators:

- `>` and `>=` for greater than, and greater than or equal.
- `<` and `<=` for less than, and less than or equal.
- `==` and `!=` for equal and not equal.

The `severity` key is a label that the alarm reports with its state. Every field named in a condition must exist in `telemetry`.

## Verify the configuration {#verify}

Validation checks the file without starting the simulator. Then the step command runs the device for five ticks, so you can see that every field produces a value.

1. Validate the folder with the sample file:

   ```command id=mad-validate run="uv run --quiet dkoi validate samples/model-a-device" env="Bash 5.2; dkoi 1.0.0"
   uv run dkoi validate devices
   ```

   ```output for=mad-validate
   OK validated 1 device schema(s) (standard, profile=none)
   ```

2. Run five ticks of the simulator:

   ```command id=mad-step run="uv run --quiet dkoi step samples/model-a-device --ticks 5" env="Bash 5.2; dkoi 1.0.0"
   uv run dkoi step devices --ticks 5
   ```

   ```output for=mad-step
   OK ran 5 tick(s), elapsed=5s
   ```

The step command does not print telemetry values. To read the values, start the simulator with `dkoi serve` and read the device, as described in the tutorial Run the bundled device fleet.

## Error messages {#errors}

Validation lists every error it finds, with the file and the key. [](#tab-errors) lists the errors that a device schema most often raises.

::: table {#tab-errors kind=errors}
Device schema validation messages
| Message | Cause | Effect | Fix |
|---|---|---|---|
| `unknown generator 'abc'` | The `generator` key names a generator that dkoi does not provide | Validation fails and `dkoi validate` exits with status 1 | Use one of the generator names in the telemetry generator reference |
| `duplicate device id 'pump_01' also defined in ...` | Two files in the folder set the same `id` value | Validation fails | Give each device a unique `id` value |
| `control must define a target or effects` | A control has neither `targets` nor `effects` | Validation fails | Add a `targets` key or an `effects` key to the control |
| `unknown telemetry target 'nope'` | A control target or an alarm condition names a field that is not in `telemetry` | Validation fails | Correct the name, or add the telemetry field |
| `unsupported alarm condition` | The condition is not in the form `field operator value` | Validation fails | Write the condition as `field operator value` |
| `Extra inputs are not permitted` | A top-level key is not part of the device schema | Validation fails | Remove the key or correct its spelling |
:::
