---
title: Connect dkoi to an MQTT broker
doc_number: DK1A-02-PROC-(7)
handbook: DKOI SIMULATOR HANDBOOK
part: PROCEDURES
section: "2"
subsection: "2.7"
subsystem: MQTT TRANSPORT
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
related:
  - title: MQTT topic reference
    type: reference
    number: DK1A-03-REF-(11)
    file: ../reference/mqtt-topics.md
  - title: Project file reference
    type: reference
    number: DK1A-03-REF-(2)
    file: ../reference/project-schema.md
  - title: Stream telemetry over WebSocket
    type: how-to guide
    number: DK1A-02-PROC-(8)
    file: use-websocket.md
---

## Before you start {#before}

With MQTT on, the server publishes the telemetry of each device to a broker on each step. It also applies the control writes that clients publish to the broker. dkoi is an MQTT client and runs no broker.

You need the following:

- dkoi 1.0.0, installed with uv or pip.
- An MQTT broker that accepts anonymous clients, such as Mosquitto on `localhost:1883`.
- The Mosquitto command-line clients `mosquitto_sub` and `mosquitto_pub`, or another MQTT client.

Start the broker before or after `dkoi serve`. Since 1.2 the server logs each failed connection and tries again, with a wait that doubles up to 5 seconds, and `GET /health` shows whether MQTT is up.

## Connect from the command line {#cli}

The `--mqtt-host` option turns MQTT on with the default settings. The defaults are port 1883, the prefix `dkoi`, the topic `{prefix}/{device}/telemetry`, QoS 0 and JSON payloads.

To connect the example schemas to a local broker:

1. Start the server:

   ```command id=mq-serve norun="starts a server that runs until stopped; the next command runs against a server" env="Bash 5.2; dkoi 1.0.0"
   dkoi serve schemas --mqtt-host localhost
   ```

2. In a second shell, print the topics of the first six messages:

   ```command id=mq-topics run="bash ../samples/with-broker.sh bash samples/use-mqtt/serve-schemas.sh" env="Bash 5.2; dkoi 1.0.0; Mosquitto 2.0"
   mosquitto_sub -t 'dkoi/+/telemetry' -C 6 -v \
       | cut -d' ' -f1 | sort
   ```

3. Check that each device of the folder has one topic:

   ```output for=mq-topics
   dkoi/fleet_vehicle_01/telemetry
   dkoi/industrial_pump_01/telemetry
   dkoi/manufacturing_line_01/telemetry
   dkoi/rooftop_hvac_01/telemetry
   dkoi/solar_inverter_01/telemetry
   dkoi/warehouse_env_01/telemetry
   ```

The `--mqtt` option takes a URL such as `mqtt://broker.local:1883` in place of a host. [](#tab-cli) lists the options that change the defaults:

::: table {#tab-cli kind=data}
MQTT options of dkoi serve
| Parameter | Value |
|---|---|
| `--mqtt URL` | Broker URL with the `mqtt` or `mqtts` scheme, or `host:port`. Turns MQTT on. `mqtts` connects over TLS, on port 8883 unless the URL names one. `user:password@` in the URL logs in. |
| `--mqtt-host HOST` | Broker host name. Turns MQTT on. |
| `--mqtt-port PORT` | Broker port for `--mqtt-host`, 1883 by default |
| `--mqtt-topic-prefix TEXT` | First part of every topic |
| `--mqtt-telemetry-topic TEXT` | Template of the telemetry topic |
| `--mqtt-qos 0, 1 or 2` | QoS of each publish and of the control subscription |
| `--mqtt-retain` | The broker keeps the last telemetry message of each topic |
| `--fmt FORMAT` | Payload codec: `json`, `cbor`, `msgpack` or `protobuf` |
| `--mqtt-ca FILE` | CA certificate that verifies an `mqtts` broker, in place of the system CAs |
| `--mqtt-cert FILE`, `--mqtt-key FILE` | Client certificate and key for a broker that asks for one |
| `--mqtt-insecure` | Skips the certificate check of an `mqtts` broker. For test brokers only. |
:::

## Connect over TLS with a password {#tls}

Since 1.1, an `mqtts://` URL connects over TLS and checks the broker certificate against the system CAs, or against the file of `--mqtt-ca`. A user name and password come from the URL, or from the environment variables `DKOI_MQTT_USERNAME` and `DKOI_MQTT_PASSWORD` when the URL has none. Keep the password out of the command line with the variables:

```command id=mq-tls norun="needs a TLS broker" env="Bash 5.2; dkoi 1.1"
DKOI_MQTT_USERNAME=plant DKOI_MQTT_PASSWORD=secret \
    dkoi serve schemas --mqtt mqtts://broker.local --mqtt-ca ca.pem
```

`dkoi serve` connects once before it starts. It exits with status 1 and the reason, such as `CERTIFICATE_VERIFY_FAILED`, when the TLS connection fails. In 1.0 an `mqtts://` URL connected without TLS and dropped the login.

## Write a control {#control}

The server subscribes to `{prefix}/+/controls/+/set`. A client writes a control by publishing to `{prefix}/{device_id}/controls/{name}/set`. The payload is a JSON object with the key `value`, or a plain value.

To raise the flow setpoint of the example pump, publish the new value:

```command id=mq-pub norun="needs the server and broker of the steps above; the sample run of the topic command covers the connection" env="Bash 5.2; Mosquitto 2.0"
mosquitto_pub -t dkoi/industrial_pump_01/controls/flow_setpoint/set \
    -m '{"value": 100}'
```

Then read the flow of the pump a few times. The value climbs from 80.0 toward 100 by about 2 each second:

```command id=mq-read norun="the value changes on every read" env="Bash 5.2; curl 8"
curl http://localhost:8000/devices/industrial_pump_01/telemetry/flow
```

The server checks the value against the control definition. It drops a write for an unknown device or a topic of another shape with no reply. Since 1.1 it logs a warning on the `dkoi.mqtt` logger for an unknown control or a value that the control refuses.

## Set MQTT in the project file {#project}

A project file keeps the MQTT settings with the project. This project publishes with the prefix `factory1`, a topic built from the location of each device, and QoS 1:

```yaml src=samples/use-mqtt/project/dkoi.yaml norun="a project file; the command in this section serves it" env="dkoi 1.0.0"
```

[](#tab-keys) lists the keys of `transports.mqtt`:

::: table {#tab-keys kind=config}
MQTT keys of the project file
| Setting | Type | Default | Range | Description | Source |
|---|---|---|---|---|---|
| `enabled` | boolean | `false` | true or false | Turns MQTT on. | ../../src/dkoi/core/schema.py:617 |
| `url` | string | mqtt://localhost:1883 | `mqtt` or `mqtts` URL | Broker address. | ../../src/dkoi/core/schema.py:618 |
| `topic_prefix` | string | dkoi | any text | First part of every topic. | ../../src/dkoi/core/schema.py:619 |
| `telemetry_topic` | string | {prefix}/{device}/telemetry | template | Telemetry topic of each device. | ../../src/dkoi/core/schema.py:620 |
| `qos` | integer | 0 | 0, 1 or 2 | QoS of publish and subscribe. | ../../src/dkoi/core/schema.py:621 |
| `retain` | boolean | `false` | true or false | Broker keeps the last message. | ../../src/dkoi/core/schema.py:622 |
| `format` | string | json | `json`, `cbor`, `msgpack`, `protobuf` | Payload codec. | ../../src/dkoi/core/schema.py:623 |
:::

The telemetry template takes the variables of [](#tab-vars). A device without a `kind`, `site`, `area` or `line` value gets the default of the table. The server drops empty parts, so the topic never holds `//`.

::: table {#tab-vars kind=data}
Telemetry topic variables
| Parameter | Value |
|---|---|
| `{prefix}` | The topic prefix |
| `{device}` | The device ID |
| `{device_id}` | The device ID |
| `{kind}` | The `kind` of the device, or `unknown` |
| `{site}` | The `site` of the device, or `default` |
| `{area}` | The `area` of the device, or `default` |
| `{line}` | The `line` of the device, or `default` |
:::

Serve the project and read one topic. The device in the sample has the site `plant_a`, the line `water_loop` and the kind `pump`:

```command id=mq-project run="bash ../samples/with-broker.sh bash samples/use-mqtt/serve-project.sh" env="Bash 5.2; dkoi 1.0.0; Mosquitto 2.0"
mosquitto_sub -t 'factory1/#' -C 1 -v | cut -d' ' -f1
```

```output for=mq-project
factory1/plant_a/water_loop/pump/pump_01/telemetry
```

A `--mqtt` or `--mqtt-host` option on the command line replaces the whole `transports.mqtt` block of the project file. Each MQTT setting then returns to its default, unless another option of [](#tab-cli) sets it. Put the broker address in `url` to keep the project settings.

## Verify the configuration {#verify}

1. Start the broker, then start `dkoi serve` with MQTT on.
2. Run the subscribe command of [](#cli) with the prefix of the configuration.
3. Check that one topic arrives for each device on each step.

## Error messages {#errors}

[](#tab-errors) lists the messages and symptoms of the MQTT transport and their fixes.

::: table {#tab-errors kind=errors}
MQTT errors
| Message | Cause | Effect | Fix |
|---|---|---|---|
| `Unsupported MQTT URL scheme 'http'` | The URL scheme is not `mqtt` or `mqtts` | `dkoi serve` stops at start | Use a URL that starts with `mqtt://` or `mqtts://` |
| `MQTT URL must include a host` | The URL has no host name | `dkoi serve` stops at start | Add the host to the URL |
| No message arrives | The broker was not reachable when the server started | The MQTT transport stops and does not try again | Start the broker, then restart `dkoi serve` |
| Topics have the prefix `dkoi` | A command-line MQTT option replaced the project settings | The server ignores the project prefix and template | Remove `--mqtt` and `--mqtt-host`, and set `url` in the project file |
| A control write has no effect | The device, the control or the value is not valid | The server drops the write | Check the topic against `GET /devices/{id}/controls`, and send a value in the allowed range |
:::
