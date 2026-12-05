# dkoi

<p align="center">
  <img src="assets/icon-mono.png" alt="dkoi logo" width="120">
</p>

<p align="center">
  <a href="https://github.com/aidrecabrera/dkoi/blob/main/pyproject.toml"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/badges/python-dark.svg"><img alt="Python 3.12 or later" src="assets/badges/python-light.svg"></picture></a>
  <a href="https://github.com/aidrecabrera/dkoi/blob/main/pyproject.toml"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/badges/ruff-dark.svg"><img alt="Ruff" src="assets/badges/ruff-light.svg"></picture></a>
  <a href="https://github.com/aidrecabrera/dkoi/blob/main/pyproject.toml"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/badges/mypy-dark.svg"><img alt="Mypy strict" src="assets/badges/mypy-light.svg"></picture></a>
</p>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/overview/dkoi-overview-dark.png">
  <img alt="dkoi overview. dkoi reads the YAML schemas of the devices, the project and the scenarios. It runs each device at a fixed tick. Clients connect to dkoi through the REST API, the WebSocket and Prometheus. dkoi sends data out through MQTT, a webhook and a JSONL file. The dkoi export command writes the contract files." src="assets/overview/dkoi-overview-light.png">
</picture>

dkoi simulates industrial IoT devices from YAML schemas. You describe a device once, and dkoi runs it on a tick engine and serves its telemetry and controls to clients. The same schema produces the contract files that other teams build against, so the API, the topics and the register maps cannot drift apart.

Say the name as "decoy". dkoi 1.0.0 needs Python 3.12 or later.

## Run it

These commands install dkoi from source and start the six example devices in `schemas/`:

```bash
git clone https://github.com/aidrecabrera/dkoi.git
cd dkoi
uv sync --all-extras
uv run dkoi serve schemas
```

The server listens on port 8000. In a second shell, list the devices and read one device:

```bash
curl http://localhost:8000/devices
curl http://localhost:8000/devices/industrial_pump_01/telemetry
```

The first command prints the device IDs:

```json
["fleet_vehicle_01","rooftop_hvac_01","manufacturing_line_01","industrial_pump_01","solar_inverter_01","warehouse_env_01"]
```

The [installation guide](docs/installation.md) covers pip, Docker and shell completion. The [quickstart](docs/quickstart.md) continues from here.

## What dkoi gives you

Each row is one thing dkoi derives from the device schemas:

| Output | How you get it | Reference |
| --- | --- | --- |
| REST API | `dkoi serve`, port 8000 by default | [REST API](docs/reference/rest-api.md) |
| WebSocket streams | `/events` for all devices, `/devices/{id}/stream` for one | [WebSocket API](docs/reference/websocket-api.md) |
| MQTT telemetry and controls | `--mqtt-host` or `--mqtt` on `dkoi serve` | [MQTT topics](docs/reference/mqtt-topics.md) |
| JSONL file | `--file-output telemetry.jsonl` | [Transport adapters](docs/reference/adapters.md) |
| Webhook | `--webhook URL`, one POST per device per tick | [Transport adapters](docs/reference/adapters.md) |
| Prometheus metrics | `--metrics`, served at `/metrics` | [Transport adapters](docs/reference/adapters.md) |
| Modbus TCP server | `--modbus-port 5020`, the addresses of the Modbus map | [Transport adapters](docs/reference/adapters.md#modbus) |
| OPC UA server | `--opcua-endpoint opc.tcp://0.0.0.0:4840`, the nodes of the OPC UA map. Needs the `opcua` extra. | [Transport adapters](docs/reference/adapters.md#opcua) |
| Kafka records | `--kafka-bootstrap localhost:9092`, the topics of the Kafka map, controls included. Needs the `kafka` extra. | [Transport adapters](docs/reference/adapters.md#kafka) |
| InfluxDB lines | `--influx-url URL`, with the token in `INFLUX_TOKEN` | [Transport adapters](docs/reference/adapters.md#influx) |
| OpenAPI 3.1 and AsyncAPI 2.6 | `dkoi export openapi`, `dkoi export asyncapi` | [Generated contracts](docs/reference/generated-contracts.md) |
| OPC UA, Modbus and Kafka maps | `dkoi export opcua-nodes`, `modbus-map`, `kafka-topics`; `influx-lines` prints a sample, not a contract | [Generated contracts](docs/reference/generated-contracts.md) |

## Use cases

These three examples use the pump schema and the project from the sections below. Each output comes from a real run of dkoi 1.0.0.

### Test an MQTT consumer without hardware

dkoi takes the place of the plant equipment. Start it with a broker address:

```bash
uv run dkoi serve devices --seed 42 --mqtt-host localhost
```

dkoi publishes the telemetry of the pump each second. Your ingest service receives it through its subscription, and a control write goes back through the broker:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/diagrams/usecase-mqtt-dark.svg">
  <img alt="Four MQTT messages in time order. dkoi publishes telemetry each second to dkoi/pump_01/telemetry. The broker delivers it to the ingest service through dkoi/+/telemetry. The ingest service publishes a control write to dkoi/pump_01/controls/set_pressure/set. The broker delivers it to dkoi through dkoi/+/controls/+/set, and dkoi moves the target to the new value at 0.2 bar/s." src="assets/diagrams/usecase-mqtt-light.svg">
</picture>

Each telemetry message holds a timestamp and the fields of the device:

```json
{
  "ts": 1793558253.1207128,
  "pressure": 4.5055770719383155,
  "vibration": 0.8004524500836124,
  "running": true,
  "motor_load": 61.60090490016722
}
```

This command sends the control write of the sequence:

```bash
mosquitto_pub -t dkoi/pump_01/controls/set_pressure/set -m '{"value": 8.5}'
```

### Prove a fault scenario in CI

A scenario makes a fault into a test that gives the same result on each run. The `overpressure` scenario of [Projects and scenarios](#projects-and-scenarios) moves the pump target from 4.5 bar to 9.5 bar, and its assertion checks the value at 25 s:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/diagrams/usecase-scenario-dark.svg">
  <img alt="Line chart of the pump target pressure. The target is 4.5 bar until 5 s, increases in a straight line to 9.5 bar at 25 s, and stays at 9.5 bar until 30 s. The assertion checks the target at 25 s." src="assets/diagrams/usecase-scenario-light.svg">
</picture>

`dkoi step` runs the scenario without a server:

```bash
uv run dkoi step . --ticks 30
```

```text
PASS overpressure assertion 0 at 25s
OK ran 30 tick(s), elapsed=30s
```

When the assertion expects 9.0, the step prints the difference and exits with status 1, so the CI job fails:

```text
FAIL overpressure assertion 0 at 25s
  pump_01.pressure.target: expected 9.0, got 9.5
```

### Catch contract drift in a pull request

If a pull request changes the name of a field, each client that reads the field stops working. Keep a snapshot of the contracts in the repository:

```bash
uv run dkoi snapshot devices --out .dkoi/snapshots
```

The CI job compares the contracts with the snapshot. After a change of `pressure` to `pressure_bar`, five contracts change and the check exits with status 1:

```bash
uv run dkoi snapshot check devices --out .dkoi/snapshots
```

Five of the seven contracts change, so the check fails:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/diagrams/contract-drift-dark.svg">
  <img alt="After pressure changes to pressure_bar, snapshot check fails five contract files. It passes capabilities.json and openapi.json. It then exits with status 1." src="assets/diagrams/contract-drift-light.svg">
</picture>

## How it works

dkoi loads the device schemas, applies the defaults of the active profile and the project file, and builds one engine. On each tick the engine advances every signal generator, evaluates formulas and alarms, and applies due scenario steps. Each transport runs its own loop and reads the current device state on its own interval.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/diagrams/system-context-dark.svg">
  <img alt="A developer runs dkoi. Client applications request data over REST and WebSocket. dkoi publishes to an MQTT broker and posts to a webhook receiver. Prometheus scrapes the metrics. Contract consumers build against the exported files." src="assets/diagrams/system-context-light.svg">
</picture>

### Repeatable runs

With a seed, two `dkoi step` runs with the same schemas, scenario and number of ticks produce the same values. Scenario assertions in CI depend on that.<!-- claim: tests/test_engine.py::test_project_runtime_seed_makes_ticks_repeatable --> Since 1.2, each field draws from its own random stream. The seed, the device id and the field name key the stream, so a field added to one device leaves the values of every other field as they were.<!-- claim: tests/test_streams.py::test_an_unrelated_edit_keeps_the_values --> Scenario times count whole ticks from the start of the scenario.<!-- claim: tests/test_ticks.py::test_scenario_time_counts_from_activation -->

Two limits apply in 1.x. The `ts` field holds the wall-clock time of the tick, so it differs between runs. Under `dkoi serve`, each transport samples the state on its own timer, so two served streams do not match message for message. The [architecture description](docs/concepts/architecture.md) and the [tick engine page](docs/concepts/runtime-model.md) explain the parts.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/diagrams/layered-architecture-dark.svg">
  <img alt="The command line and the server load the schemas. The command line writes the contract files. The web console, a separate SvelteKit app, reads the server over REST and WebSocket. The server publishes to the MQTT broker, posts to the webhook receiver and appends to a telemetry file." src="assets/diagrams/layered-architecture-light.svg">
</picture>

### How alarms, the clock and scenarios change state

Each chart shows the normal path of one part. A checked model of each part sits behind its chart.

An alarm goes off only after its on delay. A latched alarm stays up until you acknowledge it:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/diagrams/alarm-states-dark.svg">
  <img alt="A latched alarm starts quiet. A value that goes too high starts the on delay. When the delay ends, the alarm goes off and waits for you to acknowledge it. When the value comes back in range, the off delay runs. After the delay and your acknowledgment, the alarm goes quiet." src="assets/diagrams/alarm-states-light.svg">
</picture>

The realtime clock runs until you pause it. The manual clock moves only when you advance it:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/diagrams/clock-states-dark.svg">
  <img alt="Two clocks. The realtime clock goes from running to paused when you pause, and back when you resume. No tick runs after pause answers. The manual clock waits until you advance it. The ticks then run, and it waits again." src="assets/diagrams/clock-states-light.svg">
</picture>

A scenario runs its steps and checks until you reset it. A reset puts every device back:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/diagrams/scenario-states-dark.svg">
  <img alt="One scenario run. With no scenario, you start one and it runs. Each check passes or fails. A failed check has a trace ready. You can reset from any state, and every device goes back to its values from the start." src="assets/diagrams/scenario-states-light.svg">
</picture>

### How devices and connections change state

A dropout makes a device lost. A fault makes its values or messages wrong on purpose:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/diagrams/dropout-states-dark.svg">
  <img alt="A device that answers. A dropout makes it lost until the dropout ends. While lost, REST answers 503, the streams send nothing, and the values hold still. A fault that you start stays active until it ends." src="assets/diagrams/dropout-states-light.svg">
</picture>

An MQTT connection that fails waits and tries again:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/diagrams/transport-states-dark.svg">
  <img alt="One MQTT connection. dkoi connects to the broker. If the connect fails or the broker drops the connection, dkoi waits and tries again. While it waits, the health endpoint says degraded. You can stop serve from any state." src="assets/diagrams/transport-states-light.svg">
</picture>

The Sparkplug B edge node sends its birth messages before any data:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/diagrams/sparkplug-states-dark.svg">
  <img alt="The Sparkplug B edge node. It connects, sends its birth messages and goes online. When the host asks for a rebirth, it sends the births again. If the connect fails or the broker drops the connection, it waits and tries again. Online, data goes out when a value changes." src="assets/diagrams/sparkplug-states-light.svg">
</picture>

## Describe a device

A device schema is a YAML file with `schema: dkoi.device/v1`. It has six parts. This short schema shows each part once and is valid as it is:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/diagrams/device-dissection-dark.svg">
  <img alt="A short pump schema with one bracket for each part. Identity says what the device is and how often it updates. Metadata holds extra facts that the API returns. Tags label the device. Telemetry holds the values dkoi sends, and controls hold the values a client can write. Alarms hold the conditions dkoi checks on each tick." src="assets/diagrams/device-dissection-light.svg">
</picture>

A full schema has more fields in each part. This pump has four telemetry fields, one control and one alarm:

```yaml
schema: dkoi.device/v1
id: pump_01
kind: pump
site: plant_a
area: utilities
line: water_loop
interval: 1s

metadata:
  manufacturer: faker:company
  serial: faker:ean13
  criticality: high

tags:
  - pump
  - rotating-equipment

telemetry:
  pressure:
    type: float
    unit: bar
    generator: target_walk
    min: 0
    max: 10
    speed: 0.2
    initial: 4.5

  vibration:
    type: float
    unit: mm_s
    generator: sine_wave
    amplitude: 0.8
    frequency: 0.2
    noise: 0.05

  running:
    type: bool
    generator: boolean_flap
    initial: true

  motor_load:
    type: float
    unit: percent
    generator: formula
    expression: base_load + vibration * 2 + running_bonus
    inputs:
      base_load: 40
      vibration: $.vibration
      running_bonus: 20 if $.running else 0

controls:
  set_pressure:
    type: float
    target: pressure.target
    min: 0
    max: 10

alarms:
  high_pressure:
    condition: pressure > 9
    severity: warning
```

In the pump, the parts connect like this:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/diagrams/device-anatomy-dark.svg">
  <img alt="The set_pressure control sets the target of the pressure field. Each tick, dkoi checks pressure and raises the high_pressure alarm when it is more than 9. The motor_load formula reads the vibration and running fields. Each field names its generator." src="assets/diagrams/device-anatomy-light.svg">
</picture>

Check a schema before you serve it:

```bash
uv run dkoi validate path/to/devices
```

The [device schema reference](docs/reference/device-schema.md) lists every field. The [modelling guide](docs/how-to/model-a-device.md) walks through a new device.

## Signal generators

dkoi 1.0.0 has 16 built-in generators. Each telemetry field names one with `generator:`:

| Generator | Output | Required parameters |
| --- | --- | --- |
| `constant` | A fixed value | `value` |
| `counter` | A value that grows by `step` per second of simulated time | none |
| `random_walk` | A bounded random walk | `min`, `max`, `step` |
| `target_walk` | A walk toward a setpoint that a control can change | `min`, `max`, `speed` |
| `sine_wave` | A sine wave with optional noise | `amplitude`, `frequency` |
| `sawtooth` | A linear ramp from `min` to `max` that restarts each `period` | none |
| `square_wave` | Alternates between `low` and `high` | none |
| `noise` | Gaussian noise with `mean` and `stddev` | none |
| `boolean_flap` | A boolean that flips with `probability` per second | none |
| `spike` | A base value with random spikes | none |
| `dropout` | A normal value with random gaps | none |
| `schedule` | Values at fixed times from the start of the run | `events` |
| `state_machine` | Named states with transition probabilities | `states`, `transitions` |
| `formula` | An expression over other fields | `expression` |
| `replay_csv` | Values from one column of a CSV file | `path`, `field` |
| `replay_jsonl` | Values from one field of a JSONL file | `path`, `field` |

The [generator reference](docs/reference/telemetry-generators.md) gives every parameter with its default.

### What each generator sends

The plots show the values of each generator for 60 ticks of 1 s. Each plot has the name of a real signal with the same shape. The real signal comes from a common maker part, such as an Arduino, ESP32 or STM32 board, or from industrial equipment.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/diagrams/signal-generators-1-dark.svg">
  <img src="assets/diagrams/signal-generators-1-light.svg" alt="Plots of the first eight generators, each with the name of a real signal and its settings">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/diagrams/signal-generators-2-dark.svg">
  <img src="assets/diagrams/signal-generators-2-light.svg" alt="Plots of the last eight generators, each with the name of a real signal and its settings">
</picture>

dkoi made the values in the plots. The script `docs/tools/signal_traces.py` runs one device with all 16 generators and the seed 42. At 10 s, a control write sets the room temperature setpoint to 22. The test `tests/test_signal_traces.py` runs the device again and compares the values. The test fails when a generator sends different values.

Two plots use a slow time scale. Mains voltage changes at 50 Hz or 60 Hz, and an Arduino PWM pin changes at about 490 Hz. The plots show the same shapes at 0.05 Hz.

### Real signals and sources

Each generator has an industrial example and, where one exists, an example from a common maker part. The sources describe the real signal or the model of the generator.

#### Fixed values, counters and walks

- `constant`
  - Maker example. The 3.3 V supply of an [ESP32 Feather V2](https://www.adafruit.com/product/5400).
  - Industrial example. The 230 V nominal supply voltage.
  - Source. [IEC 60038:2009](https://webstore.iec.ch/publication/153).
- `counter`
  - Maker example. The energy register of a PZEM-004T meter module, in steps of 1 Wh.
  - Industrial example. The kWh register of an electricity meter.
  - Source. [PZEM-004T V3.0 manual](https://narodmon.com/img/sens/PZEM-004Tv3.pdf); [IEC 62053-21:2020](https://webstore.iec.ch/en/publication/28660).
- `random_walk`
  - Maker example. A tank level from an [HC-SR04](https://www.adafruit.com/product/3942) distance sensor.
  - Industrial example. The level of a process tank.
  - Source. K. Pearson, [The problem of the random walk](https://doi.org/10.1038/072294b0), Nature 72, 294 (1905).
- `target_walk`
  - Maker example. A [DS18B20](https://www.adafruit.com/product/374) temperature with a heater on a relay.
  - Industrial example. A room temperature that moves to a controller setpoint.
  - Source. [DS18B20 data sheet](https://www.analog.com/products/DS18B20); K. J. Åström and R. M. Murray, Feedback Systems, Princeton University Press, 2021.

#### Repeating signals

- `sine_wave`
  - Maker example. The cosine output of the [ESP32 DAC](https://docs.espressif.com/projects/esp-idf/en/stable/esp32/api-reference/peripherals/dac.html).
  - Industrial example. Mains voltage at 230 V RMS, with a peak of 325 V.
  - Source. [IEC 60038:2009](https://webstore.iec.ch/publication/153).
- `sawtooth`
  - Maker example. The timer counter of an [STM32 Feather](https://www.adafruit.com/product/4382) in upcounting mode.
  - Industrial example. The horizontal sweep of an analog oscilloscope.
  - Source. [STM32F405 reference manual RM0090](https://www.st.com/resource/en/reference_manual/dm00031020.pdf); Tektronix, [XYZs of Oscilloscopes](https://web.mst.edu/cottrell/me240/resources/Inst_manuals/XYZ's%20of%20oscilloscopes_2.pdf), 2001.
- `square_wave`
  - Maker example. An Arduino PWM pin with a duty cycle of 25 %.
  - Industrial example. A square wave that turns on and off at regular intervals.
  - Source. [Arduino analogWrite reference](https://reference.arduino.cc/reference/en/language/functions/analog-io/analogwrite/); Tektronix, [XYZs of Oscilloscopes](https://web.mst.edu/cottrell/me240/resources/Inst_manuals/XYZ's%20of%20oscilloscopes_2.pdf), 2001.

#### Random signals

- `noise`
  - Maker example. A raw reading of the ESP32 ADC.
  - Industrial example. The thermal noise of a resistor.
  - Source. [ESP-IDF ADC calibration](https://docs.espressif.com/projects/esp-idf/en/stable/esp32/api-reference/peripherals/adc_calibration.html); J. B. Johnson, [Phys. Rev. 32, 97](https://doi.org/10.1103/PhysRev.32.97) (1928); H. Nyquist, [Phys. Rev. 32, 110](https://doi.org/10.1103/PhysRev.32.110) (1928).
- `boolean_flap`
  - Maker example. The output of a [PIR motion sensor](https://www.adafruit.com/product/189).
  - Industrial example. A random telegraph signal, which is noise with two states.
  - Source. S. Machlup, [J. Appl. Phys. 25, 341](https://doi.org/10.1063/1.1721637) (1954).
- `spike`
  - Industrial example. A surge on a low-voltage AC supply.
  - Source. [IEEE C62.41.1-2002](https://standards.ieee.org/standard/C62_41_1-2002.html).
- `dropout`
  - Maker example. The Wi-Fi signal strength (RSSI) of an ESP32.
  - Industrial example. Burst loss on a radio link.
  - Source. [ESP-IDF Wi-Fi API](https://docs.espressif.com/projects/esp-idf/en/stable/esp32/api-reference/network/esp_wifi.html); E. N. Gilbert, [Bell Syst. Tech. J. 39, 1253](https://doi.org/10.1002/j.1538-7305.1960.tb03959.x) (1960).

#### Timed, calculated and recorded signals

- `schedule`
  - Maker example. A heater setpoint from the alarms of a [DS3231 clock](https://www.adafruit.com/product/3013).
  - Industrial example. An HVAC setback outside working hours.
  - Source. ANSI/ASHRAE/IES Standard 90.1-2022, section 6.4.3.3.
- `state_machine`
  - Industrial example. The state of a packaging machine, such as idle, execute or aborted.
  - Source. ANSI/ISA-TR88.00.02-2015, PackML.
- `formula`
  - Maker example. The power register of an [INA219](https://www.adafruit.com/product/904), which multiplies current by bus voltage.
  - Industrial example. Instantaneous power, p = u × i.
  - Source. [INA219 data sheet](https://www.ti.com/lit/ds/symlink/ina219.pdf); [IEC 60050, IEV 131-11-30](https://www.electropedia.org/iev/iev.nsf/IEVref_xref/en:131-11-30).
- `replay_csv`
  - Maker example. A CSV log on a [microSD card breakout](https://www.adafruit.com/product/254).
  - Industrial example. An export from a data historian.
  - Source. [RFC 4180](https://www.rfc-editor.org/rfc/rfc4180).
- `replay_jsonl`
  - Industrial example. A telemetry archive in JSON Lines, such as a recording of the dkoi file transport.
  - Source. [JSON Lines](https://jsonlines.org/); [Record and replay telemetry](docs/how-to/record-and-replay.md).

## Projects and scenarios

A project file, `dkoi.yaml`, names the device and scenario folders and sets the runtime, the profile and the transports. Values you set win over the profile defaults. This project runs the pump with a fixed seed:

```yaml
schema: dkoi.project/v1
name: pump-station-demo

runtime:
  seed: 42
  tick: 1s

profiles:
  active: industrial

devices:
  path: ./devices

scenarios:
  path: ./scenarios
  default: overpressure

transports:
  rest:
    enabled: true
    port: 8000
  mqtt:
    enabled: true
    url: mqtt://localhost:1883
    topic_prefix: dkoi
  file:
    enabled: true
    path: ./telemetry.jsonl

observability:
  metrics: true
```

A scenario is a timeline of changes and a list of assertions. This one raises the pump setpoint to 9.5 bar over 20 s, starting 5 s into the run:

```yaml
schema: dkoi.scenario/v1
name: overpressure
timeline:
  - at: 5s
    ramp:
      pump_01.pressure.target: 9.5
      over: 20s
assertions:
  - at: 25s
    expect:
      pump_01.pressure.target: 9.5
```

`dkoi step` runs the project without a server and exits with status 1 when an assertion fails, so a CI job can run it:

```bash
uv run dkoi step path/to/project --ticks 30
```

```text
PASS overpressure assertion 0 at 25s
OK ran 30 tick(s), elapsed=30s
```

The [project file reference](docs/reference/project-schema.md), the [scenario schema reference](docs/reference/scenario-schema.md) and the [scenario guide](docs/how-to/write-a-scenario.md) give the details.

## Profiles

A profile fills in defaults for a kind of use. Set it in `profiles.active` of the project file. Without it, dkoi uses `personal`. `uv run dkoi profiles` lists the profiles:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/diagrams/profile-matrix-dark.svg">
  <img alt="A matrix of the seven profiles and what each turns on. All profiles turn on REST. All except load-test turn on WebSocket. Industrial and edge turn on MQTT, and replay turns on the JSONL file. QA and replay set the clock to manual. The figure shows the profiles of 1.0." src="assets/diagrams/profile-matrix-light.svg">
</picture>

The [profile reference](docs/reference/profiles.md) lists each default value.

## Contracts in CI

Three commands run in CI on each pull request. `snapshot` runs on your machine when you accept a contract change, and you commit the files it writes:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/diagrams/ci-chain-dark.svg">
  <img alt="In CI, three commands run in order. They are validate, test-adapters and snapshot check. Each exits with status 1 when its check fails. On your machine, dkoi snapshot writes the files that snapshot check reads." src="assets/diagrams/ci-chain-light.svg">
</picture>

```bash
# In CI
uv run dkoi validate schemas
uv run dkoi test-adapters schemas
uv run dkoi snapshot check schemas --out .dkoi/snapshots

# On your machine, then commit .dkoi/snapshots
uv run dkoi snapshot schemas --out .dkoi/snapshots
```

`validate` checks the references in formulas, control targets and alarms. It also checks state machines, replay files and scenario targets. `dkoi docs schemas --out contracts` writes all nine contract files to one folder.

## Plugins

A plugin is a Python package with an object in the `dkoi.plugins` entry point group. dkoi calls the `register(registry)` method of that object. The method adds extensions to the registry, such as generators, transports and codecs:

```python
class ExamplePlugin:
    name = "example"

    def register(self, registry):
        registry.register_generator("example_signal", ExampleSignal)
        registry.register_exporter("example_map", export_example_map)
```

Every dkoi command loads the installed plugins, so a plugin generator works in `validate`, `step` and `serve`. `uv run dkoi plugins` lists the registered extensions. `dkoi serve` does not start a transport from a plugin, so a custom transport runs from a launcher of its own. The [adapter guide](docs/how-to/write-an-adapter.md) shows such a launcher, and the [plugin API reference](docs/reference/plugin-api.md) gives the full interface.

## Docker

The image runs `dkoi serve schemas` and takes extra `serve` options as arguments:

```bash
docker build -t dkoi .
docker run -p 8000:8000 dkoi --seed 42
```

`docker compose up -d` starts dkoi with five copies of each example device and a Mosquitto broker that receives their telemetry. It also serves Modbus TCP on port 5020 and OPC UA on port 4840.

## Console

`console/` holds a SvelteKit web interface for a running simulator. It reads the API at `http://localhost:8000` unless `VITE_API_BASE_URL` says otherwise:

```bash
cd console
npm install
npm run dev
```

After a schema change, `make console-types` regenerates the contract files and types the console builds against.

## Documentation

The handbook in [`docs/`](docs/index.md) has four parts:

| Part | Pages |
| --- | --- |
| Getting started | [Installation](docs/installation.md) and the [quickstart](docs/quickstart.md)<br>Tutorials: [first device](docs/tutorials/first-device.md), [pump station](docs/tutorials/pump-station.md)<br>Tutorials: [MQTT](docs/tutorials/mqtt-telemetry.md) and [failure scenario](docs/tutorials/failure-scenario.md) |
| Procedures | In [`docs/how-to/`](docs/how-to/)<br>Model a device, then add telemetry and controls<br>Write scenarios, and record and replay telemetry<br>Connect MQTT and WebSocket clients<br>Export contracts and keep snapshots<br>Write an adapter, and troubleshoot |
| Reference | In [`docs/reference/`](docs/reference/)<br>Commands and profiles<br>Project, device and scenario schemas<br>Generators and controls<br>Transports and payloads<br>REST, WebSocket and MQTT<br>Contracts and the plugin API |
| Theory of operation | In [`docs/concepts/`](docs/concepts/)<br>Architecture and the tick engine<br>Schema-first contracts<br>Scenarios and testing |

Each page is a source for the tech-docs handbook format. `make docs` builds every page to HTML and to A4 and Letter PDF and runs the documentation checks; it needs the tech-docs skill, at the folder `TECHDOCS` names.

## Development

dkoi uses uv for dependencies and Hatchling to build. These targets run the checks:

| Command | What it runs |
| --- | --- |
| `make check` | lint, format check, type check and tests; CI runs this target |
| `make test` | `uv run pytest` |
| `make lint` | `uv run ruff check .` |
| `make typecheck` | `uv run mypy core shell serializers`, in strict mode |
| `make contracts` | exports the contracts the console builds against |
| `make docs` | builds and checks the handbook, after `make lint-readme` |
| `make lint-readme` | checks this README and `schemas/README.md` with the handbook writing rules |
| `make diagrams` | redraws the README figures from `docs/tools/` |
| `make docker-up` | `docker compose up --build -d` |

The code is in three packages:

| Folder | Contents |
| --- | --- |
| `src/dkoi/core/` | The engine, the schema models and the generators<br>Validation, plugins and profiles<br>The contract builders |
| `src/dkoi/shell/` | The command line and the FastAPI app<br>The MQTT client, WebSocket, webhook and file output<br>The conformance checks |
| `src/dkoi/serializers/` | JSON, CBOR, MessagePack and protobuf codecs |

The other folders hold supporting files:

| Folder | Contents |
| --- | --- |
| `schemas/` | six example devices |
| `tests/` | the pytest suite and its fixtures |
| `docs/` | the handbook |
| `assets/` | the logo and the README diagrams |
| `console/` | the web console |

## Acknowledgements

dkoi builds on [FastAPI](https://fastapi.tiangolo.com/), [Pydantic](https://docs.pydantic.dev/), [Typer](https://typer.tiangolo.com/), [aiomqtt](https://github.com/sbtinstruments/aiomqtt) and [Faker](https://faker.readthedocs.io/).

## License

The [Apache License 2.0](LICENSE) covers dkoi.
