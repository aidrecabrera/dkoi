---
title: WebSocket API reference
doc_number: DK1A-03-REF-(10)
handbook: DKOI SIMULATOR HANDBOOK
part: REFERENCE
section: "3"
subsection: "3.10"
subsystem: WEBSOCKET API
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
  - term: WebSocket
    reason: protocol name
related:
  - title: REST API reference
    type: reference
    number: DK1A-03-REF-(9)
    file: rest-api.md
  - title: Stream telemetry over WebSocket
    type: how-to guide
    number: DK1A-02-PROC-(8)
    file: ../how-to/use-websocket.md
  - title: Control reference
    type: reference
    number: DK1A-03-REF-(6)
    file: controls.md
---

## Overview {#overview}

The server offers two WebSocket endpoints. The `/events` endpoint sends the telemetry of all devices and the scenario status. The `/devices/{device_id}/stream` endpoint sends the telemetry of one device. Both endpoints send messages only, except for the ping message of [](#ping). A client cannot write a control over WebSocket. The control reference lists the REST and MQTT ways to write one.

## Endpoint /events {#events}

The `/events` endpoint sends messages on each step of the simulation. On each step, it sends one `device.telemetry.updated` message for each device. While a scenario is active, it also sends one `scenario.status` message on each step.

The endpoint takes no query parameters. Its messages use the envelope of [](#envelope). [](#tab-event-types) lists the types:

::: table {#tab-event-types kind=api-params}
Event types of the events endpoint
| Parameter | Type | Unit | Range | Default | Description |
|---|---|---|---|---|---|
| `device.telemetry.updated` | message | none | one per device per step | none | Payload `telemetry`, the state of the device. The `deviceId` key names the device. |
| `scenario.status` | message | none | one per step while a scenario is active | none | Payload with the scenario counters and the assertion results. |
| `connection.pong` | message | none | reply to a ping | none | Empty payload. |
| `alarm.raised`, `alarm.cleared`, `alarm.acked` | message | none | one per alarm change | none | Since 1.5. Payload `alarm`, `severity` and, when set, `priority`. The `deviceId` key names the device. |
:::

## Ping {#ping}

A client sends `{"type": "ping"}` to the endpoint. The server replies with a `connection.pong` message. The server ignores other client messages.

## Endpoint /devices/{device_id}/stream {#stream}

The device stream sends the telemetry of one device on each device interval, as set by the `interval` key of the device file. Each message holds `ts`, the time of the last tick, and the telemetry fields of the device.

[](#tab-stream) lists the query parameter.

::: table {#tab-stream kind=api-params}
Query parameter of the device stream
| Parameter | Type | Unit | Range | Default | Description |
|---|---|---|---|---|---|
| `format` | text | none | `json`, `cbor`, `msgpack` or `protobuf` | `json` | Message format. `json` sends text messages, and the other formats send binary messages. |
:::

The stream sends a JSON object without the envelope of [](#envelope). For an unknown device, the server accepts the connection and then closes it with code 1008.

## Message envelope {#envelope}

Each `/events` message is a JSON object. [](#tab-envelope) lists its keys:

::: table {#tab-envelope kind=api-params}
Envelope keys
| Parameter | Type | Unit | Range | Default | Description |
|---|---|---|---|---|---|
| `type` | text | none | the event types of the events endpoint | none | Kind of the message. |
| `version` | integer | none | `1` | `1` | Version of the envelope. |
| `ts` | text | ISO 8601 | UTC time | none | Time that the server built the message. |
| `payload` | object | none | per event type | none | Content of the message. |
| `deviceId` | text | none | a device id | none | Device of the message. Present only for `device.telemetry.updated` and the alarm events. |
:::

## Errors {#errors}

[](#tab-errors) lists the ways that a connection ends.

::: table {#tab-errors kind=errors}
Connection endings
| Message | Cause | Effect | Fix |
|---|---|---|---|
| Close code 1008 | The device in the stream path does not exist | The connection closes after it opens | Use an id from the device list of the REST API |
| Send failure | The client disconnects during a send | The server stops sending on that connection | Reconnect |
:::

## Example {#example}

The sample client connects to both endpoints of a server with the device of the device schema reference. It sends a ping and prints the reply. It also prints the first telemetry message, reads one message from the device stream, and tries an unknown device. The client is in the samples folder of this page:


Run the client against a server that the command starts:

```command id=code-ws-run run="bash ../samples/with-server.sh samples/device-schema --seed 42 -- uv run --quiet python samples/websocket-api/client.py" env="Bash 5.2; dkoi 1.0.0"
dkoi serve samples/device-schema
```

```output for=code-ws-run
connection.pong 1 ['payload', 'ts', 'type', 'version']
device.telemetry.updated pump_station_01 ['flow_rate', 'pressure', 'status']
['flow_rate', 'pressure', 'seq', 'status', 'ts']
ConnectionClosedError 1008
```
