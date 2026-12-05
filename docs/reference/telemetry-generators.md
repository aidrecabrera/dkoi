---
title: Telemetry generator reference
doc_number: DK1A-03-REF-(5)
handbook: DKOI SIMULATOR HANDBOOK
part: REFERENCE
section: "3"
subsection: "3.5"
subsystem: TELEMETRY GENERATORS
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
typed_values:
  - value: clamp(x, low, high)
    reason: the reader types this call in a formula expression
related:
  - title: Device schema reference
    type: reference
    number: DK1A-03-REF-(3)
    file: device-schema.md
  - title: Control reference
    type: reference
    number: DK1A-03-REF-(6)
    file: controls.md
  - title: Add a telemetry field
    type: how-to guide
    number: DK1A-02-PROC-(2)
    file: ../how-to/add-telemetry.md
  - title: How scenarios change a running simulation
    type: theory of operation
    number: DK1A-04-THEORY-(4)
    file: ../concepts/scenarios.md
---

## Overview {#overview}

A telemetry field produces its values with a generator. The `generator` key of the field names the generator. The other keys of the field set its parameters, as listed in the sections below. dkoi has 16 built-in generators, and a plugin can add more.

## Common keys {#common}

[](#tab-common) lists the keys that every telemetry field accepts.

::: table {#tab-common kind=config}
Keys of every telemetry field
| Setting | Type | Default | Range | Description | Source |
|---|---|---|---|---|---|
| `generator` | text | required | a registered generator name | Generator of the field. | ../../src/dkoi/core/schema.py:117 |
| `initial` | any | none | a value of the field type | Value that the generator starts from. It replaces the value that the generator computes at load. | ../../src/dkoi/core/generators.py:755 |
| `type` | text | required | any text | Data type. The generator ignores it. | ../../src/dkoi/core/schema.py:116 |
| `unit` | text | none | any text | Unit of measurement. The generator ignores it. | ../../src/dkoi/core/schema.py:119 |
:::

The loader drops a parameter that the generator does not define, with no message. A misspelled parameter therefore has no effect, and the field takes the default of the generator. A required parameter that is missing stops the load of the device.

## Generator summary {#summary}

[](#tab-summary) lists the generators and the kind of value that each one produces.

::: table {#tab-summary kind=data}
Generators
| Parameter | Value |
|---|---|
| `constant` | The same value on every tick |
| `counter` | A value that grows by a fixed amount per second |
| `random_walk` | A value that moves at random within a range |
| `target_walk` | A value that moves toward a target that a control sets |
| `sine_wave` | A sine wave with optional noise |
| `sawtooth` | A value that rises linearly and then restarts |
| `square_wave` | A value that alternates between two levels |
| `noise` | Gaussian noise around a mean |
| `boolean_flap` | A boolean that flips at random |
| `spike` | A base value with occasional short spikes |
| `dropout` | A normal value with occasional short periods of another value |
| `schedule` | Values at fixed times, optionally repeated |
| `state_machine` | A state that changes at random with set probabilities |
| `formula` | A value computed from other fields |
| `first_order`, `rate_limit` and the other blocks of [](#blocks) | Since 1.5. Dynamic blocks that follow other fields over time |
| `replay_csv` | Values from a column of a CSV file |
| `replay_jsonl` | Values from a field of a JSON Lines file |
:::

## Constant and counter {#counting}

[](#tab-counting) lists the parameters of the two generators.

::: table {#tab-counting kind=config}
Constant and counter parameters
| Setting | Type | Default | Range | Description | Source |
|---|---|---|---|---|---|
| `constant.value` | any | required | any value | Value that the field holds. | ../../src/dkoi/core/generators.py:433 |
| `counter.start` | number | 0.0 | any number | Value at the start of the run. | ../../src/dkoi/core/generators.py:120 |
| `counter.step` | number | 1.0 | any number | Amount added per second. Negative values count down. | ../../src/dkoi/core/generators.py:121 |
:::

## Walks {#walks}

A random walk changes by a random amount on each tick and stays inside its range. The largest change per second equals `step`.

[](#tab-walks) lists the parameters of the walks.

::: table {#tab-walks kind=config}
Walk parameters
| Setting | Type | Default | Range | Description | Source |
|---|---|---|---|---|---|
| `random_walk.min` | number | required | below `max` | Lowest value. | ../../src/dkoi/core/generators.py:61 |
| `random_walk.max` | number | required | above `min` | Highest value. | ../../src/dkoi/core/generators.py:62 |
| `random_walk.step` | number | `step` or `sigma` | 0 or more | Largest change per second, drawn on every tick. The spread of the walk changes with the tick. | ../../src/dkoi/core/generators.py:63 |
| `random_walk.sigma` | number | `step` or `sigma` | 0 or more | Since 1.3. Standard deviation per square root of a second, so the walk has the same spread at any tick. Give `step` or `sigma`, not both. | ../../src/dkoi/core/generators.py:65 |
| `target_walk.min` | number | required | below `max` | Lowest value. | ../../src/dkoi/core/generators.py:89 |
| `target_walk.max` | number | required | above `min` | Highest value. | ../../src/dkoi/core/generators.py:90 |
| `target_walk.speed` | number | required | 0 or more | Largest move per second toward the target. | ../../src/dkoi/core/generators.py:91 |
| `target_walk.jitter` | number | 0.02 | 0 or more | Since 1.3. Largest random offset added on each tick, in signal units. | ../../src/dkoi/core/generators.py:94 |
:::

The target walk moves toward its target at `speed` and adds a small random offset on each tick. A control that writes the target changes the direction of the move.

## Periodic waves {#periodic}

[](#tab-periodic) lists the parameters of the waves.

::: table {#tab-periodic kind=config}
Periodic parameters
| Setting | Type | Default | Range | Description | Source |
|---|---|---|---|---|---|
| `sine_wave.amplitude` | number | required | any number | Peak value of the wave. | ../../src/dkoi/core/generators.py:143 |
| `sine_wave.frequency` | number | required | below half the tick rate | Cycles per second. Since 1.1, `dkoi validate` warns when the value exceeds the Nyquist limit, half the tick rate. The ticks then sample an alias of the wave. The same check applies to the `period` of `sawtooth` and `square_wave`. | ../../src/dkoi/core/generators.py:144 |
| `sine_wave.noise` | number | 0.0 | 0 or more | Standard deviation of the random jitter added to each value. | ../../src/dkoi/core/generators.py:145 |
| `sine_wave.active_only` | boolean | false | `true` or `false` | When true, the value is 0.0 while the wave is inactive. | ../../src/dkoi/core/generators.py:146 |
| `sawtooth.min` | number | 0.0 | any number | Value at the start of each period. | ../../src/dkoi/core/generators.py:174 |
| `sawtooth.max` | number | 1.0 | any number | Value at the end of each period. | ../../src/dkoi/core/generators.py:175 |
| `sawtooth.period` | duration | 1.0 | greater than 0 | Length of one period, in seconds. | ../../src/dkoi/core/generators.py:176 |
| `square_wave.low` | any | false | any value | Value during the low part of the period. | ../../src/dkoi/core/generators.py:204 |
| `square_wave.high` | any | true | any value | Value during the high part of the period. | ../../src/dkoi/core/generators.py:205 |
| `square_wave.period` | duration | 1.0 | greater than 0 | Length of one period, in seconds. | ../../src/dkoi/core/generators.py:206 |
| `square_wave.duty_cycle` | number | 0.5 | 0 to 1 | Fraction of the period that the value is high. | ../../src/dkoi/core/generators.py:207 |
:::

## Noise and random events {#events}

The probability of a random event is a rate per second. On each tick, the event occurs with the probability multiplied by the length of the tick.

[](#tab-events) lists the parameters of the noise and event generators.

::: table {#tab-events kind=config}
Noise and event parameters
| Setting | Type | Default | Range | Description | Source |
|---|---|---|---|---|---|
| `noise.mean` | number | 0.0 | any number | Mean of the values. The field starts at this value. | ../../src/dkoi/core/generators.py:234 |
| `noise.stddev` | number | 1.0 | 0 or more | Standard deviation of the values. | ../../src/dkoi/core/generators.py:235 |
| `boolean_flap.probability` | number | 0.1 | 0 or more | Chance per second that the value flips. | ../../src/dkoi/core/generators.py:255 |
| `spike.base` | any | 0.0 | any value | Value between spikes. | ../../src/dkoi/core/generators.py:272 |
| `spike.spike` | any | 1.0 | any value | Value during a spike. | ../../src/dkoi/core/generators.py:273 |
| `spike.probability` | number | 0.01 | 0 or more | Chance per second that a spike starts. | ../../src/dkoi/core/generators.py:274 |
| `spike.duration` | duration | 1.0 | greater than 0 | Length of a spike, in seconds. | ../../src/dkoi/core/generators.py:275 |
| `dropout.normal` | any | 1.0 | any value | Value between dropouts. | ../../src/dkoi/core/generators.py:308 |
| `dropout.value` | any | none | any value | Value during a dropout. | ../../src/dkoi/core/generators.py:309 |
| `dropout.probability` | number | 0.01 | 0 or more | Chance per second that a dropout starts. | ../../src/dkoi/core/generators.py:310 |
| `dropout.duration` | duration | 1.0 | greater than 0 | Length of a dropout, in seconds. | ../../src/dkoi/core/generators.py:311 |
:::

## Schedules and state machines {#states}

A schedule holds a list of events. Each event has an `at` time, in seconds from the start of the run, and a `value`. The field holds the value of the last event whose time has passed. With `loop` set to true, the schedule restarts after the time of its last event.

[](#tab-schedule) lists the parameters of the schedule.

::: table {#tab-schedule kind=config}
Schedule parameters
| Setting | Type | Default | Range | Description | Source |
|---|---|---|---|---|---|
| `schedule.events` | list | required | items with `at` and `value` | Events in time order. | ../../src/dkoi/core/generators.py:344 |
| `schedule.loop` | boolean | false | `true` or `false` | Restarts the schedule after its last event. | ../../src/dkoi/core/generators.py:347 |
:::

A state machine holds one state at a time. On each tick it draws one random number and moves to the first listed target whose probabilities cover that number. The probabilities of the targets of one state sum to at most 1. The machine keeps its state when no target covers the number.

[](#tab-states) lists the parameters of the state machine.

::: table {#tab-states kind=config}
State machine parameters
| Setting | Type | Default | Range | Description | Source |
|---|---|---|---|---|---|
| `state_machine.states` | list | required | text values | States of the machine. | ../../src/dkoi/core/generators.py:384 |
| `state_machine.transitions` | map | `transitions` or `rates` | state names and probabilities | For each state, the chance of moving to each other state on a tick. The dwell times change with the tick. | ../../src/dkoi/core/generators.py:385 |
| `state_machine.rates` | map | `transitions` or `rates` | state names and rates per second | Since 1.3. For each state, the rate of each move per second. On each tick, the machine leaves a state with total rate R with a probability of one minus e to the power of minus R times the tick. The dwell times then do not depend on the tick. | ../../src/dkoi/core/generators.py:387 |
| `state_machine.initial` | text | first state | a state name | Starting state. | ../../src/dkoi/core/generators.py:755 |
:::

## Formulas {#formulas}

A formula computes its value from the other fields of the device after each tick. [](#tab-formula) lists its keys.

::: table {#tab-formula kind=config}
Formula parameters
| Setting | Type | Default | Range | Description | Source |
|---|---|---|---|---|---|
| `formula.expression` | text | required | a valid expression | The expression to evaluate. | ../../src/dkoi/core/generators.py:450 |
| `formula.inputs` | map | empty | names and values or references | Names that the expression uses, and their values. | ../../src/dkoi/core/generators.py:451 |
:::

The expression accepts numbers, names and text in quotes. It also accepts arithmetic, comparisons, and the operators `and`, `or` and `not`. The conditional form `a if condition else b` works. A reference such as `$.flow` reads the value of another field. Each other name must appear in `inputs`, or be one of the names in [](#tab-formula-names).

::: table {#tab-formula-names kind=data}
Names in a formula, since 1.4
| Parameter | Value |
|---|---|
| `min`, `max`, `abs`, `round` | The Python built-ins |
| `clamp(x, low, high)` | x, limited to the range from low to high |
| `sqrt`, `exp` and `log` | The functions of Python's `math` module. A value outside a function's domain, such as the square root of -1, is a gap |
| `sin` and `cos` | The functions of Python's `math` module, in radians |
| `t` | Simulated seconds since the start, at the end of the tick |
| `dt` | Seconds of the tick |
| `$prev.FIELD` | The value of the field on the tick before. Before the first tick, it is the field's `initial` value |
:::

A formula may call no other function. A name in `inputs` hides a name of the table.

Since 1.6, dkoi evaluates a formula with an interpreter of these forms, without Python's `eval`. Arithmetic and ordering need numbers or booleans. `dkoi validate` rejects text in arithmetic, such as `'ab' * 3`. A text value that reaches arithmetic at run time makes a gap, where 1.5 repeated the text. Comparisons for equality, the boolean operators and `if ... else` take any value.

### Evaluation order

Since 1.4, formulas run in dependency order, so a formula that reads another formula sees its value of the same tick, wherever the file declares each. 1.3 ran them in declaration order, so a formula that read a later formula was a tick behind. A cycle, such as `x` reading `y` and `y` reading `x`, runs in declaration order, and `dkoi validate` warns with `formula cycle: x -> y -> x`. Read one side with `$prev` to break the cycle.

A text value in `inputs` that contains `$.` is a reference to the current value of a field. Write the reference as `$.` and the field name, such as `$.room_temp`. A reference with a further part, such as `$.room_temp.current`, stops the first tick with the error `unknown formula state reference`.

::: warning
Do not add `.current` to a field reference. The validation accepts the reference, and the first tick fails.
:::

## Dynamic blocks {#blocks}

Since 1.5, a block computes its value from other fields over time, as a plant, a controller or a sensor does. An input is an expression, such as `$.valve` or `$.flow * 3.6`, or a number. Blocks run after the plain generators of each tick, in dependency order with the formulas, and each block advances once per tick. A loop, such as a controller that reads the plant it drives, needs `$prev` on one input; `dkoi validate` reports a loop through a block without it as an error, `algebraic loop: ...`. [](#tab-blocks) lists the blocks.

::: table {#tab-blocks kind=config}
Dynamic blocks
| Setting | Type | Default | Range | Description | Source |
|---|---|---|---|---|---|
| `first_order.input` | expression | required | an expression or a number | Value to follow. | ../../src/dkoi/core/blocks.py:64 |
| `first_order.tau` | seconds | required | above 0 | Time constant. The block reaches 63.2% of a step after one `tau`. | ../../src/dkoi/core/blocks.py:65 |
| `first_order.gain` | number | 1 | any | Factor on the input. | ../../src/dkoi/core/blocks.py:66 |
| `first_order.deadtime` | seconds | 0 | 0 or more | Delay before the block sees a change of the input. | ../../src/dkoi/core/blocks.py:67 |
| `rate_limit.input` | expression | required | an expression or a number | Value to move toward. | ../../src/dkoi/core/blocks.py:64 |
| `rate_limit.rate` | number | required | any | Largest change in units per second. | ../../src/dkoi/core/blocks.py:90 |
| `integrator.input` | expression | required | an expression or a number | Value that the block adds `gain` x input x tick of each tick. | ../../src/dkoi/core/blocks.py:64 |
| `integrator.gain` | number | 1 | any | Factor on the input. | ../../src/dkoi/core/blocks.py:108 |
| `integrator.min` | number | none | any | Lower limit of the sum. | ../../src/dkoi/core/blocks.py:109 |
| `integrator.max` | number | none | any | Upper limit of the sum. Write `current` to reset the sum. | ../../src/dkoi/core/blocks.py:110 |
| `totalizer.input` | expression | required | an expression or a number | As `integrator`, but the block adds only positive input, such as delivered volume. It takes `gain`, `min` and `max` too. | ../../src/dkoi/core/blocks.py:64 |
| `pid.setpoint` | expression | required | an expression or a number | Target of the controller. Writable. | ../../src/dkoi/core/blocks.py:142 |
| `pid.measurement` | expression | required | an expression or a number | Value under control. The derivative acts on it. | ../../src/dkoi/core/blocks.py:143 |
| `pid.kp` | number | 1 | any | Proportional gain. Writable. | ../../src/dkoi/core/blocks.py:144 |
| `pid.ki` | number | 0 | any | Integral gain. The integral stops while the output is at a limit. Writable. | ../../src/dkoi/core/blocks.py:145 |
| `pid.kd` | number | 0 | any | Derivative gain. Writable. | ../../src/dkoi/core/blocks.py:146 |
| `pid.out_min` | number | 0 | at most `out_max` | Lower output limit. | ../../src/dkoi/core/blocks.py:147 |
| `pid.out_max` | number | 100 | at least `out_min` | Upper output limit. | ../../src/dkoi/core/blocks.py:148 |
| `pid.mode` | literal | `auto` | `auto` or `manual` | In `manual` mode the block outputs `output`. A switch between modes is bumpless. Writable. | ../../src/dkoi/core/blocks.py:149 |
| `pid.output` | number | none | any | Output in `manual` mode. Writable. | ../../src/dkoi/core/blocks.py:150 |
| `hysteresis.input` | expression | required | an expression or a number | Value to compare. | ../../src/dkoi/core/blocks.py:64 |
| `hysteresis.low` | number | required | at most `high` | Below this value the block is false. | ../../src/dkoi/core/blocks.py:185 |
| `hysteresis.high` | number | required | at least `low` | Above this value the block is true. Between the limits it keeps its value. | ../../src/dkoi/core/blocks.py:186 |
| `quantize.input` | expression | required | an expression or a number | Value to round. | ../../src/dkoi/core/blocks.py:64 |
| `quantize.step` | number | 1 | above 0 | The block rounds the input to a multiple of `step`. | ../../src/dkoi/core/blocks.py:209 |
| `delay.input` | expression | required | an expression or a number | Value to delay. | ../../src/dkoi/core/blocks.py:64 |
| `delay.delay` | seconds | required | 0 or more | The block outputs the input as it was `delay` seconds ago, and the value of `current`, none by default, until then. | ../../src/dkoi/core/blocks.py:228 |
:::

This device holds a level controller and the tank that it drives. The controller reads the level of the tick before, which breaks the loop:

```yaml src=samples/level-loop/tank.yaml norun="a device file; the command below checks it and runs it" id=code-level-loop env="YAML 1.2; dkoi 1.5.0"
```

Validate the folder and run 30 ticks:

```command id=code-level-check run="uv run --quiet dkoi validate samples/level-loop --strict && uv run --quiet dkoi step samples/level-loop --ticks 30 --seed 1" env="Bash 5.2; dkoi 1.5.0"
dkoi validate samples/level-loop --strict
dkoi step samples/level-loop --ticks 30 --seed 1
```

```output for=code-level-check
OK validated 1 device schema(s) (strict, profile=none)
OK ran 30 tick(s), elapsed=30s
```


dkoi has no domain models, such as a pump curve or motor heating; write them as plugins with these blocks as a model.

## Replay {#replay}

A replay generator reads values from a file, one value per tick. When the values run out, the field keeps the last value, unless `loop` is true. The `path` is relative to the folder of the device file.

[](#tab-replay) lists the parameters of the replay generators.

::: table {#tab-replay kind=config}
Replay parameters
| Setting | Type | Default | Range | Description | Source |
|---|---|---|---|---|---|
| `replay_csv.path` | path | required | an existing file | CSV file. A file that does not exist stops the load. | ../../src/dkoi/core/generators.py:654 |
| `replay_csv.field` | text | required | a column name | Column that holds the values. | ../../src/dkoi/core/generators.py:655 |
| `replay_csv.loop` | boolean | false | `true` or `false` | Restarts from the first value after the last. | ../../src/dkoi/core/generators.py:656 |
| `replay_jsonl.path` | path | required | an existing file | JSON Lines file, with one JSON object per line. | ../../src/dkoi/core/generators.py:633 |
| `replay_jsonl.field` | text | required | a key, `telemetry.NAME` or a dotted path | Key that holds the values. The loader also finds a key inside the `telemetry` object, and it accepts a path that starts with `$.`. | ../../src/dkoi/core/generators.py:634 |
| `replay_jsonl.loop` | boolean | false | `true` or `false` | Restarts from the first value after the last. | ../../src/dkoi/core/generators.py:635 |
| `replay_*.timestamp` | text | none | a column or key | Since 1.5. Column or key of each row's time, in seconds or ISO 8601. The field then takes the value at the simulated time of the recording, not one row per tick. | ../../src/dkoi/core/generators.py:535 |
| `replay_*.interpolation` | literal | `step` | `step` or `linear` | Since 1.5. With `timestamp`: hold the last value, or interpolate numbers between rows. | ../../src/dkoi/core/generators.py:536 |
| `replay_*.speed` | number | 1 | above 0 | Since 1.5. Recorded seconds per simulated second. | ../../src/dkoi/core/generators.py:638 |
| `replay_*.offset` | duration | 0 | 0 or more | Since 1.5. Where in the recording to start, after its first row. | ../../src/dkoi/core/generators.py:639 |
:::

Since 1.5, a recording at a different rate from the tick replays at its own rate with `timestamp`. A 1 Hz file at a 0.5 s tick holds each value for two ticks, or interpolates between them with `interpolation: linear`. With `loop`, the time wraps after the last row. dkoi parses each file once and shares its values between the fields and the replicas that read it. With `scale: 1000`, dkoi still reads a file once.

The loader converts CSV values to numbers, booleans or text, depending on their form. A file with no value for the field stops the load with an error that says the source did not contain values.

## Example {#example}

The following device file uses five generators. The `door_open` field follows a schedule that repeats every 30 seconds:

```yaml src=samples/telemetry-generators/generators.yaml norun="a device file; the commands below check it and run it" id=code-generators env="YAML 1.2; dkoi 1.0.0"
```

Validate the folder and run three ticks:

```command id=code-step run="uv run --quiet dkoi validate samples/telemetry-generators && uv run --quiet dkoi step samples/telemetry-generators --ticks 3 --seed 42" env="Bash 5.2; dkoi 1.0.0"
dkoi validate samples/telemetry-generators
dkoi step samples/telemetry-generators --ticks 3 --seed 42
```

```output for=code-step
OK validated 1 device schema(s) (standard, profile=none)
OK ran 3 tick(s), elapsed=3s
```
