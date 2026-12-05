from pathlib import Path

from typer.testing import CliRunner

from dkoi.core.engine import Engine
from dkoi.shell.cli import app


def test_repo_schema_examples_load() -> None:
    schema_dir = Path(__file__).resolve().parents[1] / "schemas"

    engine = Engine()
    engine.load_schemas(schema_dir)

    expected_devices = {
        "industrial_pump_01",
        "rooftop_hvac_01",
        "solar_inverter_01",
        "fleet_vehicle_01",
        "warehouse_env_01",
        "manufacturing_line_01",
    }

    assert set(engine.devices) == expected_devices
    assert len(engine.devices) == len(expected_devices)


def test_every_example_passes_strict_validation() -> None:
    schema_dir = Path(__file__).resolve().parents[1] / "schemas"
    result = CliRunner().invoke(app, ["validate", str(schema_dir), "--strict"])
    assert result.exit_code == 0, result.stdout
    assert "warning" not in result.stdout


def test_the_example_pump_reports_pump_quantities() -> None:
    engine = Engine()
    engine.load_schemas(Path(__file__).resolve().parents[1] / "schemas")
    pump = engine.devices["industrial_pump_01"]
    assert set(pump.state) == {"discharge_pressure", "flow", "motor_current", "bearing_vibration_rms", "status"}
    assert set(pump.controls) == {"flow_setpoint", "pressure_setpoint"}
    pump.apply_control("flow_setpoint", 60.0)
    for _ in range(20):
        pump.tick(1.0)
    assert abs(pump.state["flow"] - 60.0) < 0.5
    assert pump.state["motor_current"] == 8.0 + pump.state["flow"] * 0.25
