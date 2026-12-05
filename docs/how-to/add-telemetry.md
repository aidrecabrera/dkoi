---
title: Add a telemetry field
doc_number: DK1A-02-PROC-(2)
handbook: DKOI SIMULATOR HANDBOOK
part: PROCEDURES
section: "2"
subsection: "2.2"
subsystem: TELEMETRY FIELDS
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
  - title: Add a control
    type: how-to guide
    number: DK1A-02-PROC-(3)
    file: add-controls.md
  - title: Telemetry generator reference
    type: reference
    number: DK1A-03-REF-(5)
    file: ../reference/telemetry-generators.md
---

## Before you start {#before}

Every telemetry field belongs to the `telemetry` section of a device schema. The procedure adds fields to a device file that already has an `id` and an `interval`. You need the following:

- A device schema file with an `id` and an `interval`, as described in the how-to guide Model a device.
- dkoi 1.0.0, installed as described in the handbook page Install dkoi.

This procedure uses the sample file `pump.yaml`. It has one field, `flow_rate`, and four fields that the procedure adds.

## Add the field {#add}

Each field has a name, a `type` and a `generator`. The `type` value is a label, such as `float`, `int`, `bool` or `enum`. The `generator` value selects the function that produces the values, and its settings follow it.

1. Add a field under the `telemetry` section of the device file:

   ```yaml src=samples/add-telemetry/pump.yaml region=added norun="the added fields of the sample; the verification section reads the whole file" env="dkoi 1.0.0"
   ```

The sample adds four fields. The `vibration` field is a sine wave with noise. The `run_hours` field counts up. The `efficiency` field is a formula that reads `flow_rate`. The `pump_mode` field follows a schedule of timed values.

Every generator accepts the `initial` key, which sets the first value. The `unit` key is a label, and it does not change the values.

## Choose the generator {#generators}

Each generator reads its own settings. These are the most common generators:

- `random_walk` drifts within `min` and `max` by `step` at each tick.
- `target_walk` moves toward a `target` by `speed`. Its `min` and `max` set the bounds.
- `sine_wave` oscillates with `amplitude` and `frequency`. Its `noise` key adds Gaussian noise.
- `counter` increases by `step` at each tick, from `start`.
- `constant` returns the value of its `value` key.
- `state_machine` moves between `states` with the probabilities of its `transitions`.
- `schedule` returns the `value` of the latest event whose `at` time has passed.
- `formula` computes the value from an `expression` and named `inputs`.

The formula reads other fields by a reference such as `$.flow_rate`. A reference to a field in `inputs` gives the current value of that field, and it does not take a `.current` suffix. The formula accepts arithmetic and comparison operators. It does not accept function calls.

The telemetry generator reference lists the settings of every generator. dkoi does not report a misspelled setting. The generator ignores it, so check the field values after you add a field.

## Verify the configuration {#verify}

Validation checks the file and the formula references. Then start the simulator and list the fields of the device.

1. Validate the device folder:

   ```command id=atel-validate run="uv run --quiet dkoi validate samples/add-telemetry" env="Bash 5.2; dkoi 1.0.0"
   uv run dkoi validate devices
   ```

   ```output for=atel-validate
   OK validated 1 device schema(s) (standard, profile=none)
   ```

2. Start the simulator on the device folder and list the fields in the telemetry of the device:

   ```command id=atel-keys run="bash ../samples/with-server.sh samples/add-telemetry -- bash samples/add-telemetry-checks/keys.sh" env="Bash 5.2; curl; grep"
   curl -s http://localhost:8000/devices/pump_01/telemetry \
       | grep -o '"[a-z_]*":'
   ```


The output lists the timestamp, the tick number `seq` and then one line for each field. The `seq` line is new in 1.2. The four fields that you added are on the lines after `flow_rate`:

```output for=atel-keys
"ts":
"seq":
"flow_rate":
"vibration":
"run_hours":
"efficiency":
"pump_mode":
```

## Error messages {#errors}

Validation reports each error with the path to its field. [](#tab-errors) lists the errors of the fields that this procedure adds.

::: table {#tab-errors kind=errors}
Telemetry field errors
| Message | Cause | Effect | Fix |
|---|---|---|---|
| `unknown generator 'xyz'` | The `generator` value is not a generator that dkoi provides | Validation fails | Use one of the generator names in the telemetry generator reference |
| `unsupported formula expression node 'Call'` | The formula calls a function | Validation fails | Replace the call with arithmetic or comparisons |
| `unknown formula reference '$.nope'` | The formula reads a field that is not in `telemetry` | Validation fails | Correct the field name, or add the field |
| `invalid formula expression: invalid syntax` | The expression is not valid Python arithmetic | Validation fails | Correct the expression |
| `replay file '...' does not exist` | A `replay_csv` or `replay_jsonl` field names a file that is not there | Validation fails | Correct the `path` value, which is relative to the device file |
:::
