from pathlib import Path

from dkoi.core.engine import Engine
from dkoi.core.profiles import apply_profile_defaults, profile_names
from dkoi.core.validation import validate_path


def test_apply_profile_defaults_preserves_explicit_overrides() -> None:
    raw = {
        "schema": "dkoi.project/v1",
        "name": "industrial-project",
        "profiles": {"active": "industrial"},
        "transports": {"mqtt": {"enabled": False, "qos": 2}},
        "observability": {"metrics": False},
    }

    merged = apply_profile_defaults(raw)

    assert merged["transports"]["mqtt"]["enabled"] is False
    assert merged["transports"]["mqtt"]["qos"] == 2
    assert merged["transports"]["mqtt"]["telemetry_topic"] == "{prefix}/{site}/{line}/{device}/telemetry"
    assert merged["transports"]["opcua"]["enabled"] is True
    assert merged["transports"]["modbus"]["enabled"] is True
    assert merged["observability"]["metrics"] is False
    assert merged["observability"]["logs"] == "json"


def test_profile_names_include_expected_builtin_profiles() -> None:
    assert profile_names() == ["ci", "demo", "edge", "industrial", "load-test", "personal", "qa", "replay"]


def test_engine_load_project_applies_industrial_profile_defaults(tmp_path: Path) -> None:
    devices = tmp_path / "devices"
    devices.mkdir()
    (devices / "sensor.yaml").write_text(
        """
schema: dkoi.device/v1
id: sensor
interval: 1s
telemetry:
  temp:
    type: float
    generator: constant
    value: 10.0
"""
    )
    (tmp_path / "dkoi.yaml").write_text(
        """
schema: dkoi.project/v1
name: industrial-project
profiles:
  active: industrial
devices:
  path: ./devices
"""
    )

    engine = Engine()
    project = engine.load_path(tmp_path)

    assert project is not None
    assert project.transports.mqtt.enabled is True
    assert project.transports.mqtt.qos == 1
    assert project.transports.opcua.enabled is True
    assert project.transports.modbus.enabled is True
    assert project.docs.asyncapi is True
    assert engine.metrics_enabled is True
    assert engine.mqtt_telemetry_topic_template == "{prefix}/{site}/{line}/{device}/telemetry"


def test_validation_reports_unknown_profile(tmp_path: Path) -> None:
    (tmp_path / "dkoi.yaml").write_text(
        """
schema: dkoi.project/v1
name: bad-profile
profiles:
  active: unknown
"""
    )

    result = validate_path(tmp_path)

    assert not result.ok
    assert "unknown profile 'unknown'" in result.issues[0].message
