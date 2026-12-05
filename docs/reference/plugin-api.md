---
title: Plugin API reference
doc_number: DK1A-03-REF-(14)
handbook: DKOI SIMULATOR HANDBOOK
part: REFERENCE
section: "3"
subsection: "3.14"
subsystem: PLUGIN API
prefix: DKR
doc_type: api-reference
profile: software
mode: standard
basic_date: 2026-11-01
change_date: 2026-11-01
applies_to: dkoi 1.0.0
allow_terms:
  - term: dkoi
    reason: product name
related:
  - title: Telemetry generator reference
    type: reference
    number: DK1A-03-REF-(5)
    file: telemetry-generators.md
  - title: dkoi command reference
    type: reference
    number: DK1A-03-REF-(1)
    file: cli.md
  - title: Transport adapter reference
    type: reference
    number: DK1A-03-REF-(8)
    file: adapters.md
---

## Overview {#overview}

A plugin adds extensions to dkoi through a registry. The registry holds the names of the extensions in nine kinds. Since 1.5, five of them change what dkoi does. They are `generator`, `transport`, `codec`, `exporter` and `scenario_action`. The loader accepts the other four through 1.x and warns that they have no effect, and `dkoi plugins` marks them so.

A package provides a plugin through the entry point group `dkoi.plugins`. The plugin API version is `DKOI_PLUGIN_API = 1`, in `dkoi.core.plugins`.

## Import path {#imports}

Since 1.1, a plugin imports the names it needs from the module `dkoi.plugins`, such as `from dkoi.plugins import Engine, PluginRegistry, TransportDocs`. That module keeps its names through 1.x, whatever happens to the modules behind it. It holds these names:

- `Device`, `DkoiPlugin`, `Engine` and `Generator`
- `PluginKind`, `PluginRegistry`, `TransportAdapter` and `TransportDocs`
- `default_registry`, `load_entrypoint_plugins`, `plugin_kinds` and `register_generator`

dkoi 1.0 installed its code as the top-level packages `core`, `shell` and `serializers`, so a 1.0 plugin imports `core.plugins` or `core.engine`. Those imports still work in 1.x and return the same objects as the new paths, with a `DeprecationWarning` that names the replacement. The three old packages go away in 2.0.

## Plugin object {#plugin}

A plugin is an object, or a class that the loader instantiates, with the two members of [](#tab-plugin).

::: table {#tab-plugin kind=api-params}
Plugin members
| Parameter | Type | Unit | Range | Default | Description |
|---|---|---|---|---|---|
| `name` | text | none | the name rule of [](#names) | none | Name of the plugin. |
| `register` | method | none | one argument, the registry | none | Adds the extensions of the plugin to the registry. |
:::

## Registry methods {#registry}

The registry has one method for each kind and one generic method. [](#tab-methods) lists the arguments that they take.

::: table {#tab-methods kind=api-params}
Registration arguments
| Parameter | Type | Unit | Range | Default | Description |
|---|---|---|---|---|---|
| `name` | text | none | the name rule of [](#names) | none | Name of the extension. |
| `target` | object | none | any object | none | Class or object of the extension. |
| `replace` | boolean | none | `true` or `false` | `true` | When false, a name that is already registered raises an error. |
:::

Each kind has a method named `register_` followed by the kind, such as `register_generator`. The generic `register` method takes the kind as its first argument.

## Plugin kinds {#kinds}

[](#tab-kinds) lists the kinds and what the simulator does with each one.

::: table {#tab-kinds kind=data}
Plugin kinds
| Parameter | Value |
|---|---|
| `generator` | Used by the device files. A device field whose `generator` names the plugin uses its class. |
| `transport` | Since 1.5, started by `dkoi serve` from the project section `transports.NAME`: dkoi calls the target with the engine and the section's keys, other than `enabled`, and runs the returned adapter with the built-in ones. `enabled: false` skips it. |
| `codec` | Since 1.5, a `format` of the MQTT and Kafka transports. The target is a callable, or has an `encode` method, that takes the payload and returns bytes. |
| `exporter` | Since 1.5, the command `dkoi export NAME TARGET`, and a file of `dkoi snapshot` and `dkoi docs`. The target is a callable, or has an `export` method, that takes the engine and returns text. Its `filename` attribute names the file, `NAME.txt` by default. |
| `scenario_action` | Since 1.5, a timeline step `action: {name: NAME, ...}`. dkoi calls the target, or its `apply` method, with the engine and the other keys at the step's time. |
| `validator`, `profile`, `example_pack`, `storage_backend` | Stored and listed with `(no effect)`. The registration prints a warning. |
:::

A generator class takes its parameters as constructor arguments, and it has a `current` attribute, a `tick` method and a `mutate` method. The telemetry generator reference describes the built-in generators, which follow the same pattern.

## Names {#names}

A name starts with a letter. The rest of the name holds letters, digits, `_`, `.` and `-`. Any other name stops the registration with the error `invalid plugin name`.

## Entry points {#entry}

The loader reads the entry point group `dkoi.plugins`. A package declares its plugin in that group in its package metadata. The loader instantiates the entry point when it is a class, and uses any other object as it is. The loader does not call a function. It then calls the `register` method of the plugin. The loader skips a candidate that does not provide the plugin members, with the warning `does not provide a dkoi plugin`.

Every dkoi command runs the loader when it starts. A generator from an entry point is therefore available to `validate`, `step`, `serve`, `docs` and the `export` commands. Since 1.5, the loader skips a plugin that fails to load or sets an `api_version` above `DKOI_PLUGIN_API`. It prints a warning that names the plugin, and the command goes on. 1.4 stopped every command with the error.

## Example {#example}

The sample script below registers a generator in a separate registry, from an entry point that it creates. It then prints the loaded plugin, the generator names, and the number of kinds with the first one:

```command id=code-plugin run="uv run --quiet python samples/plugin-api/demo_plugin.py" env="Bash 5.2; dkoi 1.0.0"
uv run python demo_plugin.py
```

```output for=code-plugin
['demo']
['half']
9 generator
```
