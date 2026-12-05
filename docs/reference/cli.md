---
title: dkoi command reference
doc_number: DK1A-03-REF-(1)
handbook: DKOI SIMULATOR HANDBOOK
part: REFERENCE
section: "3"
subsection: "3.1"
subsystem: COMMAND LINE INTERFACE
prefix: DKR
doc_type: cli-reference
profile: software
mode: standard
basic_date: 2026-11-01
change_date: 2026-11-01
applies_to: dkoi 1.0.0
allow_terms:
  - term: dkoi
    reason: product name
related:
  - title: Run a deterministic simulation
    type: how-to guide
    number: DK1A-02-PROC-(5)
    file: ../how-to/run-deterministic-simulation.md
  - title: Export the generated contracts
    type: how-to guide
    number: DK1A-02-PROC-(9)
    file: ../how-to/export-contracts.md
  - title: Check that the adapter contracts agree
    type: how-to guide
    number: DK1A-02-PROC-(11)
    file: ../how-to/test-adapters.md
  - title: Project file reference
    type: reference
    number: DK1A-03-REF-(2)
    file: project-schema.md
---

## Synopsis {#synopsis}

The `dkoi` command runs the simulator and its tools. Each invocation takes global options, one command, and the arguments of that command.

The usage line is `dkoi [OPTIONS] COMMAND [ARGS]...`. Replace `COMMAND` with one of the commands in [](#commands).

[](#tab-global) lists the global options. Each command also accepts `--help`, which prints the options of that command.

::: table {#tab-global kind=options}
Global options
| Option | Argument | Default | Description |
|---|---|---|---|
| `--version`, `-V` | none | none | Print the version and exit. |
| `--help` | none | none | Print the help of the command and exit. |
:::

## Targets {#targets}

Most commands take a `TARGET` argument. A target is one of the following:

- A project file named `dkoi.yaml`, `dkoi.yml`, `project.yaml` or `project.yml`.
- A directory that holds one of those project files.
- A directory of device schema files, each a `*.yaml` file.

A target that does not exist stops the command with exit code 2 and prints `Invalid value for 'TARGET'`.

## Commands {#commands}

The `dkoi` command has the following commands:

- `serve`, which runs the simulator and its HTTP API.
- `init`, which creates a new project. Since 1.6.
- `validate`, which checks the target without running it.
- `diff`, which classifies contract changes as breaking or additive. Since 1.5.
- `test`, which runs scenarios to their last assertion and writes reports. Since 1.4.
- `step`, which runs a headless simulation for a set of ticks.
- `snapshot`, which writes and checks contract snapshots.
- `docs`, which writes the generated contracts to a directory.
- `test-adapters`, which checks that the generated contracts agree.
- `export`, which prints one generated contract.
- `import`, which writes device schemas from other formats. Since 1.6.
- `record` and `fit`, which capture MQTT traffic and fit a device to it. Since 1.6.
- `examples`, which prints where the bundled examples are. Since 1.4.
- `plugins`, `profiles`, `version` and `completion`, which list or print information.

### serve

`serve` loads the target, starts the simulation, and runs the HTTP API until the process receives an interrupt. The HTTP server listens on all network interfaces, on port 8000 by default.

The usage line is `dkoi serve TARGET [OPTIONS]`. [](#targets) defines the `TARGET` argument.

[](#tab-serve) lists the options of `serve`.

::: table {#tab-serve kind=options}
Options of serve
| Option | Argument | Default | Description |
|---|---|---|---|
| `--port` | `INTEGER` | project `transports.rest.port`, or `8000` | HTTP listen port. |
| `--host` | `TEXT` | project `transports.rest.host`, or `0.0.0.0` | Since 1.1. HTTP listen address. Use `127.0.0.1` to keep the server on this machine. |
| `--mqtt` | `TEXT` | none | MQTT broker URL or `host:port`. Enables the MQTT transport and takes precedence over `--mqtt-host`. |
| `--mqtt-host` | `TEXT` | none | MQTT broker host name. Enables the MQTT transport. |
| `--mqtt-port` | `INTEGER` | `1883` | MQTT broker port, used with `--mqtt-host`. |
| `--mqtt-topic-prefix` | `TEXT` | project value, or `dkoi` | MQTT topic prefix for telemetry and controls. |
| `--mqtt-telemetry-topic` | `TEXT` | project value, or `{prefix}/{device}/telemetry` | MQTT telemetry topic template. The project file reference lists the variables. |
| `--mqtt-qos` | `INTEGER` from 0 to 2 | project value, or 0 | MQTT QoS for publish and subscribe. |
| `--mqtt-retain`, `--no-mqtt-retain` | flag | project value, or off | Retain MQTT telemetry messages. |
| `--mqtt-ca` | `PATH` | project value, or the system CAs | Since 1.1. CA certificate file that verifies an `mqtts://` broker. |
| `--mqtt-cert` | `PATH` | project value, or none | Since 1.1. Client certificate file for an `mqtts://` broker. |
| `--mqtt-key` | `PATH` | project value, or none | Since 1.1. Private key of `--mqtt-cert`, when the certificate file does not hold it. |
| `--mqtt-insecure` | flag | off | Since 1.1. Skips the broker certificate check of an `mqtts://` URL. For test brokers only. |
| `--fmt` | `json`, `cbor`, `msgpack` or `protobuf` | project value, or `json` | Serialization format for MQTT payloads. |
| `--fail-fast`, `--no-fail-fast` | flag | project `runtime.fail_fast`, or off | Since 1.2. Exits with status 1 and the error of each transport that is not up within `--startup-timeout`. |
| `--startup-timeout` | `FLOAT` | project `runtime.startup_timeout`, or 10 | Since 1.2. Seconds that `--fail-fast` waits. |
| `--scale` | `INTEGER` | project value, or 1 for a directory | Device replication factor. |
| `--seed` | `INTEGER` | none | Seed of the simulation random stream. |
| `--tick` | `TEXT` | project value, or `1s` | Simulation tick interval, such as `250ms`, `1s`, `2m` or `1h`. |
| `--file-output` | `PATH` | none | Write telemetry to a JSON Lines file. |
| `--webhook` | `TEXT` | none | POST each telemetry event as JSON to this URL. |
| `--metrics` | flag | off | Expose Prometheus metrics at `/metrics`. |
| `--modbus-port` | `INTEGER` | project value, or off | Serve the Modbus register map over Modbus TCP on this port. It listens on all interfaces, or on the address that `--modbus-host` sets. |
| `--modbus-host` | `TEXT` | `transports.modbus.host`, or `0.0.0.0` with `--modbus-port` | Since 1.4. Address of the Modbus server. 1.3 kept the project's host with `--modbus-port`, against these docs. |
| `--kafka-bootstrap` | `TEXT` | project value, or off | Send telemetry to Kafka at `HOST:PORT`, and read control records. Needs the `kafka` extra. |
| `--influx-url` | `TEXT` | project value, or off | Write telemetry as line protocol to this InfluxDB write URL. The token comes from `INFLUX_TOKEN`. |
| `--opcua-endpoint` | `TEXT` | project value, or off | Serve the OPC UA node map at this endpoint, such as `opc.tcp://0.0.0.0:4840`. Needs the `opcua` extra. |
:::

Start the server on port 8080 with a fixed seed:

```command placeholders="TARGET" norun="starts a server that runs until it is stopped" env="Bash 5.2; dkoi 1.0.0"
dkoi serve TARGET --port 8080 --seed 42
```

Replace `TARGET` with a target, as described in [](#targets).

The next command starts a server on a free port, requests the device list, and stops the server:

```command id=code-serve run="bash ../samples/with-server.sh ../../schemas -- bash -c 'curl -s -o /dev/null -w \"%{http_code}\\n\" $DKOI_URL/devices'" env="Bash 5.2; dkoi 1.0.0"
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8000/devices
```

The server answers with status 200 when it is running:

```output for=code-serve
200
```

### init

Since 1.6, `dkoi init [FOLDER] [--name NAME] [--force]` creates a project. It writes `dkoi.yaml`, a pump in `devices/pump_01.yaml` and a scenario in `scenarios/overpressure.yaml`. It also writes a CI workflow in `.github/workflows/dkoi.yml` that runs the dkoi GitHub Action. The project turns on four settings that 1.x keeps opt-in for existing projects. These are a REST server on `127.0.0.1`, `validation: strict`, per-device Modbus units and MQTT `status`.

The new project passes `dkoi validate` and `dkoi test`. It refuses to overwrite a file without `--force`.

### validate

`validate` checks the target and its device schemas without starting the simulation. It prints one line per problem, as `FILE:LINE:COLUMN:FIELD: MESSAGE`, and exits with code 1 when it finds a problem. Line and column are new in 1.6. Since 1.6 it also reads a `.yml` file that declares `schema: dkoi.device/v1` or `dkoi.scenario/v1`, and two files with the same name, such as `pump.yaml` and `pump.yml`, are an error.

The usage line is `dkoi validate TARGET [OPTIONS]`.

[](#tab-validate) lists the options of `validate`.

::: table {#tab-validate kind=options}
Options of validate
| Option | Argument | Default | Description |
|---|---|---|---|
| `--strict` | flag | off | Fails on warnings as well as errors. A warning is about a file that still runs. [](#tab-warnings) lists the warnings. The project key `validation: strict` does the same. |
| `--profile` | `TEXT` | the active profile of the project, or `none` | Since 1.2. Validates the project with this profile in place of `profiles.active`. An unknown name is an error. |
| `--format` | `text` or `github` | `text` | Since 1.6. `github` also prints each problem as a GitHub Actions annotation, `::error file=F,line=L,col=C::...`, so a pull request shows it on its line. |
:::

::: table {#tab-warnings kind=data}
Warnings of validate
| Parameter | Value |
|---|---|
| Scenario time | A step or assertion time between two ticks |
| Sine frequency | A sine faster than half the tick rate |
| Write target | A control target that the generator cannot change |
| Unreachable state | A state of a state machine that nothing reaches |
| Ordering alarm | An ordering alarm on a field that is not a number |
| Late step | A scenario step after the last assertion |
| Deprecated key | A key that a later key replaces, with the key to use instead |
:::

Validate the sample schemas in the `schemas` folder of the dkoi source tree:

```command id=code-validate run="uv run --quiet dkoi validate ../../schemas" env="Bash 5.2; dkoi 1.0.0"
uv run dkoi validate schemas
```

```output for=code-validate
OK validated 6 device schema(s) (standard, profile=none)
```

Since 1.3, `validate` prints the oldest release that reads the files when they set a key that a release after 1.0 added. It also prints up to three of the keys from that release. The sample device in `samples/cli-versions` uses `bindings.modbus` and `sigma`, two keys of 1.3:

```command id=code-versions run="uv run --quiet dkoi validate samples/cli-versions" env="Bash 5.2; dkoi 1.6.0"
dkoi validate samples/cli-versions
```

```output for=code-versions
OK validated 1 device schema(s) (standard, profile=none)
requires dkoi 1.3 or later, for these keys:
  telemetry.flow.bindings in pump.yaml
  telemetry.flow.sigma in pump.yaml
```


An older install rejects a project or scenario file with a key it does not know, and ignores an unknown key in a telemetry field or a control. The reference tables mark each such key with "Since 1.x". A deprecated key prints a warning that names what to use instead; it keeps working through 1.x.

### diff

Since 1.5, `diff` compares the contracts of a target with a base and classifies each change. The usage line is `dkoi diff TARGET --base BASE [--fail-on breaking] [--format markdown|json]`. BASE is a folder, or a git ref such as `main` or `v1.4.0` in the git history of TARGET. [](#tab-diff) lists what `diff` calls breaking. `diff` reads a git ref with its own `dkoi.lock.yaml`, and writes no lockfile.

::: table {#tab-diff kind=data}
What diff calls breaking
| Parameter | Value |
|---|---|
| Modbus | A removed register, or a register with a new unit, table, address or type. A change of word order, scale or offset is also breaking. A new register is additive. |
| OPC UA | A removed node, or a node with a new NodeId or DataType. A new node is additive. |
| Payload | A device or field that the MQTT, Kafka and REST telemetry payloads no longer carry, or a field with a new type. A new device or field is additive. |
| Topics | An MQTT or Kafka topic that moves or disappears. |
:::

With `--fail-on breaking`, the command exits with code 1 when it finds a breaking change, so a CI job can block it. A field renamed from `pressure` to `pressure_bar` is breaking in all three contracts; a field added to a project with a lockfile is additive only.

```command id=code-diff norun="needs a git history" env="Bash 5.2; dkoi 1.5"
dkoi diff devices --base main --fail-on breaking
```

For the REST paths and parameters, run a dedicated OpenAPI tool, such as oasdiff, on the output of `dkoi export openapi` for the two versions.

### test

Since 1.4, `test` runs each scenario of a project to its last assertion and reports one result per scenario. The usage line is `dkoi test TARGET [OPTIONS]`. [](#tab-test) lists the options.

::: table {#tab-test kind=options}
Options of test
| Option | Argument | Default | Description |
|---|---|---|---|
| `--scenario` | `TEXT` | every scenario | Scenario to run. Repeat the option for more. |
| `--seed` | `INTEGER` | the scenario's seed, the project's, or a new one | Seed of every run. The report prints the seed of each run, so you can run a failure again with it. |
| `--junit` | `FILE` | none | Write a JUnit XML report: one test case per scenario, with a `failure` element that holds each failed check. |
| `--json` | `FILE` | none | Write the results as JSON. |
| `--failures` | `DIR` | `.dkoi/failures` | Folder of the failure traces. |
| `--seeds` | `RANGE` | none | Since 1.6. Run each scenario once per seed, such as `1..20` or `1..5,9`, and report each assertion whose outcome depends on the seed. It does not go with `--seed`. |
:::

Each failed scenario writes a trace, `trace.jsonl`, in the folder `DIR/SCENARIO`. The trace holds one JSON line per tick, from 50 ticks before the first failing tick to 50 ticks after it, with the published state of every device. The command exits with code 1 when a scenario fails, and with code 2 for an unknown scenario.

```command id=code-test placeholders="PROJECT" norun="needs a project with scenarios; tests/test_dkoi_test.py runs it" env="Bash 5.2; dkoi 1.4"
dkoi test PROJECT --junit build/dkoi-junit.xml
```

Replace `PROJECT` with the folder of a project that has scenarios.

With `--seeds`, the command runs each scenario under every seed and then checks each assertion across the runs. An assertion that passes under some seeds and fails under others depends on the seed. The command prints it with the seeds under which it fails, and exits with code 1. An assertion that fails under every seed is a plain failure. A threshold that sits inside the noise band of a signal is the usual cause.

The JUnit and JSON reports hold one case per scenario and seed, named `SCENARIO[seed=N]`. A scenario that observes the system under test runs in real time, so `--seeds` skips it.

The sample project in `samples/cli-seeds` has a noise signal with mean 50 and an assertion `lt: 50.5`. Run it under seeds 1 to 20:

```command id=code-seeds run="uv run --quiet dkoi test samples/cli-seeds --seeds 1..20" exit=1 env="Bash 5.2; dkoi 1.6.0"
dkoi test samples/cli-seeds --seeds 1..20
```

```output for=code-seeds
FAIL near_noise under 20 seed(s)
  assertion 1: seed-dependent, fails under 6 of 20 seed(s): 1, 7, 9, 10, 18, 19
```

### step

`step` runs a headless simulation for the number of ticks set by `--ticks`. It activates the scenario that `--scenario` names and reports the scenario assertions. It runs without a server and without transports.

The usage line is `dkoi step TARGET [OPTIONS]`.

[](#tab-step) lists the options of `step`.

::: table {#tab-step kind=options}
Options of step
| Option | Argument | Default | Description |
|---|---|---|---|
| `--ticks` | `INTEGER` of 1 or more | `1` | Number of simulation ticks to run. |
| `--scenario` | `TEXT` | none | Scenario to activate before the first tick. |
| `--scale` | `INTEGER` | project value, or 1 for a directory | Device replication factor. |
| `--seed` | `INTEGER` | none | Seed of the simulation random stream. |
| `--save-state` | `FILE` | none | Since 1.6. Write the engine's state after the last tick. |
| `--from-state` | `FILE` | none | Since 1.6. Start from a saved state of the same files. |
| `--tick` | `TEXT` | project value, or `1s` | Simulation tick interval, in the format of `serve`. |
:::

Run three ticks with a fixed seed:

```command id=code-step run="uv run --quiet dkoi step ../../schemas --ticks 3 --seed 42" env="Bash 5.2; dkoi 1.0.0"
uv run dkoi step schemas --ticks 3 --seed 42
```

```output for=code-step
OK ran 3 tick(s), elapsed=3s
```

For each scenario assertion, `step` prints `PASS` or `FAIL`, with the assertion index and the simulated time. A failed assertion, or one that the run did not reach, exits with code 1.

### snapshot

`snapshot` writes the generated contracts of the target to a snapshot directory, with a manifest that records a SHA-256 checksum of each artifact. `snapshot check` compares the current contracts with that manifest.

The usage lines are `dkoi snapshot TARGET [--out PATH]`, `dkoi snapshot check TARGET [--out PATH]` and `dkoi snapshot update TARGET [--out PATH]`. The first writes a snapshot. The second compares the current contracts with the snapshot, and since 1.3 prints a unified diff of at most 50 lines for each changed artifact. The third, new in 1.3, rewrites the snapshot from the current contracts.

[](#tab-snapshot) lists the option of `snapshot`.

::: table {#tab-snapshot kind=options}
Options of snapshot
| Option | Argument | Default | Description |
|---|---|---|---|
| `--out` | `PATH` | `.dkoi/snapshots` | Snapshot directory. |
:::

Write a snapshot and then check it:

```command id=code-snapshot run="uv run --quiet dkoi snapshot ../../schemas --out build/snap > /dev/null && uv run --quiet dkoi snapshot check ../../schemas --out build/snap | grep -oE 'PASS|FAIL' | sort | uniq -c" env="Bash 5.2; dkoi 1.0.0"
dkoi snapshot ../../schemas --out build/snap
dkoi snapshot check ../../schemas --out build/snap
```

```output for=code-snapshot
      7 PASS
```

### docs

`docs` writes the generated contracts to a directory. The directory holds these files:

- `openapi.json`, the REST API contract.
- `asyncapi.json`, the MQTT and WebSocket contract.
- `capabilities.json` and `protocols.json`, the console documents.
- `modbus.csv`, `opcua-nodes.json` and `kafka-topics.json`, the adapter maps.
- `influx-lines.lp`, a sample of one tick's telemetry in InfluxDB line protocol, which is not a contract.
- `README.md`, an index of the devices and scenarios of the target.

The usage line is `dkoi docs TARGET [--out PATH] [--force]`. The `--out` option sets the output directory, which defaults to `docs` in the working directory. Since 1.1, dkoi records the files it writes, with a hash of each, in `.dkoi-docs.json` in that directory. It refuses to overwrite a file that it did not write, or that changed since it wrote it, and then writes nothing; `--force` overwrites such files. A folder that dkoi 1.0 wrote has no record, so its first run under 1.1 needs `--force`, except for the `README.md` index that 1.0 wrote, which dkoi takes over. Write the contracts of the sample schemas to `build/contracts`, which holds the nine contract files and the record:

```command id=code-docs run="rm -rf build/contracts && uv run --quiet dkoi docs ../../schemas --out build/contracts > /dev/null && find build/contracts -type f | wc -l" env="Bash 5.2; dkoi 1.0.0"
dkoi docs schemas --out build/contracts
find build/contracts -type f | wc -l
```

```output for=code-docs
10
```

### test-adapters

`test-adapters` loads the target, builds each adapter contract in memory, and checks that the contracts describe the same devices, telemetry fields and controls. It needs no running simulator and no broker.

Since 1.3, `dkoi test-adapters TARGET --runtime [--ticks N] [--seed S]` also runs the engine for N ticks, 1000 by default. It checks each payload that the transports would send against the schemas of the AsyncAPI contract. The transports are REST, MQTT, Kafka, the WebSocket endpoints and the file output. Each transport and device gets a row with the number of payloads checked, or the first violation.

Since 1.3, `--live [--live-ticks N]` serves Modbus, OPC UA and the configured MQTT broker on local ports. For N ticks, 10 by default, it reads every point with pymodbus, asyncua and aiomqtt clients and compares each value with REST. It needs the `live` extra. The how-to guide Check that the adapter contracts agree describes it.

Each check prints one row with `PASS` or `FAIL`. The command exits with code 1 when any check fails. The command takes only the `TARGET` argument. The how-to guide Check that the adapter contracts agree lists the checks for each contract. Count the results of the sample schemas:

```command id=code-conformance run="uv run --quiet dkoi test-adapters ../../schemas | grep -oE 'PASS|FAIL' | sort | uniq -c" env="Bash 5.2; dkoi 1.0.0"
dkoi test-adapters schemas | grep -oE 'PASS|FAIL' | sort | uniq -c
```

```output for=code-conformance
    115 PASS
```

### export

`export` prints one generated contract to standard output. Redirect the output to a file with `>`. Each subcommand takes a `TARGET` argument.

The usage line is `dkoi export SUBCOMMAND TARGET [OPTIONS]`. Each subcommand prints one contract to standard output.

[](#tab-export) lists the subcommands.

::: table {#tab-export kind=options}
Export subcommands
| Option | Argument | Default | Description |
|---|---|---|---|
| `asyncapi` | none | none | Print the AsyncAPI contract as JSON. |
| `openapi` | none | none | Print the OpenAPI contract as JSON. |
| `capabilities` | none | none | Print the console capabilities document as JSON. |
| `protocols` | none | none | Print the protocol map of each device as JSON. |
| `proto` | none | none | Since 1.6. Print a `.proto` file with one message per device, for the `protobuf-typed` format. A project pins the field numbers in `dkoi.lock.yaml`. |
| `json-schema` | `KIND`: `device`, `scenario` or `project` | none | Since 1.3. Print the JSON Schema of a v1 file. The `jsonschema` folder of the source tree holds the same files. |
| `modbus-map` | `--extended` | off | Print the Modbus register map as CSV. Since 1.3, a map that uses `bindings.modbus` or per-device units adds six columns. They are `unit_id`, `register`, `encoding` and `word_order`, then `scale` and `offset`. The `register` column holds the 0-based address. `--extended` adds the columns to any map. A project writes `dkoi.lock.yaml` on the first run. |
| `kafka-topics` | `--topic-prefix TEXT`, `--payload-format TEXT` | `dkoi`, `json` | Print the Kafka topic map as JSON. |
| `opcua-nodes` | `--namespace TEXT` | `urn:dkoi` | Print the OPC UA node map as JSON. |
| `influx-lines` | `--measurement TEXT` | none | Print a current telemetry snapshot as InfluxDB line protocol. |
| `nodeset2` | `--namespace TEXT` | `urn:dkoi` | Since 1.6. Print the OPC UA node map as NodeSet2 XML, for another OPC UA stack to import. The NodeIds are those that `serve` uses. |
| `wot-td` | `--base-url TEXT` | `http://localhost:8000` | Since 1.6. Print a W3C WoT Thing Description 1.1 for each device, as a JSON list. Each telemetry field becomes a read-only property, and each control an action, with forms on the REST routes. |
:::

An OPC UA stack imports the NodeSet2 file with every variable typed as in the node map. Each Thing Description is valid against the W3C TD 1.1 JSON Schema, and its forms point at the REST routes.

The Modbus map has one row per register. Print the first rows for the sample schemas, without the path and kind columns:

```command id=code-export run="uv run --quiet dkoi export modbus-map ../../schemas | head -3 | cut -d, -f1,2,5,6,7" env="Bash 5.2; dkoi 1.0.0"
dkoi export modbus-map schemas | head -3
```

```output for=code-export
device,name,table,address,data_type
fleet_vehicle_01,battery_soc,input_register,30001,float
fleet_vehicle_01,motor_temperature_c,input_register,30003,float
```

### import

Since 1.6, `import nodeset FILE [--out FOLDER] [--force]` reads an OPC UA NodeSet2 file and writes a v1 device skeleton for each object with variables. Without `--out`, it prints the schemas to standard output as YAML documents. With `--out`, it writes one `ID.yaml` file per device, and it refuses to overwrite a file without `--force`.

The import reads the first namespace of the file. A variable belongs to its nearest ancestor object that is not a folder, and that object becomes a device. Folders above a device become its site, area and line.

Each variable becomes a field with a constant generator that holds its initial value, and a writable variable also becomes a control of the same name that sets the field. The OPC UA data type and the properties of the standard variable types go into `bindings.opcua`. These are the unit and range of an AnalogItemType, the states of a TwoStateDiscreteType and the EnumStrings of a MultiStateDiscreteType. So `dkoi export nodeset2` of the new device has the same variables and data types. The command prints a note for each node it skips, such as a method.

### record and fit

Since 1.6, `record --mqtt TOPIC --duration TIME [--url URL] [--out FILE]` subscribes to the topic filter on the broker, `mqtt://localhost:1883` by default. For the given time it writes each message to a JSON lines file, `recording.jsonl` by default. Repeat `--mqtt` for more filters. Each line holds the receive time `t`, the `topic` and the `payload`, which stays JSON when it is JSON and is text otherwise. The file stays on the machine that runs the command.

`fit RECORDING [--out FOLDER] [--force]` writes a v1 device for each recorded topic. The device id is the topic segment before `/telemetry`, as dkoi publishes it, or else the topic. The interval is the median time between messages, read from the numeric `ts` of the payload, or else from the receive time. Each payload key other than `ts` and `seq` becomes a field, fitted on its own:

- A value that never changes becomes `constant`.
- A number becomes `random_walk` with the recorded range and `sigma` when each value is close to the one before it. `sigma` is the spread of the change per square root of a second. It becomes `noise` with `mean` and `stddev` when the values do not follow each other.
- A boolean becomes `boolean_flap` with its flips per second.
- Text becomes `state_machine` with `rates` per second. The rates are the maximum-likelihood estimates for the exponential holding times that the generator samples.

#### Precision of the fit

The command prints a fit report to standard error, with the number of samples behind each estimate. The fit does not model correlations between fields. The estimates assume one message per change of the source. A field that changes more often than the source sends it gives rates that are too low. From one hour of a known device sampled at 0.1 s, the fit recovers sigma, the noise, the flip rate and every transition rate within 10 %. The precision of a rate grows with the number of transitions in the recording, so a rare transition needs a longer recording.

### plugins

`plugins` lists the extension points and the plugins registered for each one. The list includes the plugins installed in the `dkoi.plugins` entry point group, because every command loads them when it starts.

The usage line is `dkoi plugins`. The command prints a table with box-drawing characters, so the page shows no output for it.

### profiles

`profiles` lists the built-in project profiles and the defaults each one applies. It takes no options.

```command norun="prints a table with box-drawing characters" env="Bash 5.2; dkoi 1.0.0"
dkoi profiles
```

### examples

Since 1.4, the wheel holds the examples. `dkoi examples path` prints the folder of the six example devices, and `dkoi examples path sut` the folder of the reference system-under-test project. In a source checkout, they are the `schemas` and `examples/sut` folders.

```command id=code-examples norun="the path depends on the install" env="Bash 5.2; dkoi 1.4"
dkoi validate "$(dkoi examples path)"
```

### version

`version` prints the installed package version. The same value prints with `dkoi --version`.

```command id=code-version run="uv run --quiet dkoi version" env="Bash 5.2; dkoi 1.0.0"
dkoi version
```

```output for=code-version
1.6.0
```

### completion

`completion` prints a shell completion script for `bash`, `zsh` or `fish`. The default shell is `bash`. The script calls the `dkoi` command on `PATH` to complete each word. Source it from the shell's start-up file, such as `dkoi completion bash > ~/.dkoi-complete.bash` and a line `. ~/.dkoi-complete.bash` in `~/.bashrc`. Before 1.6 the script asked for completions in a form that dkoi did not answer, so it completed nothing.

The usage line is `dkoi completion SHELL`, where `SHELL` is `bash`, `zsh` or `fish`.

## Exit codes {#exit-codes}

Each command exits with one of the codes in [](#tab-exit). A command that stops on an error prints the error to standard error.

::: table {#tab-exit kind=exit-codes}
Exit codes
| Code | Meaning |
|---|---|
| 0 | The command completed and every check passed. |
| 1 | A check failed: `validate` found a problem, `step` found a failed or unreached assertion, `snapshot check` found a difference, or `test-adapters` found a failed check. |
| 2 | The command line is invalid: a target or argument does not exist or has the wrong form, or an option value is out of range. |
:::
