---
title: Scenario schema reference
doc_number: DK1A-03-REF-(4)
handbook: DKOI SIMULATOR HANDBOOK
part: REFERENCE
section: "3"
subsection: "3.4"
subsystem: SCENARIO SCHEMA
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
  - title: How scenarios change a running simulation
    type: theory of operation
    number: DK1A-04-THEORY-(4)
    file: ../concepts/scenarios.md
  - title: Write a scenario
    type: how-to guide
    number: DK1A-02-PROC-(4)
    file: ../how-to/write-a-scenario.md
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

A scenario file is a timed script that changes the telemetry of running devices and checks the result. A scenario file has the `schema` value `dkoi.scenario/v1`. dkoi loads each `*.yaml` file in the scenario folder of the project, and it skips a file without that schema value. The concept page explains how a scenario changes a run. This page lists the keys.

## Scenario keys {#keys}

[](#tab-keys) lists the top-level keys of a scenario file.

::: table {#tab-keys kind=config}
Top-level scenario keys
| Setting | Type | Default | Range | Description | Source |
|---|---|---|---|---|---|
| `schema` | literal | required | `dkoi.scenario/v1` | Schema version of the file. | ../../src/dkoi/core/schema.py:571 |
| `name` | text | required | any text, unique in the folder | Name that `step --scenario` and `POST /scenarios/{name}/start` use. | ../../src/dkoi/core/schema.py:572 |
| `seed` | integer | none | any integer | Seed of the random stream. The engine applies it when the scenario activates. | ../../src/dkoi/core/schema.py:573 |
| `params` | map | empty | names and default values | Since 1.6. Parameters that the timeline and assertions use as `${name}`. [](#compose) explains them. | ../../src/dkoi/core/schema.py:574 |
| `include` | list | empty | scenario names or include maps | Since 1.6. Other scenarios of the folder whose steps and assertions this one copies in. | ../../src/dkoi/core/schema.py:575 |
| `timeline` | list | empty | steps in any order | Actions, sorted by their `at` time. | ../../src/dkoi/core/schema.py:577 |
| `assertions` | list | empty | checks in any order | Checks, sorted by their `at` time. | ../../src/dkoi/core/schema.py:578 |
:::

Give a time value, such as `at`, in seconds. Add the unit `ms`, `s`, `m` or `h` to set another scale, as in `5s` or `250ms`.

## Timeline steps {#timeline}

Each step has an `at` time and at least one of the actions `set`, `ramp`, `spike` and `dropout`. A step that has none of them stops the load. The engine applies each step once, when the simulated time reaches its `at` time.

Scenario times count from the moment the scenario starts, not from the start of the server. The engine counts them in whole ticks of `runtime.tick`. With a tick of 0.1 s, a step at `1s` applies on the tenth tick after the start. A time that falls between ticks runs at the nearest tick, and `dkoi validate` prints a warning for it. Under `dkoi validate --strict` the warning is an error.

[](#tab-steps) lists the keys of a step.

::: table {#tab-steps kind=config}
Timeline step keys
| Setting | Type | Default | Range | Description | Source |
|---|---|---|---|---|---|
| `timeline.at` | duration | required | 0 or more | Simulated time at which the step applies. | ../../src/dkoi/core/schema.py:404 |
| `timeline.name` | text | none | unique in the scenario | Since 1.4. Name of the step, for the `after` key of an assertion. | ../../src/dkoi/core/schema.py:405 |
| `timeline.set` | map | empty | targets and values | Values written once. | ../../src/dkoi/core/schema.py:406 |
| `timeline.ramp.over` | duration | required | greater than 0 | Length of the ramp. Each other key of `ramp` is a target. | ../../src/dkoi/core/schema.py:295 |
| `timeline.spike.TARGET.value` | any | required | any value | Value during the spike. | ../../src/dkoi/core/schema.py:320 |
| `timeline.spike.TARGET.duration` | duration | required | greater than 0 | Length of the spike. | ../../src/dkoi/core/schema.py:321 |
| `timeline.dropout.device` | text | required | a device id | Device that stops advancing. | ../../src/dkoi/core/schema.py:337 |
| `timeline.dropout.duration` | duration | required | greater than 0 | Length of the dropout. | ../../src/dkoi/core/schema.py:321 |
| `timeline.dropout.modbus` | literal | `silent` | `silent` or `gateway_target_failed` | Since 1.2. Answer of the Modbus server for the device during the dropout: none, or exception 0x0B. | ../../src/dkoi/core/schema.py:339 |
:::

The `set` action writes each value once. The `ramp` action moves each target in a straight line from its value at the start to the value given in the step, over `over` seconds. The `spike` action writes its value for `duration` seconds, and then writes back the value that the target had when the spike began. The `dropout` action holds the device still for `duration` seconds. A device in a dropout does not tick, so its values do not change during that time.

Since 1.2 the device also looks lost on every transport. It publishes nothing, REST answers 503 for it, the Modbus server does not answer, and OPC UA reports `BadCommunicationError`.

## Faults {#faults}

Since 1.5, a step's `fault` key starts a fault on one device. The fault applies from the tick after its step, for `duration`, so a fault at 10 s with a 0.1 s tick covers the ticks with `seq` 101 to 150. Each tick's event on the bus names the device's active faults, and the trace of `dkoi test` lists them. [](#tab-faults) lists the kinds.

::: table {#tab-faults kind=config}
Fault kinds
| Setting | Type | Default | Range | Description | Source |
|---|---|---|---|---|---|
| `stuck` | signal | none | needs `field` | The field holds the value it had at the step. | ../../src/dkoi/core/schema.py:353 |
| `drift` | signal | `rate: 0` | needs `field` | The field moves by `rate` units per second from the step. | ../../src/dkoi/core/schema.py:353 |
| `noise_burst` | signal | `sigma: 1` | needs `field` | Gaussian noise of `sigma` on each tick, drawn from the fault's seeded stream. The `probability` key, 1 by default, is the chance of noise on a tick. | ../../src/dkoi/core/schema.py:353 |
| `quantize` | signal | `step: 1` | needs `field` | The field rounded to a multiple of `step`. | ../../src/dkoi/core/schema.py:353 |
| `modbus_exception` | protocol | none | `code` 1 to 255 | Each Modbus request for the device answers this exception code. | ../../src/dkoi/core/schema.py:354 |
| `modbus_delay` | protocol | `delay: 0` | a duration | Each Modbus answer for the device waits `delay` of wall time. | ../../src/dkoi/core/schema.py:354 |
| `modbus_no_response` | protocol | none | none | The Modbus server does not answer for the device. | ../../src/dkoi/core/schema.py:354 |
| `opcua_status` | protocol | none | `code`, a status code name such as `BadSensorFailure` | The device's OPC UA variables carry the status code. | ../../src/dkoi/core/schema.py:354 |
| `mqtt_disconnect` | message | none | none | dkoi sends no MQTT message of the device. | ../../src/dkoi/core/schema.py:355 |
| `duplicate` | message | `probability: 1` | 0 to 1 | dkoi sends each MQTT message of the device twice. | ../../src/dkoi/core/schema.py:355 |
| `out_of_order` | message | `probability: 1` | 0 to 1 | dkoi holds an MQTT message back and sends it after the device's next message. | ../../src/dkoi/core/schema.py:355 |
| `timestamp_skew` | message | `skew: 0` | seconds | dkoi adds `skew` to the `ts` of the device's payloads on every transport. | ../../src/dkoi/core/schema.py:355 |
:::

A signal fault changes the reported value, as a faulty sensor would, so alarms and assertions see it; the generator keeps running underneath. Each fault names its `device`, its `kind` and its `duration`:

```yaml src=samples/scenario-examples/scenarios/faults.yaml region=faults norun="a scenario file; the command in the Includes and parameters section runs the project that holds it" env="YAML 1.2; dkoi 1.6.0"
```

## Targets {#targets}

Write a target as `DEVICE.FIELD` or `DEVICE.FIELD.ATTRIBUTE`. The device id is the part before the first dot, so a device id does not contain a dot. Without an attribute, the write sets the `current` attribute.

Each write uses the same attribute rules as a control write, described in the control reference. A write changes a field only when the generator of that field accepts the attribute. For example, a `target_walk` field accepts `current` and `target`, and a `random_walk` field accepts `current` only. Since 1.1, `dkoi validate` warns about a write that the generator cannot take.

Scenario writes skip the limits `min` and `max` of a control, so a scenario can set a value above them.

## Assertions {#assertions}

An assertion checks the targets under `expect` over a window. Each key under `expect` is a target, and each value is the value that the target must hold. Since 1.4, an assertion has one of three windows, and a value can be a map of operators. [](#tab-assertions) lists the keys.

::: table {#tab-assertions kind=config}
Assertion keys
| Setting | Type | Default | Range | Description | Source |
|---|---|---|---|---|---|
| `assertions.at` | duration | none | 0 or more | Checks the one tick at this time. | ../../src/dkoi/core/schema.py:472 |
| `assertions.during` | list | none | two durations | Since 1.4. Checks every tick from the first time to the second. The assertion fails at the first tick that does not hold, and passes at the end of the window. | ../../src/dkoi/core/schema.py:473 |
| `assertions.within` | duration | none | 0 or more | Since 1.4. Passes at the first tick that holds, up to this long after the step that `after` names; fails at the end of the window. | ../../src/dkoi/core/schema.py:474 |
| `assertions.after` | text | none | a step `name` | Since 1.4. The step whose time starts a `within` window. | ../../src/dkoi/core/schema.py:475 |
| `assertions.expect` | map | empty | targets and values | Values that the targets must hold. | ../../src/dkoi/core/schema.py:476 |
:::

An assertion sets exactly one of `at`, `during` and `within`, and `within` needs `after`. A plain value must equal the target exactly, so a value that differs in the last digit fails. An operator map holds when all of its operators hold, as in [](#tab-operators). Since 1.4, a target can also be an alarm, such as `pump_01.alarms.high_pressure.active`.

::: table {#tab-operators kind=data}
Assertion operators
| Parameter | Value |
|---|---|
| `equals: V` | The value equals V |
| `gt: N`, `ge: N`, `lt: N`, `le: N` | The value is greater than, at least, less than, or at most N |
| `between: [A, B]` | A <= value <= B |
| `approx: {value: V, tol: T}` | The value is within T of V |
| `in: [V1, V2]` | The value is one of the list |
:::

A failed operator names the target, its value, the scenario tick and the reason, such as `pump_01.pressure=6.12 at tick 300 not in [6.4, 6.5]`.

```yaml src=samples/scenario-examples/scenarios/surge.yaml region=assertions norun="a scenario file; the command in the Includes and parameters section runs the project that holds it" env="YAML 1.2; dkoi 1.6.0"
```

Each assertion prints `PASS` or `FAIL` when `step` runs it. A failed check lists each target with the expected and the actual value. A check that the run never reaches counts as a failure, and `step` exits with code 1.

## Observe the system under test {#observe}

Since 1.4, a scenario can check what the system under test does. The `observe` map names channels, and each channel records one source, as [](#tab-observe) lists. A `message` or `write` assertion reads a channel.

::: table {#tab-observe kind=config}
Observe and observation keys
| Setting | Type | Default | Range | Description | Source |
|---|---|---|---|---|---|
| `observe.NAME.mqtt` | map | none | `{subscribe: TOPIC}` | Records each message on TOPIC, which may hold `+` and `#`, from the project's MQTT broker. | ../../src/dkoi/core/schema.py:446 |
| `observe.NAME.http` | map | none | `{}` | Records each POST to `/sink/NAME` on the REST server. | ../../src/dkoi/core/schema.py:447 |
| `observe.NAME.modbus_writes` | map | none | `{device: ID}` or `{}` | Records each Modbus write to a control of the device, or of any device. | ../../src/dkoi/core/schema.py:448 |
| `observe.NAME.opcua_writes` | map | none | `{device: ID}` or `{}` | Records each OPC UA write to a control of the device, or of any device. | ../../src/dkoi/core/schema.py:449 |
| `assertions.message` | text | none | an observe channel | Checks messages on the channel. `match` maps JSONPath keys, such as `$.device` or `$.items[0].level`, to a value or an operator map. | ../../src/dkoi/core/schema.py:477 |
| `assertions.write` | text | none | an observe channel | Checks writes on the channel, to `register: {table, address}` with a 0-based address, or to `node: NODE_ID`. `value` is a value or an operator map. | ../../src/dkoi/core/schema.py:479 |
| `assertions.count` | integer | 1 | 1 or more | Matching messages or writes needed. | ../../src/dkoi/core/schema.py:483 |
| `assertions.never` | boolean | false | `true` or `false` | Fails on the first match in the window, and passes at its end. | ../../src/dkoi/core/schema.py:484 |
:::

A `message` or `write` assertion needs a window, `during` or `within` with `after`. `after` can name a step, or `alarm:DEVICE.ALARM`, which starts the window when that alarm first becomes active. A failure says what it waited for and how many items the channel received in the window, such as `no message on alerts matching $.device == 'pump_01' and $.level == 'HIGH' within 5s after alarm:pump_01.high_pressure (0 messages observed)`.

`dkoi test` runs a scenario that has `observe` channels in real time, `runtime.speed` times faster. It serves the transports of the project, so the system under test can connect. `--sut COMMAND` starts the system under test from the project folder, with `DKOI_REST_URL` and `DKOI_MODBUS_PORT` set, and stops it afterwards. dkoi records the times of the observations in simulated seconds. Under `dkoi step` and the manual clock, only a system under test in the same process can send to dkoi, through the engine's `record_message` and `record_write`.

The `examples/sut` folder of the source tree holds a reference system under test. It is a script that raises an alert and lowers a setpoint over Modbus when the pressure passes 8 bar:

```command id=code-sut norun="starts servers on fixed local ports; tests/test_observe.py runs a copy on free ports" env="Bash 5.2; dkoi 1.4"
dkoi test examples/sut --sut "python sut.py" --junit build/sut.xml
```

## Includes and parameters {#compose}

Since 1.6, a scenario can declare `params` and copy in other scenarios with `include`. dkoi expands both when it loads the folder, before it checks the scenario. A composed scenario then passes the same checks as the same steps and assertions written out in one file.

A scenario that declares `params` writes `${name}` in any text of its timeline, its assertions or its includes, keys included. A text that is only `${name}` takes the value of the parameter with its type, so `"${to}"` with `to: 8` is the number 8. Elsewhere dkoi writes the value into the text. A placeholder that names no declared parameter stops the load. A scenario with neither `params` nor `include` keeps `${name}` as plain text, as in 1.0.

An entry of `include` is a scenario name, or a map with the keys in [](#tab-include). The included steps and assertions keep their times, plus the `at` of the entry. Assertions with `within` and `after` keep counting from their named step. An include cycle, an unknown scenario or a parameter that the included scenario does not declare stops the load.

::: table {#tab-include kind=config}
Include keys
| Setting | Type | Default | Range | Description | Source |
|---|---|---|---|---|---|
| `include.scenario` | text | required | a scenario name of the folder | Scenario to copy in. | ../../src/dkoi/core/schema.py:557 |
| `include.at` | duration | 0 | 0 or more | Time added to the included steps and assertions. | ../../src/dkoi/core/schema.py:558 |
| `include.params` | map | empty | declared parameters | Values that replace the defaults of the included scenario. | ../../src/dkoi/core/schema.py:559 |
| `include.as` | text | none | any text | Prefix of the included step names, as `AS.NAME`, and of the `after` keys that refer to them, so that a scenario can include one scenario twice. | ../../src/dkoi/core/schema.py:560 |
:::

### Example of a composed scenario

This scenario runs the `raise` scenario twice, at 10 s with the value 8 and at 20 s with the value 9:

```yaml src=samples/scenario-examples/scenarios/twice.yaml norun="a scenario file; the command below runs the project that holds it" env="YAML 1.2; dkoi 1.6.0"
```

The `raise` scenario declares `to` with the default 5. It sets the pressure target of `pump_01` to `${to}` in a step named `raised`, and checks that the pressure reaches `${to}` within 15 s. Run every scenario of the sample project, the composed one included:

```command id=code-compose run="uv run --quiet dkoi test samples/scenario-examples --seed 1" env="Bash 5.2; dkoi 1.6.0"
dkoi test samples/scenario-examples --seed 1
```

```output for=code-compose
PASS faults (seed 1, 0 tick(s))
PASS raise (seed 1, 4 tick(s))
PASS surge (seed 1, 39 tick(s))
PASS twice (seed 1, 23 tick(s))
4 of 4 scenario(s) passed
```

`dkoi test --seeds` runs each scenario under many seeds. The command reference describes it.

## Validation {#validation}

`dkoi validate` checks the structure of a scenario file and the device ids of its targets. [](#tab-errors) lists the messages.

::: table {#tab-errors kind=errors}
Scenario messages
| Message | Cause | Effect | Fix |
|---|---|---|---|
| `target must include device id and field` | A target has no dot | The file does not load | Write the target as `DEVICE.FIELD` |
| `unknown device 'NAME'` | A target or a dropout names a device that the project does not have | The file does not load | Use the id of a device in the devices folder |
| `scenario timeline step must define set, ramp, spike, or dropout` | A step has no action | The file does not load | Add one action to the step |
:::

Validation does not check that a target names an existing field. A target that names an unknown field stops the run with the error `Unknown scenario telemetry field` when its step applies.

## Example {#example}

The project below has one device, `pump_01`, with a pressure field and a running flag. The scenario raises the pressure target, spikes the running flag, drops the device for four seconds, and checks the target at 25 seconds. The folder holds a project file, the device and the scenario:

```yaml src=samples/scenario-schema/scenarios/pressure_rise.yaml norun="a scenario file; the command below runs the project that holds it" id=code-scenario env="YAML 1.2; dkoi 1.0.0"
```

Run the scenario for 26 ticks. The default tick of a project is one second:

```command id=code-run run="uv run --quiet dkoi step samples/scenario-schema --scenario pressure_rise --ticks 26" env="Bash 5.2; dkoi 1.0.0"
dkoi step samples/scenario-schema --scenario pressure_rise --ticks 26
```

```output for=code-run
PASS pressure_rise assertion 0 at 25s
OK ran 26 tick(s), elapsed=26s
```
