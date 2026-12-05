---
title: Test with pytest
doc_number: DK1A-02-PROC-(14)
handbook: DKOI SIMULATOR HANDBOOK
part: PROCEDURES
section: "2"
subsection: "2.14"
subsystem: PYTEST FIXTURE
prefix: DKH
doc_type: configuration
reader_role: developer
reader_files:
  - name: examples/sut
    reason: the sample test loads this project, which ships with dkoi
profile: software
mode: standard
basic_date: 2026-11-02
change_date: 2026-11-02
applies_to: dkoi 1.4.0
allow_terms:
  - term: dkoi
    reason: product name
  - term: pytest
    reason: product name
related:
  - title: Run a deterministic simulation
    type: how-to guide
    number: DK1A-02-PROC-(5)
    file: run-deterministic-simulation.md
  - title: Scenario schema reference
    type: reference
    number: DK1A-03-REF-(4)
    file: ../reference/scenario-schema.md
---

## Before you start {#before}

Since 1.4, dkoi ships a pytest plugin with the fixture `dkoi_sim`. A test loads a project in its own process, moves simulated time forward, and reads values or Modbus registers. The plugin loads by itself, so you add nothing to your pytest configuration.

You need the following:

- dkoi 1.4 or later with the `pytest` extra. Install it with `pip install "dkoi[pytest]"` or `uv add --dev "dkoi[pytest]"`.
- A dkoi project or device folder. This guide uses `examples/sut` from the dkoi source tree, with the pump `pump_01`.

## Write a test {#write}

`dkoi_sim(PATH, seed=None, modbus=True)` loads the project under the manual clock. The time moves only when the test calls `advance`, so 60 simulated seconds take as long as their ticks take to compute.

1. Create the file `test_overpressure.py` with this test:

   ```python src=samples/test-with-pytest/test_overpressure.py norun="a test module; the command of the next step runs it" env="Python 3.13; pytest 9.0.3; pymodbus 3"
   ```

2. Run the test from the folder that holds `examples/sut`. The filter prints the number of passed tests:

   ```command id=pt-run run="bash samples/test-with-pytest/test.sh" env="Bash 5.2; pytest 9.0.3"
   pytest -q test_overpressure.py | grep -o '[0-9]* passed'
   ```

The test raises the pressure setpoint to 11 bar, runs 60 simulated seconds, and checks the alarm. It then reads the pressure from holding registers 0 and 1 as a float32, and closes its Modbus client. The output is the following:

```output for=pt-run
1 passed
```

The fixture closes the Modbus server and the simulation after the test.

[](#tab-sim) lists the methods of the object that `dkoi_sim` returns.

::: table {#tab-sim kind=data}
dkoi_sim methods
| Parameter | Value |
|---|---|
| `advance(DURATION)` | Runs the ticks of a duration such as `"10s"` or `2.5` |
| `set(TARGET, VALUE)` | Writes `DEVICE.FIELD[.ATTRIBUTE]` as a scenario `set` step does |
| `control(DEVICE, CONTROL, VALUE)` | Applies a control with its limits, as a REST or Modbus write does |
| `value(TARGET)` | Reads `DEVICE.FIELD`, `DEVICE.FIELD.ATTRIBUTE` or `DEVICE.alarms.NAME.active` |
| `start_scenario(NAME)` | Activates a scenario |
| `record_message(CHANNEL, PAYLOAD)` | Hands a message to an observe channel of the active scenario |
| `modbus_port` | Port of the Modbus server on 127.0.0.1, or `None` with `modbus=False` |
| `elapsed` | Simulated seconds since the load |
:::

## Test against the container {#container}

Since 1.4, the image `ghcr.io/aidrecabrera/dkoi` serves a project from a container, and `dkoi.testcontainers.DkoiContainer` starts it from a test. The container mounts the project folder read-only and serves REST on 8000 and Modbus on 5020, at mapped ports.

1. Install the `testcontainers` extra and Docker.
2. Create the file `test_container.py` with this test:

   ```python src=samples/test-with-pytest/test_container.py norun="needs Docker and the dkoi image; the image job of the dkoi CI runs the same steps" env="Python 3.13; pytest 9.0.3; testcontainers 4; Docker 27"
   ```

3. Run `pytest test_container.py`. The test passes when the Modbus client connects.

The container starts when `GET /health` answers `ok`, which is also the health check of the image. `get_rest_url()` gives the REST base URL. `DkoiContainer(PATH, opcua=True)` also serves OPC UA, at `get_opcua_endpoint()`.

## Verify the configuration {#verify}

1. Run the test of [](#write).
2. Check that the output is `1 passed`.
3. Change the setpoint in the test to 7, below the alarm limit of 8 bar, and run it again.
4. Check that the test fails on the alarm assertion. A test that still passes does not read the simulation.

## Error messages {#errors}

[](#tab-errors) lists the messages that a test can show, with their fixes.

::: table {#tab-errors kind=errors}
Messages of the fixture
| Message | Cause | Effect | Fix |
|---|---|---|---|
| `fixture 'dkoi_sim' not found` | The `pytest` extra is not in the environment of the test | Every test that uses the fixture errors | Install `dkoi[pytest]` in the environment that runs pytest |
| `NotADirectoryError: 'PATH' is not a directory` | The test runs from another folder, so the project path does not resolve | The test errors before it loads the project | Run pytest from the folder that holds the project, or pass an absolute path |
| `ValueError: Unknown control 'NAME'` | The control name is not in the device schema | The test fails at the control call | Use a control name from the device schema |
:::
