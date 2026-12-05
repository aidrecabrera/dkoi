"""Alarm deadband, delays, latching, acknowledgment and events. The tick is 0.1 s."""

from pathlib import Path

from fastapi.testclient import TestClient

from dkoi.core.engine import Engine
from dkoi.shell.app import create_app


def _engine(tmp_path: Path, alarm: str) -> Engine:
    (tmp_path / "devices").mkdir()
    (tmp_path / "devices" / "pump.yaml").write_text(
        "schema: dkoi.device/v1\nid: pump\ninterval: 0.1s\ntelemetry:\n"
        "  pressure:\n    type: float\n    generator: constant\n    value: 6\n"
        f"alarms:\n  high_pressure:\n    condition: pressure > 8\n    severity: high\n{alarm}"
    )
    (tmp_path / "dkoi.yaml").write_text("schema: dkoi.project/v1\nname: p\nruntime:\n  tick: 0.1s\n")
    engine = Engine()
    engine.load_path(tmp_path)
    return engine


def _set(engine: Engine, value: float) -> None:
    engine.devices["pump"].apply_target("pressure", value)


def _active(engine: Engine) -> bool:
    return bool(engine.devices["pump"].alarm_state["high_pressure"]["active"])


def test_on_delay_activates_exactly_50_ticks_after_the_crossing(tmp_path: Path) -> None:
    engine = _engine(tmp_path, "    on_delay: 5s\n    deadband: 0.5\n")
    _set(engine, 8.5)
    for _ in range(49):
        engine.tick()
        assert not _active(engine)
    engine.tick()
    assert _active(engine)


def test_a_dip_during_the_on_delay_restarts_it(tmp_path: Path) -> None:
    engine = _engine(tmp_path, "    on_delay: 1s\n")
    _set(engine, 8.5)
    for _ in range(9):
        engine.tick()
    _set(engine, 7.0)
    _set(engine, 8.5)
    for _ in range(9):
        engine.tick()
    assert not _active(engine)
    engine.tick()
    assert _active(engine)


def test_the_deadband_holds_the_alarm_until_below_7_5(tmp_path: Path) -> None:
    engine = _engine(tmp_path, "    deadband: 0.5\n")
    _set(engine, 8.5)
    assert _active(engine)
    _set(engine, 7.6)
    engine.tick()
    assert _active(engine)
    _set(engine, 7.49)
    assert not _active(engine)


def test_off_delay_keeps_the_alarm_for_its_length(tmp_path: Path) -> None:
    engine = _engine(tmp_path, "    off_delay: 2s\n")
    _set(engine, 9)
    _set(engine, 6)
    for _ in range(19):
        engine.tick()
        assert _active(engine)
    engine.tick()
    assert not _active(engine)


def test_a_latched_alarm_stays_until_acknowledged_and_emits_its_events(tmp_path: Path) -> None:
    engine = _engine(tmp_path, "    latch: true\n    priority: 700\n")
    device = engine.devices["pump"]
    subscription = engine.bus.subscribe("test")
    _set(engine, 9)
    _set(engine, 6)
    engine.tick()
    assert _active(engine)
    state = engine.ack_alarm("pump", "high_pressure")
    assert (state["active"], state["acked"], state["priority"]) == (False, True, 700)
    engine.tick()
    events = [e for item in iter(subscription.get_nowait, None) for e in item.alarm_events]
    assert [(e["event"], e["seq"]) for e in events] == [("raised", 1), ("acked", 2), ("cleared", 2)]
    assert device.alarm_state["high_pressure"]["active"] is False


def test_rest_acknowledges_an_alarm_and_refuses_an_unknown_one(tmp_path: Path) -> None:
    engine = _engine(tmp_path, "")
    _set(engine, 9)
    client = TestClient(create_app(engine))
    response = client.post("/devices/pump/alarms/high_pressure/ack")
    assert response.status_code == 200 and response.json()["acked"] is True
    assert client.post("/devices/pump/alarms/nope/ack").status_code == 404


def test_rest_refuses_to_acknowledge_an_alarm_that_is_not_active(tmp_path: Path) -> None:
    engine = _engine(tmp_path, "")
    client = TestClient(create_app(engine))

    response = client.post("/devices/pump/alarms/high_pressure/ack")

    assert response.status_code == 409


def test_a_refused_acknowledge_leaves_no_alarm_event_on_the_next_tick(tmp_path: Path) -> None:
    engine = _engine(tmp_path, "")
    subscription = engine.bus.subscribe("test")
    client = TestClient(create_app(engine))
    client.post("/devices/pump/alarms/high_pressure/ack")

    engine.tick()

    events = [e for item in iter(subscription.get_nowait, None) for e in item.alarm_events]
    assert events == []


def test_rest_refuses_to_acknowledge_an_alarm_on_a_lost_device(tmp_path: Path) -> None:
    engine = _engine(tmp_path, "")
    (tmp_path / "scenarios").mkdir()
    (tmp_path / "scenarios" / "lost.yaml").write_text(
        "schema: dkoi.scenario/v1\nname: lost\ntimeline:\n  - at: 0s\n    dropout: {device: pump, duration: 5s}\n"
    )
    engine.load_path(tmp_path)
    _set(engine, 9)
    engine.activate_scenario("lost")
    client = TestClient(create_app(engine))

    response = client.post("/devices/pump/alarms/high_pressure/ack")

    assert response.status_code == 503


def test_an_alarm_without_the_new_keys_follows_its_condition_on_every_write(tmp_path: Path) -> None:
    engine = _engine(tmp_path, "")
    _set(engine, 9)
    assert _active(engine)
    _set(engine, 7.9)
    assert not _active(engine)
