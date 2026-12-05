import random
import statistics
from pathlib import Path

from dkoi.core.generators import RandomWalk, StateMachine
from dkoi.core.validation import validate_path


def _fraction_running(dt: float, seconds: float, seed: int) -> float:
    machine = StateMachine(states=["RUN", "IDLE"], rates={"RUN": {"IDLE": 0.2}, "IDLE": {"RUN": 0.5}})
    machine.rng = random.Random(seed)  # type: ignore[attr-defined]
    ticks = round(seconds / dt)
    return sum(machine.tick(dt) == "RUN" for _ in range(ticks)) / ticks


def test_state_rates_give_the_same_occupancy_at_any_tick() -> None:
    coarse = _fraction_running(1.0, 40_000, seed=1)
    fine = _fraction_running(0.1, 40_000, seed=2)
    assert abs(coarse - fine) / fine < 0.05
    assert abs(fine - 0.5 / 0.7) < 0.03  # the continuous-time answer, rate in / (rate in + rate out)


def _walk_spread(dt: float, runs: int, seconds: float) -> float:
    rng = random.Random(7)
    ends = []
    for _ in range(runs):
        walk = RandomWalk(min=-1e9, max=1e9, sigma=0.5, current=0.0)
        walk.rng = rng  # type: ignore[attr-defined]
        for _ in range(round(seconds / dt)):
            walk.tick(dt)
        ends.append(walk.current)
    return statistics.pstdev(ends)


def test_sigma_gives_the_same_spread_at_any_tick() -> None:
    coarse, fine = _walk_spread(1.0, 2000, 10), _walk_spread(0.1, 2000, 10)
    assert abs(coarse - fine) / fine < 0.05
    assert abs(fine - 0.5 * 10**0.5) / (0.5 * 10**0.5) < 0.05


def test_per_tick_keys_at_another_tick_are_a_strict_warning(tmp_path: Path) -> None:
    (tmp_path / "devices").mkdir()
    (tmp_path / "devices" / "d.yaml").write_text(
        "device: d\ninterval: 0.1\ntelemetry:\n  w: {type: float, generator: random_walk, min: 0, max: 1, step: 0.1}\n"
    )
    (tmp_path / "dkoi.yaml").write_text(
        "schema: dkoi.project/v1\nname: t\nruntime:\n  tick: 0.1s\ndevices:\n  path: ./devices\n"
    )
    warnings = [w.message for w in validate_path(tmp_path).warnings]
    assert any("step acts per tick" in w and "use sigma" in w for w in warnings)


def test_step_and_sigma_are_exclusive(tmp_path: Path) -> None:
    (tmp_path / "d.yaml").write_text(
        "device: d\ninterval: 1\ntelemetry:\n  w: {type: float, generator: random_walk, min: 0, max: 1, step: 1, sigma: 1}\n"
    )
    assert any("takes only one of step, sigma" in i.message for i in validate_path(tmp_path).issues)
