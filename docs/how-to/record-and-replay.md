---
title: Record and replay telemetry
doc_number: DK1A-02-PROC-(6)
handbook: DKOI SIMULATOR HANDBOOK
part: PROCEDURES
section: "2"
subsection: "2.6"
subsystem: RECORD AND REPLAY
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
  - title: Telemetry generator reference
    type: reference
    number: DK1A-03-REF-(5)
    file: ../reference/telemetry-generators.md
  - title: Project file reference
    type: reference
    number: DK1A-03-REF-(2)
    file: ../reference/project-schema.md
  - title: Write a scenario
    type: how-to guide
    number: DK1A-02-PROC-(4)
    file: write-a-scenario.md
---

## Before you start {#before}

The file transport records the telemetry of a running server to a JSON Lines file. The `replay_jsonl` and `replay_csv` generators then feed recorded values back into a device, one value on each step. A replayed device gives the same values on every run, so a test can check exact numbers.

You need the following:

- dkoi 1.0.0, installed with uv or pip.
- A folder of device schemas or a project to record from. This guide records the pump of the samples folder, `samples/record-and-replay/devices/pump.yaml`.

## Record telemetry {#record}

The `--file-output` option of `dkoi serve` turns the file transport on. The transport appends one line for each device on each step, and one line for each device when the server starts.

To record the pump:

1. Start the server with a file path:

   ```command id=rr-record norun="records until stopped; the recording in the next step comes from this command" env="Bash 5.2; dkoi 1.0.0"
   dkoi serve devices --seed 42 --file-output recording.jsonl
   ```

2. Stop the server with Ctrl+C after a few seconds.
3. Print the first line of the recording:

   ```command id=rr-head run="head -n 1 samples/record-and-replay/replay/pump-recording.jsonl | python3 -m json.tool" env="Bash 5.2; Python 3.13"
   head -n 1 recording.jsonl | python3 -m json.tool
   ```

4. Check that the line holds a timestamp, the device ID and the telemetry:

   ```output for=rr-head
   {
       "ts": 1793559186.574845,
       "device": "pump_01",
       "telemetry": {
           "pressure": 4.5,
           "vibration": 0.0,
           "running": true,
           "motor_load": 60.0
       }
   }
   ```

A project file turns the transport on with the keys of [](#tab-file). The `--file-output` option overrides the path of the project file.

::: table {#tab-file kind=config}
File transport keys of the project file
| Setting | Type | Default | Range | Description | Source |
|---|---|---|---|---|---|
| `transports.file.enabled` | boolean | `false` | true or false | Turns the file transport on. | ../../src/dkoi/core/schema.py:718 |
| `transports.file.path` | path | dkoi-telemetry.jsonl | file path | File that the transport appends to. | ../../src/dkoi/core/schema.py:719 |
| `transports.file.format` | string | jsonl | `jsonl` | Line format. | ../../src/dkoi/core/schema.py:720 |
| `transports.file.include_metadata` | boolean | `false` | true or false | Adds the `metadata` of the device to each line. | ../../src/dkoi/core/schema.py:721 |
:::

The `replay` profile turns the file transport on with the path `dkoi-replay.jsonl` and with the metadata. The transport never truncates the file, so a second run appends to the first recording.

## Replay a recording {#replay}

A `replay_jsonl` field reads a JSON Lines file when the device loads. On each step, it moves to the next value. This device replays the pressure of the recording:

```yaml src=samples/record-and-replay/replay/devices/pump-replay.yaml norun="a device schema; the command in the next section runs it" env="dkoi 1.0.0"
```

[](#tab-replay) lists the keys of a replay field:

::: table {#tab-replay kind=data}
Replay keys
| Parameter | Value |
|---|---|
| `path` | File to read, relative to the folder of the device schema. Required. |
| `field` | Key to read from each line. Required. |
| `loop` | `true` starts again at the first value after the last. `false` holds the last value. The default is `false`. |
:::

The `replay_jsonl` generator looks for the `field` key in three places, in this order:

- A key at the top of the line, such as `ts` or `device`.
- A key inside the `telemetry` object of the line, such as `pressure`.
- A dotted path, with or without a leading `$.`, such as `$.telemetry.pressure`.

The generator reads every line of the file and keeps each line that has the key. It does not filter by device. When two recorded devices share a field name, their values alternate in the replay. Record one device, or give each device a field name of its own.

The `replay_csv` generator reads a CSV file with a header row. The `field` key names a column. The generator reads `true` and `false` as booleans, then tries an integer, then a decimal number, and keeps any other value as text.

## Check the replay with a scenario {#check}

The value of a replayed field at elapsed time N seconds, with a 1 s tick, is line N of the file, counted from 0. A scenario assertion can therefore check exact recorded values. This scenario checks two values of the recording:

```yaml src=samples/record-and-replay/replay/scenarios/check-replay.yaml norun="a scenario file; the next command runs it" env="dkoi 1.0.0"
```

Run the project in the replay folder with the scenario:

```command id=rr-step run="uv run --quiet dkoi step samples/record-and-replay/replay --scenario check-replay --ticks 6" env="Bash 5.2; dkoi 1.0.0"
dkoi step replay --scenario check-replay --ticks 6
```

```output for=rr-step
PASS check-replay assertion 0 at 2s
PASS check-replay assertion 1 at 4s
OK ran 6 tick(s), elapsed=6s
```

## Verify the configuration {#verify}

1. Run `dkoi validate` on the folder of the replay device. The command checks that the file exists, that each line is JSON and that the field is in the file.
2. Run the step command of [](#check) on the project.
3. Check that each assertion prints `PASS` and that the command exits with status 0.

## Error messages {#errors}

`dkoi validate` reports the first three messages of [](#tab-errors). The fourth stops `dkoi serve` and `dkoi step` when the device loads.

::: table {#tab-errors kind=errors}
Replay errors
| Message | Cause | Effect | Fix |
|---|---|---|---|
| `replay file '...' does not exist` | The `path` does not lead to a file, relative to the folder of the schema | The schema does not validate | Correct the path, or give an absolute path |
| `invalid JSONL at line N` | A line of the file is not JSON | The schema does not validate | Fix or remove the line |
| `field '...' was not found in replay file` | No line of the file has the key, or the CSV has no such column | The schema does not validate | Use a key from the file, such as a telemetry field name |
| `Replay source '...' did not contain values for '...'` | The file has the key only with null values | The device does not load | Record again, or pick another field |
:::
