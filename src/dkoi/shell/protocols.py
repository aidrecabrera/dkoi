from typing import Any

from fastapi import APIRouter

from dkoi.core.kafka import build_kafka_topic_map
from dkoi.core.modbus import extended_fields, is_extended, project_modbus_map
from dkoi.core.opcua import build_opcua_nodes
from dkoi.core.engine import Engine


def build_protocols_router(engine: Engine) -> APIRouter:
    router = APIRouter()

    @router.get("/protocols")
    async def get_protocols() -> dict[str, Any]:
        return build_protocol_map(engine)

    return router


def build_protocol_map(engine: Engine) -> dict[str, Any]:
    modbus_rows = project_modbus_map(engine).rows
    opcua_nodes = build_opcua_nodes(
        engine,
        namespace=str(engine.transport_capabilities.get("opcua", {}).get("namespace", "urn:dkoi")),
    )
    kafka_transport = engine.transport_capabilities.get("kafka", {})
    kafka_topics = build_kafka_topic_map(
        engine,
        topic_prefix=str(kafka_transport.get("topicPrefix", "dkoi")),
        payload_format=str(kafka_transport.get("format", "json")),
    )
    return {
        "transports": engine.transport_capabilities,
        "devices": [
            _device_protocol_map(
                engine,
                device_id,
                modbus_rows=modbus_rows,
                opcua_nodes=opcua_nodes,
                kafka_topics=kafka_topics,
            )
            for device_id in sorted(engine.devices)
        ],
    }


def _device_protocol_map(
    engine: Engine,
    device_id: str,
    *,
    modbus_rows: list[Any],
    opcua_nodes: list[Any],
    kafka_topics: list[Any],
) -> dict[str, Any]:
    device = engine.devices[device_id]
    control_names = sorted(device.controls)
    file_transport = engine.transport_capabilities.get("file", {})
    webhook_transport = engine.transport_capabilities.get("webhook", {})
    return {
        "deviceId": device_id,
        "rest": {
            "deviceUrl": f"/devices/{device_id}",
            "telemetryUrl": f"/devices/{device_id}/telemetry",
            "alarmUrl": f"/devices/{device_id}/alarms",
            "controlUrls": {name: f"/devices/{device_id}/controls/{name}" for name in control_names},
        },
        "websocket": {
            "deviceStream": f"/devices/{device_id}/stream",
        },
        "mqtt": {
            "enabled": bool(engine.transport_capabilities.get("mqtt", {}).get("enabled")),
            "telemetryTopic": _mqtt_telemetry_topic(engine, device),
            "controlTopics": {
                name: f"{engine.mqtt_topic_prefix}/{device_id}/controls/{name}/set" for name in control_names
            },
        },
        "opcua": {
            "nodes": [
                _opcua_node_summary(node)
                for node in opcua_nodes
                if (node.source == "device" and node.browse_name == device_id)
                or _node_belongs_to_device(node, device_id)
            ],
        },
        "modbus": {
            "registers": [
                _modbus_register_summary(row, is_extended(modbus_rows))
                for row in modbus_rows
                if row.device == device_id
            ],
        },
        "kafka": {
            "topics": [_kafka_topic_summary(topic) for topic in kafka_topics if topic.device == device_id],
        },
        "file": {
            "enabled": bool(file_transport.get("enabled")),
            "path": str(file_transport.get("path", "")),
            "format": str(file_transport.get("format", "jsonl")),
            "includeMetadata": bool(file_transport.get("includeMetadata", False)),
            "recordFields": ["ts", "seq", "device", "telemetry"],
        },
        "webhook": {
            "enabled": bool(webhook_transport.get("enabled")),
            "url": str(webhook_transport.get("url", "")),
            "timeout": webhook_transport.get("timeout"),
            "includeMetadata": bool(webhook_transport.get("includeMetadata", False)),
            "headerNames": webhook_transport.get("headerNames", []),
            "deviceHeader": "X-Dkoi-Device",
        },
    }


def _mqtt_telemetry_topic(engine: Engine, device: Any) -> str:
    return (
        engine.mqtt_telemetry_topic_template.replace("{prefix}", engine.mqtt_topic_prefix)
        .replace("{site}", device.site or "")
        .replace("{area}", device.area or "")
        .replace("{line}", device.line or "")
        .replace("{kind}", device.kind or "")
        .replace("{device}", device.id)
        .replace("{device_id}", device.id)
    )


def _node_belongs_to_device(node: Any, device_id: str) -> bool:
    return str(node.source or "").startswith(f"{device_id}.") or f"/{device_id}/" in node.path


def _opcua_node_summary(node: Any) -> dict[str, Any]:
    return {
        "nodeId": node.node_id,
        "path": node.path,
        "browseName": node.browse_name,
        "nodeClass": node.node_class,
        "dataType": node.data_type,
        "access": node.access,
        "source": node.source,
        "unit": node.unit,
    }


def _modbus_register_summary(row: Any, extended: bool) -> dict[str, Any]:
    summary = {
        "name": row.name,
        "path": row.path,
        "kind": row.kind,
        "table": row.table,
        "address": row.address,
        "dataType": row.data_type,
        "unit": row.unit,
        "access": row.access,
    }
    if extended:
        fields = extended_fields(row)
        summary |= {
            "unitId": row.unit_id,
            "register": row.register,
            "encoding": fields["encoding"],
            "wordOrder": fields["word_order"] or None,
            "scale": row.encoding.scale,
            "offset": row.encoding.offset,
        }
    return summary


def _kafka_topic_summary(topic: Any) -> dict[str, Any]:
    return {
        "name": topic.name,
        "direction": topic.direction,
        "key": topic.key,
        "payloadFormat": topic.payload_format,
        "fields": topic.fields,
        "controls": topic.controls,
    }
