---
title: Write a scenario
doc_number: DK1A-02-PROC-(4)
handbook: DKOI SIMULATOR HANDBOOK
part: PROCEDURES
section: "2"
subsection: "2.4"
subsystem: SCENARIOS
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
  - title: Run a deterministic simulation
    type: how-to guide
    number: DK1A-02-PROC-(5)
    file: run-deterministic-simulation.md
  - title: Script a pump failure with assertions
    type: tutorial
    number: DK1A-01-TUT-(6)
    file: ../tutorials/failure-scenario.md
  - title: Scenario schema reference
    type: reference
    number: DK1A-03-REF-(4)
    file: ../reference/scenario-schema.md
---

## Before you start {#before}

A scenario changes the telemetry of running devices at set times and checks the state at other times. It needs a project, because the project file names the folder of scenarios. You need the following:

- A project folder with a project file that sets `scenarios.path` and `devices.path`. The sample folder of this procedure has these files.
- At least one device schema in the device folder. The sample device has the fields `flow_rate`, `temperature` and `status`.
- dkoi 1.0.0, installed as described in the handbook page Install dkoi.

The scenario in this procedure is the file `scenarios/fault.yaml`. A scenario file has the keys `schema`, `name`, an optional `seed`, a `timeline` and a list of `assertions`.

## Set the timeline actions {#actions}

Each timeline entry has an `at` time and one action. The engine applies the entries in time order. An entry with an action of `set`, `ramp`, `spike` or `dropout` is valid. Validation rejects an entry without any of these actions.

1. Add a `set` action to change a target at a time:

   ```yaml src=samples/scenario-howto/scenarios/fault.yaml region=set-target norun="the first timeline entry of the sample; the verification section runs the whole file" env="dkoi 1.0.0"
   ```

   Write the target as `device.field.attribute`. Without the attribute, the field value changes. This action moves the target of `flow_rate` to 80.0, so the flow rate moves toward it.

2. Add a `ramp` action to move one or more numeric targets over a time:

   ```yaml src=samples/scenario-howto/scenarios/fault.yaml region=ramp norun="the ramp entry of the sample; the verification section runs the whole file" env="dkoi 1.0.0"
   ```

   Set `over` to the duration of the ramp. Each other key is a target, and each target must hold a number.

3. Add a `spike` action to hold a value for a duration:

   ```yaml src=samples/scenario-howto/scenarios/fault.yaml region=spike norun="the spike entry of the sample; the verification section runs the whole file" env="dkoi 1.0.0"
   ```

   Expect `temperature` to hold 80.0 for two seconds, then to return to the value that it had before the spike.

4. Add a `dropout` action to stop the ticks of one device for a duration:

   ```yaml src=samples/scenario-howto/scenarios/fault.yaml region=dropout norun="the dropout entry of the sample; the verification section runs the whole file" env="dkoi 1.0.0"
   ```

   While a device drops out, its telemetry does not change. The other devices keep ticking.

The timeline also sets `pump_01.status.current` to FAULT at 8 s. The state machine accepts that value.

## Write the assertions {#assertions}

An assertion checks the state at a time. The engine evaluates it after the timeline actions of the same tick, so a check at the time of a spike sees the spike value.

1. Add the assertions to the `assertions` list:

   ```yaml src=samples/scenario-howto/scenarios/fault.yaml region=assertions norun="the assertions of the sample; the verification section runs the whole file" env="dkoi 1.0.0"
   ```

Each assertion target has the form `device.field`, or `device.field.attribute` for a generator attribute. The engine compares each value with exact equality. Use exact values only for fields that hold them, such as a constant, a state, or a target after a ramp. A value from a random walk or a target walk does not match a fixed number.

## Activate the scenario {#activate}

A project starts a scenario in two ways. The `default` key of the `scenarios` section names the scenario that the simulator starts. The REST API also starts any scenario by name.

1. Set the default scenario in the project file:

   ```yaml src=samples/scenario-howto/dkoi.yaml norun="the project file of the sample; the commands in the verification section read it" env="dkoi 1.0.0"
   ```

With the `default` key set, `dkoi serve` and `dkoi step` run the scenario without the `--scenario` option.

## Verify the configuration {#verify}

Validation checks the scenario against the device schemas. The step command then runs the timeline and prints the result of each assertion.

1. Validate the project folder:

   ```command id=aws-validate run="uv run --quiet dkoi validate samples/scenario-howto" env="Bash 5.2; dkoi 1.0.0"
   uv run dkoi validate scenario-project
   ```

2. Run twelve ticks with the scenario:

   ```command id=aws-step run="uv run --quiet dkoi step samples/scenario-howto --scenario pump_fault --ticks 12" env="Bash 5.2; dkoi 1.0.0"
   uv run dkoi step scenario-project \
       --scenario pump_fault --ticks 12
   ```

The validation prints:

```output for=aws-validate
OK validated 1 device schema(s) (standard, profile=personal)
```

The step command prints the result of each assertion and the number of ticks:

```output for=aws-step
PASS pump_fault assertion 0 at 0s
PASS pump_fault assertion 1 at 6s
PASS pump_fault assertion 2 at 7s
PASS pump_fault assertion 3 at 8s
PASS pump_fault assertion 4 at 11s
OK ran 12 tick(s), elapsed=12s
```

3. Start the simulator and activate the scenario over REST:

   ```command id=aws-rest run="bash ../samples/with-server.sh samples/scenario-howto -- bash samples/scenario-howto-checks/start.sh" env="Bash 5.2; curl; grep"
   URL=http://localhost:8000
   curl -s -X POST "$URL/scenarios/pump_fault/start" \
       | grep -oE '"(active|assertionsPassed)":[^,]*'
   ```

The endpoint returns the scenario status. The lines below show the name of the scenario and the result of its assertions:

```output for=aws-rest
"active":"pump_fault"
"assertionsPassed":true
```

## Error messages {#errors}

Validation reports each error with the path to the entry. [](#tab-errors) lists the errors that a scenario most often raises.

::: table {#tab-errors kind=errors}
Scenario validation messages
| Message | Cause | Effect | Fix |
|---|---|---|---|
| `target must include device id and field` | A target has no device prefix, such as `flow` in place of `pump_01.flow` | Validation fails | Write the target as `device.field` |
| `unknown device 'pump_99'` | A target names a device that is not in the project | Validation fails | Correct the device ID |
| `unknown telemetry target 'nope'` | An assertion names a field that the device does not have | Validation fails | Correct the field name |
| `Extra inputs are not permitted` | An entry of `timeline` has a key that is not an action, such as `expect` | Validation fails | Move the key into an assertion |
| `assertion(s) were not reached` | The ticks ended before the time of some assertions | `dkoi step` prints a line with the number of assertions and exits with status 1 | Run more ticks |
:::
