from pathlib import Path

from dkoi.core.engine import Engine
from dkoi.shell.metrics import render_prometheus_metrics


def test_render_prometheus_metrics_includes_runtime_and_numeric_telemetry(tmp_path: Path) -> None:
    (tmp_path / "device.yaml").write_text(
        """
id: sensor
interval: 1.0
telemetry:
  temp:
    type: float
    generator: constant
    value: 10.0
  status:
    type: string
    generator: constant
    value: RUNNING
controls:
  set_temp:
    type: float
    target: temp.current
alarms:
  high_temp:
    condition: temp > 9
    severity: warning
metadata: {}
"""
    )
    engine = Engine()
    engine.load_schemas(tmp_path)
    engine.tick(2.0)

    text = render_prometheus_metrics(engine)

    assert "dkoi_devices_total 1" in text
    assert "dkoi_simulation_elapsed_seconds 2.0" in text
    assert 'dkoi_device_controls_total{device="sensor"} 1' in text
    assert 'dkoi_device_telemetry_value{device="sensor",field="temp"} 10.0' in text
    assert 'dkoi_device_alarm_active{device="sensor",alarm="high_temp",severity="warning"} 1' in text
    assert 'field="status"' not in text
