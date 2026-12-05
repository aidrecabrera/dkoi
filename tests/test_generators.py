import pytest
from pathlib import Path
from typing import Any

from dkoi.core.generators import (
    BooleanFlap,
    Counter,
    RandomWalk,
    TargetWalk,
    Sawtooth,
    SineWave,
    SquareWave,
    Noise,
    Spike,
    Dropout,
    Schedule,
    StateMachine,
    Constant,
    Formula,
    ReplayCsv,
    ReplayJsonl,
    build_generator,
    register_generator,
)


def test_random_walk_stays_within_bounds() -> None:
    gen = RandomWalk(min=0.0, max=10.0, step=1.0, current=5.0)
    for _ in range(500):
        v = gen.tick(1.0)
        assert 0.0 <= v <= 10.0


def test_target_walk_converges_to_target() -> None:
    gen = TargetWalk(min=0.0, max=100.0, speed=10.0, target=90.0, current=10.0)
    for _ in range(20):
        gen.tick(1.0)
    assert gen.current > 75.0


def test_target_walk_mutate_changes_target() -> None:
    gen = TargetWalk(min=0.0, max=100.0, speed=5.0, target=50.0, current=50.0)
    gen.mutate("target", 99.0)
    assert gen.target == 99.0


def test_counter_advances_by_scaled_step() -> None:
    gen = Counter(start=10.0, step=2.0)
    assert gen.current == 10.0
    assert gen.tick(0.5) == 11.0
    assert gen.tick(2.0) == 15.0


def test_sine_wave_oscillates() -> None:
    gen = SineWave(amplitude=1.0, frequency=1.0)
    values = [gen.tick(0.1) for _ in range(100)]
    assert max(values) > 0.8
    assert min(values) < -0.8


def test_sine_wave_zeroes_when_inactive() -> None:
    gen = SineWave(amplitude=5.0, frequency=10.0, active_only=True, active=False)
    for _ in range(20):
        assert gen.tick(0.1) == 0.0


def test_sine_wave_mutate_active_with_string() -> None:
    gen = SineWave(amplitude=1.0, frequency=1.0, active_only=True, active=False)
    gen.mutate("active", "ON")
    assert gen.active is True


def test_sawtooth_ramps_and_wraps() -> None:
    gen = Sawtooth(min=0.0, max=10.0, period=4.0)
    assert gen.tick(1.0) == 2.5
    assert gen.tick(3.0) == 0.0


def test_square_wave_switches_by_duty_cycle() -> None:
    gen = SquareWave(low=0, high=1, period=4.0, duty_cycle=0.5)
    assert gen.tick(1.0) == 1
    assert gen.tick(1.0) == 0


def test_noise_emits_around_mean() -> None:
    gen = Noise(mean=5.0, stddev=0.0)
    assert gen.tick(1.0) == 5.0


def test_boolean_flap_can_force_toggle() -> None:
    gen = BooleanFlap(probability=1.0, current=False)
    assert gen.tick(1.0) is True
    gen.mutate("current", "off")
    assert gen.current is False


def test_spike_and_dropout_support_failure_signals() -> None:
    spike = Spike(base=10, spike=99, probability=1.0, duration=1.0)
    dropout = Dropout(normal="online", value=None, probability=1.0, duration=1.0)

    assert spike.tick(1.0) == 99
    assert dropout.tick(1.0) is None


def test_schedule_applies_time_based_values() -> None:
    gen = Schedule(events=[{"at": "1s", "value": "RUNNING"}, {"at": "3s", "value": "FAULT"}])

    assert gen.current == "RUNNING"
    assert gen.tick(1.0) == "RUNNING"
    assert gen.tick(2.0) == "FAULT"


def test_state_machine_transitions_deterministically() -> None:
    gen = StateMachine(
        states=["A", "B"],
        transitions={"A": {"B": 1.0}, "B": {"A": 1.0}},
        current="A",
    )
    assert gen.tick(1.0) == "B"
    assert gen.tick(1.0) == "A"


def test_state_machine_absorbing_state() -> None:
    gen = StateMachine(
        states=["RUNNING", "FAULT"],
        transitions={"RUNNING": {"FAULT": 1.0}, "FAULT": {}},
        current="RUNNING",
    )
    gen.tick(1.0)
    for _ in range(10):
        assert gen.tick(1.0) == "FAULT"


def test_state_machine_mutate_forces_state() -> None:
    gen = StateMachine(
        states=["A", "B", "C"],
        transitions={},
        current="A",
    )
    gen.mutate("current", "C")
    assert gen.current == "C"


def test_constant_never_changes() -> None:
    gen = Constant(value=42.0)
    for _ in range(10):
        assert gen.tick(1.0) == 42.0


def test_formula_evaluates_state_references_and_inputs() -> None:
    gen = Formula(
        expression="base_load + vibration * 2 + running_bonus",
        inputs={
            "base_load": 40,
            "vibration": "$.vibration",
            "running_bonus": "20 if $.running else 0",
        },
    )

    assert gen.evaluate({"vibration": 3.5, "running": True}) == 67.0
    assert gen.evaluate({"vibration": 3.5, "running": False}) == 47.0


def test_replay_jsonl_steps_through_telemetry_values(tmp_path: Path) -> None:
    replay = tmp_path / "run.jsonl"
    replay.write_text(
        """
{"device":"sensor","telemetry":{"temp":10.0}}
{"device":"sensor","telemetry":{"temp":11.5}}
""".strip()
        + "\n"
    )

    gen = ReplayJsonl(path=str(replay), field="temp")

    assert gen.current == 10.0
    assert gen.tick(1.0) == 11.5
    assert gen.tick(1.0) == 11.5


def test_replay_jsonl_can_loop(tmp_path: Path) -> None:
    replay = tmp_path / "run.jsonl"
    replay.write_text('{"telemetry":{"temp":10.0}}\n{"telemetry":{"temp":11.0}}\n')

    gen = ReplayJsonl(path=str(replay), field="telemetry.temp", loop=True)

    assert gen.tick(1.0) == 11.0
    assert gen.tick(1.0) == 10.0


def test_replay_csv_steps_through_values(tmp_path: Path) -> None:
    replay = tmp_path / "run.csv"
    replay.write_text("temp,status\n10.0,IDLE\n11.5,RUNNING\n")

    gen = ReplayCsv(path=str(replay), field="temp")

    assert gen.current == 10.0
    assert gen.tick(1.0) == 11.5


def test_build_generator_random_walk() -> None:
    cfg = {"type": "float", "generator": "random_walk", "min": 0.0, "max": 5.0, "step": 0.5}
    gen = build_generator(cfg)
    assert hasattr(gen, "tick")


def test_build_generator_sets_initial() -> None:
    cfg = {"type": "float", "generator": "target_walk", "min": 0.0, "max": 100.0, "speed": 1.0, "initial": 77.0}
    gen = build_generator(cfg)
    assert gen.current == 77.0


def test_build_generator_replay_jsonl(tmp_path: Path) -> None:
    replay = tmp_path / "run.jsonl"
    replay.write_text('{"temp":10.0}\n')
    gen = build_generator({"type": "float", "generator": "replay_jsonl", "path": str(replay), "field": "temp"})
    assert gen.current == 10.0


def test_register_generator_allows_plugin_style_generators() -> None:
    class OffsetGenerator:
        def __init__(self, value: float, offset: float = 1.0) -> None:
            self.value = value
            self.offset = offset
            self.current = value + offset

        def tick(self, time_step: float) -> float:
            self.current += self.offset * time_step
            return self.current

        def mutate(self, attribute: str, value: Any) -> None:
            if attribute == "current":
                self.current = float(value)

    register_generator("test_offset", OffsetGenerator)

    gen = build_generator({"type": "float", "generator": "test_offset", "value": 2.0, "offset": 3.0})

    assert gen.current == 5.0
    assert gen.tick(1.0) == 8.0


def test_noise_starts_at_its_mean() -> None:
    gen = build_generator({"type": "float", "generator": "noise", "mean": 2048.0, "stddev": 4.0})
    assert gen.current == 2048.0


@pytest.mark.parametrize(
    ("config", "attribute", "expected"),
    [
        ({"generator": "random_walk", "min": -10, "max": 10, "step": 1, "current": 0}, "current", 0),
        ({"generator": "random_walk", "min": 0, "max": 10, "step": 1}, "current", 5.0),
        ({"generator": "target_walk", "min": 0, "max": 100, "speed": 1, "target": 0}, "target", 0),
        ({"generator": "target_walk", "min": 0, "max": 100, "speed": 1, "current": 0}, "current", 0),
        ({"generator": "target_walk", "min": 0, "max": 100, "speed": 1}, "target", 50.0),
        ({"generator": "counter", "start": 5, "current": 0}, "current", 0),
        ({"generator": "counter", "start": 5}, "current", 5),
        ({"generator": "sawtooth", "min": 2, "max": 4, "current": 0}, "current", 0),
        ({"generator": "sawtooth", "min": 2, "max": 4}, "current", 2),
        ({"generator": "noise", "mean": 3, "current": 0}, "current", 0),
        ({"generator": "noise", "mean": 3}, "current", 3),
    ],
)
def test_an_explicit_zero_is_kept_and_an_omitted_value_gets_its_default(
    config: dict[str, Any], attribute: str, expected: float
) -> None:
    gen = build_generator({"type": "float", **config})
    assert getattr(gen, attribute) == expected


def test_initial_does_not_replace_an_explicit_target() -> None:
    gen = build_generator(
        {"type": "float", "generator": "target_walk", "min": 0, "max": 100, "speed": 1, "target": 0, "initial": 40}
    )
    assert gen.current == 40
    assert getattr(gen, "target") == 0


def test_initial_still_seeds_the_target_when_no_target_is_given() -> None:
    gen = build_generator(
        {"type": "float", "generator": "target_walk", "min": 0, "max": 100, "speed": 1, "initial": 40}
    )
    assert getattr(gen, "target") == 40
