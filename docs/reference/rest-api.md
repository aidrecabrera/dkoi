---
title: REST API reference
doc_number: DK1A-03-REF-(9)
handbook: DKOI SIMULATOR HANDBOOK
part: REFERENCE
section: "3"
subsection: "3.9"
subsystem: REST API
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
  - term: REST
    reason: interface name
related:
  - title: WebSocket API reference
    type: reference
    number: DK1A-03-REF-(10)
    file: websocket-api.md
  - title: Control reference
    type: reference
    number: DK1A-03-REF-(6)
    file: controls.md
  - title: Stream telemetry over WebSocket
    type: how-to guide
    number: DK1A-02-PROC-(8)
    file: ../how-to/use-websocket.md
  - title: dkoi command reference
    type: reference
    number: DK1A-03-REF-(1)
    file: cli.md
---

## Overview {#overview}

The REST API reads the state of the simulated devices and writes controls. It listens on the port that the `--port` option sets, which defaults to 8000, and it answers JSON unless a request asks for another format. The API has no authentication. Every path below is relative to the server address, such as `http://localhost:8000`.

## Devices {#devices}

### List devices

`GET /devices` returns a JSON array with the id of each device. The array is empty when the target has no devices.

### Read a device

`GET /devices/{device_id}` returns the id, the metadata, the telemetry state and the alarm state of one device. It answers 404 when the device does not exist.

### Read telemetry

`GET /devices/{device_id}/telemetry` returns the current value of every telemetry field, together with the field `ts`, the time of the last tick. [](#tab-format) lists the query parameter that sets the response format.

::: table {#tab-format kind=api-params}
Query parameter of the telemetry endpoints
| Parameter | Type | Unit | Range | Default | Description |
|---|---|---|---|---|---|
| `format` | text | none | `json`, `cbor`, `msgpack` or `protobuf` | `json` | Response format. Any other value answers 400. |
:::

Responses in `json` use the content type `application/json`. The other formats use `application/octet-stream`.

### Read one field

`GET /devices/{device_id}/telemetry/{field}` returns the value of one telemetry field, with the field `ts`. It takes the same `format` parameter. It answers 404 when the device or the field does not exist.

### List controls

`GET /devices/{device_id}/controls` returns each control with its `type`, `targets`, `allowed`, `min` and `max`. A control with `effects` shows `null` for `targets`.

### Save and load the state

Since 1.6, `POST /state/save` returns the engine's state as JSON. The state holds the tick and clock, the values and generator internals of each device, the alarm timers, the random streams and the progress of the active scenario. `POST /state/load` with that body restores it into a server loaded from the same files, so the run continues as the saved one did; a state from other files answers 422, and the server keeps the state it had. The format is JSON, not pickle, so loading it runs no code. `dkoi step --save-state FILE` and `--from-state FILE` do the same from the command line.

### Authentication

Since 1.6, with the environment variable `DKOI_API_TOKEN` set, `dkoi serve` requires `Authorization: Bearer TOKEN` on each REST request. A WebSocket client that cannot set headers sends the query parameter `token=TOKEN` instead. A REST request must use the header, because a token in the URL lands in access logs. A request without the token gets 401, and the server closes a WebSocket without it with code 1008. `/health` and `/ui` stay open; the console does not send the token, so its API calls fail while the variable holds a token. Without the variable, nothing changes. `transports.rest.cors_origins` lists browser origins, besides `localhost`, that may call the API.

### Console

Since 1.5, `GET /ui/` serves the dkoi console. The console is a web app that shows the devices, their telemetry and the protocols, and calls this API on the same origin. The wheel and the container image hold its build. In a source checkout, build it first with `cd console && npm run build:ui`; until then `/ui/` answers 404 with that hint.

Since 1.6, the scenarios page of the console runs scenarios. It starts and resets a scenario, moves the clock, and starts faults from buttons. Under the manual clock it advances the clock, and under the realtime clock it pauses and resumes it. The page shows the timeline with the applied steps and each assertion result, with a link to the trace of a failed one. It also lists the active faults and what the system under test sent.

### Read alarms

`GET /devices/{device_id}/alarms` returns the state of each alarm. Each alarm has `active`, `severity` and `condition`, and since 1.5 `acked`, and `priority` when the alarm sets it. The device schema reference explains the alarm states.

Since 1.5, `POST /devices/{device_id}/alarms/{name}/ack` acknowledges an alarm and returns its state. An unknown device or alarm answers 404. An alarm that is not active answers 409, and a device in a dropout answers 503.

### Write a control

`POST /devices/{device_id}/controls/{name}` applies a value to a control. The body is a JSON object with the key `value`. The checks of the control reference apply. [](#tab-control-body) lists the body.

::: table {#tab-control-body kind=api-params}
Body of a control write
| Parameter | Type | Unit | Range | Default | Description |
|---|---|---|---|---|---|
| `value` | any | per control | the allowed values of the control | none | Value to apply. |
:::

A write that succeeds returns 200 with the JSON object `{"ok": true, "status": "accepted", "deviceId": ..., "control": ..., "value": ...}`. A write that fails a check returns 400 with a problem details body, whose `detail` holds the message.

## Scenarios {#scenarios}

### List scenarios

`GET /scenarios` returns each loaded scenario with its `name`, `seed`, `timeline` and `assertionCount`. It also returns the status of the run.

### Read scenario status

`GET /scenarios/status` returns the active scenario, the elapsed time, the number of applied steps and the assertion results. The `enabled` key is `false` when the server holds no scenarios.

Since 1.6 the status also holds what the console's scenario runner shows. `scenarioSeconds` is the time since the scenario started, and `assertionCount` is the number of its assertions. `timeline` lists each step with its `at` time, `name`, `actions` and whether it has `applied`. `faults` lists the active faults, each with its device, kind and field and its start and end ticks. `observations` lists the newest 50 messages and writes that the observe channels recorded from the system under test. `traces` maps the index of each failed assertion to its trace route, and each assertion result holds the `tick` that decided it.

### Read a failure trace

Since 1.6, `GET /scenarios/trace/{index}` returns JSON lines of the ticks around a failed assertion of the active scenario, in the format of the traces that `dkoi test` writes. It holds up to 50 ticks before the failing tick and 50 after it, each with the published state of every device. The trace grows as the clock runs, until it holds the 50 ticks after the failure. The route answers 404 for an assertion that has not failed, and after a reset.

### Start a fault

Since 1.6, `POST /faults` starts a fault now, as a timeline step with a `fault` key would. The JSON body holds the keys of a scenario fault, such as `{"device": "pump_01", "kind": "stuck", "field": "pressure", "duration": "10s"}`, and the answer is the scenario status. The route answers 404 for an unknown device, and 422 for a fault that the scenario schema rejects, such as a signal fault without a field.

### Start a scenario

`POST /scenarios/{name}/start` activates a scenario and returns the status. It answers 404 with the message `Unknown scenario` when no scenario has that name.

### Reset scenarios

`POST /scenarios/reset` stops the active scenario, clears its assertion results, and returns the status. Since 1.1 it also returns every device to the state it had when the scenario started, including the random stream. Send `POST /scenarios/reset?restore=false` to keep the devices as the scenario left them, as 1.0 did.

## Health {#health}

Since 1.2, `GET /health` reports the state of each transport. The answer holds `status`, which is `ok` or `degraded`, and `down`, the list of transports without a connection. It also holds the current `tick` and `elapsed` time. When a tick fails, the realtime clock stops, `status` is `degraded`, and `tick_error` holds the error. A reload of the project clears it. `transports` maps each transport name to `connected`, `messagesTotal`, `errorsTotal`, `droppedTotal` and `lastError`. `connected` is `null` for a transport that does not connect, such as the file output. A transport that connects is down from its start until its first connect succeeds.

## Clock {#clock}

Since 1.2 the server exposes its clock. `GET /clock` returns the fields in [](#tab-clock).

::: table {#tab-clock kind=data}
Clock status fields
| Parameter | Value |
|---|---|
| `mode` | `realtime` or `manual` |
| `tick` | Ticks since the start |
| `tickInterval` | Seconds per tick |
| `elapsed` | Simulated seconds since the start |
| `ts` | Simulated Unix time of the last tick |
| `speed` | Simulated seconds per wall second under the realtime clock |
| `paused` | `true` after `POST /clock/pause`, until `POST /clock/resume` |
:::

`POST /clock/advance` runs ticks at once under the manual clock. The JSON body holds either `ticks`, a count from 1, or `duration`. A duration such as `"5s"` rounds to whole ticks. The answer holds the clock status, the `telemetry` of every device after the last tick, and the `assertions` that those ticks evaluated. The server answers 409 under the realtime clock or while the clock is paused, and 422 for a body with both keys or neither.

`POST /clock/pause` stops the realtime clock, and `POST /clock/resume` starts it again. Both return the clock status. Under the manual clock, pause answers 409, because that clock moves only on advance. A duration longer than 1,000,000 ticks answers 422.

## Contracts and capabilities {#contracts}

`GET /capabilities` returns the document that describes the running server. The document has several top-level keys. The most useful are `features`, `runtime`, `transports` and `docs`.

`GET /protocols` returns the map of each device to its protocol addresses.

`GET /openapi.json` returns the OpenAPI document that FastAPI generates from the routes of this page. The AsyncAPI document is at `GET /asyncapi.json`. The contract reference describes both documents.

## Metrics {#metrics}

`GET /metrics` returns Prometheus metrics. The server registers the route only when metrics are on. Turn metrics on with the `--metrics` option or with `observability.metrics` in the project file.

[](#tab-metrics) lists the metrics. The metrics about dkoi itself are new in 1.2. The per-field value gauges grow with the number of devices; `observability.device_values: false` leaves them out.

::: table {#tab-metrics kind=data}
Prometheus metrics
| Parameter | Value |
|---|---|
| `dkoi_devices_total`, `dkoi_scenarios_total` | Gauges of the loaded devices and scenarios |
| `dkoi_simulation_elapsed_seconds` | Gauge of the simulated time |
| `dkoi_device_interval_seconds`, `dkoi_device_controls_total` | Gauges per device |
| `dkoi_device_telemetry_value` | Gauge per numeric field, labeled `device` and `field` |
| `dkoi_device_alarm_active` | Gauge per alarm, 1 while it is active |
| `dkoi_tick_duration_seconds` | Histogram of the time that one tick takes |
| `dkoi_tick_lag_seconds` | Gauge of how late the last realtime tick ran |
| `dkoi_transport_messages_total`, `dkoi_transport_errors_total`, `dkoi_transport_dropped_total` | Counters per transport, labeled `transport` |
| `dkoi_transport_connected` | Gauge per transport that connects, 1 when it is up |
| `dkoi_scenario_assertions_total` | Counter of evaluated assertions, labeled `result` with `passed` or `failed` |
:::

## Errors {#errors}

Since 1.3, every error answer is an RFC 9457 problem details object with the media type `application/problem+json`. Its `type` is `about:blank` and its `title` names the status. `status` is the code, and `detail` holds the message that 1.0 sent as plain text. A 422 for a request that does not match the API also holds `errors`, the list of problems. The status codes are the same as in 1.0.

Since 1.3 the OpenAPI document also lists a concrete path for each device, such as `/devices/pump_01/telemetry`, with a schema of its fields. It also lists one for each control, with a typed request body. The generic `/devices/{device_id}` paths stay, and both describe the same routes.

[](#tab-errors) lists the status codes that the endpoints return.

::: table {#tab-errors kind=errors}
Status codes
| Message | Cause | Effect | Fix |
|---|---|---|---|
| `404` | The device, the field, the control path or the scenario does not exist | The response has no body, except for a scenario that does not exist, which returns the message `Unknown scenario` | Use an id from `GET /devices` or a name from `GET /scenarios` |
| `400` | A control write fails a check, the control name is unknown, or the `format` value is not a known format | The `detail` of the problem body holds the message | Send a value that the control accepts, or use `json`, `cbor`, `msgpack` or `protobuf` |
:::

## Example {#example}

The sample script below starts a server with the device of the device schema reference. It lists the devices, reads the scenario status, and requests a device that does not exist:

```bash src=samples/rest-api/requests.sh id=code-requests run="bash ../samples/with-server.sh samples/device-schema --seed 42 -- bash samples/rest-api/requests.sh" env="Bash 5.2; dkoi 1.0.0; curl 8"
```

The output is the following:

```output for=code-requests
["pump_station_01"]
{
    "enabled": false,
    "active": null,
    "elapsed": 0.0,
    "appliedSteps": 0,
    "totalSteps": 0,
    "assertionsComplete": true,
    "assertionsPassed": true,
    "assertions": [],
    "scenarioSeconds": 0.0,
    "assertionCount": 0,
    "timeline": [],
    "traces": {},
    "faults": [],
    "observations": []
}
404
```
