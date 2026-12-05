---
title: Generated contract reference
doc_number: DK1A-03-REF-(13)
handbook: DKOI SIMULATOR HANDBOOK
part: REFERENCE
section: "3"
subsection: "3.13"
subsystem: GENERATED CONTRACTS
prefix: DKR
doc_type: systems-data
profile: software
mode: standard
basic_date: 2026-11-01
change_date: 2026-11-01
applies_to: dkoi 1.0.0
allow_terms:
  - term: dkoi
    reason: product name
  - term: OpenAPI
    reason: specification name
  - term: AsyncAPI
    reason: specification name
related:
  - title: dkoi command reference
    type: reference
    number: DK1A-03-REF-(1)
    file: cli.md
  - title: Export the generated contracts
    type: how-to guide
    number: DK1A-02-PROC-(9)
    file: ../how-to/export-contracts.md
  - title: Freeze generated contracts in snapshots
    type: how-to guide
    number: DK1A-02-PROC-(10)
    file: ../how-to/snapshots.md
  - title: REST API reference
    type: reference
    number: DK1A-03-REF-(9)
    file: rest-api.md
  - title: How one schema drives every contract
    type: theory of operation
    number: DK1A-04-THEORY-(3)
    file: ../concepts/schema-first-design.md
---

## Introduction {#intro}

dkoi builds its contracts from the loaded device schemas. The contracts describe the REST API, the MQTT and WebSocket messages, and the maps of the adapters. The contracts describe the schemas that the server or command loaded. A change to a schema file takes effect when the next load reads it. This page lists the contract documents and their content.

## Functional description {#function}

The server serves two contract documents, and the `docs` and `export` commands write them to files. [](#fig-fanout) shows how one schema feeds the live transports and the contract files.

::: figure {#fig-fanout src=../concepts/figures/contract-fanout.svg kind=block}
Live transports and contract files built from the loaded schemas
:::

### OpenAPI document {#openapi}

The OpenAPI document describes the REST routes. Its version is 3.1.0, and its title is `dkoi`. It lists the device routes, the control route, the capabilities and protocol routes, and the scenario routes. The document does not list the WebSocket endpoints, the metrics route, or the AsyncAPI route.

### AsyncAPI document {#asyncapi}

The AsyncAPI document describes the MQTT and WebSocket messages. Its version is 2.6.0. It holds one telemetry channel and one control channel for each device, and it holds the WebSocket event channels.

The control channel lists the device ids and the control names of the loaded project as enumerated values. The document also holds an `x-dkoi` extension. For each device, it lists the kind and the location. It also lists the tags, the telemetry fields, the controls and the alarms.

The server entries of the document list the default ports, 1883 for MQTT and 8000 for WebSocket.

### Contract files {#files}

The `docs` command writes the contracts to one folder. The folder holds these files:

- `openapi.json` and `asyncapi.json`, the two documents above.
- `capabilities.json` and `protocols.json`, the console documents.
- `modbus.csv`, `opcua-nodes.json` and `kafka-topics.json`, the adapter maps.
- `influx-lines.lp`, a sample of the telemetry in InfluxDB line protocol. It is not a contract. It holds the values of one tick, which change from run to run.
- `README.md`, an index of the devices and scenarios.

The `export` command prints one of these contracts to standard output. The command reference lists the subcommands.

Since 1.6, `export` also prints two standard documents that are not in the folder. `nodeset2` prints the OPC UA node map as NodeSet2 XML. `wot-td` prints a W3C WoT Thing Description 1.1 for each device.

## Performance and design data {#data}

[](#tab-data) lists the properties of the contract documents.

::: table {#tab-data kind=data}
Contract properties
| Parameter | Value |
|---|---|
| OpenAPI version | 3.1.0 |
| AsyncAPI version | 2.6.0 |
| Served by the running server | `/openapi.json` and `/asyncapi.json` |
| Written by `docs` | `openapi.json`, `asyncapi.json` and the other files of the folder |
| Depends on | The loaded device schemas and the scenario files |
| Authentication | None |
:::
