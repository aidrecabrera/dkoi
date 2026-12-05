from typing import Any

import pytest
from dkoi.core.schema import AlarmConfig, DeviceConfig, GeneratorConfig, ControlConfig
from dkoi.core.device import Device


def _make_device(
    telemetry: dict[str, dict[str, Any]],
    controls: dict[str, dict[str, Any]],
    alarms: dict[str, dict[str, Any]] | None = None,
) -> Device:
    cfg = DeviceConfig(
        device="test_device",
        interval=1.0,
        telemetry={k: GeneratorConfig(**v) for k, v in telemetry.items()},
        controls={k: ControlConfig(**v) for k, v in controls.items()},
        alarms={k: AlarmConfig(**v) for k, v in (alarms or {}).items()},
        metadata={},
    )
    return Device(cfg)


def test_tick_updates_state() -> None:
    dev = _make_device(
        {"temperature": {"type": "float", "generator": "random_walk", "min": 0.0, "max": 100.0, "step": 1.0}},
        {},
    )
    dev.tick(1.0)
    assert "temperature" in dev.state


def test_apply_control_mutates_target() -> None:
    dev = _make_device(
        {
            "temp": {
                "type": "float",
                "generator": "target_walk",
                "min": 0.0,
                "max": 100.0,
                "speed": 5.0,
                "initial": 20.0,
            }
        },
        {"set_temp": {"type": "float", "targets": "temp.target"}},
    )
    dev.apply_control("set_temp", 80.0)
    assert dev.telemetry_generators["temp"].target == 80.0  # type: ignore


def test_apply_control_runs_effects() -> None:
    dev = _make_device(
        {
            "running": {"type": "bool", "generator": "constant", "value": False},
            "status": {
                "type": "string",
                "generator": "state_machine",
                "states": ["IDLE", "RUNNING"],
                "transitions": {},
                "initial": "IDLE",
            },
        },
        {
            "start": {
                "type": "command",
                "effects": {
                    "running.current": True,
                    "status.current": "RUNNING",
                },
            }
        },
    )
    dev.apply_control("start", None)
    assert dev.state["running"] is True
    assert dev.state["status"] == "RUNNING"


def test_alarms_evaluate_numeric_and_string_conditions() -> None:
    dev = _make_device(
        {
            "temp": {"type": "float", "generator": "constant", "value": 80.0},
            "status": {"type": "string", "generator": "constant", "value": "RUNNING"},
        },
        {"set_temp": {"type": "float", "target": "temp.current"}},
        {
            "high_temp": {"condition": "temp > 90", "severity": "warning"},
            "running": {"condition": 'status == "RUNNING"', "severity": "info"},
        },
    )

    assert dev.alarm_state["high_temp"]["active"] is False
    assert dev.alarm_state["running"]["active"] is True
    dev.apply_control("set_temp", 95.0)
    assert dev.alarm_state["high_temp"]["active"] is True


def test_formula_telemetry_tracks_other_signals() -> None:
    dev = _make_device(
        {
            "running": {"type": "bool", "generator": "constant", "value": True},
            "vibration": {"type": "float", "generator": "constant", "value": 3.0},
            "motor_load": {
                "type": "float",
                "generator": "formula",
                "expression": "base_load + vibration * 2 + running_bonus",
                "inputs": {
                    "base_load": 40,
                    "vibration": "$.vibration",
                    "running_bonus": "20 if $.running else 0",
                },
            },
        },
        {"stop": {"type": "command", "effects": {"running.current": False}}},
    )

    assert dev.state["motor_load"] == 66.0
    dev.apply_control("stop", None)
    assert dev.state["motor_load"] == 46.0


def test_apply_control_unknown_raises() -> None:
    dev = _make_device({}, {})
    with pytest.raises(ValueError, match="Unknown control"):
        dev.apply_control("ghost", 1.0)


def test_state_machine_initial_is_set() -> None:
    dev = _make_device(
        {
            "status": {
                "type": "enum",
                "generator": "state_machine",
                "states": ["RUNNING", "IDLE"],
                "transitions": {"RUNNING": {"IDLE": 1.0}, "IDLE": {}},
                "initial": "RUNNING",
            }
        },
        {},
    )
    assert dev.state["status"] == "RUNNING"


def test_metadata_faker_is_resolved() -> None:
    cfg = DeviceConfig(
        device="d",
        interval=1.0,
        telemetry={},
        controls={},
        metadata={"mac": "faker:mac_address"},
    )
    dev = Device(cfg)
    assert ":" in dev.metadata["mac"]


@pytest.mark.parametrize("value", ["abc", None, [1], "nan", "inf", True])
def test_numeric_control_rejects_non_finite_values_and_keeps_state(value: Any) -> None:
    dev = _make_device(
        {"limit": {"type": "float", "generator": "constant", "value": 10.0}},
        {"set_limit": {"type": "float", "targets": "limit"}},
        {"high": {"condition": "limit > 50", "severity": "warning"}},
    )
    with pytest.raises(ValueError, match="must be a"):
        dev.apply_control("set_limit", value)
    assert dev.state["limit"] == 10.0
    dev.tick(1.0)


def test_numeric_control_accepts_numeric_text() -> None:
    dev = _make_device(
        {"limit": {"type": "float", "generator": "constant", "value": 10.0}},
        {"set_limit": {"type": "float", "targets": "limit", "max": 50}},
    )
    dev.apply_control("set_limit", "42")
    assert dev.state["limit"] == 42.0


def test_numeric_alarm_reads_inactive_while_the_value_is_missing() -> None:
    dev = _make_device(
        {"flow": {"type": "float", "generator": "dropout", "normal": 10.0, "probability": 1000.0, "duration": 5}},
        {},
        {"low_flow": {"condition": "flow < 5", "severity": "warning"}},
    )
    dev.tick(1.0)
    assert dev.state["flow"] is None
    assert dev.alarm_state["low_flow"]["active"] is False


def test_formula_division_by_zero_gives_no_value_for_that_tick() -> None:
    dev = _make_device(
        {
            "load": {"type": "float", "generator": "constant", "value": 0},
            "per_unit": {
                "type": "float",
                "generator": "formula",
                "expression": "100 / load",
                "inputs": {"load": "$.load"},
            },
        },
        {},
    )
    dev.tick(1.0)
    assert dev.state["per_unit"] is None
