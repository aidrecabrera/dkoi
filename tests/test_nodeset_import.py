import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import pytest
import yaml
from typer.testing import CliRunner

from dkoi.core.engine import Engine
from dkoi.core.opcua import build_opcua_nodes
from dkoi.core.standards import build_nodeset2
from dkoi.core.validation import validate_path
from dkoi.shell.cli import app

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "tests/fixtures/nodeset/boiler.NodeSet2.xml"
runner = CliRunner()


def _variables(xml: str) -> dict[str, tuple[str, int]]:
    """browse name -> (data type, access level) of each variable in namespace 1 that is not a property."""
    root = ET.fromstring(xml)
    ns = {"u": "http://opcfoundation.org/UA/2011/03/UANodeSet.xsd"}
    aliases = {a.get("Alias"): (a.text or "").strip() for a in root.iterfind("u:Aliases/u:Alias", ns)}
    by_id = {aliases.get(k, k): k for k in aliases}
    found = {}
    for variable in root.iterfind("u:UAVariable", ns):
        refs = [
            (r.get("ReferenceType"), (r.text or "").strip()) for r in variable.iterfind("u:References/u:Reference", ns)
        ]
        if ("HasTypeDefinition", "i=68") in refs:
            continue
        data_type = variable.get("DataType", "")
        found[variable.get("BrowseName", "").split(":", 1)[-1]] = (
            by_id.get(data_type, data_type),
            int(variable.get("AccessLevel", "1")),
        )
    return found


def _import(source: Path, out: Path) -> list[Path]:
    result = runner.invoke(app, ["import", "nodeset", str(source), "--out", str(out)])
    assert result.exit_code == 0, result.output
    return sorted(out.glob("*.yaml"))


def _engine(folder: Path) -> Engine:
    engine = Engine()
    engine.load_path(folder)
    return engine


def test_the_exported_nodeset_of_an_imported_device_has_the_same_variables_and_data_types(tmp_path: Path) -> None:
    _import(SAMPLE, tmp_path)
    exported = build_nodeset2(_engine(tmp_path))
    source = _variables(SAMPLE.read_text())
    variables = _variables(exported)
    assert {name: variables[name][0] for name in source} == {name: data_type for name, (data_type, _) in source.items()}
    writable = {name for name, (_, access) in source.items() if access & 2}
    assert writable == {"Setpoint"}
    assert writable == {name for name, (_, access) in variables.items() if access & 2}


def test_the_standard_variable_types_keep_their_properties(tmp_path: Path) -> None:
    _import(SAMPLE, tmp_path)
    nodes = {node.browse_name: node for node in build_opcua_nodes(_engine(tmp_path)) if node.node_class == "variable"}
    assert (nodes["Temperature"].type_definition, nodes["Temperature"].unit) == ("AnalogItemType", "degC")
    assert nodes["Temperature"].eu_range == (0.0, 150.0)
    assert nodes["Running"].states == ("Off", "Firing")
    assert nodes["Mode"].states == ("Standby", "Heating", "Purge")
    assert nodes["Temperature"].path == "dkoi/Plant/Boiler1/Telemetry/Temperature"


def test_the_skeleton_starts_from_the_initial_values_and_its_control_sets_the_field(tmp_path: Path) -> None:
    _import(SAMPLE, tmp_path)
    engine = _engine(tmp_path)
    device = engine.devices["Boiler1"]
    engine.tick()
    assert (device.state["Temperature"], device.state["Mode"], device.state["Serial"]) == (72.5, "Heating", "B-0042")
    device.apply_control("Setpoint", 95.0)
    engine.tick()
    assert device.state["Setpoint"] == 95.0


def test_the_skeleton_passes_strict_validation_and_the_skipped_method_is_reported(tmp_path: Path) -> None:
    result = runner.invoke(app, ["import", "nodeset", str(SAMPLE), "--out", str(tmp_path)])
    assert "note: method Boiler1.Reset is not imported" in result.output
    validation = validate_path(tmp_path)
    assert validation.passes(strict=True), (validation.errors, validation.warnings)


@pytest.mark.parametrize("schema", sorted((ROOT / "schemas").glob("example_*.yaml")), ids=lambda p: p.stem)
def test_reimporting_a_dkoi_export_keeps_each_telemetry_variable(schema: Path, tmp_path: Path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    (project / schema.name).write_text(schema.read_text())
    original = _engine(project)
    nodeset = tmp_path / "export.xml"
    nodeset.write_text(build_nodeset2(original))
    files = _import(nodeset, tmp_path / "imported")
    imported = _engine(tmp_path / "imported")
    assert len(files) == len(original.devices)

    def telemetry(engine: Engine) -> dict[str, Any]:
        return {
            node.path: node.data_type
            for node in build_opcua_nodes(engine)
            if node.node_class == "variable" and "/Telemetry/" in node.path
        }

    before, after = telemetry(original), telemetry(imported)
    assert before
    assert {path: after.get(path) for path in before} == before


def test_stdout_holds_one_yaml_document_per_device_and_out_refuses_to_overwrite(tmp_path: Path) -> None:
    result = runner.invoke(app, ["import", "nodeset", str(SAMPLE)])
    documents = [doc for doc in yaml.safe_load_all(result.stdout) if doc]
    assert [doc["id"] for doc in documents] == ["Boiler1"]
    _import(SAMPLE, tmp_path)
    again = runner.invoke(app, ["import", "nodeset", str(SAMPLE), "--out", str(tmp_path)])
    assert again.exit_code == 1
    assert "pass --force" in again.output
