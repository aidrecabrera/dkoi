import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Any

_FOLDER_TYPE = "i=61"
_OBJECTS_FOLDER = "i=85"
_TYPE_DEFINITIONS = {"i=2368": "AnalogItemType", "i=2373": "TwoStateDiscreteType", "i=2376": "MultiStateDiscreteType"}
_DATA_TYPES = {
    "i=1": "Boolean", "i=4": "Int16", "i=5": "UInt16", "i=6": "Int32", "i=7": "UInt32", "i=8": "Int64",
    "i=9": "UInt64", "i=10": "Float", "i=11": "Double", "i=12": "String", "i=21": "LocalizedText",
}  # fmt: skip
_FIELD_TYPES = {
    "Boolean": "bool", "Int16": "int", "UInt16": "int", "Int32": "int", "UInt32": "int", "Int64": "int",
    "UInt64": "int", "Float": "float", "Double": "float", "String": "string", "LocalizedText": "string",
}  # fmt: skip
_DEFAULT_DATA_TYPE = {"bool": "Boolean", "int": "Int64", "float": "Double", "string": "String"}
_REFERENCE_TYPES = {"i=35": "Organizes", "i=40": "HasTypeDefinition", "i=46": "HasProperty", "i=47": "HasComponent"}


@dataclass
class _Node:
    node_id: str
    node_class: str
    browse_name: str
    parent: str | None
    data_type: str | None = None
    access_level: int = 1
    type_definition: str | None = None
    value: ET.Element | None = None
    children: list[str] = field(default_factory=list)


@dataclass
class ImportResult:
    devices: list[dict[str, Any]]
    notes: list[str]


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _child(element: ET.Element, name: str) -> ET.Element | None:
    return next((item for item in element if _local(item.tag) == name), None)


def _children(element: ET.Element, name: str) -> list[ET.Element]:
    return [item for item in element if _local(item.tag) == name]


def _descendant(element: ET.Element, name: str) -> ET.Element | None:
    return next((item for item in element.iter() if _local(item.tag) == name), None)


def _texts(element: ET.Element | None, name: str) -> list[str]:
    if element is None:
        return []
    found = []
    for item in element.iter():
        if _local(item.tag) == name:
            text = _child(item, "Text")
            found.append((text.text if text is not None else item.text) or "")
    return found


def _identifier(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_]+", "_", name).strip("_")
    return cleaned if cleaned and not cleaned[0].isdigit() else f"n_{cleaned}"


def parse_nodeset(xml: str) -> ImportResult:
    root = ET.fromstring(xml)
    aliases = {item.get("Alias", ""): (item.text or "").strip() for item in root.iter() if _local(item.tag) == "Alias"}
    uris = _texts(_child(root, "NamespaceUris"), "Uri")
    notes: list[str] = []
    if len(uris) > 1:
        notes.append(f"the file has {len(uris)} namespaces; only the first, {uris[0]}, is imported")

    def resolve(value: str | None) -> str | None:
        if value is None:
            return None
        return aliases.get(value, value).strip()

    def own(node_id: str) -> bool:
        return node_id.startswith("ns=1;")

    nodes: dict[str, _Node] = {}
    for element in root:
        kind = _local(element.tag)
        if kind not in ("UAObject", "UAVariable", "UAMethod"):
            continue
        node_id = element.get("NodeId", "")
        if not own(node_id):
            continue
        browse = element.get("BrowseName", "").split(":", 1)[-1]
        node = _Node(node_id, kind, browse, element.get("ParentNodeId"))
        node.data_type = resolve(element.get("DataType", "i=24" if kind == "UAVariable" else None))
        node.access_level = int(element.get("AccessLevel", "1"))
        node.value = _child(element, "Value")
        references = _child(element, "References")
        for reference in _children(references, "Reference") if references is not None else []:
            kind_of = resolve(reference.get("ReferenceType")) or ""
            kind_of = _REFERENCE_TYPES.get(kind_of, kind_of)
            target = resolve(reference.text) or ""
            forward = reference.get("IsForward", "true").lower() != "false"
            if kind_of == "HasTypeDefinition":
                node.type_definition = target
            elif not forward and node.parent is None and kind_of in ("HasComponent", "Organizes", "HasProperty"):
                node.parent = target
            elif forward and kind_of in ("HasComponent", "Organizes", "HasProperty"):
                node.children.append(target)
        nodes[node_id] = node
    for node in nodes.values():  # forward references name the parent of a node without ParentNodeId
        for child in node.children:
            if child in nodes and nodes[child].parent is None:
                nodes[child].parent = node.node_id

    def is_folder(node: _Node) -> bool:
        return node.type_definition == _FOLDER_TYPE

    def device_of(node: _Node) -> _Node | None:
        current = nodes.get(node.parent or "")
        while current is not None and (current.node_class != "UAObject" or is_folder(current)):
            current = nodes.get(current.parent or "")
        return current

    def properties(node: _Node) -> dict[str, _Node]:
        return {
            nodes[child].browse_name: nodes[child]
            for child in [n.node_id for n in nodes.values() if n.parent == node.node_id]
            if nodes[child].node_class == "UAVariable" and nodes[child].type_definition == "i=68"
        }

    devices: dict[str, dict[str, Any]] = {}
    for node in nodes.values():
        if node.node_class == "UAObject" or node.type_definition == "i=68":  # PropertyType: read with its owner
            continue
        owner = device_of(node)
        if owner is None:
            notes.append(f"{node.browse_name} ({node.node_id}) is not inside an object; skipped")
            continue
        if node.node_class == "UAMethod":
            notes.append(f"method {owner.browse_name}.{node.browse_name} is not imported; add a control by hand")
            continue
        device = devices.setdefault(owner.node_id, _device(owner, nodes))
        data_type = node.data_type if node.data_type in _FIELD_TYPES else _DATA_TYPES.get(node.data_type or "")
        if data_type is None:
            notes.append(f"{owner.browse_name}.{node.browse_name} has data type {node.data_type}; skipped")
            continue
        name = _identifier(node.browse_name)
        if name in device["telemetry"]:
            notes.append(f"{owner.browse_name} has two variables named {name}; the second is skipped")
            continue
        device["telemetry"][name] = _field(node, data_type, properties(node))
        if node.access_level & 2:
            device.setdefault("controls", {})[name] = {"type": _FIELD_TYPES[data_type], "target": f"{name}.current"}
    return ImportResult([devices[key] for key in sorted(devices, key=lambda k: devices[k]["id"])], notes)


def _device(owner: _Node, nodes: dict[str, _Node]) -> dict[str, Any]:
    folders: list[str] = []
    current = nodes.get(owner.parent or "")
    while current is not None:
        folders.insert(0, current.browse_name)
        current = nodes.get(current.parent or "")
    if folders and folders[0] == "dkoi":
        folders = folders[1:]
    device: dict[str, Any] = {"schema": "dkoi.device/v1", "id": _identifier(owner.browse_name), "interval": "1s"}
    for key, folder in zip(("site", "area", "line"), folders[-3:], strict=False):
        device[key] = folder
    device["telemetry"] = {}
    return device


def _scalar(value: ET.Element | None, data_type: str) -> Any:
    kind = _FIELD_TYPES[data_type]
    element = next((item for item in value.iter() if item is not value), None) if value is not None else None
    if element is not None and kind == "string" and _local(element.tag) == "LocalizedText":
        texts = _texts(value, "LocalizedText")
        return texts[0] if texts else ""
    text = (element.text or "").strip() if element is not None else ""
    if kind == "bool":
        return text.lower() == "true"
    if kind == "int":
        return int(text) if text else 0
    if kind == "float":
        return float(text) if text else 0.0
    return text


def _field(node: _Node, data_type: str, props: dict[str, _Node]) -> dict[str, Any]:
    kind = _FIELD_TYPES[data_type]
    type_definition = _TYPE_DEFINITIONS.get(node.type_definition or "")
    binding: dict[str, Any] = {}
    entry: dict[str, Any] = {"type": kind}
    if type_definition == "MultiStateDiscreteType":
        states = _texts(props["EnumStrings"].value, "LocalizedText") if "EnumStrings" in props else []
        index = _scalar(node.value, data_type) if kind == "int" else 0
        entry = {"type": "string", "generator": "state_machine", "states": states or ["state_0"], "rates": {}}
        entry["initial"] = entry["states"][index] if 0 <= index < len(entry["states"]) else entry["states"][0]
        binding["type"] = type_definition
        return entry | {"bindings": {"opcua": binding}}
    if type_definition == "TwoStateDiscreteType":
        entry["type"] = "bool"
        binding["type"] = type_definition
        for key, prop in (("true_state", "TrueState"), ("false_state", "FalseState")):
            if prop in props:
                texts = _texts(props[prop].value, "LocalizedText")
                if texts:
                    binding[key] = texts[0]
        entry |= {"generator": "constant", "value": _scalar(node.value, "Boolean")}
        return entry | {"bindings": {"opcua": binding}}
    if "EngineeringUnits" in props:
        value = props["EngineeringUnits"].value
        units = _texts(_descendant(value, "DisplayName"), "Text") if value is not None else []
        if units and units[0]:
            entry["unit"] = units[0]
    entry |= {"generator": "constant", "value": _scalar(node.value, data_type)}
    if type_definition == "AnalogItemType":
        binding["type"] = type_definition
        if "EURange" in props and props["EURange"].value is not None:
            low, high = _descendant(props["EURange"].value, "Low"), _descendant(props["EURange"].value, "High")
            if low is not None and high is not None:
                binding["eu_range"] = [float(low.text or 0), float(high.text or 0)]
    if data_type != _DEFAULT_DATA_TYPE[kind] and data_type != "LocalizedText":
        binding["data_type"] = data_type
    if binding:
        entry["bindings"] = {"opcua": binding}
    return entry
