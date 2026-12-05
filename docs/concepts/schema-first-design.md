---
title: How one schema drives every contract
doc_number: DK1A-04-THEORY-(3)
handbook: DKOI SIMULATOR HANDBOOK
part: THEORY OF OPERATION
section: "4"
subsection: "4.3"
subsystem: SCHEMA-FIRST DESIGN
prefix: DKC
doc_type: theory-of-operation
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
  - title: dkoi architecture
    type: architecture
    number: DK1A-04-ARCH-(1)
    file: architecture.md
  - title: Device schema reference
    type: reference
    number: DK1A-03-REF-(3)
    file: ../reference/device-schema.md
  - title: Generated contract reference
    type: reference
    number: DK1A-03-REF-(13)
    file: ../reference/generated-contracts.md
  - title: Check that the adapter contracts agree
    type: how-to guide
    number: DK1A-02-PROC-(11)
    file: ../how-to/test-adapters.md
---

## Overview {#overview}

Every interface of a dkoi run comes from the same device schemas. The schemas declare the identity of each device, its telemetry fields, its controls, its alarms and its metadata. The loader reads them once, and the engine runs them. The REST API, the WebSocket endpoints, the MQTT transport, the file and webhook outputs and the contract documents all describe the same devices. A developer changes the behavior of a simulation by editing a schema, and does not write simulation code.

## Why one schema {#why}

A simulator built as code ties the device behavior to the code that wires the transports and writes the contracts. Each new interface then needs its own code, and the interfaces can drift apart. A schema gives one place to review. Validation checks it before any run starts.

The schema holds what a device is and does. The engine produces the values, and the transports send them. A change to the schema does not require a change to the engine or the transports.

## How it works {#how}

A device schema is a YAML file. Its telemetry, controls and alarms are maps keyed by name. The reference page of the device schema lists each key. The loader turns the file into typed models, and then the engine creates one device for each model.

The contract documents come from the same models as the live transports. A field in the REST API therefore also appears in the OpenAPI document and the AsyncAPI document.

[](#fig-fanout) shows how the loaded devices feed the live transports and the contract files.

::: figure {#fig-fanout src=../concepts/figures/contract-fanout.svg kind=block}
Live transports and contract files that the loaded device models feed
:::

Validation runs before any of this. [](#fig-validate) shows the branches of the validate command. The command reads a single file as a device file or a folder as a project or as a set of device files. It then checks the project file, the device files and the scenario files, and it exits with code 1 when a check fails.

::: figure {#fig-validate src=../concepts/figures/validation-flow.svg kind=flowchart}
Branches of the validate command, from the target to the exit code
:::

## Protocol agreement {#agreement}

The transports do not keep their own copy of the device state. Each one reads the state that the engine holds after each tick. The REST API, the WebSocket endpoints, the MQTT telemetry and the file and webhook outputs therefore report the same values for the same tick.

The adapter contract check compares the generated contracts with each other. It confirms that every contract names the same devices, telemetry fields and controls, and that the MQTT, WebSocket and REST paths of each control exist. The how-to guide Check that the adapter contracts agree shows how to run it.

## Limits {#limits}

- The schema language accepts any text as a telemetry `type`. The generated contracts map the common types to JSON types, and an unknown type becomes a string.
- A schema change needs a new load. The server does not reload schemas while it runs.
- The contract documents describe the default ports of the server, and not the ports of a running server.
