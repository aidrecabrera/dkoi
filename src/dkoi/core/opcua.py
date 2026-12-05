from dataclasses import dataclass
from typing import Any, Literal

from dkoi.core.device import Device
from dkoi.core.engine import Engine

OpcUaNodeClass = Literal["object", "variable", "method"]


@dataclass(frozen=True)
class OpcUaNode:
    node_id: str
    browse_name: str
    display_name: str
    node_class: OpcUaNodeClass
    parent: str | None
    path: str
    data_type: str | None = None
    access: Literal["read", "write", "read_write"] | None = None
    source: str | None = None
    unit: str | None = None
    type_definition: str | None = None
    eu_range: tuple[float, float] | None = None
    states: tuple[str, ...] | None = None


def build_opcua_nodes(engine: Engine, namespace: str = "urn:dkoi") -> list[OpcUaNode]:
    rows = [
        OpcUaNode(
            node_id=f"nsu={namespace};s=dkoi",
            browse_name="dkoi",
            display_name="dkoi",
            node_class="object",
            parent=None,
            path="dkoi",
            source="root",
        )
    ]
    seen_folders = {"dkoi"}

    for device in sorted(engine.devices.values(), key=lambda item: item.id):
        parent_path = "dkoi"
        for segment in _device_folder_segments(device):
            folder_path = f"{parent_path}/{segment}"
            if folder_path not in seen_folders:
                rows.append(
                    OpcUaNode(
                        node_id=_node_id(namespace, folder_path),
                        browse_name=segment,
                        display_name=segment,
                        node_class="object",
                        parent=_node_id(namespace, parent_path),
                        path=folder_path,
                        source="folder",
                    )
                )
                seen_folders.add(folder_path)
            parent_path = folder_path

        rows.extend(_device_nodes(device, namespace, parent_path))

    return rows


def render_opcua_nodes(nodes: list[OpcUaNode]) -> list[dict[str, Any]]:
    return [_render(node) for node in nodes]


def _render(node: OpcUaNode) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "node_id": node.node_id,
        "browse_name": node.browse_name,
        "display_name": node.display_name,
        "node_class": node.node_class,
        "parent": node.parent,
        "path": node.path,
        "data_type": node.data_type,
        "access": node.access,
        "source": node.source,
        "unit": node.unit,
    }
    if node.type_definition:
        entry["type_definition"] = node.type_definition
        entry["eu_range"] = list(node.eu_range) if node.eu_range else None
        entry["states"] = list(node.states) if node.states else None
    return entry


def _device_nodes(device: Device, namespace: str, parent_path: str) -> list[OpcUaNode]:
    device_path = f"{parent_path}/{device.id}"
    device_node_id = _node_id(namespace, device_path)
    rows = [
        OpcUaNode(
            node_id=device_node_id,
            browse_name=device.id,
            display_name=device.id,
            node_class="object",
            parent=_node_id(namespace, parent_path),
            path=device_path,
            source="device",
        )
    ]

    telemetry_parent = _append_folder(rows, namespace, device_path, "Telemetry")
    for name in sorted(device.telemetry):
        signal = device.telemetry[name]
        path = f"{telemetry_parent}/{name}"
        rows.append(
            OpcUaNode(
                node_id=_node_id(namespace, path),
                browse_name=name,
                display_name=name,
                node_class="variable",
                parent=_node_id(namespace, telemetry_parent),
                path=path,
                access="read",
                source=f"{device.id}.{name}",
                unit=signal.unit,
                **_typed(signal.type, signal.bindings, signal.model_extra or {}),
            )
        )

    controls_parent = _append_folder(rows, namespace, device_path, "Controls")
    for name in sorted(device.controls):
        control = device.controls[name]
        path = f"{controls_parent}/{name}"
        rows.append(
            OpcUaNode(
                node_id=_node_id(namespace, path),
                browse_name=name,
                display_name=name,
                node_class="method" if control.type == "command" else "variable",
                parent=_node_id(namespace, controls_parent),
                path=path,
                data_type=None
                if control.type == "command"
                else _typed(control.type, control.bindings, {})["data_type"],
                access=None if control.type == "command" else "write",
                source=f"{device.id}.controls.{name}",
            )
        )

    if device.alarms:
        alarms_parent = _append_folder(rows, namespace, device_path, "Alarms")
        for name in sorted(device.alarms):
            path = f"{alarms_parent}/{name}"
            rows.append(
                OpcUaNode(
                    node_id=_node_id(namespace, path),
                    browse_name=name,
                    display_name=name,
                    node_class="variable",
                    parent=_node_id(namespace, alarms_parent),
                    path=path,
                    data_type="Boolean",
                    access="read",
                    source=f"{device.id}.alarms.{name}",
                )
            )

    return rows


def _append_folder(rows: list[OpcUaNode], namespace: str, parent_path: str, name: str) -> str:
    path = f"{parent_path}/{name}"
    rows.append(
        OpcUaNode(
            node_id=_node_id(namespace, path),
            browse_name=name,
            display_name=name,
            node_class="object",
            parent=_node_id(namespace, parent_path),
            path=path,
            source="folder",
        )
    )
    return path


def _device_folder_segments(device: Device) -> list[str]:
    return [segment for segment in (device.site, device.area, device.line) if segment]


def _node_id(namespace: str, path: str) -> str:
    return f"nsu={namespace};s={path}"


def _typed(type_name: str, bindings: Any, extra: dict[str, Any]) -> dict[str, Any]:
    binding = bindings.opcua if bindings is not None else None
    if binding is None:
        return {"data_type": _opcua_data_type(type_name)}
    typed: dict[str, Any] = {"data_type": binding.data_type or _opcua_data_type(type_name)}
    if binding.type == "AnalogItemType":
        low, high = binding.eu_range or (extra.get("min"), extra.get("max"))
        typed["eu_range"] = (float(low), float(high)) if low is not None and high is not None else None
    elif binding.type == "TwoStateDiscreteType":
        typed["data_type"] = "Boolean"
        typed["states"] = (binding.false_state, binding.true_state)
    elif binding.type == "MultiStateDiscreteType":
        typed["data_type"] = "UInt32"
        typed["states"] = tuple(binding.states or extra.get("states") or ())
    typed["type_definition"] = binding.type
    return typed


def _opcua_data_type(type_name: str) -> str:
    normalized = type_name.lower()
    if normalized in {"float", "double", "number"}:
        return "Double"
    if normalized in {"int", "integer"}:
        return "Int64"
    if normalized in {"bool", "boolean"}:
        return "Boolean"
    return "String"
