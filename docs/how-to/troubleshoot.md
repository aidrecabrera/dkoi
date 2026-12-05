---
title: Troubleshoot dkoi
doc_number: DK1A-02-PROC-(13)
handbook: DKOI SIMULATOR HANDBOOK
part: PROCEDURES
section: "2"
subsection: "2.13"
subsystem: FAULT FINDING
prefix: DKH
doc_type: troubleshooting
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
  - title: dkoi command reference
    type: reference
    number: DK1A-03-REF-(1)
    file: ../reference/cli.md
  - title: Connect dkoi to an MQTT broker
    type: how-to guide
    number: DK1A-02-PROC-(7)
    file: use-mqtt.md
  - title: Project file reference
    type: reference
    number: DK1A-03-REF-(2)
    file: ../reference/project-schema.md
---

## Before you start {#before}

Most dkoi problems show up in the output of one command, so start with the command that failed. This page maps each symptom to its cause and its fix. Run `dkoi validate` on the schema folder before you start a server, because `dkoi serve` and `dkoi step` load the schemas without checking them first.

You need the following:

- dkoi 1.0.0, installed with uv or pip.
- A folder of device schemas, or a project folder with a `dkoi.yaml` file.
- curl and jq, for the request and recording examples.
- Mosquitto, with `mosquitto_sub`, for the MQTT example.

The examples use the sample folder `samples/troubleshoot` in the dkoi project. Each command runs inside that folder.

## Check the exit status {#exit}

The exit status of a dkoi command tells you what kind of failure occurred. Check it before you read the output. [](#tab-exit) lists the statuses. An uncaught exception also exits with status `1`, and it prints a traceback in place of a message.

::: table {#tab-exit kind=exit-codes}
Exit statuses of dkoi commands
| Code | Meaning |
|---|---|
| `0` | The command finished, and every check passed. |
| `1` | A check failed, such as a validation issue or a scenario assertion. |
| `2` | The command line is not valid, such as a missing path or a scale below 1. |
:::

## Fix schema problems {#schema}

Run `dkoi validate` on the folder before you change anything else. The command prints one line for each problem, and it exits with status `1` when it finds one. Each line names the file, then since 1.6 the line and column in it, then the location of the field, then the message.

The folder `broken` holds two problems. Run this command in the sample folder:

```command id=ts-validate run="cd samples/troubleshoot && COLUMNS=200 uv run --quiet dkoi validate broken" exit=1 env="Bash 5.2; dkoi 1.0.0"
dkoi validate broken
```

The command prints the following lines and exits with status `1`:

```output for=ts-validate
broken/colour.yaml:3:1:colour: Extra inputs are not permitted
broken/pump.yaml:7:5:telemetry.temp.generator: unknown generator 'my_gen'
```

To fix a schema problem:

1. Open the file that the line names.
2. Correct the value at the location that the line gives.
3. Run `dkoi validate` again, until the command prints `OK` and exits with status `0`.

A file that is not valid YAML stops the command with a traceback instead of a line. The last lines of the traceback name the file and the line, so fix the syntax there and run the command again. When validation passes but the server still fails, see [](#gap).

### Validation passes but the server fails {#gap}

Since 1.2, `dkoi validate` checks the parameters of each generator and then builds every device as the engine does, so a file that passes validation also loads. A `constant` generator needs `value`, and a file that sets `initial` instead fails validation. The folder `gap` shows this case:

```command id=ts-gap-check run="cd samples/troubleshoot && COLUMNS=200 uv run --quiet dkoi validate gap" exit=1 env="Bash 5.2; dkoi 1.2"
dkoi validate gap
```

```output for=ts-gap-check
gap/pump.yaml:5:3:telemetry.temp.value: required by constant
```

Change `initial` to `value` in the device file, and run the command again. A parameter that the generator does not know, such as `stpe` for `step`, gives the warning `unknown parameter of random_walk (did you mean step?)`. Under `--strict` it is an error. A load error that no check names gets `does not load:` and the message of the engine. A `formula` that names a field that the device does not have is such an error. In 1.0, both cases passed validation and stopped `dkoi step` or `dkoi serve` with a traceback.

## Fix start-up failures {#start}

A device that names an unknown generator stops `dkoi serve`, `dkoi step`, `dkoi docs` and the `dkoi export` commands. Each of them stops with `KeyError: '...'` and a traceback, and exits with status `1`. Run `dkoi validate` on the folder to find the file and the generator name.

A path that does not exist stops a command with status `2`. Check the path, and give the folder of the device schemas or the project file.

### Generators from plugins are unknown {#plugins}

Every dkoi command loads the plugins in the `dkoi.plugins` entry point group when it starts. A generator from a plugin that is still unknown comes from a package that the environment does not have. `dkoi validate` reports it as an unknown generator, and the other commands stop with a `KeyError`.

Install the plugin package in the environment that runs dkoi. Then run `dkoi plugins` and check that the generator is in the list.

## Fix HTTP and control responses {#http}

Since 1.3, each error has an RFC 9457 problem body, and its `detail` key names the reason. A rejected control write gets status `400`, and the detail names the value and the rule. A missing device or telemetry field gets status `404`, and since 1.6 the detail tells the two apart. An unknown scenario gets status `404`, and the detail names the scenario.

A write over MQTT that has no effect gets no reply. For a known device, send the same value over HTTP to see the reason.

The sample device `pump_01` accepts a pressure from 0 to 10 bar, and its `set_compressor` control accepts `ON` or `OFF`. The script sends requests that fail, and it prints the status and the detail of each one:

```bash src=samples/troubleshoot/http-errors.sh id=ts-http run="bash ../samples/with-server.sh samples/troubleshoot/devices -- bash samples/troubleshoot/http-errors.sh" env="Bash 5.2; curl 8; dkoi 1.0.0"
```

The output is the following:

```output for=ts-http
unknown device: 404 no device has that id
unknown field: 404 device 'pump_01' has no telemetry field 'nope'
unknown control: 400 Unknown control 'set_flow'
above maximum: 400 Value '99' is above maximum for control 'set_pressure'
invalid value: 400 Invalid value 'MAYBE' for control 'set_compressor'
unknown scenario: 404 Unknown scenario 'nope'
```

## Fix WebSocket disconnects {#ws}

A device stream closes with close code `1008` when the device ID is unknown. The client reports `received 1008 (policy violation)`. Compare the ID with the list that `GET /devices` returns.

A device stream with an unknown `format` value drops the connection without a close frame. The client reports `no close frame received or sent`. Use `json`, `cbor`, `msgpack` or `protobuf` as the value.

## Fix MQTT problems {#mqtt}

Since 1.2, the server logs a transport that fails and starts it again. When the broker is not reachable, the server prints a line such as `mqtt: [Errno 111] Connection refused; retrying in 2.0 s` and tries again after a wait that doubles up to 5 seconds. `GET /health` reports `degraded` and the last error of each transport that is down.

To restore telemetry over MQTT:

1. Start the broker. The server connects within 5 seconds, and needs no restart.
2. Check that `GET /health` reports `ok`, and that one topic arrives for each device, such as `dkoi/pump_01/telemetry`.

In CI, pass `--fail-fast` or use the `ci` profile. Then `dkoi serve` exits with status 1 and the error when a broker is missing, in place of waiting for it.

A `--mqtt` or `--mqtt-host` option replaces the whole `transports.mqtt` block of the project file. The prefix and the telemetry topic then return to their defaults, so the topics start with `dkoi`. Put the broker address in the `url` key of the project file, and remove the option.

A control write over MQTT that names an unknown device gets no reply. Since 1.1, the server logs a warning on the `dkoi.mqtt` logger for a write to an unknown control, or with a value that the control refuses. The server drops the write. Check that the topic ends in `/controls/{name}/set` and starts with the prefix of the project. For a known device, send the same value over HTTP to see the reason.

### Fix a refused broker URL {#mqtt-url}

A `--mqtt` URL must start with `mqtt://` or `mqtts://`. `dkoi serve` stops at start with the message `Unsupported MQTT URL scheme '...'` when the scheme is wrong, and with `MQTT URL must include a host` when the URL has no host name.

### Command-line options replace project settings {#override}

The sample project sets the topic prefix `factory1`. The command-line option `--mqtt-host` replaces that block, so the topics start with `dkoi`. The sample starts its own broker and serves the project with that option. The subscriber reads one topic:

```command id=ts-mqtt run="bash ../samples/with-broker.sh bash samples/troubleshoot/mqtt-override.sh" env="Bash 5.2; Mosquitto 2.0; dkoi 1.0.0"
mosquitto_sub -t '#' -C 1 -v -W 10 | cut -d' ' -f1
```

```output for=ts-mqtt
dkoi/pump_01/telemetry
```

## Fix repeated values in a recording {#file}

The file transport of dkoi 1.1 and earlier wrote one line for each device when the server started, before the first tick. The first two lines of those recordings hold the same initial values, so skip the first line when you compare or replay one. Since 1.2, the file transport writes one line for each device at each tick that publishes it, and each line has the tick number `seq`.

The sample records for two seconds and prints the tick number and the device of the first two lines:

```bash src=samples/troubleshoot/file-lines.sh id=ts-file run="bash samples/troubleshoot/file-lines.sh" env="Bash 5.2; jq 1.7; dkoi 1.0.0"
```

The output is the following:

```output for=ts-file
{"seq":1,"device":"pump_01"}
{"seq":2,"device":"pump_01"}
```

The two lines come from ticks 1 and 2, so neither one is a repeat.

## Fix scenario problems {#scenarios}

Scenario assertions compare values exactly. A value that differs in its last digit fails, even when it looks right.

A `set` or a `spike` on the `current` value of a `target_walk` or `random_walk` generator has no effect. For a `target_walk`, set `pump_01.pressure.target` instead, because the generator moves the current value toward that target.

An assertion, or a timeline step, that names an unknown device or field stops the run with a `ValueError`.

The scenario in the sample project sets `pump_01.pressure` to 9.0, and it expects that value at 2 s. The set has no effect, so the assertion fails:

```yaml src=samples/troubleshoot/project/scenarios/check-pressure.yaml norun="a scenario file; the command below runs it" env="dkoi 1.0.0"
```

Run the scenario with the project:

```command id=ts-step run="cd samples/troubleshoot && COLUMNS=200 uv run --quiet dkoi step project --scenario check-pressure --ticks 2" exit=1 env="Bash 5.2; dkoi 1.0.0"
dkoi step project --scenario check-pressure --ticks 2
```

```output for=ts-step
FAIL check-pressure assertion 0 at 2s
  pump_01.pressure: expected 9.0, got 8.796127434127913
```

The current value stays near 4.5, the start value of the walk.

## Error messages {#errors}

[](#tab-schema) lists the messages of the schema checks. [](#tab-runtime) lists the messages of start-up and scenario runs. [](#tab-http) lists the messages of control writes, and [](#tab-cli) lists the messages of the command line and the transports. The `...` in a message stands for the value that dkoi puts there.

### Schema checks {#err-schema}

::: table {#tab-schema kind=errors}
Messages of the schema checks
| Message | Cause | Effect | Fix |
|---|---|---|---|
| `'...' must contain a YAML mapping` | The top level of the file is a list or a scalar, not a mapping. | `dkoi validate` reports the file and exits with status `1`. | Write the keys and their values at the top level of the file. |
| `Value error, duration must be greater than 0` | A `tick` or an `interval` is zero or negative. | `dkoi validate` reports the location and exits with status `1`. | Use a duration above zero, such as `1s` or `500ms`. |
| `duplicate device id '...' also defined in ...` | Two schema files declare the same device ID. | `dkoi validate` reports the second file. When the server loads the folder, the later file replaces the earlier device. | Give each device a unique ID. |
| `duplicate scenario name '...' also defined in ...` | Two scenario files declare the same name. | `dkoi validate` reports the second file. The server keeps the scenario of the later file. | Rename one of the scenarios. |
| `transition map must be an object` | A state of a `state_machine` generator is not a mapping of next states. | `dkoi validate` reports the state and exits with status `1`. | Write each state as a mapping of next states to probabilities. |
| `transition probabilities must sum to 1.0 or less` | The probabilities of one state add up to more than 1.0. | `dkoi validate` reports the state and exits with status `1`. | Lower one or more probabilities of the state. |
| `formula requires an expression` | A `formula` field has no `expression` key. | `dkoi validate` reports the field and exits with status `1`. | Add an `expression` key that holds the formula. |
| `invalid formula expression: ...` | The expression is not valid Python expression syntax. The text after the colon comes from the parser. | `dkoi validate` reports the field and exits with status `1`. | Correct the syntax of the expression. |
| `unknown formula reference '$.ghost.value'` | The expression names a `$.` path with a field that the device does not have. | `dkoi validate` reports the field and exits with status `1`. | Use a telemetry field of the same device. |
| `replay_csv requires a path` | A `replay_csv` field has no `path` key. | `dkoi validate` reports the field and exits with status `1`. | Add a `path` key that names the CSV file. |
| `replay file '...' does not exist` | The `path` does not lead to a file. dkoi resolves a relative path from the folder of the device file, so the message shows the full path. | `dkoi validate` reports the path and exits with status `1`. | Correct the path, or give an absolute path. |
| `field '...' was not found in replay file` | The CSV file has no column with that name, or the JSON Lines file has no line with that key. | `dkoi validate` reports the field and exits with status `1`. | Use a column or key that the file holds. |
| `minimum cannot be greater than maximum` | A control has a `min` above its `max`. | `dkoi validate` reports the `min` key and exits with status `1`. | Swap the limits, or correct one of them. |
| `control must define a target or effects` | A control has neither `target`, `targets` nor `effects`. | `dkoi validate` reports the control and exits with status `1`. The server rejects writes to the control. | Add a `target` or `effects` key to the control. |
| `unknown telemetry target '...'` | A control target, an alarm condition or a scenario value names a field that the device does not have. | `dkoi validate` reports the location and exits with status `1`. | Use a telemetry field of the same device. |
| `unsupported alarm condition` | The condition does not have the form field, operator and value. | `dkoi validate` reports the alarm and exits with status `1`. | Write the condition in the form `pressure > 9`. |
| `target must include device id and field` | A scenario target has no dot, so it cannot name both a device and a field. | `dkoi validate` reports the target and exits with status `1`. | Write the target as `device_id.field`. |
| `unknown device '...'` | A scenario target, dropout or assertion names a device that the project does not have. | `dkoi validate` reports the target and exits with status `1`. | Correct the device ID. |
| `device schema directory does not exist` | The `path` of `devices` in the project does not lead to a folder. | `dkoi validate` reports the path and exits with status `1`. | Correct the path, relative to the project file. |
| `scenario directory does not exist` | The `path` of `scenarios` does not lead to a folder, and the project names a default scenario. | `dkoi validate` reports the path and exits with status `1`. | Correct the path, or remove the `default` key. |
| `unknown scenario '...'` | The `default` key of `scenarios` names a scenario that no file defines. | `dkoi validate` reports the key and exits with status `1`. | Correct the name, or add the scenario file. |
| `unknown generator '...'` | The `generator` key of a telemetry field names no generator of dkoi. | `dkoi validate` reports the field and exits with status `1`. `dkoi serve`, `dkoi step` and `dkoi export` stop with a `KeyError`. | Correct the name, or use a generator from the telemetry generator reference. |
:::

### Runtime checks {#err-runtime}

::: table {#tab-runtime kind=errors}
Messages of start-up and scenario runs
| Message | Cause | Effect | Fix |
|---|---|---|---|
| `Unknown scenario '...'` | No loaded scenario has the name given to `dkoi step --scenario` or to a start request. | `dkoi step` stops with a traceback. The start endpoint answers with status `404` and this text as the body. | Correct the name, or add the scenario file to the scenario folder. |
| `Unknown scenario device '...'` | A scenario target or assertion names a device that the server does not hold. | The run stops with a `ValueError`. | Correct the device ID. |
| `Unknown scenario telemetry field '...'` | A scenario target or assertion names a field that the device does not have. | The run stops with a `ValueError`. | Correct the field name. |
| `Scenario target '...' must include a device id and telemetry field` | A scenario target has no dot. | The run stops with a `ValueError`. | Write the target as `device_id.field`. |
| `Scenario ramp target '...' requires numeric values` | A `ramp` targets a field whose value is not a number. | The run stops with a `ValueError`. | Ramp numeric fields to numeric values. |
| `Replay source '...' did not contain values for '...'` | The replay file holds no values for the field, or only null values. | `dkoi serve` and `dkoi step` stop when the device loads. | Record the telemetry again, or use another field. |
| `Unsupported alarm condition '...'` | The condition does not have the form field, operator and value. | The device fails to load, so `dkoi serve` and `dkoi step` stop. | Write the condition in the form `pressure > 9`. |
| `Unknown telemetry field '...' in alarm condition` | The condition names a field that the device does not have. | The device fails to load. | Use a telemetry field of the same device. |
| `Alarm condition '...' requires numeric operands` | An operator such as `>` compares with a value that is not a number, such as `pressure > high`. | The device fails to load. | Compare with a number, or use `==` or `!=`. A field with no value, such as during a dropout, makes the alarm inactive and is not an error. |
| `invalid formula expression: ...` | The expression is not valid Python syntax. | The device fails to load. | Correct the expression. |
| `unsupported formula expression node '...'` | The expression uses a construct that dkoi does not allow, such as a function call. | The device fails to load. | Use arithmetic, comparisons, boolean operators or `if ... else`. |
| `unknown formula variable '...'` | The expression names a variable that is neither an input nor a `$.` path. | The device fails to load, although `dkoi validate` passes. | Write the field as `$.field`, or declare the name under `inputs`. |
| `unknown formula state reference '$.path'` | A `$.` path names a field that the device state does not hold. | The device fails to load. | Correct the path to a telemetry field of the device. |
| `Generator '...' does not implement protocol` | A generator class from a plugin lacks the `current` attribute, or the `tick` or `mutate` member. | The device fails to load. | Add the missing members to the generator class. |
:::

### Control and HTTP checks {#err-http}

::: table {#tab-http kind=errors}
Messages of control writes
| Message | Cause | Effect | Fix |
|---|---|---|---|
| `Unknown control '...'` | The name is not a control of the device. | The server answers with status `400` and this text. MQTT drops the write without a reply. | Use a control name from `GET /devices/{id}/controls`. |
| `Invalid value '...' for control '...'` | The value is not one of the `allowed` values of the control. | Status `400` with this text, or no reply on MQTT. | Send one of the allowed values. |
| `Value '...' is below minimum for control '...'` | The value is less than the `min` of the control. | Status `400` with this text, or no reply on MQTT. | Send a value at or above `min`. |
| `Value '...' is above maximum for control '...'` | The value is greater than the `max` of the control. | Status `400` with this text, or no reply on MQTT. | Send a value at or below `max`. |
| `Control '...' has no target or effects` | The control defines neither a target nor effects. | Status `400` with this text, or no reply on MQTT. | Add a `target` or `effects` key to the control. |
| `Unknown telemetry field '...'` | A control writes to a field that the device does not have. | Status `400` with this text, or no reply on MQTT. | Correct the target of the control. |
:::

### Command and transport checks {#err-cli}

::: table {#tab-cli kind=errors}
Messages of the command line and transports
| Message | Cause | Effect | Fix |
|---|---|---|---|
| `snapshot check requires a project path` | `dkoi snapshot check` runs without the project path. | The command exits with status `2`. | Add the project path after `check`. |
| `'...' does not exist` | The path given to `dkoi snapshot` does not exist. | The command exits with status `2`. | Give the path of an existing project. |
| `snapshot manifest not found at ...` | The snapshot folder holds no `manifest.json` file. | `dkoi snapshot check` exits with status `1`. | Create the snapshot with `dkoi snapshot` first. |
| `scale must be at least 1` | The `--scale` option is below 1. | The command exits with status `2`. | Use 1 or a larger number. |
| `tick must be a duration such as 500ms, 1s, 2m, or 1h` | The `--tick` option does not hold a duration. | The command exits with status `2`. | Write the duration with a unit, such as `500ms`. |
| `tick must be greater than 0` | The `--tick` option is zero or negative. | The command exits with status `2`. | Use a duration above zero. |
| `Unsupported MQTT URL scheme '...'` | The `--mqtt` URL starts with a scheme other than `mqtt` or `mqtts`. | `dkoi serve` stops at start. | Start the URL with `mqtt://` or `mqtts://`. |
| `MQTT URL must include a host` | The `--mqtt` URL has no host name. | `dkoi serve` stops at start. | Add the host name to the URL. |
:::
