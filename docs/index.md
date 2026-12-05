---
title: dkoi simulator handbook
doc_number: DK1A-00-INDEX-(0)
handbook: DKOI SIMULATOR HANDBOOK
part: INTRODUCTION
section: "0"
subsection: "0.1"
subsystem: HANDBOOK INDEX
prefix: DKI
doc_type: area-overview
audience: technical
profile: software
mode: standard
basic_date: 2026-11-01
change_date: 2026-11-01
applies_to: dkoi 1.0.0
allow_terms:
  - term: dkoi
    reason: product name
related:
  - title: Install dkoi
    type: how-to guide
    number: DK1A-01-INST-(1)
    file: installation.md
  - title: Run the bundled device fleet
    type: tutorial
    number: DK1A-01-TUT-(2)
    file: quickstart.md
  - title: Build your first simulated device
    type: tutorial
    number: DK1A-01-TUT-(3)
    file: tutorials/first-device.md
  - title: Build a pump station project
    type: tutorial
    number: DK1A-01-TUT-(4)
    file: tutorials/pump-station.md
  - title: Publish telemetry and take controls over MQTT
    type: tutorial
    number: DK1A-01-TUT-(5)
    file: tutorials/mqtt-telemetry.md
  - title: Script a pump failure with assertions
    type: tutorial
    number: DK1A-01-TUT-(6)
    file: tutorials/failure-scenario.md
  - title: Model a device
    type: how-to guide
    number: DK1A-02-PROC-(1)
    file: how-to/model-a-device.md
  - title: Add a telemetry field
    type: how-to guide
    number: DK1A-02-PROC-(2)
    file: how-to/add-telemetry.md
  - title: Add a control
    type: how-to guide
    number: DK1A-02-PROC-(3)
    file: how-to/add-controls.md
  - title: Write a scenario
    type: how-to guide
    number: DK1A-02-PROC-(4)
    file: how-to/write-a-scenario.md
  - title: Run a deterministic simulation
    type: how-to guide
    number: DK1A-02-PROC-(5)
    file: how-to/run-deterministic-simulation.md
  - title: Record and replay telemetry
    type: how-to guide
    number: DK1A-02-PROC-(6)
    file: how-to/record-and-replay.md
  - title: Connect dkoi to an MQTT broker
    type: how-to guide
    number: DK1A-02-PROC-(7)
    file: how-to/use-mqtt.md
  - title: Stream telemetry over WebSocket
    type: how-to guide
    number: DK1A-02-PROC-(8)
    file: how-to/use-websocket.md
  - title: Export the generated contracts
    type: how-to guide
    number: DK1A-02-PROC-(9)
    file: how-to/export-contracts.md
  - title: Freeze generated contracts in snapshots
    type: how-to guide
    number: DK1A-02-PROC-(10)
    file: how-to/snapshots.md
  - title: Check that the adapter contracts agree
    type: how-to guide
    number: DK1A-02-PROC-(11)
    file: how-to/test-adapters.md
  - title: Write a plugin
    type: how-to guide
    number: DK1A-02-PROC-(12)
    file: how-to/write-an-adapter.md
  - title: Troubleshoot dkoi
    type: how-to guide
    number: DK1A-02-PROC-(13)
    file: how-to/troubleshoot.md
  - title: Test with pytest
    type: how-to guide
    number: DK1A-02-PROC-(14)
    file: how-to/test-with-pytest.md
  - title: dkoi command reference
    type: reference
    number: DK1A-03-REF-(1)
    file: reference/cli.md
  - title: Project file reference
    type: reference
    number: DK1A-03-REF-(2)
    file: reference/project-schema.md
  - title: Device schema reference
    type: reference
    number: DK1A-03-REF-(3)
    file: reference/device-schema.md
  - title: Scenario schema reference
    type: reference
    number: DK1A-03-REF-(4)
    file: reference/scenario-schema.md
  - title: Telemetry generator reference
    type: reference
    number: DK1A-03-REF-(5)
    file: reference/telemetry-generators.md
  - title: Control reference
    type: reference
    number: DK1A-03-REF-(6)
    file: reference/controls.md
  - title: Profile reference
    type: reference
    number: DK1A-03-REF-(7)
    file: reference/profiles.md
  - title: Transport adapter reference
    type: reference
    number: DK1A-03-REF-(8)
    file: reference/adapters.md
  - title: REST API reference
    type: reference
    number: DK1A-03-REF-(9)
    file: reference/rest-api.md
  - title: WebSocket API reference
    type: reference
    number: DK1A-03-REF-(10)
    file: reference/websocket-api.md
  - title: MQTT topic reference
    type: reference
    number: DK1A-03-REF-(11)
    file: reference/mqtt-topics.md
  - title: Payload and codec reference
    type: reference
    number: DK1A-03-REF-(12)
    file: reference/payloads.md
  - title: Generated contract reference
    type: reference
    number: DK1A-03-REF-(13)
    file: reference/generated-contracts.md
  - title: Plugin API reference
    type: reference
    number: DK1A-03-REF-(14)
    file: reference/plugin-api.md
  - title: dkoi architecture
    type: explanation
    number: DK1A-04-ARCH-(1)
    file: concepts/architecture.md
  - title: How the tick engine runs
    type: explanation
    number: DK1A-04-THEORY-(2)
    file: concepts/runtime-model.md
  - title: How one schema drives every contract
    type: explanation
    number: DK1A-04-THEORY-(3)
    file: concepts/schema-first-design.md
  - title: How scenarios change a running simulation
    type: explanation
    number: DK1A-04-THEORY-(4)
    file: concepts/scenarios.md
  - title: How dkoi is tested
    type: explanation
    number: DK1A-04-THEORY-(5)
    file: concepts/testing-strategy.md
  - title: What dkoi guarantees
    type: explanation
    number: DK1A-04-THEORY-(6)
    file: concepts/guarantees.md
---

## What the handbook covers {#covers}

This handbook describes dkoi 1.0.0, a simulator that runs industrial IoT devices from YAML schemas. It has four sections, and every page belongs to one of them. The related pages at the end of this page link each page in section order.

[](#tab-sections) lists the sections and who reads each one.

::: table {#tab-sections kind=data}
Handbook sections
| Parameter | Value |
|---|---|
| Section 1, getting started | Installation, a quickstart and four tutorials. Read it first; each tutorial ends with a running simulation |
| Section 2, procedures | One task per page, such as adding a control, writing a scenario or connecting a broker |
| Section 3, reference | Commands, schema fields and generator parameters with defaults and limits, and the REST, WebSocket and MQTT interfaces |
| Section 4, theory of operation | How the engine ticks, how one schema produces every contract, and how scenarios and tests work |
:::

## Where to start {#start}

A new reader installs dkoi with the procedure in section 1.1 and runs the quickstart in section 1.2. The first-device tutorial then builds a device schema from an empty file. A reader who already runs dkoi goes to the procedure for the task, and to section 3 for exact values.

The example device schemas ship in the `schemas` folder of the repository. Every command in sections 1 and 2 runs against them or against a sample file shown on the page.

## How each page is built {#built}

Each page is a tech-docs source file. The documentation build runs every command and sample on the page against dkoi 1.0.0. It compares the real output with the output the page shows, so a page that disagrees with the program fails the build. Numbers in reference tables carry the source line they come from, and the build checks each one.
