from typing import Any
from xml.sax.saxutils import escape, quoteattr

from dkoi.core.engine import Engine
from dkoi.core.opcua import OpcUaNode, build_opcua_nodes

_DATA_TYPES = {
    "Double": "i=11", "Float": "i=10", "Int16": "i=4", "Int32": "i=6", "Int64": "i=8", "UInt16": "i=5",
    "UInt32": "i=7", "UInt64": "i=9", "Boolean": "i=1", "String": "i=12",
}  # fmt: skip
_TYPE_DEFINITIONS = {"AnalogItemType": "i=2368", "TwoStateDiscreteType": "i=2373", "MultiStateDiscreteType": "i=2376"}


def _nodeset_id(node_id: str) -> str:
    """nsu=URI;s=PATH as it is in namespace 1 of the NodeSet."""
    return "ns=1;s=" + node_id.split(";s=", 1)[1]


def build_nodeset2(engine: Engine, namespace: str = "urn:dkoi") -> str:
    nodes = build_opcua_nodes(engine, namespace)
    by_id = {node.node_id: node for node in nodes}
    out = [
        '<?xml version="1.0" encoding="utf-8"?>',
        '<UANodeSet xmlns="http://opcfoundation.org/UA/2011/03/UANodeSet.xsd">',
        f"  <NamespaceUris><Uri>{escape(namespace)}</Uri></NamespaceUris>",
        "  <Aliases>",
        *(f'    <Alias Alias="{name}">{node}</Alias>' for name, node in _DATA_TYPES.items()),
        '    <Alias Alias="HasComponent">i=47</Alias>',
        '    <Alias Alias="HasProperty">i=46</Alias>',
        '    <Alias Alias="Organizes">i=35</Alias>',
        '    <Alias Alias="HasTypeDefinition">i=40</Alias>',
        "  </Aliases>",
    ]
    for node in nodes:
        out += _node_xml(node, by_id)
    out.append("</UANodeSet>")
    return "\n".join(out) + "\n"


def _node_xml(node: OpcUaNode, by_id: dict[str, OpcUaNode]) -> list[str]:
    parent = by_id.get(node.parent or "")
    parent_ref = _nodeset_id(parent.node_id) if parent else "i=85"
    nodeid, name = _nodeset_id(node.node_id), quoteattr(f"1:{node.browse_name}")
    display = escape(node.display_name)
    if node.node_class == "object":
        kind = "i=61" if node.source in ("folder", "root") else "i=58"
        return [
            f"  <UAObject NodeId={quoteattr(nodeid)} BrowseName={name} ParentNodeId={quoteattr(parent_ref)}>",
            f"    <DisplayName>{display}</DisplayName>",
            "    <References>",
            f'      <Reference ReferenceType="HasTypeDefinition">{kind}</Reference>',
            f'      <Reference ReferenceType="Organizes" IsForward="false">{parent_ref}</Reference>',
            "    </References>",
            "  </UAObject>",
        ]
    if node.node_class == "method":
        return [
            f"  <UAMethod NodeId={quoteattr(nodeid)} BrowseName={name} ParentNodeId={quoteattr(parent_ref)}>",
            f"    <DisplayName>{display}</DisplayName>",
            "    <References>",
            f'      <Reference ReferenceType="HasComponent" IsForward="false">{parent_ref}</Reference>',
            "    </References>",
            "  </UAMethod>",
        ]
    data_type = node.data_type or "String"
    access = 3 if node.access in ("write", "read_write") else 1
    type_definition = _TYPE_DEFINITIONS.get(node.type_definition or "", "i=63")
    return [
        f"  <UAVariable NodeId={quoteattr(nodeid)} BrowseName={name} ParentNodeId={quoteattr(parent_ref)}"
        f' DataType="{data_type}" AccessLevel="{access}" UserAccessLevel="{access}">',
        f"    <DisplayName>{display}</DisplayName>",
        "    <References>",
        f'      <Reference ReferenceType="HasTypeDefinition">{type_definition}</Reference>',
        f'      <Reference ReferenceType="HasComponent" IsForward="false">{parent_ref}</Reference>',
        "    </References>",
        "  </UAVariable>",
    ]


_JSON_TYPES = {"float": "number", "double": "number", "number": "number", "int": "integer", "integer": "integer"}


def _json_type(type_name: str) -> str:
    kind = type_name.lower()
    if kind in {"bool", "boolean"}:
        return "boolean"
    return _JSON_TYPES.get(kind, "string")


def build_thing_description(engine: Engine, device_id: str, base_url: str = "http://localhost:8000") -> dict[str, Any]:
    device = engine.devices[device_id]
    base = base_url.rstrip("/")
    properties: dict[str, Any] = {}
    for name, field in sorted(device.telemetry.items()):
        prop: dict[str, Any] = {"type": _json_type(field.type), "readOnly": True, "observable": False}
        if field.unit:
            prop["unit"] = field.unit
        prop["forms"] = [
            {
                "href": f"{base}/devices/{device_id}/telemetry/{name}",
                "contentType": "application/json",
                "op": ["readproperty"],
            }
        ]
        properties[name] = prop
    actions: dict[str, Any] = {}
    for name, control in sorted(device.controls.items()):
        value: dict[str, Any] = {"type": _json_type(control.type)}
        if control.allowed:
            value = {"type": "string", "enum": list(control.allowed)}
        if control.min is not None:
            value["minimum"] = control.min
        if control.max is not None:
            value["maximum"] = control.max
        actions[name] = {
            "input": {"type": "object", "properties": {"value": value}, "required": ["value"]},
            "forms": [
                {
                    "href": f"{base}/devices/{device_id}/controls/{name}",
                    "contentType": "application/json",
                    "htv:methodName": "POST",
                    "op": ["invokeaction"],
                }
            ],
        }
    td: dict[str, Any] = {
        "@context": ["https://www.w3.org/2022/wot/td/v1.1", {"htv": "http://www.w3.org/2011/http#"}],
        "id": f"urn:dkoi:device:{device_id}",
        "title": device_id,
        "securityDefinitions": {"nosec_sc": {"scheme": "nosec"}, "bearer_sc": {"scheme": "bearer", "in": "header"}},
        "security": ["nosec_sc"],
        "properties": properties,
        "actions": actions,
    }
    if device.kind:
        td["@type"] = device.kind
    return td
