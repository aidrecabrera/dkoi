---
title: Payload and codec reference
doc_number: DK1A-03-REF-(12)
handbook: DKOI SIMULATOR HANDBOOK
part: REFERENCE
section: "3"
subsection: "3.12"
subsystem: PAYLOADS AND CODECS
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
  - term: MQTT
    reason: protocol name
  - term: WebSocket
    reason: protocol name
related:
  - title: MQTT topic reference
    type: reference
    number: DK1A-03-REF-(11)
    file: mqtt-topics.md
  - title: REST API reference
    type: reference
    number: DK1A-03-REF-(9)
    file: rest-api.md
  - title: WebSocket API reference
    type: reference
    number: DK1A-03-REF-(10)
    file: websocket-api.md
  - title: Transport adapter reference
    type: reference
    number: DK1A-03-REF-(8)
    file: adapters.md
---

## Overview {#overview}

A payload is the body of one message that dkoi sends. Every payload is a mapping of names to values. The mapping holds the timestamp `ts` and the telemetry fields of one device. A control or an alarm uses a smaller object. dkoi encodes the same mapping in four formats. They are `json`, `cbor`, `msgpack` and `protobuf`.

Since 1.3, each value has its declared type. A field with `type: int` rounds half away from zero. A `bool` field takes the numbers 0 and 1 and the texts true, false, on and off. A text field takes the text of any value. A gap, a value of none, publishes as `on_missing` says.

Since 1.2, `ts` is the simulated time of the tick, in seconds since the Unix epoch. It is `runtime.epoch` plus the tick number times the tick. Without `runtime.epoch`, tick 0 is the time that the server started, so `ts` follows the wall clock as in 1.0. Under the manual clock and in `dkoi step`, tick 0 is 2026-01-01T00:00:00Z, so two runs give the same timestamps. Every telemetry payload also holds `seq`, the number of the tick, from 1. All transports publish the sample of one tick with the same `ts` and `seq`.

### Publication and dropouts

Each device publishes once per `interval`, rounded to whole ticks, and not on every tick as in 1.0. The setting `runtime.publish: every_tick` restores the 1.0 behavior.

During a scenario dropout a device publishes nothing. REST answers 503 for it, and OPC UA reports `BadCommunicationError`. The Modbus server does not answer, or answers exception 0x0B when the dropout sets `modbus: gateway_target_failed`.

## Formats {#formats}

[](#tab-formats) lists the four formats and the setting that selects each one.

::: table {#tab-formats kind=api-params}
Payload formats
| Parameter | Type | Unit | Range | Default | Description |
|---|---|---|---|---|---|
| `json` | text | none | UTF-8 text | default | Compact JSON with no spaces. |
| `cbor` | binary | none | binary | none | CBOR map, RFC 8949. |
| `msgpack` | binary | none | binary | none | MessagePack map with binary strings. |
| `protobuf` | binary | none | binary | none | `google.protobuf.Struct` message. Needs no `.proto` file. |
| `protobuf-typed` | binary | none | binary | none | Since 1.6, MQTT and Kafka only. The device's own message from `dkoi export proto`: `ts` is field 1, `seq` field 2, and each telemetry field keeps the number that `dkoi.lock.yaml` pins. A gap is an absent field. |
:::

The sending interface selects the format. The REST API and the device stream take the `format` query parameter. The MQTT transport takes `transports.mqtt.format` or the `--fmt` option. The file adapter and the webhook adapter always send JSON.

The protobuf format stores every number as a double, so an integer returns as a float; the protobuf-typed format keeps an integer field as `int64`. The encoder accepts mappings, lists and scalar values. It rejects any other Python object.

## Telemetry payload {#telemetry}

A telemetry payload holds the time of the last tick and the value of each field. [](#tab-telemetry) lists the interfaces that send it.

::: table {#tab-telemetry kind=data}
Telemetry payload by interface
| Parameter | Value |
|---|---|
| REST, all telemetry | `ts`, `seq` and every field, in the format of the `format` parameter |
| REST, one field | `ts` and the one field |
| MQTT telemetry | `ts`, `seq` and every field, in the format of the MQTT transport |
| WebSocket events | One message with the envelope of the WebSocket reference, and `payload.telemetry` with every field |
| WebSocket device stream | `ts`, `seq` and every field; a JSON text message for `json` and a binary message for the other formats |
| File output | `ts`, `seq`, `device` and `telemetry`; plus `metadata` when the setting is on |
| Webhook | `ts`, `seq`, `device` and `telemetry`; plus `metadata` when the setting is on |
:::

## Control and alarm payloads {#control}

A control payload is a JSON object with the key `value`, or a plain value on MQTT. The control reference and the MQTT topic reference give the REST body and the MQTT payload.

An alarm state maps each alarm name to an object. The object has the keys `active`, `severity` and `condition`. The REST API returns it at `GET /devices/{device_id}/alarms`.

## Example {#example}

The sample script requests the telemetry of one device in three binary formats. It decodes each response and prints the field names. The `json` format is the default. It needs no decoder. The script is in the samples folder of this page.

```python src=samples/payloads/decode.py id=code-decode env="Python 3.13; cbor2; msgpack; protobuf" norun="a client that needs a running server; the command below starts one"
```

Run the script against a server that the command starts:

```command id=code-decode-run run="bash ../samples/with-server.sh samples/device-schema --seed 42 -- uv run --quiet python samples/payloads/decode.py" env="Bash 5.2; dkoi 1.0.0"
dkoi serve samples/device-schema
```

```output for=code-decode-run
['flow_rate', 'pressure', 'seq', 'status', 'ts']
['flow_rate', 'pressure', 'seq', 'status', 'ts']
['flow_rate', 'pressure', 'seq', 'status', 'ts']
```
