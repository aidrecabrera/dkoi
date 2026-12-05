import json
from pathlib import Path
from typing import Any

import jsonschema
import pytest

from dkoi.core.engine import Engine
from dkoi.core.opcua import build_opcua_nodes
from dkoi.core.standards import build_nodeset2, build_thing_description

ROOT = Path(__file__).resolve().parents[1]
TD_SCHEMA = json.loads((ROOT / "tests/fixtures/wot/td-json-schema-validation.json").read_text())
EXAMPLES = sorted((ROOT / "schemas").glob("example_*.yaml"))


def _engine(schema: Path, tmp_path: Path) -> Engine:
    folder = tmp_path / "project"
    folder.mkdir(exist_ok=True)
    (folder / schema.name).write_text(schema.read_text())
    engine = Engine()
    engine.load_path(folder)
    return engine


@pytest.mark.parametrize("schema", EXAMPLES, ids=lambda p: p.stem)
async def test_an_opc_ua_stack_imports_the_nodeset_with_every_variable_typed(schema: Path, tmp_path: Path) -> None:
    pytest.importorskip("asyncua")
    from asyncua import Server, ua

    engine = _engine(schema, tmp_path)
    path = tmp_path / "nodeset.xml"
    path.write_text(build_nodeset2(engine))
    server = Server()
    await server.init()
    imported = await server.import_xml(str(path))
    index = await server.get_namespace_index("urn:dkoi")
    nodes = build_opcua_nodes(engine)
    assert len(imported) == len(nodes)
    data_types = {"Double": ua.ObjectIds.Double, "Float": ua.ObjectIds.Float, "Int64": ua.ObjectIds.Int64,
                  "Int32": ua.ObjectIds.Int32, "Boolean": ua.ObjectIds.Boolean, "String": ua.ObjectIds.String}  # fmt: skip
    for node in nodes:
        target = server.get_node(ua.NodeId(node.node_id.split(";s=", 1)[1], index))
        assert (await target.read_browse_name()).Name == node.browse_name
        if node.node_class == "variable":
            data_type = await target.read_data_type()
            assert data_type.Identifier == data_types[node.data_type or "String"], node.path
            writable = await target.read_attribute(ua.AttributeIds.AccessLevel)
            assert bool(writable.Value.Value & 2) == (node.access in ("write", "read_write")), node.path
        if node.parent:
            parent = await target.get_parent()
            assert parent is not None
            assert parent.nodeid.Identifier == node.parent.split(";s=", 1)[1]


@pytest.mark.parametrize("schema", EXAMPLES, ids=lambda p: p.stem)
def test_each_thing_description_is_valid_against_the_w3c_schema(schema: Path, tmp_path: Path) -> None:
    engine = _engine(schema, tmp_path)
    validator = jsonschema.Draft7Validator(TD_SCHEMA)
    for device_id in engine.devices:
        td = build_thing_description(engine, device_id)
        errors = [f"{list(e.absolute_path)}: {e.message}" for e in validator.iter_errors(td)]
        assert errors == [], device_id


def test_the_thing_description_forms_point_at_the_rest_routes(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    from dkoi.shell.app import create_app

    engine = _engine(ROOT / "schemas/example_pump.yaml", tmp_path)
    engine.tick()
    device_id = next(iter(engine.devices))
    td = build_thing_description(engine, device_id, base_url="http://testserver")
    client = TestClient(create_app(engine))
    for name, prop in td["properties"].items():
        response = client.get(prop["forms"][0]["href"])
        assert response.status_code == 200, name
    name, action = next(iter(td["actions"].items()))
    value: Any = _sample(action["input"]["properties"]["value"])
    response = client.post(action["forms"][0]["href"], json={"value": value})
    assert response.status_code == 200, response.text


def _sample(schema: dict[str, Any]) -> Any:
    if "enum" in schema:
        return schema["enum"][0]
    if schema["type"] == "boolean":
        return True
    if schema["type"] in ("number", "integer"):
        return schema.get("minimum", 0)
    return "x"
