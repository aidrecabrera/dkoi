from pathlib import Path

from dkoi.core.engine import Engine

DEVICE = """\
schema: dkoi.device/v1
id: fan
interval: 1s
telemetry:
  speed:
    type: float
    generator: target_walk
    min: 0
    max: 2000
    speed: 50
    initial: 1000
    vary: {initial: 5, speed: 10}
"""


def _initials(tmp_path: Path, seed: int = 3) -> dict[str, tuple[float, float]]:
    (tmp_path / "devices").mkdir(parents=True, exist_ok=True)
    (tmp_path / "devices" / "fan.yaml").write_text(DEVICE)
    (tmp_path / "dkoi.yaml").write_text(f"schema: dkoi.project/v1\nname: p\nruntime:\n  scale: 100\n  seed: {seed}\n")
    engine = Engine()
    engine.load_path(tmp_path)
    return {
        device.id: (device.state["speed"], device.telemetry_generators["speed"].speed)  # type: ignore[attr-defined]
        for device in engine.devices.values()
    }


def test_replicas_draw_distinct_values_within_the_percent(tmp_path: Path) -> None:
    values = _initials(tmp_path)
    initials = [initial for initial, _ in values.values()]
    speeds = [speed for _, speed in values.values()]
    assert len(set(initials)) == 100 and all(950 <= v <= 1050 for v in initials)
    assert len(set(speeds)) == 100 and all(45 <= v <= 55 for v in speeds)


def test_the_same_seed_gives_the_same_replicas_and_another_does_not(tmp_path: Path) -> None:
    assert _initials(tmp_path / "a") == _initials(tmp_path / "b")
    assert _initials(tmp_path / "c", seed=4) != _initials(tmp_path / "a")


def test_a_single_device_is_not_varied(tmp_path: Path) -> None:
    (tmp_path / "fan.yaml").write_text(DEVICE)
    engine = Engine()
    engine.load_path(tmp_path)
    assert engine.devices["fan"].state["speed"] == 1000
