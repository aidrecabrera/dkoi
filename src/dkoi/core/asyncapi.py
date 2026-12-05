from typing import Any

from dkoi.core.device import Device
from dkoi.core.engine import Engine
from dkoi.core.schema import GeneratorConfig


def build_asyncapi_document(engine: Engine) -> dict[str, Any]:
    device_ids = sorted(engine.devices)
    device_messages = {
        f"{component_name(device_id)}Telemetry": _telemetry_message(device)
        for device_id, device in sorted(engine.devices.items())
    }

    return {
        "asyncapi": "2.6.0",
        "info": {
            "title": "dkoi simulated device streams",
            "version": "1.0.0",
            "description": "Generated contract for dkoi MQTT and WebSocket telemetry/control surfaces.",
        },
        "servers": {
            "mqtt": {
                "url": "mqtt://{host}:{port}",
                "protocol": "mqtt",
                "variables": {
                    "host": {"default": "localhost"},
                    "port": {"default": "1883"},
                },
            },
            "websocket": {
                "url": "ws://{host}:{port}",
                "protocol": "ws",
                "variables": {
                    "host": {"default": "localhost"},
                    "port": {"default": "8000"},
                },
            },
        },
        "channels": {
            _asyncapi_mqtt_telemetry_topic(engine): _mqtt_telemetry_channel(engine, device_ids),
            f"{engine.mqtt_topic_prefix}/{{deviceId}}/controls/{{controlName}}/set": _mqtt_control_channel(engine),
            "/events": _websocket_events_channel(),
            "/devices/{deviceId}/stream": _websocket_telemetry_channel(device_ids),
        },
        "components": {
            "messages": {
                **device_messages,
                **_control_messages(engine),
                "ControlCommand": {
                    "name": "ControlCommand",
                    "title": "Control command",
                    "payload": {"$ref": "#/components/schemas/ControlCommand"},
                },
                "DkoiEvent": {
                    "name": "DkoiEvent",
                    "title": "dkoi event",
                    "payload": {"$ref": "#/components/schemas/DkoiEvent"},
                },
            },
            "schemas": {
                **{
                    f"{component_name(device_id)}TelemetryPayload": _telemetry_payload_schema(device)
                    for device_id, device in sorted(engine.devices.items())
                },
                "ControlCommand": _control_command_schema(engine),
                "DkoiEvent": _event_schema(),
            },
        },
        "x-dkoi": {
            "deviceCount": len(device_ids),
            "devices": [
                _device_summary(device) for device in sorted(engine.devices.values(), key=lambda item: item.id)
            ],
        },
    }


_TOPIC_ATTRIBUTES = {"site": "site", "area": "area", "line": "line", "kind": "kind"}


def _mqtt_telemetry_channel(engine: Engine, device_ids: list[str]) -> dict[str, Any]:
    parameters: dict[str, Any] = {
        "deviceId": {"description": "Simulated device id.", "schema": _enum_schema(device_ids)},
    }
    template = engine.mqtt_telemetry_topic_template
    for placeholder, attribute in _TOPIC_ATTRIBUTES.items():
        if f"{{{placeholder}}}" in template:
            values = sorted({str(getattr(device, attribute) or "") for device in engine.devices.values()})
            parameters[placeholder] = {"description": f"Device {attribute}.", "schema": _enum_schema(values)}
    return {
        "description": "MQTT telemetry published by dkoi for each simulated device.",
        "parameters": parameters,
        "subscribe": {
            "operationId": "publishMqttTelemetry",
            "summary": "Publish device telemetry over MQTT.",
            "message": _telemetry_message_union(device_ids),
        },
    }


def _asyncapi_mqtt_telemetry_topic(engine: Engine) -> str:
    template = engine.mqtt_telemetry_topic_template
    return (
        template.replace("{prefix}", engine.mqtt_topic_prefix)
        .replace("{device}", "{deviceId}")
        .replace("{device_id}", "{deviceId}")
    )


def _websocket_telemetry_channel(device_ids: list[str]) -> dict[str, Any]:
    return {
        "description": "WebSocket telemetry stream for one simulated device.",
        "parameters": {
            "deviceId": {"description": "Simulated device id.", "schema": _enum_schema(device_ids)},
        },
        "subscribe": {
            "operationId": "streamWebSocketTelemetry",
            "summary": "Stream device telemetry over WebSocket.",
            "message": _telemetry_message_union(device_ids),
        },
    }


def _websocket_events_channel() -> dict[str, Any]:
    return {
        "description": "Versioned backend events consumed by the dkoi console.",
        "subscribe": {
            "operationId": "streamDkoiEvents",
            "summary": "Stream versioned backend events.",
            "message": {"$ref": "#/components/messages/DkoiEvent"},
        },
    }


def _mqtt_control_channel(engine: Engine) -> dict[str, Any]:
    control_names = sorted({control_name for device in engine.devices.values() for control_name in device.controls})
    return {
        "description": "MQTT control commands consumed by dkoi.",
        "parameters": {
            "deviceId": {"description": "Simulated device id.", "schema": _enum_schema(sorted(engine.devices))},
            "controlName": {"description": "Control name.", "schema": _enum_schema(control_names)},
        },
        "publish": {
            "operationId": "receiveMqttControl",
            "summary": "Receive a control command over MQTT.",
            "message": _control_message_union(engine),
        },
    }


def _control_message_union(engine: Engine) -> dict[str, Any]:
    refs = [
        {"$ref": f"#/components/messages/{_control_message_name(device_id, name)}"}
        for device_id, device in sorted(engine.devices.items())
        for name in sorted(device.controls)
    ]
    if not refs:
        return {"$ref": "#/components/messages/ControlCommand"}
    return refs[0] if len(refs) == 1 else {"oneOf": refs}


def _control_message_name(device_id: str, control: str) -> str:
    return f"{component_name(device_id)}{component_name(control)}Control"


def _control_messages(engine: Engine) -> dict[str, Any]:
    messages: dict[str, Any] = {}
    for device_id, device in sorted(engine.devices.items()):
        for name, control in sorted(device.controls.items()):
            value: dict[str, Any]
            if control.allowed is not None:
                value = {"type": "string", "enum": list(control.allowed)}
            elif control.type.lower() in {"float", "double", "number", "int", "integer"} or control.min is not None:
                value = {"type": "integer" if control.type.lower() in {"int", "integer"} else "number"}
                if control.min is not None:
                    value["minimum"] = control.min
                if control.max is not None:
                    value["maximum"] = control.max
            else:
                value = {}
            messages[_control_message_name(device_id, name)] = {
                "name": _control_message_name(device_id, name),
                "title": f"{device_id} {name}",
                "summary": f"Topic {engine.mqtt_topic_prefix}/{device_id}/controls/{name}/set. "
                "The payload is this object, or the value alone.",
                "payload": {
                    "type": "object",
                    "required": ["value"],
                    "additionalProperties": False,
                    "properties": {"value": value},
                },
            }
    return messages


def _telemetry_message_union(device_ids: list[str]) -> dict[str, Any]:
    refs = [{"$ref": f"#/components/messages/{component_name(device_id)}Telemetry"} for device_id in device_ids]
    if not refs:
        return {"$ref": "#/components/messages/ControlCommand"}
    if len(refs) == 1:
        return refs[0]
    return {"oneOf": refs}


def _telemetry_message(device: Device) -> dict[str, Any]:
    return {
        "name": f"{component_name(device.id)}Telemetry",
        "title": f"{device.id} telemetry",
        "payload": {"$ref": f"#/components/schemas/{component_name(device.id)}TelemetryPayload"},
    }


def _telemetry_payload_schema(device: Device) -> dict[str, Any]:
    properties: dict[str, Any] = {
        "ts": {
            "type": "number",
            "format": "double",
            "description": "Simulated time of the tick, as Unix seconds: runtime.epoch plus the tick number times the tick.",
        },
        "seq": {
            "type": "integer",
            "minimum": 0,
            "description": "Number of the tick, from 1. Every transport publishes the sample of one tick with the same seq.",
        },
    }
    required = ["ts", "seq"]

    for name, telemetry in device.telemetry.items():
        properties[name] = _signal_schema(telemetry)
        if telemetry.on_missing != "omit":
            required.append(name)

    return {
        "type": "object",
        "additionalProperties": False,
        "properties": properties,
        "required": required,
    }


# generators that can produce a value of None: a dropout, a formula whose input is missing,
# a schedule before its first event
GAP_GENERATORS = {"dropout", "formula", "schedule"}


def _signal_schema(signal: GeneratorConfig) -> dict[str, Any]:
    schema = _json_schema_for_signal_type(signal.type)
    if signal.on_missing == "null" and signal.generator in GAP_GENERATORS:
        schema["type"] = [schema["type"], "null"]
    schema["x-dkoi-generator"] = signal.generator
    if signal.unit:
        schema["x-unit"] = signal.unit
    minimum = signal.model_extra.get("min") if signal.model_extra else None
    maximum = signal.model_extra.get("max") if signal.model_extra else None
    if minimum is not None:
        schema["minimum"] = minimum
    if maximum is not None:
        schema["maximum"] = maximum
    if signal.initial is not None:
        schema["default"] = signal.initial
    return schema


def _json_schema_for_signal_type(signal_type: str) -> dict[str, Any]:
    normalized = signal_type.lower()
    if normalized in {"float", "double", "number"}:
        return {"type": "number", "format": "double"}
    if normalized in {"int", "integer"}:
        return {"type": "integer"}
    if normalized in {"bool", "boolean"}:
        return {"type": "boolean"}
    if normalized in {"enum", "str", "string"}:
        return {"type": "string"}
    return {"type": "string", "x-dkoi-type": signal_type}


def _control_command_schema(engine: Engine) -> dict[str, Any]:
    controls: dict[str, Any] = {}
    for device_id, device in sorted(engine.devices.items()):
        controls[device_id] = {
            name: {
                "type": control.type,
                "target": control.targets,
                "allowed": control.allowed,
                "min": control.min,
                "max": control.max,
            }
            for name, control in sorted(device.controls.items())
        }

    return {
        "oneOf": [
            {"type": "string"},
            {"type": "number"},
            {"type": "boolean"},
            {
                "type": "object",
                "additionalProperties": True,
                "properties": {"value": {}},
            },
        ],
        "x-dkoi-controls": controls,
    }


EVENT_TYPES = (
    "device.telemetry.updated",
    "scenario.status",
    "connection.pong",
    "alarm.raised",
    "alarm.cleared",
    "alarm.acked",
)


def _event_schema() -> dict[str, Any]:
    """The envelope of each /events message. It lists the event types and the payload of each:
    an alarm event carries the seq of the tick whose telemetry raised it."""
    telemetry = {
        "type": "object",
        "required": ["telemetry"],
        "properties": {"telemetry": {"type": "object", "additionalProperties": True}},
    }
    alarm = {
        "type": "object",
        "additionalProperties": False,
        "required": ["alarm", "severity"],
        "properties": {
            "alarm": {"type": "string"},
            "severity": {"type": "string"},
            "priority": {"type": "integer", "minimum": 1, "maximum": 1000},
        },
    }
    status = {"type": "object", "required": ["active"], "properties": {"active": {"type": "string"}}}
    empty = {"type": "object", "additionalProperties": False, "properties": {}}
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["type", "version", "ts", "payload"],
        "properties": {
            "type": {"type": "string", "enum": list(EVENT_TYPES)},
            "version": {"type": "integer", "minimum": 1},
            "ts": {"type": "string", "format": "date-time"},
            "seq": {"type": "integer", "minimum": 0},
            "deviceId": {"type": "string"},
            "payload": {"anyOf": [telemetry, alarm, status, empty]},
        },
    }


def _device_summary(device: Device) -> dict[str, Any]:
    return {
        "id": device.id,
        "kind": device.kind,
        "site": device.site,
        "area": device.area,
        "line": device.line,
        "tags": device.tags,
        "telemetry": sorted(device.telemetry),
        "controls": sorted(device.controls),
        "alarms": sorted(device.alarms),
    }


def _enum_schema(values: list[str]) -> dict[str, Any]:
    schema: dict[str, Any] = {"type": "string"}
    if values:
        schema["enum"] = values
    return schema


def component_name(raw: str) -> str:
    return "".join(part.capitalize() for part in raw.replace("-", "_").split("_") if part) or "Device"


def build_asyncapi3_document(engine: Engine) -> dict[str, Any]:
    """The same contract in AsyncAPI 3.0, where each operation says whether dkoi sends or receives.

    In 2.x, `subscribe` describes the messages that the application sends; 3.0 names that action `send`.
    """
    legacy = build_asyncapi_document(engine)
    channels: dict[str, Any] = {}
    operations: dict[str, Any] = {}
    for index, (address, channel) in enumerate(legacy["channels"].items()):
        channel_id = _channel_id(address, index)
        parameters = {
            name: {"description": item.get("description", ""), "enum": item["schema"]["enum"]}
            for name, item in channel.get("parameters", {}).items()
            if item.get("schema", {}).get("enum")
        }
        for key, action in (("subscribe", "send"), ("publish", "receive")):
            if key not in channel:
                continue
            operation = channel[key]
            refs = operation["message"].get("oneOf", [operation["message"]])
            messages = {ref["$ref"].rsplit("/", 1)[1]: {"$ref": ref["$ref"]} for ref in refs}
            channels[channel_id] = {
                "address": address,
                "description": channel.get("description", ""),
                "messages": messages,
                **({"parameters": parameters} if parameters else {}),
            }
            operations[operation["operationId"]] = {
                "action": action,
                "summary": operation.get("summary", ""),
                "channel": {"$ref": f"#/channels/{channel_id}"},
                "messages": [{"$ref": f"#/channels/{channel_id}/messages/{name}"} for name in messages],
            }
    servers = {
        name: {
            "host": server["url"].split("://", 1)[1],
            "protocol": server["protocol"],
            "variables": server.get("variables", {}),
        }
        for name, server in legacy["servers"].items()
    }
    return {
        "asyncapi": "3.0.0",
        "info": legacy["info"],
        "servers": servers,
        "channels": channels,
        "operations": operations,
        "components": legacy["components"],
        "x-dkoi": legacy["x-dkoi"],
    }


def _channel_id(address: str, index: int) -> str:
    words = [part for part in address.replace("{", "").replace("}", "").replace("/", " ").split() if part]
    return "".join(word[:1].upper() + word[1:] for word in words) or f"channel{index}"
