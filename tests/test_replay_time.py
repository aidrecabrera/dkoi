from pathlib import Path

import pytest

import dkoi.core.generators as generators
from dkoi.core.engine import Engine


def _project(tmp_path: Path, field: str, scale: int = 1, tick: str = "0.5s") -> Engine:
    (tmp_path / "devices").mkdir(exist_ok=True)
    (tmp_path / "devices" / "meter.yaml").write_text(
        f"schema: dkoi.device/v1\nid: meter\ninterval: {tick}\ntelemetry:\n  flow:\n    type: float\n{field}"
    )
    (tmp_path / "dkoi.yaml").write_text(
        f"schema: dkoi.project/v1\nname: p\nruntime:\n  tick: {tick}\n  scale: {scale}\n"
    )
    engine = Engine()
    engine.load_path(tmp_path)
    return engine


def _csv(tmp_path: Path) -> None:
    (tmp_path / "devices").mkdir(exist_ok=True)
    (tmp_path / "devices" / "flow.csv").write_text("t,flow\n0,10\n1,20\n2,30\n3,40\n")


def _series(engine: Engine, ticks: int, device: str = "meter") -> list[float]:
    values = [engine.devices[device].state["flow"]]
    for _ in range(ticks):
        engine.tick()
        values.append(engine.devices[device].state["flow"])
    return values


REPLAY = "    generator: replay_csv\n    path: flow.csv\n    field: flow\n    timestamp: t\n"


def test_a_1_hz_recording_at_a_half_second_tick_holds_each_value_for_two_ticks(tmp_path: Path) -> None:
    _csv(tmp_path)
    assert _series(_project(tmp_path, REPLAY), 6) == [10, 10, 20, 20, 30, 30, 40]


def test_linear_interpolation_fills_the_ticks_between_samples(tmp_path: Path) -> None:
    _csv(tmp_path)
    assert _series(_project(tmp_path, REPLAY + "    interpolation: linear\n"), 6) == [10, 15, 20, 25, 30, 35, 40]


def test_without_a_timestamp_each_tick_takes_the_next_row(tmp_path: Path) -> None:
    _csv(tmp_path)
    plain = "    generator: replay_csv\n    path: flow.csv\n    field: flow\n"
    assert _series(_project(tmp_path, plain), 3) == [10, 20, 30, 40]


def test_speed_and_offset_move_through_the_recording(tmp_path: Path) -> None:
    _csv(tmp_path)
    assert _series(_project(tmp_path, REPLAY + "    speed: 2\n    offset: 1s\n"), 3) == [20, 30, 40, 40]


def test_iso_timestamps_in_jsonl_and_loop(tmp_path: Path) -> None:
    (tmp_path / "devices").mkdir()
    (tmp_path / "devices" / "flow.jsonl").write_text(
        '{"at": "2026-01-01T00:00:00Z", "flow": 1}\n{"at": "2026-01-01T00:00:01Z", "flow": 2}\n'
        '{"at": "2026-01-01T00:00:02Z", "flow": 3}\n'
    )
    field = "    generator: replay_jsonl\n    path: flow.jsonl\n    field: flow\n    timestamp: at\n    loop: true\n"
    assert _series(_project(tmp_path, field, tick="1s"), 4) == [1, 2, 1, 2, 1]


def test_a_thousand_replicas_parse_the_file_once_and_share_its_values(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _csv(tmp_path)
    monkeypatch.setattr(generators, "_REPLAY_CACHE", {})
    monkeypatch.setattr(generators, "_SERIES_CACHE", {})
    before = generators.REPLAY_LOADS["count"]
    engine = _project(tmp_path, REPLAY, scale=1000)
    assert len(engine.devices) == 1000
    assert generators.REPLAY_LOADS["count"] - before == 1
    lists = {id(device.telemetry_generators["flow"]._values) for device in engine.devices.values()}  # type: ignore[attr-defined]
    assert len(lists) == 1
