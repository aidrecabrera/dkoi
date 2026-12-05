---
title: Profile reference
doc_number: DK1A-03-REF-(7)
handbook: DKOI SIMULATOR HANDBOOK
part: REFERENCE
section: "3"
subsection: "3.7"
subsystem: PROJECT PROFILES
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
  - title: Project file reference
    type: reference
    number: DK1A-03-REF-(2)
    file: project-schema.md
  - title: dkoi command reference
    type: reference
    number: DK1A-03-REF-(1)
    file: cli.md
---

## Overview {#overview}

A profile is a set of default values for a project file. The project file names one profile in `profiles.active`. dkoi fills in each key that the file leaves out from that profile. A value that the file sets always wins over the profile. dkoi has eight built-in profiles. The `ci` profile is new in 1.2.

## How profiles apply {#apply}

dkoi applies the profile before it reads the rest of the project file. The merge works as follows:

- dkoi merges a nested section, such as `transports.mqtt`, key by key. The file can change one key and keep the others from the profile.
- A key that the file sets replaces the profile value.
- A project file without `profiles` uses the `personal` profile.
- A profile name that dkoi does not have stops the load with the error `unknown profile`.

The validation output reports the active profile after the mode, as in `OK validated 1 device schema(s) (standard, profile=qa)`.

## Profile names {#names}

[](#tab-profile-keys) lists the profile key of the project file and the built-in names.

::: table {#tab-profile-keys kind=config}
Profile keys
| Setting | Type | Default | Range | Description | Source |
|---|---|---|---|---|---|
| `profiles.active` | text | `personal` | A built-in profile name | Profile whose defaults fill in the project file. | ../../src/dkoi/core/schema.py:276 |
| `personal` | profile | `personal` | a built-in name | Profile for everyday use. | ../../src/dkoi/core/profiles.py:6 |
| `ci` | profile | `ci` | a built-in name | Since 1.2. Profile for servers in CI jobs, with a realtime clock, seed 1 and `fail_fast`. | ../../src/dkoi/core/profiles.py:61 |
| `demo` | profile | `demo` | a built-in name | Profile for demonstrations, with metrics, AsyncAPI and pretty logs. | ../../src/dkoi/core/profiles.py:15 |
| `qa` | profile | `qa` | a built-in name | Profile for tests, with a manual clock and a fixed seed. | ../../src/dkoi/core/profiles.py:24 |
| `industrial` | profile | `industrial` | a built-in name | Profile for plant-like setups, with MQTT, OPC UA and Modbus. | ../../src/dkoi/core/profiles.py:34 |
| `load-test` | profile | `load-test` | a built-in name | Profile for load runs, with the REST API, no WebSocket and a realtime clock. Before 1.2 it set a manual clock, which produces no load once the clock applies. | ../../src/dkoi/core/profiles.py:50 |
| `replay` | profile | `replay` | a built-in name | Profile for recorded runs, with a JSON Lines output file. | ../../src/dkoi/core/profiles.py:71 |
| `edge` | profile | `edge` | a built-in name | Profile for edge gateways, with MQTT and the REST API. | ../../src/dkoi/core/profiles.py:82 |
:::

## Profile contents {#contents}

[](#tab-contents) lists the values that each profile sets. A blank cell means that the profile leaves the key at its default in the project file reference.

::: table {#tab-contents kind=data}
Values that each profile sets
| Parameter | Value |
|---|---|
| `personal` | REST and WebSocket on; MQTT off; OpenAPI on; AsyncAPI off; metrics off; text logs |
| `ci` | Realtime clock; seed 1; fail fast; REST and WebSocket on; MQTT off; OpenAPI and AsyncAPI on; metrics on; JSON logs |
| `demo` | REST and WebSocket on; MQTT off; OpenAPI and AsyncAPI on; metrics on; pretty logs |
| `qa` | Manual clock; seed 1; REST and WebSocket on; MQTT off; OpenAPI and AsyncAPI on; metrics on; JSON logs |
| `industrial` | REST and WebSocket on; MQTT on with QoS 1 and the site and line topic template; OPC UA and Modbus on; OpenAPI and AsyncAPI on; metrics on; JSON logs |
| `load-test` | Realtime clock; REST on; WebSocket off; MQTT off; OpenAPI and AsyncAPI on; metrics on; JSON logs |
| `replay` | Manual clock; REST and WebSocket on; MQTT off; JSON Lines file on with metadata; OpenAPI and AsyncAPI on; metrics on; JSON logs |
| `edge` | REST and WebSocket on; MQTT on with QoS 1; OpenAPI and AsyncAPI on; metrics on; JSON logs |
:::

Every profile sets the MQTT payload format to `json`. The `qa` profile also sets the seed to 1.

The capabilities document reports the clock setting only. The project file reference lists the settings that a profile sets without effect in this release.

## Example {#example}

The project below selects the `qa` profile. The validation reports the profile, and the profile supplies the defaults for the transports and observability:

```yaml src=samples/profiles/dkoi.yaml norun="a project file; the command below validates its folder" id=code-profile env="YAML 1.2; dkoi 1.0.0"
```

Validate the folder:

```command id=code-validate run="uv run --quiet dkoi validate samples/profiles" env="Bash 5.2; dkoi 1.0.0"
dkoi validate samples/profiles
```

```output for=code-validate
OK validated 1 device schema(s) (standard, profile=qa)
```

The `dkoi profiles` command prints the same defaults as a table. The table uses box-drawing characters, so this page does not show its output.
