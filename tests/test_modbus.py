import csv
import io
from pathlib import Path

from dkoi.core.engine import Engine
from dkoi.core.modbus import build_modbus_map, render_modbus_map_csv


def test_build_modbus_map_assigns_stable_tables_and_addresses(tmp_path: Path) -> None:
    (tmp_path / "pump.yaml").write_text(
        """
schema: dkoi.device/v1
id: pump_01
interval: 1s
telemetry:
  pressure:
    type: float
    unit: bar
    generator: constant
    value: 4.0
  cycle_count:
    type: int
    generator: constant
    value: 7
  running:
    type: bool
    generator: constant
    value: true
  status:
    type: string
    generator: constant
    value: RUNNING
controls:
  set_pressure:
    type: float
    target: pressure.current
  start:
    type: bool
    target: running.current
"""
    )
    engine = Engine()
    engine.load_schemas(tmp_path)

    rows = build_modbus_map(engine)

    assert [(row.name, row.table, row.address) for row in rows] == [
        ("cycle_count", "input_register", 30001),
        ("pressure", "input_register", 30002),
        ("running", "discrete_input", 10001),
        ("set_pressure", "holding_register", 40001),
        ("start", "coil", 1),
    ]


def test_render_modbus_map_csv(tmp_path: Path) -> None:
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

    rendered = render_modbus_map_csv(build_modbus_map(engine))
    rows = list(csv.DictReader(io.StringIO(rendered)))

    assert rows[0]["device"] == "sensor"
    assert rows[0]["table"] == "input_register"
    assert rows[0]["address"] == "30001"
