---
title: Export the API contracts
doc_number: DK1A-02-PROC-(9)
handbook: DKOI SIMULATOR HANDBOOK
part: PROCEDURES
section: "2"
subsection: "2.9"
subsystem: CONTRACT EXPORT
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
  - title: Generated contract reference
    type: reference
    number: DK1A-03-REF-(13)
    file: ../reference/generated-contracts.md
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

dkoi writes the contracts of a simulation from its device schemas, without a running server. The OpenAPI 3.1 contract describes the REST API. The AsyncAPI 2.6 contract, or 3.0 on request, describes the MQTT topics and the WebSocket streams. Client generators and contract tests read these files.

You need the following:

- dkoi 1.0.0, installed with uv or pip.
- A folder of device schemas, a project folder or a project file. This guide uses the folder `samples/export-contracts/devices`, which holds one pump.
- jq 1.7 or another JSON tool, to read the contracts.

The `dkoi export` commands print one contract to standard output. The `dkoi docs` command writes every contract to a folder.

## Export the REST contract {#openapi}

The `dkoi export openapi` command prints the OpenAPI contract of the REST API.

To export and read the contract:

1. Write the contract to a file:

   ```command id=ex-openapi-file norun="writes a file; the next command prints the same contract" env="Bash 5.2; dkoi 1.0.0"
   dkoi export openapi devices > openapi.json
   ```

2. Print the version and the paths:

   ```command id=ex-openapi run="uv run --quiet dkoi export openapi samples/export-contracts/devices | jq -r '.openapi, (.paths | keys[])'" env="Bash 5.2; dkoi 1.0.0; jq 1.7"
   jq -r '.openapi, (.paths | keys[])' openapi.json
   ```

3. Check that the version is 3.1.0 and that the paths of the devices, controls and scenarios are in the list:

   ```output for=ex-openapi
   3.1.0
   /capabilities
   /clock
   /clock/advance
   /clock/pause
   /clock/resume
   /devices
   /devices/pump_01/controls/set_pressure
   /devices/pump_01/telemetry
   /devices/{device_id}
   /devices/{device_id}/alarms
   /devices/{device_id}/alarms/{name}/ack
   /devices/{device_id}/controls
   /devices/{device_id}/controls/{name}
   /devices/{device_id}/telemetry
   /devices/{device_id}/telemetry/{field}
   /faults
   /health
   /protocols
   /scenarios
   /scenarios/reset
   /scenarios/status
   /scenarios/trace/{index}
   /scenarios/{name}/start
   /sink/{name}
   /state/load
   /state/save
   ```

The OpenAPI contract holds generic paths, in which the device ID and the field name are path parameters. Since 1.3 it also holds one typed path for each device and each control, with the fields and types of the device. A client generator then produces one type per device. The `/clock` and `/health` paths are new in 1.2, and `/sink/{name}` in 1.4. The server also serves `/openapi.json`, `/asyncapi.json` and, with the `--metrics` option, `/metrics`. The contract leaves these paths out.

## Export the event contract {#asyncapi}

The `dkoi export asyncapi` command prints the AsyncAPI contract of the MQTT topics and the WebSocket streams. It holds one telemetry message for each device, with the type, unit, range and default of each field. Since 1.3 it also holds one typed message for each control, with the number range or the allowed values of the control. The operations follow the AsyncAPI 2 convention. A `subscribe` operation is on each channel on which dkoi sends, and a `publish` operation is on the control channel on which it receives.

The contract of dkoi 1.0 had the operations the other way round, so a generated client of 1.0 treats telemetry as an input to send. `--asyncapi-version 3.0` prints the same contract in AsyncAPI 3.0, with `action: send` and `action: receive`; 2.6 stays the default in 1.x. Both outputs validate against the official AsyncAPI JSON schemas.

To export and read the contract:

1. Write the contract to a file:

   ```command id=ex-asyncapi-file norun="writes a file; the next command prints the same contract" env="Bash 5.2; dkoi 1.0.0"
   dkoi export asyncapi devices > asyncapi.json
   ```

2. Print the version, the channels and the messages:

   ```command id=ex-asyncapi run="uv run --quiet dkoi export asyncapi samples/export-contracts/devices | jq -r '.asyncapi, (.channels | keys_unsorted[]), (.components.messages | keys[])'" env="Bash 5.2; dkoi 1.0.0; jq 1.7"
   jq -r '.asyncapi, (.channels | keys_unsorted[]),
       (.components.messages | keys[])' asyncapi.json
   ```

3. Check that the version is 2.6.0 and that a telemetry message has the name of each device:

   ```output for=ex-asyncapi
   2.6.0
   dkoi/{deviceId}/telemetry
   dkoi/{deviceId}/controls/{controlName}/set
   /events
   /devices/{deviceId}/stream
   ControlCommand
   DkoiEvent
   Pump01SetPressureControl
   Pump01Telemetry
   ```

[](#tab-channels) lists the four channels of the contract:

::: table {#tab-channels kind=data}
AsyncAPI channels
| Parameter | Value |
|---|---|
| `dkoi/{deviceId}/telemetry` | MQTT. dkoi sends the telemetry of each device on each step. |
| `dkoi/{deviceId}/controls/{controlName}/set` | MQTT. dkoi receives control writes. |
| `/events` | WebSocket. dkoi sends the telemetry and scenario events of all devices. |
| `/devices/{deviceId}/stream` | WebSocket. dkoi sends the telemetry of one device. |
:::

The MQTT channels follow the `transports.mqtt` block of a project file. For the MQTT project of the MQTT guide, the telemetry channel starts with `factory1/` and holds the `{site}`, `{line}` and `{kind}` parameters. Since 1.3 the contract declares each of these parameters, with the values of the devices as an enum. Export the project, not its device folder, to keep these settings.

## Write every contract at once {#docs}

The `dkoi docs` command writes the two contracts, the protocol maps and an index to one folder. The default folder is `docs`. dkoi never overwrites a file in that folder that it did not write. It stops with status 1 and writes nothing, unless you pass `--force`. To write the contracts of the pump:

```command id=ex-docs run="bash samples/export-contracts/write-all.sh" env="Bash 5.2; dkoi 1.0.0"
dkoi docs devices --out contracts
ls contracts
```

```output for=ex-docs
OK wrote 9 contract artifact(s) to contracts
README.md
asyncapi.json
capabilities.json
influx-lines.lp
kafka-topics.json
modbus.csv
opcua-nodes.json
openapi.json
protocols.json
```

[](#tab-files) lists each file and the export command that prints the same content:

::: table {#tab-files kind=data}
Files of dkoi docs
| Parameter | Value |
|---|---|
| `openapi.json` | REST API contract. `dkoi export openapi` |
| `asyncapi.json` | MQTT and WebSocket contract. `dkoi export asyncapi` |
| `capabilities.json` | Contract of the web console. `dkoi export capabilities` |
| `protocols.json` | Protocols of each device. `dkoi export protocols` |
| `modbus.csv` | Modbus register map. `dkoi export modbus-map` |
| `opcua-nodes.json` | OPC UA node map. `dkoi export opcua-nodes` |
| `kafka-topics.json` | Kafka topic map. `dkoi export kafka-topics` |
| `influx-lines.lp` | Telemetry at the start, as InfluxDB line protocol. `dkoi export influx-lines` |
| `README.md` | Index of the files, with the number of fields, controls and alarms of each device |
:::

The influx-lines file holds values from the generators, so its content changes on each run. The snapshot guide shows how to compare the other files in CI.

## Verify the configuration {#verify}

1. Run `dkoi validate` on the device folder, and check that it prints no error.
2. Run the command of [](#asyncapi) on the folder or project.
3. Check that the contract has one telemetry message for each device, and that the MQTT channels carry the prefix of the project.

## Error messages {#errors}

[](#tab-errors) lists the errors and symptoms of the export commands and their fixes.

::: table {#tab-errors kind=errors}
Export errors
| Message | Cause | Effect | Fix |
|---|---|---|---|
| `Path '...' does not exist` | The target folder or file does not exist | The command exits with status 2 | Give the path of a device folder, a project folder or a project file |
| `KeyError: '...'` and a traceback | A device schema is not valid, such as a schema with an unknown generator | The command exits with status 1 and prints no contract | Run `dkoi validate` on the folder and fix each error |
| The contract has no telemetry message | The folder holds no device schema | The command exits with status 0 with a contract for no devices | Point the command at the folder of the device schemas |
| MQTT channels start with `dkoi` | The command read the device folder, not the project | The contract leaves out the MQTT settings of the project | Export the project folder or the project file |
:::
