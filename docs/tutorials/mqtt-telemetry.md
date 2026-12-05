---
title: Publish telemetry and take controls over MQTT
doc_number: DK1A-01-TUT-(5)
handbook: DKOI SIMULATOR HANDBOOK
part: GETTING STARTED
section: "1"
subsection: "1.5"
subsystem: MQTT TELEMETRY
prefix: DKS
doc_type: tutorial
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
  - term: Mosquitto
    reason: name of the MQTT broker used in the steps
related:
  - title: Build your first simulated device
    type: tutorial
    number: DK1A-01-TUT-(3)
    file: first-device.md
  - title: Connect dkoi to an MQTT broker
    type: how-to guide
    number: DK1A-02-PROC-(7)
    file: ../how-to/use-mqtt.md
  - title: MQTT topic reference
    type: reference
    number: DK1A-03-REF-(11)
    file: ../reference/mqtt-topics.md
---

## What you will build {#goal}

You will publish the telemetry of a compressor to an MQTT broker. Then you will send two controls to the compressor through the broker and read the results from the telemetry topic. The steps use a local Mosquitto broker and need no other device.

## Before you start {#before}

You need the following:

- dkoi 1.0.0, installed as described in the handbook page Install dkoi.
- Mosquitto, with the `mosquitto` broker and the `mosquitto_sub` and `mosquitto_pub` clients.
- A terminal open in the dkoi folder for each of the three terminals this tutorial uses.

The dkoi folder contains `mosquitto.conf`, which listens on port 1883 and accepts anonymous clients. The steps use that file.

## Start the broker {#broker}

The broker carries the messages between dkoi and the clients. Start it first, so that the simulator can connect when it starts.

1. Start Mosquitto with the configuration file of the dkoi folder:

   ```command id=mqt-broker norun="runs until stopped; the checks in the stages below start a broker on a free port" env="Bash 5.2; mosquitto 2"
   mosquitto -c mosquitto.conf
   ```

2. Leave this terminal running and open a second terminal for the next steps.

## Write a device schema {#schema}

The compressor schema has three telemetry fields, two controls and one alarm. The `pressure_setpoint` control sets the target of `pressure_bar`. The `compressor_state` control turns the vibration signal on and off.

1. Create the folder for the schema:

   ```command id=mqt-mkdir norun="creates a folder in the reader's workspace" env="Bash 5.2"
   mkdir mqtt-telemetry
   ```

2. Create the file `mqtt-telemetry/compressor.yaml` with this content:

   ```yaml src=samples/mqtt-telemetry/compressor.yaml norun="a device schema; the simulator in the next stage reads it" env="dkoi 1.0.0"
   ```

The `interval` of `1s` makes the simulator publish one message for each device every second.

## Start the simulator with MQTT {#serve}

The `--mqtt` option gives the broker address. It turns on the MQTT transport, so the simulator publishes telemetry and listens for controls.

1. Start the simulator with the broker address:

   ```command id=mqt-serve norun="runs until stopped; the checks in the stages below start it on a free port" env="Bash 5.2; dkoi 1.0.0"
   uv run dkoi serve mqtt-telemetry --mqtt localhost:1883
   ```

The startup summary has an MQTT line with the broker address, the `json` format and the topic prefix `dkoi`. Press `Ctrl-C` in the terminal of the simulator when you finish the stages below.

## Read the telemetry {#subscribe}

The simulator publishes one message for each device at each tick. The telemetry topic of a device is `dkoi/{device}/telemetry`. The `+` wildcard matches one topic level, so the pattern below matches every device.

1. Subscribe to the telemetry of all devices and print the field names of the first message:

   ```command id=mqt-sub run="bash ../samples/with-broker.sh bash samples/mqtt-telemetry-checks/checks.sh subscribe" env="Bash 5.2; mosquitto-clients 2"
   mosquitto_sub -h localhost -p 1883 \
       -t "dkoi/+/telemetry" -C 1 \
       | grep -o '"[a-z_]*":'
   ```

The message holds the timestamp, the tick number `seq` and the four telemetry fields of the compressor:

```output for=mqt-sub
"ts":
"seq":
"pressure_bar":
"motor_temp_c":
"vibration_rms":
"run_state":
```

## Send a control {#control}

Publish a control message to `dkoi/{device}/controls/{name}/set`. The payload is a JSON object with a `value` key. The simulator reads the new value and moves the target of the field.

1. Set the pressure setpoint to 12.0 bar:

   ```command id=mqt-control run="bash ../samples/with-broker.sh bash samples/mqtt-telemetry-checks/checks.sh control" env="Bash 5.2; mosquitto-clients 2; Python 3"
   mosquitto_pub -h localhost -p 1883 \
       -t dkoi/compressor-01/controls/pressure_setpoint/set \
       -m '{"value": 12.0}'
   sleep 8
   mosquitto_sub -h localhost -p 1883 \
       -t dkoi/compressor-01/telemetry -C 1 \
       | python3 -c 'import json, sys
   print(round(json.load(sys.stdin)["pressure_bar"]))'
   ```

The command waits eight seconds and then prints the pressure, rounded to a whole number. The pressure rises by 0.5 bar each second, from 8.5 to the new setpoint:

```output for=mqt-control
12
```

dkoi ignores a control message that the device rejects, such as a value above the maximum of the control. The broker gives no reply in that case. Read the telemetry to confirm that the value changed.

## Turn the compressor off {#off}

The `compressor_state` control accepts the values `ON` and `OFF`. When the value is `OFF`, the sine wave of `vibration_rms` stops and the field reads 0.

1. Publish the value `OFF` and read the vibration after two seconds:

   ```command id=mqt-off run="bash ../samples/with-broker.sh bash samples/mqtt-telemetry-checks/checks.sh off" env="Bash 5.2; mosquitto-clients 2; Python 3"
   mosquitto_pub -h localhost -p 1883 \
       -t dkoi/compressor-01/controls/compressor_state/set \
       -m '{"value": "OFF"}'
   sleep 2
   mosquitto_sub -h localhost -p 1883 \
       -t dkoi/compressor-01/telemetry -C 1 \
       | python3 -c 'import json, sys
   print(round(json.load(sys.stdin)["vibration_rms"]))'
   ```

The command prints the vibration after the change:

```output for=mqt-off
0
```

To turn the compressor back on, publish the value `ON` to the same topic.

## Change the topic prefix {#topics}

The prefix is the first level of every topic. The default is `dkoi`. The `--mqtt-topic-prefix` option changes it, and the topics of every device change with it.

1. Stop the previous simulator and start it with the prefix `myplant`:

   ```command id=mqt-prefix norun="runs until stopped; the check below starts it on a free port with the same option" env="Bash 5.2; dkoi 1.0.0"
   uv run dkoi serve mqtt-telemetry \
       --mqtt localhost:1883 --mqtt-topic-prefix myplant
   ```

2. Subscribe to the telemetry under the new prefix and print the topic of the first message:

   ```command id=mqt-prefix-sub run="bash ../samples/with-broker.sh bash samples/mqtt-telemetry-checks/checks.sh prefix" env="Bash 5.2; mosquitto-clients 2"
   mosquitto_sub -h localhost -p 1883 \
       -t "myplant/+/telemetry" -C 1 -v \
       | cut -d' ' -f1
   ```

The command prints the topic of the message:

```output for=mqt-prefix-sub
myplant/compressor-01/telemetry
```

The control topics follow the same prefix. The simulator subscribes to `{prefix}/+/controls/+/set`.

### Topic templates and other options

The `--mqtt-telemetry-topic` option replaces the telemetry topic template. The template takes these variables:

- `{prefix}`, the topic prefix.
- `{device}`, the device ID.
- `{kind}`, `{site}`, `{area}` and `{line}`, the fields of the device schema.

For example, `{prefix}/{kind}/{device}/data` publishes the compressor to `dkoi/screw-compressor/compressor-01/data`.

Three more options change how dkoi publishes:

- `--mqtt-qos 1` publishes and subscribes with quality of service 1, which delivers each message at least once.
- `--mqtt-retain` makes the broker keep the last telemetry message of each device.
- `--fmt cbor` or `--fmt msgpack` publishes binary payloads instead of JSON.

## Next steps {#next}

- To connect dkoi to a broker in a production setting, see the how-to guide Connect dkoi to an MQTT broker.
- For the full list of topics and payload fields, see the MQTT topic reference.
- To script a fault on a device and check the result, continue with the tutorial Script a pump failure with assertions.
