from pathlib import Path

from dkoi.core.validation import validate_path


def test_validate_accepts_device_v1_schema(tmp_path: Path) -> None:
    (tmp_path / "pump.yaml").write_text(
        """
schema: dkoi.device/v1
id: pump_01
kind: pump
interval: 1s
telemetry:
  pressure:
    type: float
    unit: bar
    generator: target_walk
    min: 0
    max: 10
    speed: 0.2
controls:
  set_pressure:
    type: float
    target: pressure.target
"""
    )

    result = validate_path(tmp_path)

    assert result.ok
    assert [device.device for device in result.devices] == ["pump_01"]


def test_validate_reports_unknown_generator(tmp_path: Path) -> None:
    (tmp_path / "bad.yaml").write_text(
        """
id: pump_01
interval: 1.0
telemetry:
  pressure:
    type: float
    generator: not_real
controls: {}
metadata: {}
"""
    )

    result = validate_path(tmp_path)

    assert not result.ok
    assert "unknown generator" in result.issues[0].message


def test_validate_reports_unknown_control_target(tmp_path: Path) -> None:
    (tmp_path / "bad.yaml").write_text(
        """
id: pump_01
interval: 1.0
telemetry:
  pressure:
    type: float
    generator: constant
    value: 4.0
controls:
  set_pressure:
    type: float
    target: missing.target
metadata: {}
"""
    )

    result = validate_path(tmp_path)

    assert not result.ok
    assert "unknown telemetry target 'missing'" in result.issues[0].message


def test_validate_reports_unknown_alarm_target(tmp_path: Path) -> None:
    (tmp_path / "bad.yaml").write_text(
        """
id: pump_01
interval: 1.0
telemetry:
  pressure:
    type: float
    generator: constant
    value: 4.0
controls: {}
alarms:
  high_temp:
    condition: temperature > 90
    severity: warning
metadata: {}
"""
    )

    result = validate_path(tmp_path)

    assert not result.ok
    assert "unknown telemetry target 'temperature'" in result.issues[0].message


def test_validate_reports_unknown_formula_reference(tmp_path: Path) -> None:
    (tmp_path / "bad.yaml").write_text(
        """
id: pump_01
interval: 1.0
telemetry:
  load:
    type: float
    generator: formula
    expression: "$.missing * 2"
"""
    )

    result = validate_path(tmp_path)

    assert not result.ok
    assert "unknown formula reference '$.missing'" in result.issues[0].message


def test_validate_reports_duplicate_devices(tmp_path: Path) -> None:
    for name in ("one.yaml", "two.yaml"):
        (tmp_path / name).write_text(
            """
id: pump_01
interval: 1.0
telemetry:
  pressure:
    type: float
    generator: constant
    value: 4.0
controls: {}
metadata: {}
"""
        )

    result = validate_path(tmp_path)

    assert not result.ok
    assert any("duplicate device id" in issue.message for issue in result.issues)


def test_validate_project_config_loads_device_path(tmp_path: Path) -> None:
    devices = tmp_path / "devices"
    devices.mkdir()
    (devices / "pump.yaml").write_text(
        """
id: pump_01
interval: 1.0
telemetry:
  pressure:
    type: float
    generator: constant
    value: 4.0
controls: {}
metadata: {}
"""
    )
    (tmp_path / "dkoi.yaml").write_text(
        """
schema: dkoi.project/v1
name: pump-station-demo
runtime:
  tick: 1s
  scale: 3
profiles:
  active: industrial
devices:
  path: ./devices
transports:
  mqtt:
    enabled: true
    url: mqtt://localhost:1883
    qos: 1
  file:
    enabled: true
    path: ./telemetry.jsonl
    include_metadata: true
  webhook:
    enabled: true
    url: https://example.test/dkoi
    timeout: 2s
    include_metadata: true
    headers:
      X-Test: dkoi
docs:
  openapi: true
  asyncapi: true
observability:
  metrics: true
  logs: json
"""
    )

    result = validate_path(tmp_path)

    assert result.ok
    assert result.project is not None
    assert result.project.profiles.active == "industrial"
    assert result.project.transports.file.enabled is True
    assert result.project.transports.webhook.timeout == 2.0
    assert [device.device for device in result.devices] == ["pump_01"]


def test_validate_project_reports_invalid_scenario_target(tmp_path: Path) -> None:
    devices = tmp_path / "devices"
    scenarios = tmp_path / "scenarios"
    devices.mkdir()
    scenarios.mkdir()
    (devices / "pump.yaml").write_text(
        """
id: pump_01
interval: 1.0
telemetry:
  pressure:
    type: float
    generator: constant
    value: 4.0
controls: {}
metadata: {}
"""
    )
    (scenarios / "bad.yaml").write_text(
        """
schema: dkoi.scenario/v1
name: bad_fault
timeline:
  - at: 1s
    set:
      pump_01.missing: 99
"""
    )
    (tmp_path / "dkoi.yaml").write_text(
        """
schema: dkoi.project/v1
name: bad-scenario-project
devices:
  path: ./devices
scenarios:
  path: ./scenarios
  default: bad_fault
"""
    )

    result = validate_path(tmp_path)

    assert not result.ok
    assert any("unknown telemetry target 'missing'" in issue.message for issue in result.issues)


def test_validate_project_reports_invalid_scenario_assertion_target(tmp_path: Path) -> None:
    devices = tmp_path / "devices"
    scenarios = tmp_path / "scenarios"
    devices.mkdir()
    scenarios.mkdir()
    (devices / "pump.yaml").write_text(
        """
id: pump_01
interval: 1.0
telemetry:
  pressure:
    type: float
    generator: constant
    value: 4.0
controls: {}
metadata: {}
"""
    )
    (scenarios / "bad.yaml").write_text(
        """
schema: dkoi.scenario/v1
name: bad_assertion
assertions:
  - at: 1s
    expect:
      pump_01.missing: 99
"""
    )
    (tmp_path / "dkoi.yaml").write_text(
        """
schema: dkoi.project/v1
name: bad-assertion-project
devices:
  path: ./devices
scenarios:
  path: ./scenarios
  default: bad_assertion
"""
    )

    result = validate_path(tmp_path)

    assert not result.ok
    assert any("unknown telemetry target 'missing'" in issue.message for issue in result.issues)


def test_validate_project_reports_invalid_scenario_action_targets(tmp_path: Path) -> None:
    devices = tmp_path / "devices"
    scenarios = tmp_path / "scenarios"
    devices.mkdir()
    scenarios.mkdir()
    (devices / "pump.yaml").write_text(
        """
id: pump_01
interval: 1.0
telemetry:
  pressure:
    type: float
    generator: constant
    value: 4.0
"""
    )
    (scenarios / "bad.yaml").write_text(
        """
schema: dkoi.scenario/v1
name: bad_actions
timeline:
  - at: 1s
    ramp:
      over: 2s
      pump_01.missing: 99
  - at: 2s
    spike:
      pump_01.ghost:
        value: 10
        duration: 1s
  - at: 3s
    dropout:
      device: ghost
      duration: 1s
"""
    )
    (tmp_path / "dkoi.yaml").write_text(
        """
schema: dkoi.project/v1
name: bad-actions-project
devices:
  path: ./devices
scenarios:
  path: ./scenarios
  default: bad_actions
"""
    )

    result = validate_path(tmp_path)

    assert not result.ok
    assert any(issue.location == "timeline.0.ramp.pump_01.missing" for issue in result.issues)
    assert any(issue.location == "timeline.1.spike.pump_01.ghost" for issue in result.issues)
    assert any(issue.location == "timeline.2.dropout.device" for issue in result.issues)


def test_validate_replay_jsonl_generator_resolves_relative_file(tmp_path: Path) -> None:
    recordings = tmp_path / "recordings"
    devices = tmp_path / "devices"
    recordings.mkdir()
    devices.mkdir()
    (recordings / "sensor.jsonl").write_text('{"telemetry":{"temp":10.0}}\n')
    (devices / "sensor.yaml").write_text(
        """
schema: dkoi.device/v1
id: sensor
interval: 1s
telemetry:
  temp:
    type: float
    generator: replay_jsonl
    path: ../recordings/sensor.jsonl
    field: temp
"""
    )

    result = validate_path(devices)

    assert result.ok


def test_validate_replay_csv_generator_resolves_relative_file(tmp_path: Path) -> None:
    recordings = tmp_path / "recordings"
    devices = tmp_path / "devices"
    recordings.mkdir()
    devices.mkdir()
    (recordings / "sensor.csv").write_text("temp,status\n10.0,IDLE\n")
    (devices / "sensor.yaml").write_text(
        """
schema: dkoi.device/v1
id: sensor
interval: 1s
telemetry:
  temp:
    type: float
    generator: replay_csv
    path: ../recordings/sensor.csv
    field: temp
"""
    )

    result = validate_path(devices)

    assert result.ok


def test_validate_replay_jsonl_generator_reports_missing_field(tmp_path: Path) -> None:
    replay = tmp_path / "sensor.jsonl"
    replay.write_text('{"telemetry":{"pressure":4.0}}\n')
    (tmp_path / "sensor.yaml").write_text(
        """
schema: dkoi.device/v1
id: sensor
interval: 1s
telemetry:
  temp:
    type: float
    generator: replay_jsonl
    path: sensor.jsonl
    field: temp
"""
    )

    result = validate_path(tmp_path)

    assert not result.ok
    assert any("was not found in replay file" in issue.message for issue in result.issues)


def test_validate_project_with_scale_uses_the_suffixed_device_ids(tmp_path: Path) -> None:
    from dkoi.core.engine import Engine

    devices, scenarios = tmp_path / "devices", tmp_path / "scenarios"
    devices.mkdir()
    scenarios.mkdir()
    (devices / "pump.yaml").write_text(
        "schema: dkoi.device/v1\nid: pump\ninterval: 1s\n"
        "telemetry:\n  v:\n    type: float\n    generator: constant\n    value: 1\n"
    )
    (tmp_path / "dkoi.yaml").write_text(
        "schema: dkoi.project/v1\nname: p\nruntime:\n  scale: 2\ndevices:\n  path: ./devices\n"
        "scenarios:\n  path: ./scenarios\n  default: s\n"
    )
    for target, valid in (("pump.v", False), ("pump_0002.v", True)):
        (scenarios / "s.yaml").write_text(
            f"schema: dkoi.scenario/v1\nname: s\ntimeline:\n  - at: 1s\n    set:\n      {target}: 5\n"
        )
        assert validate_path(tmp_path).ok is valid
        if valid:
            Engine().load_path(tmp_path)
