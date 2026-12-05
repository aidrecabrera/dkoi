# Changelog

Every release in 1.x keeps the `dkoi.device/v1`, `dkoi.scenario/v1` and `dkoi.project/v1` schemas. A new key is optional, and a file that loads in an earlier 1.x release still loads. Where a bug fix changes behavior that a user could depend on, the entry names the key that restores the old behavior.

## 1.6.0

Adoption, standards and the test workflow.

### Changed behavior

- A `.yml` file in a device or scenario folder loads when it declares `schema: dkoi.device/v1` or `dkoi.scenario/v1`; 1.5 read only `*.yaml`. A `.yml` file without a dkoi schema, such as a `docker-compose.yml`, is still skipped. Two files with one name, such as `pump.yaml` and `pump.yml`, are an error.
- `dkoi validate` prints each problem as `FILE:LINE:COLUMN:FIELD: MESSAGE`, with the position of the field in the YAML file.
- Formulas run in a small interpreter instead of `eval`. Text in arithmetic, such as `'ab' * 3`, is a validation error, and text that reaches arithmetic at run time makes a gap; 1.5 repeated the text.
- A formula that is nested too deeply to run fails `dkoi validate`. Before, it passed and stopped with a recursion error at run time.
- In a formula, `$.a.b` and `$.a_b` read their own values. Before, both read the same value.
- With `DKOI_API_TOKEN` set, `serve` no longer warns that it listens on all interfaces.

### Added

- Optional bearer-token authentication with `DKOI_API_TOKEN`, for REST and WebSocket clients; `/health` and `/ui` stay open. `transports.rest.cors_origins` adds browser origins.
- Typed `/events` messages in the AsyncAPI contract.
- A GitHub Action, `action.yml`, that validates a project with annotations, can fail on breaking changes, and can run `dkoi test`; `dkoi validate --format github`.
- `dkoi init` writes a project with a device, a scenario and a CI workflow, with the opt-in settings of 1.x turned on.
- `vary` on a telemetry field gives each replica under `runtime.scale` its own initial values and parameters, seeded by its id.
- A page of guarantees and limits in the docs.
- Kafka `topic_strategy: shared`, record headers, and SASL and TLS settings.
- `dkoi export proto` and the `protobuf-typed` format, with field numbers pinned in `dkoi.lock.yaml`.
- `dkoi export nodeset2` prints the OPC UA node map as NodeSet2 XML, and `dkoi export wot-td` prints a W3C WoT Thing Description 1.1 per device.
- `POST /state/save`, `POST /state/load`, and `dkoi step --save-state` and `--from-state` save and restore a run as JSON.
- `make bench`; faster loading of large fleets, concurrent webhook posts, and batched OPC UA writes.
- OPC UA `security` with Basic256Sha256, `users` with passwords from environment variables, and `anonymous: false`.
- The console's scenarios page runs scenarios: clock controls, fault buttons, the timeline, assertion results with failure traces, and what the system under test sent. `GET /scenarios/trace/{index}` and `POST /faults` serve it, and `/scenarios/status` gains the fields it reads.
- Scenario `params` and `include`, and `dkoi test --seeds 1..20`, which reports assertions whose outcome depends on the seed.
- `dkoi import nodeset FILE` writes v1 device skeletons from a NodeSet2 file.
- `dkoi record --mqtt TOPIC --duration TIME` captures MQTT traffic, and `dkoi fit` writes a v1 device fitted to it.

### Deprecated

- `device`, the alias of `id` in a device file, warns; use `id`.

### Fixed

- A REST request takes the token only from the `Authorization` header. A token in the URL works only for WebSocket clients, so it does not land in access logs.
- Shell completion, which completed nothing since 1.0: the scripts asked Typer for a shell it does not know.
- The console build that `serve` ships at `/ui` holds no demo data; a demo build labels every page.
- The docs called the InfluxDB line protocol sample a contract; it is a sample of one tick.
- `dkoi test --sut` starts the transports with the settings that `serve` uses. Before, it dropped the OPC UA security and users, the MQTT TLS, qos and status settings, and the REST token. It now also starts every other transport that the project turns on.
- `GET /devices/{id}/telemetry/{field}` answered `no device has that id` for an unknown field of a known device; the detail now names the field. The route also answered during a scenario dropout, while every other transport went silent; it now answers 503 like the rest of the device's routes.
- Stopping the Modbus server waited for each connected client to disconnect, so `dkoi serve` hung on shutdown and the `dkoi_sim` fixture failed after 60 s while a client stayed connected. The server now closes its clients when it stops.
- The handbook pages printed their claim tags as text. The claims move to `docs/claims.yaml`, which also checks that each claimed sentence is still on its page.
- Pause stops the realtime clock at once. Before, one more tick could run after `POST /clock/pause` answered.
- During a dropout, MQTT, Kafka, WebSocket and the file output go quiet on the same ticks that REST and Modbus report the device as lost. Before, they went quiet one tick late. No key restores the old timing, because it disagreed with REST.
- A signal fault no longer changes a device's values during its dropout.
- A check that fails at 0 s has its trace at once, not one tick later.
- Acknowledging an alarm that is not active answers 409 and sends no event. Acknowledging one on a device in a dropout answers 503, as every other device route does.
- `POST /clock/advance` answers 409 while the clock is paused.
- Sparkplug: a rebirth no longer lets device data go out between the node birth and the device births.
- Sparkplug: the edge node notices a dropped connection and reconnects, even when no value changes. It ignores a host STATE message that is not a JSON object.
- Sparkplug: a planned stop sends NDEATH before it disconnects, so the host sees the node go offline.
- `dkoi serve` stops on Ctrl-C even while a Modbus client stays connected. Before, it waited until the client hung up.
- `/health` reports MQTT and the other transports that connect as down until their first connect succeeds. Before, it said ok while the first connect still waited for the broker.
- A state load that does not fit leaves the simulation as it was, and it sets only the saved fields. Before, it could change the engine before it failed, and a crafted body could replace any engine field.
- When a tick fails, the realtime clock stops and `/health` says `degraded` with the error. Before, the clock stopped and `/health` still said ok.
- A token with non-ASCII text gets 401. Before, it gave 500.
- `POST /clock/advance` refuses a duration longer than 1,000,000 ticks, as it already refused that many ticks. `POST /clock/pause` answers 409 under the manual clock.
- A malformed Sparkplug command is ignored with a warning. Before, it forced a reconnect.
- OPC UA: only the owner can read the private key and its folder. The server's application URI now matches its certificate, so strict clients accept it.
- Each MQTT connection keeps one client ID while dkoi runs. After a reconnect, the retained status topic ends on online. Before, the old connection's offline will could arrive after the new online.
- Loading a saved state drops the traces of the run it replaces. A reset after the load puts back the values from the scenario start. Older state files still load, and a reset after loading one keeps the current values.

## 1.5.0

Plant behavior and protocol depth.

### Changed behavior

- OPC UA control writes apply at once, or fail with `BadOutOfRange` or `BadTypeMismatch`; 1.4 accepted a bad write and reverted it on the next tick. Control variables show the control's setpoint, and every variable carries the simulated `ts` as its source timestamp.
- dkoi also subscribes to MQTT control topics derived from the telemetry topic template, such as `dkoi/plant_a/line_1/pump_01/controls/sp/set`; the 1.0 topic keeps working.
- A plugin that fails to load is skipped with a warning instead of stopping every command.
- Each alarm state gains `acked`.
- The `format` of the MQTT and Kafka transports accepts codec plugins; the JSON Schema types it as text.

### Added

- `dkoi diff --base REF_OR_DIR [--fail-on breaking]` classifies contract changes as breaking or additive across Modbus, OPC UA, payloads and topics.
- Alarm `deadband`, `on_delay`, `off_delay`, `latch` and `priority`; `POST /devices/{id}/alarms/{name}/ack`; `alarm.raised`, `alarm.cleared` and `alarm.acked` events on the bus, `/events` and, with MQTT status, MQTT.
- `bindings.opcua` for `AnalogItemType`, `TwoStateDiscreteType` and `MultiStateDiscreteType` nodes and narrower data types.
- `transports.mqtt.control_topic`, `status` (write results, a retained online and offline status with a last will, alarm events and acks), `keepalive`, `version: "5"` with response topics, and `report: exception` with `deadband`.
- Transport, codec, exporter and scenario action plugins, wired into `serve`, the formats, `dkoi export` and snapshots, and the timeline; `DKOI_PLUGIN_API = 1`.
- Replay by `timestamp`, with `interpolation`, `speed` and `offset`; each file is parsed once.
- The console at `/ui`, in the wheel and the image, with a Chromium smoke test in CI.
- Dynamic blocks `first_order`, `rate_limit`, `integrator`, `totalizer`, `pid`, `hysteresis`, `quantize` and `delay`.
- Timeline `fault` steps: `stuck`, `drift`, `noise_burst`, `quantize`, `modbus_exception`, `modbus_delay`, `modbus_no_response`, `opcua_status`, `mqtt_disconnect`, `duplicate`, `out_of_order` and `timestamp_skew`.
- A Sparkplug B 3.0 edge node transport, `transports.sparkplug`. The Eclipse TCK has not been run against it.

### Deprecated

- `validator`, `profile`, `example_pack` and `storage_backend` plugin registrations have no effect and warn.

## 1.4.0

Test the system under test.

### Changed behavior

- Formulas run in dependency order, so a formula that reads one declared after it sees the same tick's value; 1.3 read it a tick late. A cycle without `$prev` runs in declaration order, and `validate` warns about it.
- `serve --modbus-port` listens on all interfaces, as the docs said; 1.3 kept the project's `transports.modbus.host`. `--modbus-host` sets the address.
- The core dependency is `fastapi` without the `standard` extra, whose cloud CLI and Sentry SDK dkoi never used. `httpx` moves to the `live` extra. Install them yourself if your own code relied on dkoi pulling them in.

### Added

- Assertion operators `equals`, `gt`, `ge`, `lt`, `le`, `between`, `in` and `approx`; `during` and `within` with `after` windows; named timeline steps; alarm targets such as `pump_01.alarms.high.active`. Failures name the value and the tick.
- Formula functions `min`, `max`, `abs`, `clamp`, `round`, `sqrt`, `exp`, `log`, `sin` and `cos`, and the names `t`, `dt` and `$prev.FIELD`.
- `dkoi test` runs scenarios to their last assertion, prints each seed, and writes JUnit XML, JSON and a trace of the 50 ticks on each side of a failure.
- Scenario `observe` channels (MQTT subscriptions, `POST /sink/NAME`, Modbus and OPC UA writes) and `message` and `write` assertions, with `after: alarm:DEVICE.ALARM`. `dkoi test --sut COMMAND` runs a system under test against the served project. `examples/sut` is a reference system under test.
- The `dkoi_sim` pytest fixture, loaded through a pytest11 entry point; the `pytest` extra.
- A container image with a health check, 229 MB unpacked, and `dkoi.testcontainers.DkoiContainer`; the `testcontainers` extra.
- A release workflow that publishes to PyPI and ghcr.io from a tag; the examples and JSON Schemas in the wheel, and `dkoi examples path`; `SECURITY.md`.
- `make docs-samples` and a CI job that run every command sample in the docs.

### Fixed

- The image build, which failed since 1.1 because the Dockerfile did not copy `README.md` and `LICENSE`.
- The MQTT tutorial read payload fields by position, which broke when 1.2 added `seq`.

## 1.3.0

Contracts that match the wire.

### Changed behavior

- Payloads take the declared field type: a `type: int` field rounds half away from zero, a `bool` field takes 0 and 1 and the text true, false, on and off, and a text field takes the text of any value.
- The AsyncAPI 2.6 document had its operations reversed. Telemetry, `/events` and the device stream are now `subscribe`, and the control channel is `publish`, as AsyncAPI 2.x defines them. A generated client that relied on the old directions must be generated again.
- REST errors are RFC 9457 problem details (`application/problem+json`) with the same status codes, and the 1.0 message in `detail`.
- Modbus holding registers and coils read the control's current setpoint. 1.2 returned the last value written over Modbus, or 0.
- A Modbus write to part of a value of more than one register, such as one word of a float32, answers exception 3 and changes nothing. `transports.modbus.partial_write: buffer` applies the value once every word is written.
- A project records its Modbus addresses in `dkoi.lock.yaml`, written from the 1.2 allocation on the first run, so no address moves. A new field or device takes the addresses after the highest one in use. Commit the file. `transports.modbus.lock: false` keeps the 1.2 allocation.
- An integer written to a control, over any transport, stays an integer, so a 64-bit register value keeps its precision.

### Added

- `telemetry.NAME.on_missing`: `null`, `hold` or `omit` for a gap; the contracts declare nullable fields.
- `dkoi test-adapters --runtime` checks every payload of every transport against the contracts while the engine runs.
- `dkoi test-adapters --live` serves Modbus, OPC UA and the configured MQTT broker, reads every point with pymodbus, asyncua and aiomqtt, and compares each value with REST. It needs the new `live` extra.
- Typed AsyncAPI control messages and channel parameters, and `dkoi export asyncapi --asyncapi-version 3.0`.
- Typed per-device OpenAPI paths beside the generic ones.
- `bindings.modbus` on a telemetry field or control: unit, table, address, type (`int16` to `uint64`, `float32`, `float64`, `string`, `bitfield`), word order (`ABCD`, `CDAB`, `BADC`, `DCBA`), scale, offset, enum table, overflow and missing-value policy. Without it, encoding is unchanged.
- `transports.modbus.units: per_device` gives each device its own unit id and addresses.
- `dkoi export modbus-map --extended`; a map that uses bindings or per-device units adds the `unit_id`, `register`, `encoding`, `word_order`, `scale` and `offset` columns. A map without them keeps the 1.2 columns.
- `rates` for `state_machine`, `sigma` for `random_walk` and `jitter` for `target_walk`, which do not depend on the tick.
- `dkoi snapshot check` prints a diff of each changed artifact, and `dkoi snapshot update` accepts the change.
- `dkoi validate` prints the oldest dkoi release that reads the files, and the keys that need it. `dkoi export json-schema KIND` prints the JSON Schema of a v1 file, published in the `jsonschema` folder for editors.
- `validate` warnings for Modbus bindings, and for a `double` field served as float32.

### Deprecated

- `relationships` and the control `event` key have no effect. `validate` and `serve` warn when a file sets them; they keep loading through 1.x.

## 1.2.0

Deterministic core and loud failures.

### Changed behavior

- Each telemetry field draws from its own seeded random stream, so seeded values change once. Adding, reordering or renaming fields no longer changes the values of other fields. `runtime.rng: legacy` restores the shared 1.0 stream.
- `ts` in every payload is the simulated time of the tick. Without `runtime.epoch` it starts at the start time, so it still follows the wall clock. Under the manual clock and in `dkoi step` it starts at 2026-01-01T00:00:00Z. Every telemetry payload gains `seq`, the tick number.
- A device publishes once per `interval`, rounded to whole ticks, not on every tick. `runtime.publish: every_tick` restores the 1.0 behavior.
- A device in a scenario dropout publishes nothing. REST answers 503 for it; the Modbus server stays silent, or answers exception 0x0B with `dropout.modbus: gateway_target_failed`; and OPC UA reports `BadCommunicationError`.
- `runtime.clock: manual` applies: `serve` does not tick until `POST /clock/advance`. The realtime clock ticks on absolute deadlines. The load-test profile now uses the realtime clock.
- `validate` reports a missing required generator parameter as an error, because the load crashes on it, and builds every device as the engine does.

### Added

- The tick event bus: all transports publish the sample of one tick with the same `ts` and `seq`.
- `runtime.epoch`, `runtime.rng`, `runtime.publish`, `runtime.speed`, `runtime.fail_fast`, `runtime.startup_timeout` and `observability.device_values`; `dropout.modbus` in scenarios.
- `dkoi step --out FILE` writes one JSON line per published sample.
- `GET /clock`, `POST /clock/advance`, `POST /clock/pause` and `POST /clock/resume`.
- `GET /health`; transports are restarted with backoff after a failure; `serve --fail-fast` and `--startup-timeout`; the `ci` profile.
- Metrics about dkoi: tick duration and lag, per-transport messages, errors, drops and connection, and assertion results.
- `validate --profile NAME`, and these new warnings: unknown generator parameters with suggestions, states that nothing reaches, ordering alarms on non-numeric fields, steps after the last assertion, intervals that are not whole ticks, and fields named `ts` or `seq`.

## 1.1.0

Stop misleading users.

### Changed behavior

- Simulated time counts whole ticks, and scenario times count from activation. `POST /scenarios/reset` restores the devices; `?restore=false` keeps the 1.0 reset.
- A control write that cannot take effect is refused: REST answers 400, and MQTT and Kafka log the write. `constant` and `state_machine` still accept any attribute name.
- An explicit `0` for `current` or `target` is kept.
- `mqtts://` uses TLS and the credentials in the URL.
- `serve` honors `transports.rest`, `transports.websocket`, the `docs` flags and `observability.logs`. It warns when it listens on all interfaces.
- `dkoi docs` refuses to overwrite files it did not write without `--force`.
- The example pump reports pump quantities; the aliased sines in the examples run at 0.05 Hz.
- The code lives in the `dkoi` package; `core`, `shell` and `serializers` remain as deprecated aliases until 2.0, and `dkoi.plugins` is the stable plugin import path.

### Added

- The Apache-2.0 license and corrected package metadata.
- `validate` warnings and `--strict`, or the project key `validation: strict`; warnings for scenario times between ticks, signals above the Nyquist limit and write targets a generator cannot change.
- `--mqtt-ca`, `--mqtt-cert`, `--mqtt-key`, `--mqtt-insecure` and the login variables `DKOI_MQTT_USERNAME` and `DKOI_MQTT_PASSWORD`.
- `serve --host`.
- CI on Python 3.12, 3.13 and 3.14.
- Doc claims tied to tests, and a check that the source citations in the reference tables stay correct.
