from pathlib import Path

from dkoi.core.engine import Engine
from dkoi.shell.conformance import conformance_passed, run_adapter_conformance


def test_run_adapter_conformance_passes_for_device_with_controls_and_alarm(tmp_path: Path) -> None:
    (tmp_path / "pump.yaml").write_text(
        """
schema: dkoi.device/v1
id: pump_01
kind: pump
site: plant_a
line: water_loop
interval: 1s
telemetry:
  pressure:
    type: float
    generator: target_walk
    min: 0
    max: 10
    speed: 0.2
    initial: 4.5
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
    target: pressure.target
  stop:
    type: command
    effects:
      running.current: false
alarms:
  high_pressure:
    condition: pressure > 9
    severity: warning
"""
    )
    engine = Engine()
    engine.load_path(tmp_path)
    engine.mqtt_telemetry_topic_template = "{prefix}/{site}/{line}/{device}/telemetry"

    findings = run_adapter_conformance(engine)

    assert conformance_passed(findings)
    assert {finding.surface for finding in findings} >= {
        "openapi",
        "asyncapi",
        "mqtt",
        "opcua",
        "modbus",
        "kafka",
        "influx",
        "metrics",
    }
    assert any(finding.subject == "pump_01.pressure" and finding.surface == "opcua" for finding in findings)
    assert any(
        finding.subject == "pump_01.controls.set_pressure" and finding.surface == "modbus" for finding in findings
    )
