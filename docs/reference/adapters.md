---
title: Transport adapter reference
doc_number: DK1A-03-REF-(8)
handbook: DKOI SIMULATOR HANDBOOK
part: REFERENCE
section: "3"
subsection: "3.8"
subsystem: TRANSPORT ADAPTERS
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
  - term: MQTT
    reason: transport name
  - term: WebSocket
    reason: transport name
related:
  - title: Project file reference
    type: reference
    number: DK1A-03-REF-(2)
    file: project-schema.md
  - title: dkoi command reference
    type: reference
    number: DK1A-03-REF-(1)
    file: cli.md
  - title: MQTT topic reference
    type: reference
    number: DK1A-03-REF-(11)
    file: mqtt-topics.md
  - title: Connect dkoi to an MQTT broker
    type: how-to guide
    number: DK1A-02-PROC-(7)
    file: ../how-to/use-mqtt.md
  - title: Generated contract reference
    type: reference
    number: DK1A-03-REF-(13)
    file: generated-contracts.md
---

## Overview {#overview}

A transport adapter moves telemetry out of a running simulator. Seven adapters can run during `serve`. [](#tab-switches) lists them. The REST API and the WebSocket endpoint are part of the server and are not adapters. Each adapter starts only when its switch or its command-line option is on.

## Adapter switches {#switches}

[](#tab-switches) lists the keys that turn each transport on. The project file reference gives the other keys of each transport.

::: table {#tab-switches kind=config}
Transport switches
| Setting | Type | Default | Range | Description | Source |
|---|---|---|---|---|---|
| `transports.rest.enabled` | boolean | true | `true` or `false` | Reported only. The server always runs. | ../../src/dkoi/core/schema.py:602 |
| `transports.websocket.enabled` | boolean | true | `true` or `false` | Reported only. The endpoint always runs. | ../../src/dkoi/core/schema.py:611 |
| `transports.mqtt.enabled` | boolean | false | `true` or `false` | Starts the MQTT adapter. The `--mqtt` and `--mqtt-host` options also start it. | ../../src/dkoi/core/schema.py:617 |
| `transports.file.enabled` | boolean | false | `true` or `false` | Starts the file adapter. The `--file-output` option also starts it. | ../../src/dkoi/core/schema.py:718 |
| `transports.webhook.enabled` | boolean | false | `true` or `false` | Starts the webhook adapter. The `--webhook` option also starts it. | ../../src/dkoi/core/schema.py:727 |
| `transports.opcua.enabled` | boolean | false | `true` or `false` | Starts the OPC UA server. The `--opcua-endpoint` option also starts it. | ../../src/dkoi/core/schema.py:655 |
| `transports.modbus.enabled` | boolean | false | `true` or `false` | Starts the Modbus TCP server. The `--modbus-port` option also starts it. | ../../src/dkoi/core/schema.py:667 |
| `transports.kafka.enabled` | boolean | false | `true` or `false` | Starts the Kafka adapter. The `--kafka-bootstrap` option also starts it. | ../../src/dkoi/core/schema.py:678 |
| `transports.influx.enabled` | boolean | false | `true` or `false` | Starts the InfluxDB writer. The `--influx-url` option also starts it. | ../../src/dkoi/core/schema.py:702 |
:::

A command-line option takes the place of the project value for the same adapter. The `--file-output` path resolves against the working directory. The file path in the project file resolves against the folder of the project file.

## MQTT adapter {#mqtt}

The MQTT adapter connects to the broker in the `url` setting, and it runs two loops. The publish loop sends one message per device on each step of the simulation. The subscribe loop listens for control messages. [](#tab-mqtt) describes both loops.

::: table {#tab-mqtt kind=data}
MQTT adapter behavior
| Parameter | Value |
|---|---|
| Telemetry message | One per device per step, to the topic of the `telemetry_topic` template |
| Payload | The timestamp `ts` and the telemetry fields, in the format of `transports.mqtt.format` |
| Quality of service and retain | The `qos` and `retain` settings apply to every telemetry message |
| Control subscription | `{prefix}/+/controls/+/set`, one topic per control |
| Control payload | A JSON object with `value`, or a plain value |
| Failed control | The device drops a control write that fails a check, without a reply |
:::

The MQTT topic reference lists the topics with their placeholders. The project file reference explains the telemetry template and its variables.

## File adapter {#file}

The file adapter appends telemetry to a JSON Lines file on each step of the simulation. It writes one line per device on each step. [](#tab-file) describes the lines.

::: table {#tab-file kind=data}
File adapter behavior
| Parameter | Value |
|---|---|
| Record | One JSON object per device per step |
| Fields | `ts`, `seq`, `device` and `telemetry`; `metadata` when `include_metadata` is true. `seq` is new in 1.2 |
| File | Opened in append mode, and created when it does not exist |
| Folder | Created when it does not exist |
:::

The command below starts a server with the file adapter, waits for three seconds, and prints the fields of the first record:

```command id=code-file run="bash ../samples/with-server.sh samples/device-schema --seed 42 --file-output build/telemetry.jsonl -- bash samples/adapters/file-check.sh" env="Bash 5.2; dkoi 1.0.0"
dkoi serve samples/device-schema --file-output build/telemetry.jsonl
```

```output for=code-file
written
['device', 'seq', 'telemetry', 'ts']
```

## Webhook adapter {#webhook}

The webhook adapter sends a POST request for each device on each step of the simulation. The request body is one telemetry record, in the same shape as the file record, and the `metadata` key appears when `include_metadata` is true. [](#tab-webhook) describes the requests.

::: table {#tab-webhook kind=data}
Webhook adapter behavior
| Parameter | Value |
|---|---|
| Request | One POST per device per step, with a JSON body |
| Headers | `Content-Type: application/json`, `User-Agent: dkoi/1.0`, `X-Dkoi-Device` with the device id, and the configured headers |
| Timeout | The `timeout` setting, in seconds |
| Failure | The adapter logs the error, keeps it as its last error for `GET /health`, and sends the next request on the next tick. It does not resend a failed request. |
:::

## Modbus TCP server {#modbus}

The Modbus TCP server serves the register map that `dkoi export modbus-map` prints. It listens on `transports.modbus.host` and `transports.modbus.port`, or on all interfaces at the port of `--modbus-port`. Each map row has its value at its address. The protocol address is the map address minus the first address of its table, so map address 40001 is protocol address 0. [](#tab-modbus) describes the tables, and the device schema reference lists the `bindings.modbus` keys that set a field's address and encoding.

::: table {#tab-modbus kind=data}
Modbus server behavior
| Parameter | Value |
|---|---|
| Telemetry | Input registers from 30001 for numbers, and discrete inputs from 10001 for booleans. Read only. |
| Controls | Holding registers from 40001 for numbers, and coils from 1 for booleans |
| Float | Two registers, IEEE 754 single precision, high word first, unless `bindings.modbus` sets another type or word order |
| Integer | One signed 16-bit register, clamped, unless `bindings.modbus` sets another type |
| Control read | Since 1.3, the current setpoint: the attribute that the control writes, so a read before any write returns the initial value, and a write over REST or MQTT shows on the next read. 1.2 returned the last value written over Modbus, or 0. |
| Control write | Applies the control to the device. A write to part of a value of more than one register answers exception 3, or waits for the other words under `transports.modbus.partial_write: buffer`. |
| Unit id | Any unit id reads the shared address space. Under `transports.modbus.units: per_device`, each device answers on its own unit id, and another unit id answers exception 10, `0x0A`. |
| Read function codes | 1 to 4 |
| Write function codes | 5, 6, 15 and 16 |
| Exception 1 | The request uses another function code |
| Exception 2 | An address has no map row |
| Exception 3 | The request has a wrong length or count, writes part of a value, or the control rejects the value |
:::

### Pinned addresses {#modbus-lock}

Since 1.3, a project keeps its Modbus addresses in `dkoi.lock.yaml`, next to the project file. The first command that builds the register map, such as `serve` or `dkoi export modbus-map`, writes the file from the 1.2 allocation, so no address moves. Later, a new field or device takes the addresses after the highest one in its table, and an existing field keeps its address. A removed field keeps its address reserved; delete its line from the file to free it, and commit the file with the schemas. A device folder without a project file has no lockfile, and its addresses follow the 1.0 allocation. `transports.modbus.lock: false` turns the file off.

Write a float with function code 16, so that both of its registers change in one request. The command below starts a server with Modbus on port 15502. The sample script then writes 75.0 to the `set_flow` control, reads it back, and writes 150.0, which is above the control maximum of 100.0:

```command id=code-modbus run="bash ../samples/with-server.sh samples/device-schema --modbus-port 15502 -- uv run --quiet python samples/adapters/modbus-check.py 15502" env="Bash 5.2; dkoi 1.0.0"
dkoi serve samples/device-schema --modbus-port 15502
```

```output for=code-modbus
set_flow 75.0
exception code 3
```

## OPC UA server {#opcua}

The OPC UA server serves the node map that `dkoi export opcua-nodes` prints, with the same node ids. It needs the `opcua` extra. Install it with `uv sync --extra opcua`, or with `pip install "dkoi[opcua]"`. Without the extra, `serve` stops with a message that names it. [](#tab-opcua) describes the nodes.

::: table {#tab-opcua kind=data}
OPC UA server behavior
| Parameter | Value |
|---|---|
| Endpoint | `transports.opcua.endpoint`, or the `--opcua-endpoint` value |
| Namespace | `transports.opcua.namespace`, `urn:dkoi` by default |
| Node id | A string id that holds the path of the node, such as `dkoi/pump_01/Telemetry/pressure` |
| Telemetry and alarms | Read-only variables. The server copies the device state into them on each tick. Since 1.5 the source timestamp is the simulated `ts` of the tick. |
| Controls | Writable variables. Since 1.5 a write applies at once, and the variable shows the control's setpoint. |
| Rejected write | Since 1.5 the write fails: `BadOutOfRange` for a value outside the limits or the allowed values, `BadTypeMismatch` for a value of the wrong type. 1.4 accepted the write and reverted it on the next tick. |
| Node types | Since 1.5, `bindings.opcua` on a field sets its node type: `AnalogItemType` with `EURange` and `EngineeringUnits`; `TwoStateDiscreteType` with its state names; `MultiStateDiscreteType` with `EnumStrings`. It can also set a narrower data type such as `Float`. Without it, the 1.0 data types apply. |
| Command controls | Methods with no arguments |
| Security | NoSecurity and anonymous sign-in by default. Since 1.6, `transports.opcua.security` offers Basic256Sha256 Sign and SignAndEncrypt with a self-signed certificate, `users` adds user names with passwords, and `anonymous: false` refuses anonymous sign-in. |
:::

The server starts a moment after the REST API, so a client must retry its first connection. The command below starts a server with OPC UA on port 14840. The sample script writes 75.0 to the `set_flow` control and reads it back. It then writes 150.0, which is above the control maximum, and the server refuses it:

```command id=code-opcua run="bash ../samples/with-server.sh samples/device-schema --opcua-endpoint opc.tcp://127.0.0.1:14840 -- uv run --quiet python samples/adapters/opcua-check.py opc.tcp://127.0.0.1:14840" env="Bash 5.2; dkoi 1.0.0; asyncua 2.1"
dkoi serve samples/device-schema --opcua-endpoint opc.tcp://127.0.0.1:14840
```

```output for=code-opcua
75.0 wrote read 75.0
150.0 BadOutOfRange read 75.0
```

## Sparkplug B edge node {#sparkplug}

Since 1.5, `transports.sparkplug.enabled: true` makes dkoi a Sparkplug B 3.0 edge node. The node is `edge_node_id` in the group `group_id`, on the broker at `url`. Each device is a Sparkplug device, and its metrics are its telemetry fields, `controls/NAME` and `alarms/NAME/active`. [](#tab-sparkplug) describes the session.

::: table {#tab-sparkplug kind=data}
Sparkplug B behavior
| Parameter | Value |
|---|---|
| Births | NBIRTH with `seq` 0, the `bdSeq` metric and `Node Control/Rebirth`. Then one DBIRTH per device that lists every metric with its alias, datatype and value |
| Data | DDATA by exception: only the metrics that changed, by alias, with the simulated time of the tick |
| Datatypes | Double for a float, Int64 for an integer, Boolean and String |
| Death | NDEATH is the last will, with the `bdSeq` of the NBIRTH. A device in a scenario dropout gets DDEATH, and DBIRTH when it is back. |
| Commands | NCMD `Node Control/Rebirth` publishes the births again. A DCMD metric named `controls/NAME`, or its alias, applies the control. |
| Host state | With `primary_host`, the births wait until `spBv1.0/STATE/HOST` holds `{"online": true}` |
| Aliases | Kept in `dkoi.lock.yaml`, so a new field takes a new alias and no alias moves |
:::

The tests check the session against a Mosquitto broker, and decode the payloads with protobuf from the Sparkplug B message definitions. The Eclipse Sparkplug TCK runs as a HiveMQ extension, and no one has run it against dkoi yet.

## Kafka adapter {#kafka}

The Kafka adapter connects to the broker in `transports.kafka.bootstrap`, or to the `--kafka-bootstrap` value. It uses the topics that `dkoi export kafka-topics` prints. It needs the `kafka` extra. Install it with `uv sync --extra kafka`, or with `pip install "dkoi[kafka]"`. [](#tab-kafka) describes the records.

Since 1.6 each record carries three headers. `dkoi-device` and `dkoi-seq` hold the device id and the tick number, and `dkoi-schema` names the payload schema of the AsyncAPI contract. `topic_strategy: shared` puts every device on one telemetry topic and one controls topic, keyed by device id. A control record on the shared topic names its device by its key. dkoi does not support a schema registry.

::: table {#tab-kafka kind=data}
Kafka adapter behavior
| Parameter | Value |
|---|---|
| Telemetry record | One per device per step, to `PREFIX.DEVICE.telemetry` |
| Record key | The device id |
| Telemetry value | The timestamp `ts` and the telemetry fields, in the format of `transports.kafka.format` |
| Control topic | `PREFIX.DEVICE.controls`, for each device that has controls |
| Control value | A JSON object with `control` and `value`, such as `{"control": "set_flow", "value": 75}` |
| Failed control | The adapter drops a record that is not such an object, or that the control refuses |
| Start position | The adapter reads control records sent after it starts |
:::

## InfluxDB writer {#influx}

The InfluxDB writer sends the telemetry as line protocol, the format that `dkoi export influx-lines` prints. It sends one POST request on each step of the simulation, with one line per device. The URL is a write endpoint, such as `http://localhost:8086/api/v2/write?org=dkoi&bucket=telemetry&precision=ns`. InfluxDB 2 and InfluxDB 3 accept this endpoint. Keep `precision=ns`, because each line has a timestamp in nanoseconds.

The writer reads the API token from the `INFLUX_TOKEN` environment variable, so the token stays out of the project file. A float field is always written as a float, also when its value is a whole number. InfluxDB refuses a field whose type changes. A failed request does not stop the writer, which sends the next request on the next step.

## Example {#example}

The sample script below checks the file written by a server. It runs after the server has started, so the file holds records:

```bash src=samples/adapters/file-check.sh norun="a helper script; the command in the example starts it with a server" id=code-script env="Bash 5.2; dkoi 1.0.0"
```
