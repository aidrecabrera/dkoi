from dataclasses import dataclass
from typing import Any

from dkoi.core.asyncapi import build_asyncapi_document, component_name
from dkoi.core.engine import Engine
from dkoi.core.payload_schema import schema_errors
from dkoi.core.influx import render_influx_line_protocol
from dkoi.core.kafka import build_kafka_topic_map
from dkoi.core.modbus import project_modbus_map
from dkoi.core.opcua import build_opcua_nodes
from dkoi.shell.app import create_app
from dkoi.shell.metrics import render_prometheus_metrics
from dkoi.shell.mqtt_client import MqttClient, MqttSettings


@dataclass(frozen=True)
class AdapterConformanceFinding:
    surface: str
    subject: str
    passed: bool
    message: str


def run_adapter_conformance(engine: Engine) -> list[AdapterConformanceFinding]:
    findings: list[AdapterConformanceFinding] = []
    findings.extend(_check_openapi(engine))
    findings.extend(_check_asyncapi(engine))
    findings.extend(_check_mqtt(engine))
    findings.extend(_check_opcua(engine))
    findings.extend(_check_modbus(engine))
    findings.extend(_check_kafka(engine))
    findings.extend(_check_influx(engine))
    findings.extend(_check_metrics(engine))
    return findings


def conformance_passed(findings: list[AdapterConformanceFinding]) -> bool:
    return all(finding.passed for finding in findings)


def _check_openapi(engine: Engine) -> list[AdapterConformanceFinding]:
    openapi = create_app(engine).openapi()
    paths = openapi.get("paths", {})
    expected = [
        "/devices",
        "/devices/{device_id}",
        "/devices/{device_id}/telemetry",
        "/devices/{device_id}/telemetry/{field}",
        "/devices/{device_id}/controls",
        "/devices/{device_id}/controls/{name}",
        "/devices/{device_id}/alarms",
    ]
    return [
        _finding("openapi", path, path in paths, "REST path is documented" if path in paths else "REST path missing")
        for path in expected
    ]


def _check_asyncapi(engine: Engine) -> list[AdapterConformanceFinding]:
    asyncapi = build_asyncapi_document(engine)
    channels: dict[str, Any] = asyncapi.get("channels", {})
    telemetry_channel = _asyncapi_telemetry_channel(engine)
    control_channel = f"{engine.mqtt_topic_prefix}/{{deviceId}}/controls/{{controlName}}/set"
    websocket_channel = "/devices/{deviceId}/stream"
    findings = [
        _finding("asyncapi", telemetry_channel, telemetry_channel in channels, "MQTT telemetry channel is documented"),
        _finding("asyncapi", control_channel, control_channel in channels, "MQTT control channel is documented"),
        _finding(
            "asyncapi", websocket_channel, websocket_channel in channels, "WebSocket stream channel is documented"
        ),
    ]

    enum_values = (
        channels.get(telemetry_channel, {}).get("parameters", {}).get("deviceId", {}).get("schema", {}).get("enum", [])
    )
    findings.append(
        _finding(
            "asyncapi",
            "deviceId enum",
            sorted(enum_values) == sorted(engine.devices),
            "AsyncAPI device enum matches loaded devices",
        )
    )
    return findings


def _check_mqtt(engine: Engine) -> list[AdapterConformanceFinding]:
    client = MqttClient(
        engine,
        MqttSettings(
            host="localhost",
            topic_prefix=engine.mqtt_topic_prefix,
            telemetry_topic_template=engine.mqtt_telemetry_topic_template,
        ),
    )
    findings = [
        _finding(
            "mqtt",
            "control subscription",
            client.control_subscription_topic() == f"{engine.mqtt_topic_prefix}/+/controls/+/set",
            "MQTT control subscription matches prefix",
        )
    ]
    for device_id in sorted(engine.devices):
        topic = client.telemetry_topic(device_id)
        findings.append(
            _finding(
                "mqtt",
                device_id,
                "{" not in topic and "//" not in topic and device_id in topic,
                f"MQTT telemetry topic renders as {topic}",
            )
        )
    return findings


def _check_opcua(engine: Engine) -> list[AdapterConformanceFinding]:
    nodes = build_opcua_nodes(engine)
    sources = {node.source for node in nodes}
    findings = []
    for device in sorted(engine.devices.values(), key=lambda item: item.id):
        for field in sorted(device.telemetry):
            source = f"{device.id}.{field}"
            findings.append(_finding("opcua", source, source in sources, "OPC UA node source exists for telemetry"))
        for control in sorted(device.controls):
            source = f"{device.id}.controls.{control}"
            findings.append(_finding("opcua", source, source in sources, "OPC UA node source exists for control"))
        for alarm in sorted(device.alarms):
            source = f"{device.id}.alarms.{alarm}"
            findings.append(_finding("opcua", source, source in sources, "OPC UA node source exists for alarm"))
    return findings


def _check_modbus(engine: Engine) -> list[AdapterConformanceFinding]:
    modbus_map = project_modbus_map(engine)
    rows = modbus_map.rows
    row_paths = {row.path for row in rows}
    findings = []
    for device in sorted(engine.devices.values(), key=lambda item: item.id):
        for field, signal in sorted(device.telemetry.items()):
            if _modbus_mapped_type(signal.type):
                path = f"{device.id}.{field}"
                findings.append(_finding("modbus", path, path in row_paths, "Modbus row exists for mapped telemetry"))
        for control, config in sorted(device.controls.items()):
            if _modbus_mapped_type(config.type):
                path = f"{device.id}.controls.{control}"
                findings.append(_finding("modbus", path, path in row_paths, "Modbus row exists for mapped control"))

    findings.append(
        _finding(
            "modbus",
            "register addresses",
            not modbus_map.problems,
            "; ".join(modbus_map.problems) or "Modbus addresses do not overlap within each unit and table",
        )
    )
    return findings


def _check_kafka(engine: Engine) -> list[AdapterConformanceFinding]:
    topics = build_kafka_topic_map(engine)
    telemetry_topics = {topic.device: topic for topic in topics if topic.direction == "publish"}
    control_topics = {topic.device: topic for topic in topics if topic.direction == "consume"}
    findings = []
    for device in sorted(engine.devices.values(), key=lambda item: item.id):
        telemetry_topic = telemetry_topics.get(device.id)
        findings.append(
            _finding(
                "kafka",
                f"{device.id}.telemetry",
                telemetry_topic is not None and telemetry_topic.fields == sorted(device.telemetry),
                "Kafka telemetry topic covers device fields",
            )
        )
        if device.controls:
            control_topic = control_topics.get(device.id)
            findings.append(
                _finding(
                    "kafka",
                    f"{device.id}.controls",
                    control_topic is not None and control_topic.controls == sorted(device.controls),
                    "Kafka control topic covers device controls",
                )
            )
    return findings


def _check_influx(engine: Engine) -> list[AdapterConformanceFinding]:
    rendered = render_influx_line_protocol(engine)
    return [
        _finding(
            "influx",
            device_id,
            f"device={_escape_influx_tag(device_id)}" in rendered,
            "Influx line output contains device tag",
        )
        for device_id in sorted(engine.devices)
    ]


def _check_metrics(engine: Engine) -> list[AdapterConformanceFinding]:
    rendered = render_prometheus_metrics(engine)
    findings = [
        _finding("metrics", "dkoi_devices_total", "dkoi_devices_total" in rendered, "Device count metric exists")
    ]
    for device_id in sorted(engine.devices):
        findings.append(
            _finding(
                "metrics",
                device_id,
                f'device="{_escape_prometheus_label(device_id)}"' in rendered,
                "Metrics contain device label",
            )
        )
    return findings


def _asyncapi_telemetry_channel(engine: Engine) -> str:
    return (
        engine.mqtt_telemetry_topic_template.replace("{prefix}", engine.mqtt_topic_prefix)
        .replace("{device}", "{deviceId}")
        .replace("{device_id}", "{deviceId}")
    )


def _modbus_mapped_type(type_name: str) -> bool:
    return type_name.lower() in {"float", "double", "number", "int", "integer", "bool", "boolean"}


def _escape_influx_tag(value: str) -> str:
    return value.replace("\\", "\\\\").replace(" ", "\\ ").replace(",", "\\,").replace("=", "\\=")


def _escape_prometheus_label(value: str) -> str:
    return value.replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')


def _finding(surface: str, subject: str, passed: bool, message: str) -> AdapterConformanceFinding:
    return AdapterConformanceFinding(surface=surface, subject=subject, passed=passed, message=message)


def run_runtime_conformance(engine: Engine, ticks: int) -> list[AdapterConformanceFinding]:
    """Run the engine and check every payload that the transports would send against the AsyncAPI schemas.

    The REST telemetry, the MQTT, Kafka and WebSocket stream payloads, the /events messages and the
    file records all come from the same tick sample, so each surface is checked on every tick.
    """
    document = build_asyncapi_document(engine)
    schemas = document["components"]["schemas"]
    event_schema = schemas["DkoiEvent"]
    subscription = engine.bus.subscribe("conformance", maxsize=ticks + 1)
    problems: dict[tuple[str, str], list[str]] = {}
    checked: dict[tuple[str, str], int] = {}

    def check(surface: str, device_id: str, value: Any, schema: dict[str, Any]) -> None:
        key = (surface, device_id)
        checked[key] = checked.get(key, 0) + 1
        errors = schema_errors(value, schema)
        if errors:
            problems.setdefault(key, []).extend(errors)

    try:
        for _ in range(ticks):
            engine.tick()
            event = subscription.get_nowait()
            if event is None:
                continue
            for device_id, sample in event.samples.items():
                payload_schema = schemas[f"{component_name(device_id)}TelemetryPayload"]
                flat = event.payload(device_id)
                check("mqtt/kafka/websocket stream", device_id, flat, payload_schema)
                check("file", device_id, {"ts": event.ts, "seq": event.seq, **sample.values}, payload_schema)
                device = engine.devices[device_id]
                rest = {"ts": device.last_tick_time, "seq": engine.tick_count, **device.published_state()}
                check("rest", device_id, rest, payload_schema)
                envelope = {
                    "type": "device.telemetry.updated",
                    "version": 1,
                    "ts": "2026-01-01T00:00:00+00:00",
                    "seq": event.seq,
                    "deviceId": device_id,
                    "payload": {"telemetry": sample.values},
                }
                check("websocket events", device_id, envelope, event_schema)
    finally:
        subscription.close()

    findings = []
    for (surface, device_id), count in sorted(checked.items()):
        errors = problems.get((surface, device_id), [])
        message = f"{count} payload(s) match the contract" if not errors else f"{len(errors)} violation(s); {errors[0]}"
        findings.append(AdapterConformanceFinding(f"runtime {surface}", device_id, not errors, message))
    return findings
