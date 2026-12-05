---
title: Check that the adapter contracts agree
doc_number: DK1A-02-PROC-(11)
handbook: DKOI SIMULATOR HANDBOOK
part: PROCEDURES
section: "2"
subsection: "2.11"
subsystem: ADAPTER CONFORMANCE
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
  - term: GitHub
    reason: product name of the CI service
related:
  - title: Freeze generated contracts in snapshots
    type: how-to guide
    number: DK1A-02-PROC-(10)
    file: snapshots.md
  - title: dkoi command reference
    type: reference
    number: DK1A-03-REF-(1)
    file: ../reference/cli.md
---

## Before you start {#before}

The `dkoi test-adapters` command checks that every generated contract describes the same devices, telemetry fields and controls. It needs no running simulator and no broker.

You need the following:

- dkoi 1.0.0, installed with uv or pip.
- A target. The target is a `dkoi.yaml` project file, a project folder, or a folder of device schema files.

This guide uses a folder with one device schema, `samples/pump/pump.yaml`:

```yaml src=samples/pump/pump.yaml norun="a device schema; the command in the next section reads it" env="dkoi 1.0.0"
```

## Run the conformance checks {#run}

The command loads the target, builds each contract in memory and prints one table row per check. [](#tab-surfaces) lists what the command checks in each contract.

::: table {#tab-surfaces kind=data}
Checks per contract
| Parameter | Value |
|---|---|
| `openapi` | The 7 REST paths are in the OpenAPI contract |
| `asyncapi` | The MQTT telemetry, MQTT control and WebSocket stream channels are in the AsyncAPI contract, and its device list matches the loaded devices |
| `mqtt` | The control subscription matches the topic prefix, and each device has a telemetry topic |
| `opcua` | Each telemetry field, control and alarm has an OPC UA node |
| `modbus` | Each numeric or boolean field and control has a register, and no two registers overlap within one unit and table |
| `kafka` | Each device has a telemetry topic with all its fields, and a control topic when it has controls |
| `influx` | The line protocol output has a tag for each device |
| `metrics` | The Prometheus output has the device count metric and a label for each device |
:::

To run the checks:

1. Open a shell in the folder that holds the target.
2. Run the command on the target:

   ```command id=code-run placeholders="TARGET" norun="prints a table with box-drawing characters; the next block runs the same checks" env="Bash 5.2; dkoi 1.0.0"
   dkoi test-adapters TARGET
   ```

   Replace `TARGET` with the project file or folder, such as `samples/pump`.

3. Read the `Status` column of the table. Each row is `PASS` or `FAIL`, followed by the contract name, the device or path it checked, and the check.

To count the results instead of reading the table, filter the output:

```command id=code-count run="uv run --quiet dkoi test-adapters samples/pump | grep -oE 'PASS|FAIL' | sort | uniq -c" env="Bash 5.2; dkoi 1.0.0"
dkoi test-adapters samples/pump | grep -oE 'PASS|FAIL' | sort | uniq -c
```

The sample folder gives 25 passed checks and no failed check:

```output for=code-count
     25 PASS
```

## Read every point with real clients {#live}

Since 1.3, `--live` serves the transports and reads them back. The check needs the `live` extra, which installs pymodbus. Install it with `uv sync --extra live` or `pip install "dkoi[live]"`.

```command id=code-live placeholders="TARGET" norun="starts servers on free local ports; tests/test_live_conformance.py runs it on the examples" env="Bash 5.2; dkoi 1.3"
dkoi test-adapters TARGET --live --live-ticks 10 --seed 1
```

Replace `TARGET` with the project file or folder to check.

The engine ticks by hand, 10 ticks by default. After each tick the check reads these values:

- Every row of the Modbus register map, with a pymodbus client.
- Every OPC UA variable, with an asyncua client, when you install the `opcua` extra.
- Every MQTT telemetry message from the project's broker, when `transports.mqtt.enabled` is true.

The check compares each value with the REST value of the same tick. A float32 register matches to 6 significant digits, and an integer register to half its `scale`. The clients decode with their own code, so an encoding bug in dkoi fails the check. Each register, node or device gets a row, and a failed row names the first mismatch, such as `seq 1: read 1.2e-41, REST has 87.5`.

The check skips a device in a scenario dropout, because such a device does not answer by design.

## Run the checks in CI {#ci}

The command exits with status 0 when every check passes and 1 when one check fails, so a CI job can run it as a step. Run it after `dkoi validate`, because a schema that does not validate gives no contracts to compare:

```command id=code-ci run="uv run --quiet dkoi validate samples/pump && uv run --quiet dkoi test-adapters samples/pump > /dev/null" env="Bash 5.2; dkoi 1.0.0"
uv run dkoi validate samples/pump
uv run dkoi test-adapters samples/pump
```

### Use the dkoi action in GitHub {#action}

Since 1.6, dkoi is also a GitHub Action, `aidrecabrera/dkoi`. The action installs dkoi and runs `dkoi validate --format github`, which puts each problem as an annotation on its file and line in the pull request. With `base`, it fails on breaking contract changes. With `test`, it runs the scenarios. This workflow uses all three:

```yaml src=samples/action/dkoi.yml norun="a GitHub Actions workflow; the CI of dkoi runs the action on the reference project" env="GitHub Actions; dkoi 1.6.0"
```

## Verify the configuration {#verify}

1. Run the command from [](#run) on the target.
2. Check that no row shows `FAIL`.
3. Print the exit status of the command:

   ```command id=code-status run="uv run --quiet dkoi test-adapters samples/pump > /dev/null; echo $?" env="Bash 5.2; dkoi 1.0.0"
   dkoi test-adapters samples/pump > /dev/null; echo $?
   ```

4. Check that the status is 0:

   ```output for=code-status
   0
   ```

## Error messages {#errors}

A failed check prints `FAIL` in the `Status` column, with the contract and the subject that failed. [](#tab-errors) lists the failures and their fixes.

::: table {#tab-errors kind=errors}
Conformance failures
| Message | Cause | Effect | Fix |
|---|---|---|---|
| `Modbus row exists for mapped telemetry` | A numeric or boolean field has no register | The command exits with status 1 | Run `dkoi validate` and fix the field type it reports |
| `Modbus addresses are unique within each table` | Two registers in one table share an address | The command exits with status 1 | Report the device schema as a dkoi defect |
| `AsyncAPI device enum matches loaded devices` | The device list in the AsyncAPI contract differs from the loaded devices | The command exits with status 1 | Report the device schema as a dkoi defect |
| `Invalid value for 'TARGET'` | The target path does not exist | The command exits with status 2 and checks nothing | Give a path to a project file or folder that exists |
:::
