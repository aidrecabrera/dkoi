from dataclasses import asdict, dataclass
from typing import Any

from dkoi.core.asyncapi import build_asyncapi_document, component_name
from dkoi.core.engine import Engine
from dkoi.core.kafka import build_kafka_topic_map
from dkoi.core.modbus import ModbusMapRow, allocate, extended_fields, lock_path, read_lock
from dkoi.core.opcua import build_opcua_nodes
from dkoi.core.topics import render_mqtt_topic_template


@dataclass(frozen=True)
class Change:
    contract: str
    location: str
    kind: str
    detail: str


def _modbus(engine: Engine) -> dict[str, ModbusMapRow]:
    rows = allocate(engine, read_lock(lock_path(engine))).rows  # reads the lockfile, never writes it
    return {row.path: row for row in rows}


def _modbus_shape(row: ModbusMapRow) -> dict[str, Any]:
    extra = extended_fields(row)
    return {
        "unit": row.unit_id,
        "table": row.table,
        "address": row.address,
        "type": extra["encoding"],
        "word order": extra["word_order"] or None,
        "scale": row.encoding.scale,
        "offset": row.encoding.offset,
    }


def diff_modbus(base: Engine, head: Engine) -> list[Change]:
    before, after = _modbus(base), _modbus(head)
    changes = []
    for path in sorted(before.keys() - after.keys()):
        changes.append(Change("modbus", path, "breaking", f"register {before[path].address} removed"))
    for path in sorted(after.keys() - before.keys()):
        changes.append(Change("modbus", path, "additive", f"new {after[path].table} {after[path].address}"))
    for path in sorted(before.keys() & after.keys()):
        old, new = _modbus_shape(before[path]), _modbus_shape(after[path])
        for key in old:
            if old[key] != new[key]:
                changes.append(Change("modbus", path, "breaking", f"{key} {old[key]} -> {new[key]}"))
    return changes


def _nodes(engine: Engine) -> dict[str, Any]:
    namespace = str(engine.transport_capabilities.get("opcua", {}).get("namespace", "urn:dkoi"))
    return {
        node.source: node
        for node in build_opcua_nodes(engine, namespace)
        if node.source and node.node_class != "object"
    }


def diff_opcua(base: Engine, head: Engine) -> list[Change]:
    before, after = _nodes(base), _nodes(head)
    changes = []
    for source in sorted(before.keys() - after.keys()):
        changes.append(Change("opcua", before[source].node_id, "breaking", "node removed"))
    for source in sorted(after.keys() - before.keys()):
        changes.append(Change("opcua", after[source].node_id, "additive", "new node"))
    for source in sorted(before.keys() & after.keys()):
        old, new = before[source], after[source]
        if old.node_id != new.node_id:
            changes.append(Change("opcua", old.node_id, "breaking", f"NodeId -> {new.node_id}"))
        if old.data_type != new.data_type:
            changes.append(Change("opcua", old.node_id, "breaking", f"DataType {old.data_type} -> {new.data_type}"))
    return changes


def _payloads(engine: Engine) -> dict[str, dict[str, Any]]:
    schemas = build_asyncapi_document(engine)["components"]["schemas"]
    found = {}
    for device_id in engine.devices:
        schema = schemas.get(f"{component_name(device_id)}TelemetryPayload", {})
        found[device_id] = schema
    return found


def _type(schema: dict[str, Any]) -> Any:
    if "type" in schema:
        return schema["type"]
    return sorted(str(item.get("type")) for item in schema.get("anyOf", []) if isinstance(item, dict))


def diff_payloads(base: Engine, head: Engine) -> list[Change]:
    before, after = _payloads(base), _payloads(head)
    changes = []
    for device in sorted(before.keys() - after.keys()):
        changes.append(Change("payload", device, "breaking", "device removed"))
    for device in sorted(after.keys() - before.keys()):
        changes.append(Change("payload", device, "additive", "new device"))
    for device in sorted(before.keys() & after.keys()):
        old, new = before[device].get("properties", {}), after[device].get("properties", {})
        for name in sorted(old.keys() - new.keys()):
            changes.append(Change("payload", f"{device}.{name}", "breaking", "field removed"))
        for name in sorted(new.keys() - old.keys()):
            changes.append(Change("payload", f"{device}.{name}", "additive", "new field"))
        for name in sorted(old.keys() & new.keys()):
            if _type(old[name]) != _type(new[name]):
                changes.append(
                    Change("payload", f"{device}.{name}", "breaking", f"type {_type(old[name])} -> {_type(new[name])}")
                )
    return changes


def _topics(engine: Engine) -> dict[tuple[str, str], str]:
    topics: dict[tuple[str, str], str] = {}
    prefix = engine.mqtt_topic_prefix
    for device_id in engine.devices:
        device = engine.devices[device_id]
        topics[("mqtt", device_id)] = render_mqtt_topic_template(
            engine.mqtt_telemetry_topic_template, prefix=prefix, device=device, device_id=device_id
        )
    kafka = engine.transport_capabilities.get("kafka", {})
    for topic in build_kafka_topic_map(engine, topic_prefix=str(kafka.get("topicPrefix", "dkoi"))):
        topics[(f"kafka {topic.direction}", topic.device)] = topic.name
    return topics


def diff_topics(base: Engine, head: Engine) -> list[Change]:
    before, after = _topics(base), _topics(head)
    changes = []
    for key in sorted(before.keys() & after.keys()):
        if before[key] != after[key]:
            changes.append(Change(key[0], key[1], "breaking", f"topic {before[key]} -> {after[key]}"))
    for key in sorted(before.keys() - after.keys()):
        changes.append(Change(key[0], key[1], "breaking", f"topic {before[key]} removed"))
    for key in sorted(after.keys() - before.keys()):
        changes.append(Change(key[0], key[1], "additive", f"new topic {after[key]}"))
    return changes


def diff_engines(base: Engine, head: Engine) -> list[Change]:
    return [
        *diff_modbus(base, head),
        *diff_opcua(base, head),
        *diff_payloads(base, head),
        *diff_topics(base, head),
    ]


def render_markdown(changes: list[Change]) -> str:
    breaking = sum(1 for change in changes if change.kind == "breaking")
    lines = [f"{breaking} breaking and {len(changes) - breaking} additive change(s)", ""]
    if changes:
        lines += ["| Kind | Contract | Location | Change |", "|---|---|---|---|"]
        for change in sorted(changes, key=lambda item: (item.kind != "breaking", item.contract, item.location)):
            lines.append(f"| {change.kind} | {change.contract} | `{change.location}` | {change.detail} |")
    return "\n".join(lines) + "\n"


def render_json(changes: list[Change]) -> list[dict[str, str]]:
    return [asdict(change) for change in changes]
