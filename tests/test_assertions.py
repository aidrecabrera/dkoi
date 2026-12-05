"""Assertion operators and windows. The level counts up by 1 per second, so each tick's value is known."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from dkoi.core.engine import Engine, ScenarioAssertionResult
from dkoi.core.validation import validate_path

DEVICE = """\
schema: dkoi.device/v1
id: tank
interval: 1s
telemetry:
  level:
    type: int
    generator: counter
    start: 0
    step: 1
  valve:
    type: float
    generator: constant
    value: 0
alarms:
  open:
    condition: valve > 5
    severity: high
"""


def _engine(tmp_path: Path, timeline: str, assertions: str) -> Engine:
    (tmp_path / "devices").mkdir()
    (tmp_path / "scenarios").mkdir()
    (tmp_path / "devices" / "tank.yaml").write_text(DEVICE)
    (tmp_path / "scenarios" / "s.yaml").write_text(
        f"schema: dkoi.scenario/v1\nname: s\ntimeline:\n{timeline}assertions:\n{assertions}"
    )
    (tmp_path / "dkoi.yaml").write_text("schema: dkoi.project/v1\nname: p\nruntime:\n  tick: 1s\n")
    engine = Engine()
    engine.load_path(tmp_path)
    engine.activate_scenario("s")
    return engine


NO_STEPS = "  - at: 100s\n    set:\n      tank.valve: 0\n"


def _run(engine: Engine, ticks: int) -> list[ScenarioAssertionResult]:
    for _ in range(ticks):
        engine.tick()
    return engine.scenario_assertion_results


def test_between_passes_inside_the_range(tmp_path: Path) -> None:
    engine = _engine(tmp_path, NO_STEPS, "  - at: 30s\n    expect:\n      tank.level: {between: [25, 35]}\n")
    [result] = _run(engine, 30)
    assert result.passed


def test_a_narrowed_range_fails_with_the_value_and_the_tick(tmp_path: Path) -> None:
    engine = _engine(tmp_path, NO_STEPS, "  - at: 30s\n    expect:\n      tank.level: {between: [31, 35]}\n")
    [result] = _run(engine, 30)
    assert result.failures == ["tank.level=30 at tick 30 not in [31, 35]"]


@pytest.mark.parametrize(
    ("operators", "failure"),
    [
        ("{gt: 30}", "not > 30"),
        ("{ge: 31}", "not >= 31"),
        ("{lt: 30}", "not < 30"),
        ("{le: 29}", "not <= 29"),
        ("{equals: 31}", "!= 31"),
        ("{in: [1, 2]}", "not one of [1, 2]"),
        ("{approx: {value: 32, tol: 1.5}}", "not within 1.5 of 32"),
        ("{gt: 10, lt: 20}", "not < 20"),
    ],
)
def test_each_operator_fails_with_its_reason(tmp_path: Path, operators: str, failure: str) -> None:
    engine = _engine(tmp_path, NO_STEPS, f"  - at: 30s\n    expect:\n      tank.level: {operators}\n")
    [result] = _run(engine, 30)
    assert result.failures == [f"tank.level=30 at tick 30 {failure}"]


def test_during_fails_at_the_first_tick_that_does_not_hold(tmp_path: Path) -> None:
    engine = _engine(tmp_path, NO_STEPS, "  - during: [10s, 40s]\n    expect:\n      tank.level: {lt: 20}\n")
    assert _run(engine, 19) == []
    [result] = _run(engine, 1)
    assert (result.passed, result.tick, result.failures) == (False, 20, ["tank.level=20 at tick 20 not < 20"])
    assert len(_run(engine, 30)) == 1


def test_during_passes_only_at_the_end_of_its_window(tmp_path: Path) -> None:
    engine = _engine(tmp_path, NO_STEPS, "  - during: [10s, 40s]\n    expect:\n      tank.level: {ge: 10}\n")
    assert _run(engine, 39) == []
    [result] = _run(engine, 1)
    assert result.passed and result.tick == 40


SURGE = "  - at: 10s\n    name: open_valve\n    set:\n      tank.valve: 9\n"


def test_within_after_a_step_passes_at_the_first_tick_that_holds(tmp_path: Path) -> None:
    engine = _engine(
        tmp_path, SURGE, "  - within: 5s\n    after: open_valve\n    expect:\n      tank.alarms.open.active: true\n"
    )
    [result] = _run(engine, 10)
    assert result.passed and result.tick == 10


def test_within_fails_at_the_end_of_its_window_when_nothing_held(tmp_path: Path) -> None:
    engine = _engine(
        tmp_path, SURGE, "  - within: 5s\n    after: open_valve\n    expect:\n      tank.level: {gt: 100}\n"
    )
    assert _run(engine, 14) == []
    [result] = _run(engine, 1)
    assert result.failures == ["never held between 10s and 15s; last tank.level=15 at tick 15 not > 100"]


def test_a_plain_value_keeps_the_1_0_message(tmp_path: Path) -> None:
    engine = _engine(tmp_path, NO_STEPS, "  - at: 3s\n    expect:\n      tank.level: 4\n")
    [result] = _run(engine, 3)
    assert result.failures == ["tank.level: expected 4, got 3"]


def test_after_must_name_a_step(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="after names no step: 'surge'"):
        _engine(tmp_path, SURGE, "  - within: 5s\n    after: surge\n    expect:\n      tank.level: 1\n")


def test_validate_rejects_a_bad_operand_and_an_unknown_alarm(tmp_path: Path) -> None:
    _engine(
        tmp_path,
        NO_STEPS,
        "  - at: 3s\n    expect:\n      tank.level: {between: [1]}\n      tank.alarms.shut.active: true\n",
    )
    messages = sorted(issue.message for issue in validate_path(tmp_path).issues)
    assert messages == ["between needs two numbers, such as [5.5, 6.5]", "unknown alarm 'shut'"]
