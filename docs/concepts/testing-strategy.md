---
title: How dkoi is tested
doc_number: DK1A-04-THEORY-(5)
handbook: DKOI SIMULATOR HANDBOOK
part: THEORY OF OPERATION
section: "4"
subsection: "4.5"
subsystem: TESTING
prefix: DKC
doc_type: theory-of-operation
reader_role: maintainer
profile: software
mode: standard
basic_date: 2026-11-01
change_date: 2026-11-01
applies_to: dkoi 1.0.0
allow_terms:
  - term: dkoi
    reason: product name
related:
  - title: How the tick engine runs
    type: theory of operation
    number: DK1A-04-THEORY-(2)
    file: runtime-model.md
  - title: dkoi command reference
    type: reference
    number: DK1A-03-REF-(1)
    file: ../reference/cli.md
  - title: Freeze generated contracts in snapshots
    type: how-to guide
    number: DK1A-02-PROC-(10)
    file: ../how-to/snapshots.md
  - title: Check that the adapter contracts agree
    type: how-to guide
    number: DK1A-02-PROC-(11)
    file: ../how-to/test-adapters.md
---

## Overview {#overview}

dkoi checks its schemas, its generated contracts and its simulated behavior at four levels. Each level catches a different kind of error, and no level replaces another. This page explains the four levels, the pytest suite under `tests/` and the commands that run each one.

## Why the levels differ {#why}

Projects that use dkoi run it inside their own tests and pipelines. A defect in dkoi then appears as a failing test in another project, where its cause is hard to see.

Among the four levels, only scenario runs tick the engine. The other three levels read the schemas and the generated output, so none of them starts a simulation.

## Schema validation {#validation}

The command `dkoi validate` reads the schema files and checks them without starting a simulation. It exits with status 0 when every check passes and with status 1 when it finds an issue. Each issue prints on its own line with the file, the location in that file and the message. The checks live in `src/dkoi/core/validation.py`.

The command runs these checks:

- The file parses as YAML and matches its schema model, so every required field is present and has the right type.
- Each telemetry generator name matches a registered generator, either built in or added by a plugin.
- Formula expressions parse and use only the allowed expression nodes, and each state reference names a telemetry field.
- Replay files exist, and the named field appears in them.
- Each state machine transition map holds numeric probabilities, and the probabilities of one state sum to 1.0 or less.
- Control targets name telemetry fields, and alarm conditions parse and name telemetry fields.
- Device IDs are unique in the device folder, and scenario names are unique in the scenario folder.
- Scenario steps and assertions name a device and a field that exist.

## Validation order and limits {#validation-misses}

Some faults pass validation. The check does not build the generators, so a sine wave with a text frequency passes and fails on the first tick. A YAML mapping that repeats a key keeps the last value and reports nothing.

The options `--strict` and `--profile` change only the success line. They add no checks.

[](#fig-validate) shows the order of the checks, from the target to the exit status.

::: figure {#fig-validate src=../concepts/figures/validation-flow.svg kind=flowchart}
Order of the checks in dkoi validate, from the target to the exit status
:::

## Adapter conformance {#conformance}

The command `dkoi test-adapters` loads the schemas and runs the conformance checks on each generated contract. It starts no server and connects to no broker. It exits with status 1 when any check fails. The checks live in `src/dkoi/shell/conformance.py`.

The command runs these checks:

- The OpenAPI document lists the seven device paths.
- The AsyncAPI document lists the MQTT and WebSocket channels, and its device list matches the loaded devices.
- The MQTT control subscription uses the topic prefix, and each device has a telemetry topic.
- Each telemetry field, control and alarm has an OPC UA node source.
- Each telemetry field and control of a numeric or boolean type has a Modbus row, and the addresses are unique within each table.
- Each device has a Kafka telemetry topic for its fields, and a control topic for its controls when it has any.
- Each device has a device tag in the InfluxDB line output.
- The metric `dkoi_devices_total` exists, and each device has a device label in the metrics output.

A string field needs no Modbus row, because the check maps only numeric and boolean types. The checks do not compare data types across contracts. They also do not reach the MQTT broker or the output folder.

[](#fig-contracts) shows how one device model feeds every live transport and contract file.

::: figure {#fig-contracts src=../concepts/figures/contract-fanout.svg kind=block}
Block diagram of one device model and its outputs
:::

## Scenario runs {#scenarios}

The command `dkoi step` runs a set number of ticks without waiting for a clock, then prints a PASS or FAIL line for each assertion. It exits with status 1 when an assertion fails or when the run ends before the time of an assertion. The timeline and the assertion comparison live in `src/dkoi/core/engine.py`.

A scenario holds a timeline of steps and a list of assertions. The engine applies each step when its time comes. Each assertion compares named fields with expected values at its time.

The comparison is exact. The engine uses the `!=` operator, so a float that differs in its last digit fails. A change to generator arithmetic can therefore fail a float assertion, even when the new value is close to the old one.

A seed makes the values repeatable. The engine test for seeded ticks in `tests/test_engine.py` builds two engines from one seeded project and checks that their ticks match. A different seed gives a different sequence. A run without a seed gives different values each time, so an exact assertion on such a value cannot give the same result on every run.

[](#fig-timeline) shows an example scenario with each kind of action and one assertion.

::: figure {#fig-timeline src=../concepts/figures/scenario-timeline.svg kind=timeline}
Example scenario with each action kind and one assertion
:::

## Contract snapshots {#snapshots}

The command `dkoi snapshot` writes the generated contracts to a folder and records a SHA-256 hash of each file in a manifest. The default folder is `.dkoi/snapshots`. The command `dkoi snapshot check` regenerates the contracts from the schemas and checks each saved file and each regenerated file against the manifest. It exits with status 1 when any row fails.

The snapshot holds these seven files:

- `openapi.json` for the REST contract.
- `asyncapi.json` for the MQTT and WebSocket contract.
- `capabilities.json` for the runtime capabilities.
- `protocols.json` for the protocol maps.
- `modbus.csv` for the Modbus register map.
- `opcua-nodes.json` for the OPC UA node map.
- `kafka-topics.json` for the Kafka topic map.

In a test on the example pump schema, adding a float telemetry field changed five of the seven files. The changed files were the AsyncAPI, Kafka, Modbus, OPC UA and protocol files. The REST contract and the capabilities file did not change.

The snapshot leaves out the InfluxDB line protocol export, which prints a current telemetry snapshot. A project keeps the snapshot folder in its repository, so a review shows each contract change next to the schema change that caused it. After an intended change, `dkoi snapshot` writes the files again.

## Test files by layer {#tests}

The pytest suite holds 136 tests in 20 files. [](#tab-layers) groups the files by the layer they test.

::: table {#tab-layers}
Test files grouped by the layer they test
| Layer | Test files | Tests |
|---|---|---|
| Schema checks | `test_validation.py`, `test_profiles.py`, `test_schema_examples.py` | 18 |
| Device model, generators and plugins | `test_device.py`, `test_generators.py`, `test_plugins.py` | 36 |
| Engine and scenario runs | `test_engine.py` | 15 |
| API and command line | `test_api.py`, `test_cli.py` | 45 |
| MQTT, webhook and file output | `test_mqtt_client.py`, `test_webhook.py`, `test_file_output.py` | 6 |
| Metrics and adapter lifecycle | `test_metrics.py`, `test_adapters.py` | 2 |
| Protocol maps | `test_modbus.py`, `test_opcua.py`, `test_kafka.py`, `test_influx.py` | 7 |
| Serializers | `test_serializers.py` | 6 |
| Adapter conformance | `test_conformance.py` | 1 |
:::

Run the pytest suite from the repository root, because one API test loads its scenario fixture with a path relative to the working directory. Pick the test file that matches a change, for example `uv run pytest tests/test_modbus.py` for a Modbus change.

## Commands by layer {#commands}

[](#tab-commands) lists the command for each layer.

::: table {#tab-commands}
Commands that run each layer
| Command | Layer | What it runs |
|---|---|---|
| `make test` | Test suite | `uv run pytest` |
| `make lint` | Lint | `uv run ruff check .` |
| `make fmt-check` | Format check | `uv run ruff format --check .` |
| `make typecheck` | Type check | `uv run mypy core shell serializers` |
| `make check` | Four Makefile checks | lint, format check, type check and tests, in that order |
| `make check-contracts` | Console contracts | regenerates the contracts and console types, then fails when git sees a difference in `console/src/lib/generated` |
| `uv run dkoi validate <target>` | Schema validation | the schema checks |
| `uv run dkoi test-adapters <target>` | Adapter conformance | the conformance checks |
| `uv run dkoi step <project> --seed 42 --ticks 100 --scenario <name>` | Scenario runs | a seeded run with assertions |
| `uv run dkoi snapshot <target> --out <folder>` | Contract snapshots | writes the snapshot |
| `uv run dkoi snapshot check <target> --out <folder>` | Contract snapshots | compares the snapshot |
:::

`make check` runs its four steps in order and stops at the first failure. The make targets do not run the dkoi commands against a project, but the tests in `tests/test_cli.py` run them on small schemas.

## Limits {#limits}

Some risks lie outside these layers:

- Schema validation and adapter conformance do not tick the engine, so a fault that appears only on a tick passes them.
- A folder with no device files passes `dkoi validate` with zero devices.
- No test starts a broker or connects to one. The MQTT tests check topic names and payload parsing.
- No test measures speed, latency or throughput.
- No test compares simulated values with a physical device.
