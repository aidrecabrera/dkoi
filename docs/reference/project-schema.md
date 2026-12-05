---
title: Project file reference
doc_number: DK1A-03-REF-(2)
handbook: DKOI SIMULATOR HANDBOOK
part: REFERENCE
section: "3"
subsection: "3.2"
subsystem: PROJECT FILE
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
  - title: dkoi command reference
    type: reference
    number: DK1A-03-REF-(1)
    file: cli.md
  - title: Device schema reference
    type: reference
    number: DK1A-03-REF-(3)
    file: device-schema.md
  - title: Profile reference
    type: reference
    number: DK1A-03-REF-(7)
    file: profiles.md
  - title: Run a deterministic simulation
    type: how-to guide
    number: DK1A-02-PROC-(5)
    file: ../how-to/run-deterministic-simulation.md
---

## Overview {#overview}

The project file configures a dkoi project. It sets the runtime and the active profile, and it sets the folders of device and scenario files. The transports, the contract documents and the observability settings complete the file. Every section rejects keys that it does not define. The active profile fills in the keys that the file leaves out, and a value in the file takes precedence over the profile.

## File location and loading {#location}

The commands read the project file from the target. The target is a project file, or a folder that holds one. For a folder, dkoi uses the first of the following files that exists:

- `dkoi.yaml`
- `dkoi.yml`
- `project.yaml`
- `project.yml`

The rules below apply to the project file that dkoi finds.

- Device and scenario paths are relative to the folder that holds the project file.
- Only files that end in `.yaml` load as devices and scenarios. The `.yml` extension does not load.
- dkoi skips a file in the device folder with `schema: dkoi.project/v1`, so the project file can sit beside the device files.
- A folder that holds no project file loads its `*.yaml` files as devices. No project settings apply to it.

## Top-level fields {#top}

[](#tab-top) lists the top-level keys. Each key that names a section takes the fields of [](#runtime), [](#paths), [](#transports) and [](#docs-observability).

::: table {#tab-top kind=config}
Top-level keys
| Setting | Type | Default | Range | Description | Source |
|---|---|---|---|---|---|
| `schema` | literal | required | `dkoi.project/v1` | Schema version of the file. | ../../src/dkoi/core/schema.py:814 |
| `name` | text | required | any text | Human-readable project name. | ../../src/dkoi/core/schema.py:815 |
| `runtime` | section | see [](#runtime) | | Simulation runtime. | ../../src/dkoi/core/schema.py:816 |
| `profiles` | section | see [](#paths) | | Profile selection. | ../../src/dkoi/core/schema.py:817 |
| `devices` | section | see [](#paths) | | Device file folder. | ../../src/dkoi/core/schema.py:818 |
| `scenarios` | section | see [](#paths) | | Scenario file folder and default scenario. | ../../src/dkoi/core/schema.py:819 |
| `transports` | section | see [](#transports) | | Transports and contract maps. | ../../src/dkoi/core/schema.py:820 |
| `docs` | section | see [](#docs-observability) | | Contract document flags. | ../../src/dkoi/core/schema.py:821 |
| `observability` | section | see [](#docs-observability) | | Metrics and log settings. | ../../src/dkoi/core/schema.py:822 |
| `validation` | literal | `standard` | `standard` or `strict` | Since 1.1. `strict` makes `dkoi validate` fail on warnings, as `--strict` does. | ../../src/dkoi/core/schema.py:823 |
:::

## Runtime {#runtime}

[](#tab-runtime) lists the keys of the `runtime` section. Give a duration in seconds, as in `1` or `0.5`. Add the unit `ms`, `s`, `m` or `h` to set another scale, as in `250ms` or `2m`.

::: table {#tab-runtime kind=config}
Runtime settings
| Setting | Type | Default | Range | Description | Source |
|---|---|---|---|---|---|
| `runtime.clock` | literal | `realtime` | `realtime` or `manual` | Clock of `serve`. Since 1.2, `manual` ticks only on `POST /clock/advance`. | ../../src/dkoi/core/schema.py:226 |
| `runtime.speed` | number | 1.0 | greater than 0 | Since 1.2. Simulated seconds per wall second under the realtime clock. `scale` stays the number of replicas. | ../../src/dkoi/core/schema.py:227 |
| `runtime.seed` | integer | none | any integer | Seed of the random streams. Unset uses system randomness. | ../../src/dkoi/core/schema.py:228 |
| `runtime.rng` | literal | `streams` | `streams` or `legacy` | Since 1.2. `streams` gives each field its own seeded stream. `legacy` keeps the one shared stream of 1.0, whose values change when you add any random field. | ../../src/dkoi/core/schema.py:229 |
| `runtime.epoch` | number or date | none | Unix seconds or an ISO 8601 date | Since 1.2. Time of tick 0 for the `ts` field. Without it, tick 0 is the start time, or 2026-01-01 under the manual clock. | ../../src/dkoi/core/schema.py:230 |
| `runtime.publish` | literal | `interval` | `interval` or `every_tick` | Since 1.2. `interval` publishes each device once per its interval; `every_tick` publishes every device on every tick, as 1.0 did. | ../../src/dkoi/core/schema.py:231 |
| `runtime.fail_fast` | boolean | false | `true` or `false` | Since 1.2. `serve` exits with status 1 when MQTT, Kafka, Modbus or OPC UA is not up within `startup_timeout`. The `ci` profile turns it on. | ../../src/dkoi/core/schema.py:232 |
| `runtime.startup_timeout` | number | 10 | greater than 0 | Since 1.2. Seconds that `fail_fast` waits for the transports. | ../../src/dkoi/core/schema.py:233 |
| `runtime.tick` | duration | 1.0 | greater than 0 | Simulation tick interval, in seconds. | ../../src/dkoi/core/schema.py:245 |
| `runtime.scale` | integer | 1 | 1 or more | Device replication factor. Copies each device with the suffix `_0001`, `_0002` and so on when the factor is above 1. | ../../src/dkoi/core/schema.py:246 |
:::

A seed set in the file applies to `serve` and `step`. The `--seed` and `--tick` options of those commands take precedence over the file. The `--scale` option takes precedence over `runtime.scale`.

## Profiles, devices and scenarios {#paths}

[](#tab-paths) lists the profile and folder settings.

::: table {#tab-paths kind=config}
Profile and folder settings
| Setting | Type | Default | Range | Description | Source |
|---|---|---|---|---|---|
| `profiles.active` | text | `personal` | a built-in profile name | Profile whose defaults fill in the keys the file leaves out. | ../../src/dkoi/core/schema.py:276 |
| `devices.path` | path | `./devices` | a folder, relative to the project file | Folder of device files. | ../../src/dkoi/core/schema.py:282 |
| `scenarios.path` | path | `./scenarios` | a folder, relative to the project file | Folder of scenario files. | ../../src/dkoi/core/schema.py:288 |
| `scenarios.default` | text | null | the name of a scenario in the folder | Scenario that activates when the project loads. | ../../src/dkoi/core/schema.py:289 |
:::

Seven built-in profiles exist. The profile reference names them and lists the defaults of each one.

dkoi loads a scenario file when its `schema` value is `dkoi.scenario/v1`. When `scenarios.default` names a scenario, the scenario activates at load. A default with no scenario folder stops the load with an error.

## Transports {#transports}

[](#tab-transports) lists the REST, WebSocket and MQTT transports. [](#tab-contract) lists the OPC UA and Modbus servers, [](#tab-kafka) the Kafka adapter and [](#tab-sparkplug) the Sparkplug B edge node. [](#tab-output) lists the file and webhook output. [](#unapplied) explains the settings that 1.0 only reported.

::: table {#tab-transports kind=config}
Network transport settings
| Setting | Type | Default | Range | Description | Source |
|---|---|---|---|---|---|
| `transports.rest.enabled` | boolean | true | `true` or `false` | Enables the REST transport. | ../../src/dkoi/core/schema.py:602 |
| `transports.rest.host` | text | `0.0.0.0` | an address | Bind address of the REST transport. | ../../src/dkoi/core/schema.py:603 |
| `transports.rest.port` | integer | 8000 | a port number | Listen port of the REST transport. | ../../src/dkoi/core/schema.py:604 |
| `transports.rest.cors_origins` | list | empty | browser origins | Since 1.6. Origins, besides `localhost`, that may call the API from a browser. | ../../src/dkoi/core/schema.py:605 |
| `transports.websocket.enabled` | boolean | true | `true` or `false` | Enables the WebSocket endpoints. | ../../src/dkoi/core/schema.py:611 |
| `transports.mqtt.enabled` | boolean | false | `true` or `false` | Enables MQTT telemetry publishing and control subscriptions. | ../../src/dkoi/core/schema.py:617 |
| `transports.mqtt.url` | text | `mqtt://localhost:1883` | `mqtt://` or `mqtts://` URL | Broker URL. Since 1.1, `mqtts://` connects over TLS on port 8883 by default, and `user:password@` in the URL logs in. Without them, the variables `DKOI_MQTT_USERNAME` and `DKOI_MQTT_PASSWORD` supply the login. The capabilities document shows the URL with the password replaced by `***`. | ../../src/dkoi/core/schema.py:618 |
| `transports.mqtt.topic_prefix` | text | `dkoi` | text without leading or trailing slashes | Prefix of every MQTT topic. | ../../src/dkoi/core/schema.py:619 |
| `transports.mqtt.telemetry_topic` | text | the per-device topic | a template | Telemetry topic template. The default holds three levels, the prefix, the device id and `telemetry`. Use the variables in [](#mqtt-variables). | ../../src/dkoi/core/schema.py:620 |
| `transports.mqtt.qos` | integer | 0 | 0, 1 or 2 | Quality of service for publish and subscribe. | ../../src/dkoi/core/schema.py:621 |
| `transports.mqtt.retain` | boolean | false | `true` or `false` | Retains telemetry messages on the broker. | ../../src/dkoi/core/schema.py:622 |
| `transports.mqtt.format` | literal | `json` | `json`, `cbor`, `msgpack` or `protobuf` | Payload format of telemetry messages. | ../../src/dkoi/core/schema.py:623 |
| `transports.mqtt.ca_file` | path | none | a PEM file | Since 1.1. CA certificate that verifies an `mqtts://` broker, relative to the project file. Unset uses the system CAs. | ../../src/dkoi/core/schema.py:634 |
| `transports.mqtt.cert_file` | path | none | a PEM file | Since 1.1. Client certificate for an `mqtts://` broker. | ../../src/dkoi/core/schema.py:635 |
| `transports.mqtt.key_file` | path | none | a PEM file | Since 1.1. Private key of `cert_file`, when that file does not hold it. | ../../src/dkoi/core/schema.py:636 |
| `transports.mqtt.control_topic` | text | derived from the telemetry topic | a topic template with `{control}` | Since 1.5. Control topic of each device. By default it is the telemetry topic with `controls/{control}/set` as its last levels. The 1.0 control topic keeps working; the MQTT topic reference lists both. | ../../src/dkoi/core/schema.py:637 |
| `transports.mqtt.status` | boolean | false | `true` or `false` | Since 1.5. Publish write results, a retained online and offline status with a last will, and alarm events. | ../../src/dkoi/core/schema.py:638 |
| `transports.mqtt.keepalive` | integer | 60 | seconds | Since 1.5. MQTT keepalive; the broker publishes the last will within 1.5 times it. | ../../src/dkoi/core/schema.py:639 |
| `transports.mqtt.version` | literal | `3.1.1` | `3.1.1` or `5` | Since 1.5. MQTT protocol version. Version 5 answers a write's response topic. | ../../src/dkoi/core/schema.py:640 |
| `transports.mqtt.report` | literal | `interval` | `interval` or `exception` | Since 1.5. `exception` publishes a device only when a value changed by more than `deadband`. | ../../src/dkoi/core/schema.py:641 |
| `transports.mqtt.deadband` | number | 0 | 0 or more | Since 1.5. Change that `report: exception` needs before it publishes. | ../../src/dkoi/core/schema.py:642 |
:::

::: table {#tab-contract kind=config}
OPC UA and Modbus transport settings
| Setting | Type | Default | Range | Description | Source |
|---|---|---|---|---|---|
| `transports.opcua.enabled` | boolean | false | `true` or `false` | Starts the OPC UA server during `serve`. Needs the `opcua` extra. | ../../src/dkoi/core/schema.py:655 |
| `transports.opcua.endpoint` | text | `opc.tcp://0.0.0.0:4840` | an OPC UA URL | Endpoint that the OPC UA server listens on. | ../../src/dkoi/core/schema.py:656 |
| `transports.opcua.namespace` | text | `urn:dkoi` | a URI | Namespace of the generated node ids. | ../../src/dkoi/core/schema.py:657 |
| `transports.opcua.security` | list | `[none]` | policy names | Since 1.6. Security policies of the endpoint. The text after the table names them. A secure policy makes a self-signed certificate on first start. | ../../src/dkoi/core/schema.py:658 |
| `transports.opcua.users` | map | empty | user name to an environment variable | Since 1.6. Users who sign in with a password, which each variable holds; `serve` stops when a variable is missing. | ../../src/dkoi/core/schema.py:659 |
| `transports.opcua.anonymous` | boolean | true | `true` or `false` | Since 1.6. `false` refuses anonymous sign-in. | ../../src/dkoi/core/schema.py:660 |
| `transports.opcua.certificate_dir` | path | `.dkoi/opcua` | a folder, relative to the project file | Since 1.6. Where the server keeps its private key and certificate. Only the owner can read the folder. Keep it out of version control. | ../../src/dkoi/core/schema.py:661 |
| `transports.modbus.enabled` | boolean | false | `true` or `false` | Starts the Modbus TCP server during `serve`. | ../../src/dkoi/core/schema.py:667 |
| `transports.modbus.host` | text | `0.0.0.0` | an address | Address that the Modbus server listens on. | ../../src/dkoi/core/schema.py:668 |
| `transports.modbus.port` | integer | 5020 | a port number | Port that the Modbus server listens on. | ../../src/dkoi/core/schema.py:669 |
| `transports.modbus.units` | literal | `shared` | `shared` or `per_device` | Since 1.3. `shared` serves every device in one address space on any unit id, as in 1.0. `per_device` gives each device its own unit id, from 1 in alphabetical order, and its own addresses from 0. | ../../src/dkoi/core/schema.py:670 |
| `transports.modbus.partial_write` | literal | `reject` | `reject` or `buffer` | Since 1.3. A write to part of a value of more than one register, such as one word of a float32, answers exception 3 under `reject`. Under `buffer`, the value applies once the client has written every word. | ../../src/dkoi/core/schema.py:671 |
| `transports.modbus.lock` | boolean | true | `true` or `false` | Since 1.3. Keep the Modbus addresses in `dkoi.lock.yaml` next to the project file. `false` neither reads nor writes the file, so addresses follow the 1.0 allocation. | ../../src/dkoi/core/schema.py:672 |
:::

The OPC UA security policies are `none`, `basic256sha256_sign` and `basic256sha256_sign_encrypt`.


::: table {#tab-kafka kind=config}
Kafka transport settings
| Setting | Type | Default | Range | Description | Source |
|---|---|---|---|---|---|
| `transports.kafka.enabled` | boolean | false | `true` or `false` | Starts the Kafka adapter during `serve`. Needs the `kafka` extra. | ../../src/dkoi/core/schema.py:678 |
| `transports.kafka.bootstrap` | text | `localhost:9092` | `HOST:PORT` | Kafka broker that the adapter connects to. | ../../src/dkoi/core/schema.py:679 |
| `transports.kafka.topic_prefix` | text | `dkoi` | text | Prefix of the generated topic names. | ../../src/dkoi/core/schema.py:680 |
| `transports.kafka.format` | literal | `json` | `json`, `cbor`, `msgpack` or `protobuf` | Payload format of the telemetry records. | ../../src/dkoi/core/schema.py:687 |
| `transports.kafka.topic_strategy` | literal | `per_device` | `per_device` or `shared` | Since 1.6. `shared` sends every device to `{prefix}.telemetry` and reads controls from `{prefix}.controls`, each record keyed by device id. | ../../src/dkoi/core/schema.py:681 |
| `transports.kafka.security_protocol` | literal | `PLAINTEXT` | `PLAINTEXT`, `SSL`, `SASL_PLAINTEXT` or `SASL_SSL` | Since 1.6. How to reach the broker. | ../../src/dkoi/core/schema.py:682 |
| `transports.kafka.sasl_mechanism` | literal | none | `PLAIN`, `SCRAM-SHA-256` or `SCRAM-SHA-512` | Since 1.6. SASL login, with the user name and password in `username_env` and `password_env`, by default `DKOI_KAFKA_USERNAME` and `DKOI_KAFKA_PASSWORD`. | ../../src/dkoi/core/schema.py:683 |
| `transports.kafka.ca_file` | path | system CAs | a PEM file | Since 1.6. CA that verifies the broker under TLS. | ../../src/dkoi/core/schema.py:634 |
:::


::: table {#tab-sparkplug kind=config}
Sparkplug B transport settings
| Setting | Type | Default | Range | Description | Source |
|---|---|---|---|---|---|
| `transports.sparkplug.enabled` | boolean | false | `true` or `false` | Since 1.5. Runs a Sparkplug B 3.0 edge node. The adapter reference describes it. | ../../src/dkoi/core/schema.py:602 |
| `transports.sparkplug.url` | text | `mqtt://localhost:1883` | an MQTT URL | Broker of the edge node. | ../../src/dkoi/core/schema.py:618 |
| `transports.sparkplug.group_id` | text | `dkoi` | a Sparkplug group id | Group of the edge node. | ../../src/dkoi/core/schema.py:759 |
| `transports.sparkplug.edge_node_id` | text | `dkoi` | a Sparkplug edge node id | Id of the edge node. | ../../src/dkoi/core/schema.py:760 |
| `transports.sparkplug.primary_host` | text | none | a host id | Host whose STATE must be online before the births. | ../../src/dkoi/core/schema.py:761 |
:::

::: table {#tab-output kind=config}
Output transport settings
| Setting | Type | Default | Range | Description | Source |
|---|---|---|---|---|---|
| `transports.file.enabled` | boolean | false | `true` or `false` | Enables the JSON Lines output file. | ../../src/dkoi/core/schema.py:718 |
| `transports.file.path` | path | `dkoi-telemetry.jsonl` | a file path, relative to the project file | Output file. The transport appends each record to it. | ../../src/dkoi/core/schema.py:719 |
| `transports.file.format` | literal | `jsonl` | `jsonl` | Output format. | ../../src/dkoi/core/schema.py:720 |
| `transports.file.include_metadata` | boolean | false | `true` or `false` | Adds the device metadata to each record. | ../../src/dkoi/core/schema.py:721 |
| `transports.webhook.enabled` | boolean | false | `true` or `false` | Enables webhook output. | ../../src/dkoi/core/schema.py:727 |
| `transports.webhook.url` | text | empty | `http://` or `https://` URL | Target of the POST requests. Required for an enabled webhook. | ../../src/dkoi/core/schema.py:728 |
| `transports.webhook.timeout` | duration | 5.0 | greater than 0 | Request timeout, in seconds. | ../../src/dkoi/core/schema.py:729 |
| `transports.webhook.include_metadata` | boolean | false | `true` or `false` | Adds the device metadata to each payload. | ../../src/dkoi/core/schema.py:730 |
| `transports.webhook.headers` | map | empty | header name and text value | Extra HTTP headers for each request. | ../../src/dkoi/core/schema.py:731 |
:::

[](#tab-influx) lists the settings of the InfluxDB writer. The writer reads its token from the `INFLUX_TOKEN` environment variable, not from the project file.

::: table {#tab-influx kind=config}
InfluxDB writer settings
| Setting | Type | Default | Range | Description | Source |
|---|---|---|---|---|---|
| `transports.influx.enabled` | boolean | false | `true` or `false` | Starts the InfluxDB writer during `serve`. | ../../src/dkoi/core/schema.py:702 |
| `transports.influx.url` | text | empty | `http://` or `https://` URL | The `/api/v2/write` endpoint of the database, with the `org`, `bucket` and `precision=ns` query values. Required for an enabled writer. | ../../src/dkoi/core/schema.py:703 |
| `transports.influx.measurement` | text | `dkoi_telemetry` | text | Measurement name of the written lines. | ../../src/dkoi/core/schema.py:704 |
:::

### MQTT topic variables {#mqtt-variables}

The MQTT telemetry template accepts these variables. `{prefix}` is the topic prefix. `{device}` and `{device_id}` are the device id. `{kind}`, `{site}`, `{area}` and `{line}` are the device fields of the same name. Each one defaults to `unknown` for `kind` and to `default` for the others.

[](#tab-file) describes the records of the output file and the requests of the webhook.

::: table {#tab-file kind=data}
Output records
| Parameter | Value |
|---|---|
| Record | One JSON object per device, per tick, on its own line |
| Fields | `ts`, `seq`, `device` and `telemetry`; `metadata` when `include_metadata` is true. `seq` is new in 1.2 |
| Webhook request | One POST per device, per tick, with a JSON body in the same shape |
| Webhook headers | `Content-Type: application/json`, `User-Agent: dkoi/1.0` and `X-Dkoi-Device`, plus the configured headers |
:::

## Docs and observability {#docs-observability}

[](#tab-docs) lists the flags for contract documents and metrics.

::: table {#tab-docs kind=config}
Document and observability settings
| Setting | Type | Default | Range | Description | Source |
|---|---|---|---|---|---|
| `docs.openapi` | boolean | true | `true` or `false` | Serves `/openapi.json` and `/docs`. `false` removes them. | ../../src/dkoi/core/schema.py:799 |
| `docs.asyncapi` | boolean | false | `true` or `false` | Serves `/asyncapi.json`. An explicit `false` removes it; leaving the key out keeps it. | ../../src/dkoi/core/schema.py:800 |
| `observability.metrics` | boolean | false | `true` or `false` | Exposes Prometheus metrics at `/metrics`. | ../../src/dkoi/core/schema.py:806 |
| `observability.logs` | literal | `text` | `text`, `pretty` or `json` | Log format of the server, including the uvicorn request log. | ../../src/dkoi/core/schema.py:807 |
| `observability.device_values` | boolean | true | `true` or `false` | Since 1.2. `false` leaves the per-field value gauges out of `/metrics`. | ../../src/dkoi/core/schema.py:808 |
:::

## Settings that 1.0 only reported {#unapplied}

Since 1.2, `runtime.clock` applies. Under `realtime`, `serve` ticks on a timer of one tick divided by `runtime.speed`. It schedules each tick on an absolute deadline, so the simulated time stays within a few milliseconds of the wall clock. Under `manual`, `serve` does not tick on its own. A client advances the clock with `POST /clock/advance`, which the REST reference describes. `step` advances only when the command runs, under either clock.

Since 1.1, `dkoi serve` applies the settings that 1.0 only reported:

- `transports.rest.host` and `transports.rest.port` set the listen address. The `--host` and `--port` options take precedence. The default address stays `0.0.0.0`, all interfaces, and `serve` prints a warning when it listens there, because the server has no authentication.
- `transports.rest.enabled: false` removes the REST, capabilities, protocols and scenario routes, and `transports.websocket.enabled: false` removes the WebSocket routes. With both off and no metrics, `serve` runs the simulation and its other transports without an HTTP server.
- `docs.openapi` and `docs.asyncapi` remove `/openapi.json` and `/asyncapi.json` when the project sets them to `false`. A project that leaves out `docs.asyncapi` keeps `/asyncapi.json`, as in 1.0, although the flag defaults to `false`.
- `observability.logs` sets the log format of the server. It is `text`, `pretty` with colors, or `json` with one JSON object per line.

## Example {#example}

The following project file sets the runtime, the profile, the MQTT transport, the output file and the contract documents. Its device folder holds the pump device of the sample schemas:

```yaml src=samples/project-schema/dkoi.yaml id=code-project norun="a project file; the command below validates its folder" env="YAML 1.2; dkoi 1.0.0"
```

Validate the project folder:

```command id=code-validate run="uv run --quiet dkoi validate samples/project-schema" env="Bash 5.2; dkoi 1.0.0"
dkoi validate samples/project-schema
```

```output for=code-validate
OK validated 1 device schema(s) (standard, profile=industrial)
requires dkoi 1.3 or later, for these keys:
  telemetry.status.rates in pump.yaml
```
