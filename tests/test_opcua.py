from pathlib import Path

from dkoi.core.engine import Engine
from dkoi.core.opcua import build_opcua_nodes, render_opcua_nodes


def test_build_opcua_nodes_maps_device_topology_and_sources(tmp_path: Path) -> None:
    (tmp_path / "pump.yaml").write_text(
        """
schema: dkoi.device/v1
id: pump_01
kind: pump
site: plant_a
area: utilities
line: water_loop
interval: 1s
telemetry:
  pressure:
    type: float
    unit: bar
    generator: constant
    value: 4.0
  running:
    type: bool
    generator: constant
    value: true
controls:
  set_pressure:
    type: float
    target: pressure.current
  start:
    type: command
    effects:
      running.current: true
alarms:
  high_pressure:
    condition: pressure > 9
    severity: warning
"""
    )
    engine = Engine()
    engine.load_schemas(tmp_path)

    nodes = build_opcua_nodes(engine, namespace="urn:test")
    by_path = {node.path: node for node in nodes}

    assert by_path["dkoi/plant_a"].node_class == "object"
    assert by_path["dkoi/plant_a/utilities/water_loop/pump_01"].source == "device"
    pressure = by_path["dkoi/plant_a/utilities/water_loop/pump_01/Telemetry/pressure"]
    assert pressure.node_id == "nsu=urn:test;s=dkoi/plant_a/utilities/water_loop/pump_01/Telemetry/pressure"
    assert pressure.data_type == "Double"
    assert pressure.access == "read"
    assert pressure.unit == "bar"

    set_pressure = by_path["dkoi/plant_a/utilities/water_loop/pump_01/Controls/set_pressure"]
    assert set_pressure.node_class == "variable"
    assert set_pressure.access == "write"

    start = by_path["dkoi/plant_a/utilities/water_loop/pump_01/Controls/start"]
    assert start.node_class == "method"
    assert start.data_type is None

    alarm = by_path["dkoi/plant_a/utilities/water_loop/pump_01/Alarms/high_pressure"]
    assert alarm.data_type == "Boolean"


def test_render_opcua_nodes_returns_jsonable_dicts(tmp_path: Path) -> None:
    (tmp_path / "sensor.yaml").write_text(
        """
id: sensor
interval: 1.0
telemetry:
  temp:
    type: float
    generator: constant
    value: 10.0
controls: {}
metadata: {}
"""
    )
    engine = Engine()
    engine.load_schemas(tmp_path)

    rendered = render_opcua_nodes(build_opcua_nodes(engine))

    assert rendered[0]["node_id"] == "nsu=urn:dkoi;s=dkoi"
    assert any(node["path"] == "dkoi/sensor/Telemetry/temp" for node in rendered)
