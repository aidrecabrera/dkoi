---
title: Run a deterministic simulation
doc_number: DK1A-02-PROC-(5)
handbook: DKOI SIMULATOR HANDBOOK
part: PROCEDURES
section: "2"
subsection: "2.5"
subsystem: DETERMINISTIC RUNS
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
  - title: Write a scenario
    type: how-to guide
    number: DK1A-02-PROC-(4)
    file: write-a-scenario.md
  - title: Freeze generated contracts in snapshots
    type: how-to guide
    number: DK1A-02-PROC-(10)
    file: snapshots.md
  - title: How the tick engine runs
    type: explanation
    number: DK1A-04-THEORY-(2)
    file: ../concepts/runtime-model.md
  - title: dkoi command reference
    type: reference
    number: DK1A-03-REF-(1)
    file: ../reference/cli.md
---

## Before you start {#before}

The `step` command runs the simulation in the foreground for the requested ticks, without an HTTP server or a broker. It prints the results of the scenario assertions and nothing else. You need the following:

- dkoi 1.0.0, installed as described in the handbook page Install dkoi.
- A project folder with a project file, a device folder and a scenario folder. The sample folder of this procedure has these files.

The sample project has one device, `pump_01`, with a random walk and a state machine. Its scenario checks the state of the device at 20 seconds.

## Create the device and the scenario {#files}

The random generators of the device produce different values for each seed. The scenario checks one of these values, so the result of the check depends on the seed.

1. Create the device file `deterministic-demo/devices/pump.yaml` with this content:

   ```yaml src=samples/run-deterministic/devices/pump.yaml norun="a device schema; the step commands in the next sections read it" env="dkoi 1.0.0"
   ```

2. Create the scenario file `deterministic-demo/scenarios/status_at_20s.yaml` with this content:

   ```yaml src=samples/run-deterministic/scenarios/status_at_20s.yaml norun="a scenario with one assertion; the step commands in the next sections run it" env="dkoi 1.0.0"
   ```

3. Create the project file `deterministic-demo/dkoi.yaml` with this content:

   ```yaml src=samples/run-deterministic/dkoi.yaml norun="a project file; the step commands in the next sections read it" env="dkoi 1.0.0"
   ```

## Seed the run {#seed}

The `--seed` option sets the seed of the random generators. The same seed gives the same values at each tick, so the same assertion gives the same result on every run.

1. Run 20 ticks with seed 42:

   ```command id=rds-seed42 run="uv run --quiet dkoi step samples/run-deterministic --scenario status_at_20s --ticks 20 --seed 42" env="Bash 5.2; dkoi 1.0.0"
   uv run dkoi step deterministic-demo \
       --scenario status_at_20s --ticks 20 --seed 42
   ```

The command prints the result of the assertion, which passes with this seed:

```output for=rds-seed42
PASS status_at_20s assertion 0 at 20s
OK ran 20 tick(s), elapsed=20s
```

2. Run the same scenario with seed 43:

   ```command id=rds-seed43 run="uv run --quiet dkoi step samples/run-deterministic --scenario status_at_20s --ticks 20 --seed 43" exit=1 env="Bash 5.2; dkoi 1.0.0"
   uv run dkoi step deterministic-demo \
       --scenario status_at_20s --ticks 20 --seed 43
   ```

The status is IDLE at 20 seconds with this seed, so the assertion fails and the command exits with status 1:

```output for=rds-seed43
FAIL status_at_20s assertion 0 at 20s
  pump_01.status: expected 'RUNNING', got 'IDLE'
```

A scenario file can set its own `seed` key. That seed replaces the `--seed` option for the scenario.

## Run a project file {#project}

When you pass a project file or a project folder, the runtime tick, the device scale and the default scenario come from the project. A run without `--ticks` stops after one tick.

1. Run 50 ticks with the project folder and no scenario:

   ```command id=rds-project run="uv run --quiet dkoi step samples/run-deterministic --ticks 50" env="Bash 5.2; dkoi 1.0.0"
   uv run dkoi step deterministic-demo --ticks 50
   ```

The project sets `runtime.tick` to `1s`, so 50 ticks advance the time by 50 seconds:

```output for=rds-project
OK ran 50 tick(s), elapsed=50s
```

The `step` command names a scenario folder only through the project. A device folder with no project file has no scenarios, so `--scenario` cannot find one there.

## Change the tick {#tick}

The `--tick` option replaces the tick of the project for one run. It takes a duration such as `500ms`, `1s`, `2m` or `1h`.

1. Run 100 ticks of 250 milliseconds:

   ```command id=rds-tick run="uv run --quiet dkoi step samples/run-deterministic --tick 250ms --ticks 100" env="Bash 5.2; dkoi 1.0.0"
   uv run dkoi step deterministic-demo --tick 250ms --ticks 100
   ```

The 100 ticks advance the time by 25 seconds:

```output for=rds-tick
OK ran 100 tick(s), elapsed=25s
```

## Scale the devices {#scale}

The `--scale` option creates numbered copies of each device schema. A device `pump_01` with a scale of 10 becomes ten devices, from `pump_01_0001` to `pump_01_0010`. Each copy has its own generator values. The `step` command prints no device list, so check the copies with the REST API when you start the simulator with `dkoi serve`.

```command id=rds-scale norun="shows the option; the step command prints no device list" env="Bash 5.2; dkoi 1.0.0"
uv run dkoi step deterministic-demo --scale 10 --ticks 5
```

## Use the exit status in CI {#ci}

The command exits with a status that a CI job can test. [](#tab-exit) lists the statuses.

::: table {#tab-exit kind=exit-codes}
Exit statuses of the step command
| code | meaning |
|---|---|
| 0 | Every assertion passed and all ticks ran |
| 1 | An assertion failed, or the run ended before some assertions ran |
| 2 | The command line is not valid, such as a tick count of 0 |
:::

## Verify the configuration {#verify}

A repeatable run prints the same result each time. The loop below runs the failing case with seed 43 three times and prints the last line of each run:

1. Run the seed 43 case three times:

   ```command id=rds-repeat run="bash -c 'for _ in 1 2 3; do uv run --quiet dkoi step samples/run-deterministic --seed 43 --scenario status_at_20s --ticks 20 | tail -n 1; done'" env="Bash 5.2; dkoi 1.0.0"
   for _ in 1 2 3; do
       uv run dkoi step deterministic-demo --seed 43 \
           --scenario status_at_20s --ticks 20 | tail -n 1
   done
   ```

Each run prints the same line, so the seed fixes the outcome:

```output for=rds-repeat
  pump_01.status: expected 'RUNNING', got 'IDLE'
  pump_01.status: expected 'RUNNING', got 'IDLE'
  pump_01.status: expected 'RUNNING', got 'IDLE'
```

## Error messages {#errors}

[](#tab-errors) lists the messages that the step command prints.

::: table {#tab-errors kind=errors}
Step command messages
| Message | Cause | Effect | Fix |
|---|---|---|---|
| `Unknown scenario 'nope'` | The `--scenario` name is not in the project scenario folder | The command stops with a traceback and exit status 1 | Use a scenario name from the scenario folder |
| `FAIL 1 scenario assertion(s) were not reached` | The tick count ended before the time of an assertion | The command exits with status 1 | Run more ticks |
| `Invalid value for '--ticks': 0 is not in the range x>=1.` | The tick count is below 1 | The command exits with status 2 and runs nothing | Give a tick count of 1 or more |
| `unknown telemetry target 'nope'` | An assertion names a field that the device does not have | Validation fails before the run | Correct the field name |
:::
