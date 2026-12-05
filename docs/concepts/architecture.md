---
title: dkoi architecture
doc_number: DK1A-04-ARCH-(1)
handbook: DKOI SIMULATOR HANDBOOK
part: THEORY OF OPERATION
section: "4"
subsection: "4.1"
subsystem: ARCHITECTURE
prefix: DKC
doc_type: architecture
reader_role: maintainer
profile: software
mode: standard
basic_date: 2026-11-01
change_date: 2026-11-01
applies_to: dkoi 1.0.0
allow_terms:
  - term: dkoi
    reason: product name
  - term: MQTT
    reason: protocol name
  - term: WebSocket
    reason: protocol name
related:
  - title: How the tick engine runs
    type: theory of operation
    number: DK1A-04-THEORY-(2)
    file: runtime-model.md
  - title: How one schema drives every contract
    type: theory of operation
    number: DK1A-04-THEORY-(3)
    file: schema-first-design.md
  - title: How dkoi is tested
    type: theory of operation
    number: DK1A-04-THEORY-(5)
    file: testing-strategy.md
  - title: Transport adapter reference
    type: reference
    number: DK1A-03-REF-(8)
    file: ../reference/adapters.md
---

## Introduction and goals {#goals}

dkoi simulates industrial IoT devices from YAML schemas and publishes their telemetry. The goals are one schema for every interface, repeatable runs with a seed, and interfaces that agree with each other. The product is one Python package with a command line and a server, and a separate web console in `console/` that runs with npm and reads the server.

## Context and scope {#context}

dkoi sits between the developer who writes the schemas and the systems that consume the telemetry. [](#fig-context) shows the external parties. The developer runs the command line. Client applications call the REST API and the WebSocket endpoints. dkoi publishes to an MQTT broker and posts to a webhook receiver, and Prometheus scrapes the metrics endpoint. Contract files go to the contract consumers.

::: figure {#fig-context src=../concepts/figures/system-context.svg kind=c4-context}
dkoi system context, with the external parties and their data
:::

## Solution strategy {#strategy}

The loader builds typed models from the device schemas, and the engine creates one device object for each device. The engine derives every interface from this one loaded set. The REST API, the WebSocket endpoints, the MQTT transport and the file and webhook outputs read the same device objects. The consistency of the interfaces therefore follows from the single source. The concept page on schema-first design explains the consequences.

The simulation runs on a tick loop. Each tick advances every device by one step, and the engine then applies the scenario and the assertions of the run. A seed makes the random values repeatable.

## Building block view {#blocks}

[](#fig-blocks) shows the two runtime containers. The command line and the server both load the schemas through the same engine. The command line writes contract files and runs headless steps. The server runs the tick loop, the REST API, the WebSocket endpoints and the MQTT transport, and it appends the file output and posts the webhook.

::: figure {#fig-blocks src=../concepts/figures/layered-architecture.svg kind=c4-container}
dkoi containers, the command line, the server and the console that reads the server
:::

[](#tab-modules) lists the three Python packages and their responsibility. Since 1.1 they live under the `dkoi` package, in `src/dkoi`.

::: table {#tab-modules kind=data}
Packages and their responsibility
| Parameter | Value |
|---|---|
| `dkoi.core` | The engine; the device model; generators; schema models; validation; profiles; the plugin registry; the contract builders |
| `dkoi.shell` | The command line; the FastAPI application; the REST and WebSocket routes; the MQTT client; the file and webhook adapters; the metrics route |
| `dkoi.serializers` | The payload encoders for `json`; `cbor`; `msgpack`; `protobuf` |
:::

The `dkoi.core` package does not import the `dkoi.shell` package. The shell depends on the core, so the simulation can run without the server.

### Adapter model {#adapters}

Each output of the running simulator is a transport adapter. An adapter has a name, a `start` coroutine, a `stop` coroutine, and a `docs` method that describes its settings. The adapter manager starts the adapters as tasks and stops them in order.

The MQTT client and the Kafka adapter send and receive messages. The file output, the webhook output and the InfluxDB writer only send telemetry. The Modbus TCP server and the OPC UA server answer clients. The REST and WebSocket endpoints are part of the FastAPI application, and they are not adapters.

The transport adapter reference lists the settings for each adapter.
