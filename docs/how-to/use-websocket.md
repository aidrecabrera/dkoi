---
title: Stream telemetry over WebSocket
doc_number: DK1A-02-PROC-(8)
handbook: DKOI SIMULATOR HANDBOOK
part: PROCEDURES
section: "2"
subsection: "2.8"
subsystem: WEBSOCKET STREAMS
prefix: DKH
doc_type: configuration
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
  - title: WebSocket API reference
    type: reference
    number: DK1A-03-REF-(10)
    file: ../reference/websocket-api.md
  - title: Payload and codec reference
    type: reference
    number: DK1A-03-REF-(12)
    file: ../reference/payloads.md
  - title: Connect dkoi to an MQTT broker
    type: how-to guide
    number: DK1A-02-PROC-(7)
    file: use-mqtt.md
---

## Before you start {#before}

The server streams telemetry over WebSocket as soon as `dkoi serve` runs. No option turns the streams on. A client reads the telemetry of all devices from `/events`, or of one device from `/devices/{device_id}/stream`. A WebSocket client cannot write a control; use the REST API or MQTT for control writes.

You need the following:

- dkoi 1.0.0, installed with uv or pip.
- A server started with `dkoi serve`, such as `dkoi serve schemas` on port 8000.
- A WebSocket client. This guide uses a short Python script with the `websockets` library, which dkoi installs with its server dependencies.

The script prints the type and device of each message and the names of its telemetry fields. Values and timestamps change on every run, so the script leaves them out:

```python src=samples/use-websocket/watch.py norun="a client script; the commands below run it against a server" env="Python 3.13; websockets 16.0"
```

## Stream all devices {#events}

The `/events` endpoint sends one `device.telemetry.updated` message for each device on each step of the simulation. While a scenario is active, it also sends one `scenario.status` message on each step.

To read the stream:

1. Start the server in one shell:

   ```command id=ws-serve norun="starts a server that runs until stopped; the next command runs against a server" env="Bash 5.2; dkoi 1.0.0"
   dkoi serve schemas --seed 42
   ```

2. In a second shell, read the first two messages:

   ```command id=ws-events run="bash ../samples/with-server.sh ../../schemas --seed 42 -- bash -c 'uv run --quiet python samples/use-websocket/watch.py ${DKOI_URL/http/ws}/events 2'" env="Bash 5.2; dkoi 1.0.0"
   python watch.py ws://localhost:8000/events 2
   ```

3. Check that each message names a device and its fields:

   ```output for=ws-events
   device.telemetry.updated fleet_vehicle_01
       battery_soc, ignition_state,
       motor_temperature_c, tire_pressure_psi,
       vehicle_class
   device.telemetry.updated rooftop_hvac_01
       operating_mode, supply_air_humidity,
       supply_fan_vibration, zone_temperature
   ```

Each message on `/events` is a JSON envelope with a type, a version, an ISO 8601 timestamp, the device ID and a payload. This message is from one such run:

```json src=samples/use-websocket/event.json norun="captured from a run; the timestamp differs on each run" env="dkoi 1.0.0"
```

## Stream one device {#stream}

The `/devices/{device_id}/stream` endpoint sends the telemetry of one device at the interval of that device. Each message is the state of the device with a `ts` key, without an envelope.

To read the stream of one device:

1. Read the first message of the pump from the example schemas:

   ```command id=ws-stream run="bash ../samples/with-server.sh ../../schemas --seed 42 -- bash -c 'uv run --quiet python samples/use-websocket/watch.py ${DKOI_URL/http/ws}/devices/industrial_pump_01/stream 1'" env="Bash 5.2; dkoi 1.0.0"
   python watch.py \
       ws://localhost:8000/devices/industrial_pump_01/stream 1
   ```

2. Check that the message holds the fields of the pump and `ts`:

   ```output for=ws-stream
   telemetry
       bearing_vibration_rms, discharge_pressure, flow,
       motor_current, seq, status, ts
   ```

The stream sends JSON text frames by default. For a binary codec, add the `format` query parameter with the value `cbor`, `msgpack` or `protobuf`. A binary codec sends binary frames. The payload reference describes each codec. The `/events` endpoint sends JSON only and takes no query parameter.

## Keep the connection alive {#ping}

The `/events` endpoint answers a ping message with a `connection.pong` message. The endpoint ignores every other client message. This script sends one ping and prints the reply:

```python src=samples/use-websocket/ping.py norun="a client script; the next command runs it against a server" env="Python 3.13; websockets 16.0"
```

To check the reply:

1. Run the script against the events endpoint:

   ```command id=ws-ping run="bash ../samples/with-server.sh ../../schemas --seed 42 -- bash -c 'uv run --quiet python samples/use-websocket/ping.py ${DKOI_URL/http/ws}/events'" env="Bash 5.2; dkoi 1.0.0"
   python ping.py ws://localhost:8000/events
   ```

2. Check that the reply has the type `connection.pong` and an empty payload:

   ```output for=ws-ping
   connection.pong {}
   ```

## Verify the configuration {#verify}

1. Start the server as in [](#events).
2. Run the command of [](#stream) with a device ID from the server.
3. Check that the script prints `telemetry` and the field names of that device.

## Error messages {#errors}

A failed connection raises an error in the client. [](#tab-errors) lists the errors the `websockets` library raises and their fixes.

::: table {#tab-errors kind=errors}
WebSocket connection errors
| Message | Cause | Effect | Fix |
|---|---|---|---|
| `received 1008 (policy violation)` | The device ID in the stream path does not exist | The server closes the connection with code 1008 | Use a device ID from `GET /devices` |
| `no close frame received or sent` | The `format` value is not `json`, `cbor`, `msgpack` or `protobuf` | The server drops the connection and logs a `ValueError` | Use one of the four format values |
| `Connect call failed` | No server listens at the host and port | The client stops | Start `dkoi serve`, and check the port in the URL |
:::
