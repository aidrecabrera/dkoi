---
title: Script a pump failure with assertions
doc_number: DK1A-01-TUT-(6)
handbook: DKOI SIMULATOR HANDBOOK
part: GETTING STARTED
section: "1"
subsection: "1.6"
subsystem: PUMP FAILURE SCENARIO
prefix: DKS
doc_type: tutorial
profile: software
mode: standard
basic_date: 2026-11-01
change_date: 2026-11-01
applies_to: dkoi 1.0.0
allow_terms:
  - term: dkoi
    reason: product name
related:
  - title: Build your first simulated device
    type: tutorial
    number: DK1A-01-TUT-(3)
    file: first-device.md
  - title: Write a scenario
    type: how-to guide
    number: DK1A-02-PROC-(4)
    file: ../how-to/write-a-scenario.md
  - title: Scenario schema reference
    type: reference
    number: DK1A-03-REF-(4)
    file: ../reference/scenario-schema.md
---

## What you will build {#goal}

You will write a scenario that forces a pump into the FAULT state, injects a temperature spike and checks the device state at set times. The `dkoi step` command runs the scenario without a server, and it exits with status 1 when an assertion fails. The steps need no broker and no network port.

## Before you start {#before}

You need the following:

- dkoi 1.0.0, installed as described in the handbook page Install dkoi.
- A terminal open in the dkoi folder.

This tutorial creates a project in a folder named `scenario-demo`. The project has one device and one scenario. Commands that read the project use the folder name.

## Create the project and the device {#project}

A scenario runs against the devices of a project. The project file names the device folder and the scenario folder.

1. Create the folders for the devices and the scenarios:

   ```command id=fs-mkdir norun="creates folders in the reader's workspace" env="Bash 5.2"
   mkdir -p scenario-demo/devices scenario-demo/scenarios
   ```

2. Create the file `scenario-demo/dkoi.yaml` with this content:

   ```yaml src=samples/failure-scenario/dkoi.yaml norun="a project file; the commands below read the folder that holds it" env="dkoi 1.0.0"
   ```

3. Create the file `scenario-demo/devices/pump.yaml` with this content:

   ```yaml src=samples/failure-scenario/devices/pump.yaml norun="a device schema; the scenario in the next section reads its IDs" env="dkoi 1.0.0"
   ```

The device ID is `pump_01`. A scenario names a telemetry field by the device ID and the field name, separated by a dot, such as `pump_01.status`.

The `status` field is a state machine with a FAULT state that has no outgoing transitions. A pump that enters FAULT stays there.

::: note
The `temperature_c` field uses the `constant` generator. The scenario actions `set`, `spike` and `ramp` change a field only when its generator accepts them. The `random_walk` generator ignores them without an error, so a scenario on a `random_walk` field does not change the value.
:::

## Write the scenario {#scenario}

A scenario file has a timeline of actions and a list of assertions. The actions change the device state at a time, and each assertion reads the state at a time and compares it with the expected values.

1. Create the file `scenario-demo/scenarios/pump_fault.yaml` with this content:

   ```yaml src=samples/failure-scenario/scenarios/pump_fault.yaml norun="a scenario file; the step command in the next section runs it" env="dkoi 1.0.0"
   ```

The timeline has two actions:

- At 1 s, the `set` action changes `pump_01.status` to FAULT.
- At 3 s, the `spike` action changes `pump_01.temperature_c` to 110.0 for 2 s. After 2 s, dkoi restores the value that the field had before the spike.

The assertions check the state at 0 s, 1 s, 2 s, 3 s and 5 s. The check at 5 s runs after the spike ends, so it expects the field to hold its normal value of 45.0 again.

## Run the scenario {#run}

The `step` command loads the project, activates the scenario and runs the requested ticks. It prints one line for each assertion.

1. Run six ticks with the scenario:

   ```command id=fs-step run="uv run --quiet dkoi step samples/failure-scenario --seed 42 --ticks 6 --scenario pump_fault" env="Bash 5.2; dkoi 1.0.0"
   uv run dkoi step scenario-demo \
       --seed 42 --ticks 6 --scenario pump_fault
   ```

The command prints a result for each assertion and the number of ticks it ran:

```output for=fs-step
PASS pump_fault assertion 0 at 0s
PASS pump_fault assertion 1 at 1s
PASS pump_fault assertion 2 at 2s
PASS pump_fault assertion 3 at 3s
PASS pump_fault assertion 4 at 5s
OK ran 6 tick(s), elapsed=6s
```

The command exits with status 0 when every assertion passes.

## Check that the run repeats {#determinism}

The `--seed` option makes the random generators repeatable. No assertion checks a random field, so the result does not depend on the seed. Run the same scenario with another seed:

1. Run six ticks with the seed 99:

   ```command id=fs-seed run="uv run --quiet dkoi step samples/failure-scenario --seed 99 --ticks 6 --scenario pump_fault" env="Bash 5.2; dkoi 1.0.0"
   uv run dkoi step scenario-demo \
       --seed 99 --ticks 6 --scenario pump_fault
   ```

The output matches the output of the previous stage:

```output for=fs-seed
PASS pump_fault assertion 0 at 0s
PASS pump_fault assertion 1 at 1s
PASS pump_fault assertion 2 at 2s
PASS pump_fault assertion 3 at 3s
PASS pump_fault assertion 4 at 5s
OK ran 6 tick(s), elapsed=6s
```

## See a failed assertion {#failure}

An assertion that does not match the state fails, and the command shows the field, the expected value and the actual value. The command then exits with status 1, which a CI job can use to fail the build.

1. Copy `pump_fault.yaml` to `scenario-demo/scenarios/pump_fault_idle.yaml`. Change `name` to `pump_fault_idle` and change the expected status at 1 s to IDLE. The edited assertion reads:

   ```yaml src=samples/failure-scenario/edited-assertion.yaml norun="the edited entry of the copy; the run below reads the whole copy" env="dkoi 1.0.0"
   ```

2. Run the edited scenario:

   ```command id=fs-fail run="uv run --quiet dkoi step samples/failure-scenario --scenario pump_fault_idle --seed 42 --ticks 6" exit=1 env="Bash 5.2; dkoi 1.0.0"
   uv run dkoi step scenario-demo \
       --scenario pump_fault_idle --seed 42 --ticks 6
   ```

The run prints the following lines and exits with status 1:

```output for=fs-fail
PASS pump_fault_idle assertion 0 at 0s
FAIL pump_fault_idle assertion 1 at 1s
  pump_01.status: expected 'IDLE', got 'FAULT'
PASS pump_fault_idle assertion 2 at 2s
PASS pump_fault_idle assertion 3 at 3s
PASS pump_fault_idle assertion 4 at 5s
```

The step at 1 s sets the status to FAULT, so the state at 1 s is FAULT and the assertion expecting IDLE fails. The other assertions still pass.

If the ticks end before some assertions run, the command prints the number of assertions that did not run. It also exits with status 1.

## Use a project with a default scenario {#default}

The `default` key of the `scenarios` section names the scenario that runs when the project starts. The `serve` command and the `step` command both activate it when you do not pass `--scenario`. The sample project in this stage sets the default:

1. Create the file `scenario-demo/dkoi.yaml` with this content in place of the project file of the first stage. It keeps the device and scenario folders and adds the default:

   ```yaml src=samples/failure-scenario/default/dkoi.yaml norun="a project file; the command below reads the sample folder that holds it" env="dkoi 1.0.0"
   ```

2. Run six ticks without naming a scenario:

   ```command id=fs-default run="uv run --quiet dkoi step samples/failure-scenario/default --seed 42 --ticks 6" env="Bash 5.2; dkoi 1.0.0"
   uv run dkoi step scenario-demo --seed 42 --ticks 6
   ```

The run prints the same lines as the first run:

```output for=fs-default
PASS pump_fault assertion 0 at 0s
PASS pump_fault assertion 1 at 1s
PASS pump_fault assertion 2 at 2s
PASS pump_fault assertion 3 at 3s
PASS pump_fault assertion 4 at 5s
OK ran 6 tick(s), elapsed=6s
```

## Next steps {#next}

- To write scenarios with other actions, see the how-to guide Write a scenario.
- For every key that a scenario file accepts, see the scenario schema reference.
- To publish the telemetry of a device while a scenario runs, continue with the tutorial Publish telemetry and take controls over MQTT.
