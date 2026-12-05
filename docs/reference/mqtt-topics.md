---
title: MQTT topic reference
doc_number: DK1A-03-REF-(11)
handbook: DKOI SIMULATOR HANDBOOK
part: REFERENCE
section: "3"
subsection: "3.11"
subsystem: MQTT TOPICS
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
related:
  - title: Connect dkoi to an MQTT broker
    type: how-to guide
    number: DK1A-02-PROC-(7)
    file: ../how-to/use-mqtt.md
  - title: Payload and codec reference
    type: reference
    number: DK1A-03-REF-(12)
    file: payloads.md
  - title: Transport adapter reference
    type: reference
    number: DK1A-03-REF-(8)
    file: adapters.md
  - title: Project file reference
    type: reference
    number: DK1A-03-REF-(2)
    file: project-schema.md
---

## Overview {#overview}

The MQTT transport publishes telemetry to the broker and receives control writes from it. The transport is on when the project file sets `transports.mqtt.enabled`, or when `serve` receives `--mqtt` or `--mqtt-host`. The broker address is in the `url` setting, or in the command-line option. The topic prefix and the telemetry template set the topics of the transport.

## Topic prefix {#prefix}

The topic prefix is the first part of every topic. The `transports.mqtt.topic_prefix` setting and the `--mqtt-topic-prefix` option set it, and it defaults to `dkoi`. The server removes leading and trailing slashes from the prefix. A prefix that is empty after that removal becomes `dkoi`.

## Telemetry topics {#telemetry}

Each device publishes to one topic on each step of the simulation. The topic comes from the template `transports.mqtt.telemetry_topic`, which defaults to `{prefix}/{device}/telemetry`. [](#tab-variables) lists the variables that the template accepts.

::: table {#tab-variables kind=data}
Telemetry template variables
| Parameter | Value |
|---|---|
| `{prefix}` | The topic prefix, `dkoi` by default |
| `{device}` | The device id |
| `{device_id}` | The same value as `{device}` |
| `{kind}` | The device kind, or `unknown` when the device has none |
| `{site}` | The device site, or `default` when the device has none |
| `{area}` | The device area, or `default` when the device has none |
| `{line}` | The device line, or `default` when the device has none |
:::

The renderer removes empty parts of the topic, so a variable that a device lacks does not leave a double slash. A template that uses the site and line variables therefore works for devices without those keys.

## Control topics {#control}

The server subscribes to the pattern `{prefix}/+/controls/+/set`. A client writes a control by publishing to `{prefix}/{device_id}/controls/{name}/set`. Since 1.5 it also subscribes to the control topic of each device, which `transports.mqtt.control_topic` sets, with `{control}` for the control name. By default it is the telemetry topic with its last level replaced by `controls/{control}/set`. For example, the telemetry topic `{prefix}/{site}/{line}/{device}/telemetry` gives `pump_01` the control topic `controls/sp/set` under `dkoi/plant_a/line_1/pump_01`.

The server applies the write with the checks of the control reference, and ignores a topic with another shape. MQTT has no reply to a publish, so the server logs a write that a check refuses as a warning on the `dkoi.mqtt` logger and skips it.

The payload is either a JSON object with the key `value`, such as `{"value": 75.0}`, or a plain value. [](#tab-payload) lists the key of a JSON payload. The server parses a payload that starts with a brace as JSON, with a `value` key. It reads any other payload as text.

::: table {#tab-payload kind=api-params}
Control payload
| Parameter | Type | Unit | Range | Default | Description |
|---|---|---|---|---|---|
| `value` | any | per control | allowed values | none | Value to write. |
:::

## Results, status and alarm events {#status}

Since 1.5, `transports.mqtt.status: true` turns on these topics; without it, dkoi publishes no new topic, so a wildcard subscriber sees what it saw before:

- The result of each write, on the control topic with `result` in place of `set`. The result is `{"status": "ok"}`, or `{"status": "rejected", "reason": "..."}`, with the `seq` of the write.
- A retained `{prefix}/status` of `{"state": "online"}` while dkoi runs, and `{"state": "offline"}` when it stops. The broker publishes the offline state as the last will when dkoi dies, within 1.5 times `keepalive`. Each connection keeps one client ID while dkoi runs, such as `dkoipub` or `dkoisub` plus a random part. A reconnect takes over the old session, so the broker sends the old will before the new online state.
- Alarm events, on the alarm topic `{prefix}/{device}/alarms/{alarm}` plus the level `/events`. A publish to the alarm topic plus `/ack` acknowledges the alarm.

With `transports.mqtt.version: "5"`, a write that carries an MQTT v5 response topic gets its result there, with the request's correlation data, whether or not `status` is on.

`transports.mqtt.report: exception` publishes a device only when a field changed by more than `transports.mqtt.deadband`, or a text field changed, since the device's last message.

## Quality of service and retain {#qos}

The `qos` setting, with the values 0, 1 or 2, applies to every telemetry message and to the control subscription. The `retain` setting decides whether the broker keeps the last telemetry message of each topic. The default values are 0 and false.

## Errors {#errors}

Without `status` or a response topic, the server does not reply to a control message. [](#tab-errors) lists the cases in which a message has no effect.

::: table {#tab-errors kind=errors}
Messages with no effect
| Message | Cause | Effect | Fix |
|---|---|---|---|
| Other topic shape | Topic is not a control topic | Ignored | Use the control topic |
| Unknown device | Device id not on the server | Ignored | Use a listed device id |
| Failed check | Value breaks a limit | Ignored | Send an allowed value |
| Invalid JSON | Payload starts with a brace | Ignored | Send valid JSON |
:::

## Example {#example}

The command below starts a broker and a server with the device of the device schema reference. It then waits for the first message that the server publishes under the prefix, and prints its topic:

```command id=code-topic run="bash ../samples/with-broker.sh bash samples/mqtt-topics/run.sh" env="Bash 5.2; dkoi 1.0.0"
dkoi serve samples/device-schema --mqtt-host 127.0.0.1 --mqtt-port 1883
mosquitto_sub -t 'dkoi/#' -C 1 -v
```

```output for=code-topic
dkoi/pump_station_01/telemetry
```
