from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from dkoi.core.clock import TickClock
from dkoi.core.engine import Engine
from dkoi.core.generators import Sawtooth
from dkoi.shell.app import create_app
from dkoi.shell.cli import app

DEVICE = """
schema: dkoi.device/v1
id: pump
interval: 1s
telemetry:
  mode:
    type: int
    generator: constant
    value: 0
  pressure:
    type: float
    generator: target_walk
    min: 0
    max: 100
    speed: 1
    target: 20
    initial: 20
"""


def _project(tmp_path: Path, scenario: str, *, tick: str = "0.1s", extra: str = "") -> Path:
    (tmp_path / "devices").mkdir()
    (tmp_path / "scenarios").mkdir()
    (tmp_path / "devices" / "pump.yaml").write_text(DEVICE)
    (tmp_path / "scenarios" / "s.yaml").write_text(scenario)
    (tmp_path / "dkoi.yaml").write_text(
        f"""
schema: dkoi.project/v1
name: ticks
runtime:
  tick: {tick}
  seed: 7
devices:
  path: ./devices
scenarios:
  path: ./scenarios
{extra}"""
    )
    return tmp_path


def test_the_clock_does_not_drift_over_a_million_ticks() -> None:
    clock = TickClock()
    for _ in range(1_000_000):
        clock.advance(0.1)
    assert clock.elapsed == 100000.0


def test_engine_time_lands_on_whole_seconds() -> None:
    engine = Engine()
    engine.configure_runtime(tick_interval=0.1)
    for _ in range(100_000):
        engine.tick()
    assert engine.elapsed == 10_000.0  # 100,000 += 0.1 steps give 10000.000000018848


def test_a_sawtooth_restarts_exactly_on_its_period() -> None:
    saw = Sawtooth(min=0.0, max=10.0, period=1.0)
    for _ in range(10):
        value = saw.tick(0.1)
    # at t = 1.0 s the phase wraps to 0; ten += 0.1 steps give t = 0.9999999999999999 and a value near 10
    assert value == 0.0


@pytest.mark.parametrize(("at", "tick"), [("0.3s", 3), ("1s", 10), ("6s", 60), ("12.7s", 127)])
def test_a_step_applies_on_the_tick_its_time_names(tmp_path: Path, at: str, tick: int) -> None:
    scenario = f"""
schema: dkoi.scenario/v1
name: one_step
timeline:
  - at: {at}
    set:
      pump.mode: 1
"""
    engine = Engine()
    engine.load_path(_project(tmp_path, scenario))
    engine.activate_scenario("one_step")
    for _ in range(tick - 1):
        engine.tick()
    assert engine.devices["pump"].state["mode"] == 0
    engine.tick()
    assert engine.devices["pump"].state["mode"] == 1


TWO_STEPS = """
schema: dkoi.scenario/v1
name: two_steps
timeline:
  - at: 1s
    set:
      pump.mode: 1
      pump.pressure.target: 80
  - at: 2s
    set:
      pump.mode: 2
assertions:
  - at: 1.5s
    expect:
      pump.mode: 1
  - at: 2.5s
    expect:
      pump.mode: 2
"""


def test_scenario_time_counts_from_activation(tmp_path: Path) -> None:
    engine = Engine()
    engine.load_path(_project(tmp_path, TWO_STEPS))
    for _ in range(600):
        engine.tick()
    engine.activate_scenario("two_steps")
    assert engine.devices["pump"].state["mode"] == 0
    for _ in range(25):
        engine.tick()
    assert [result.passed for result in engine.scenario_assertion_results] == [True, True]


def test_reset_restores_devices_to_their_state_before_the_scenario(tmp_path: Path) -> None:
    engine = Engine()
    engine.load_path(_project(tmp_path, TWO_STEPS))
    for _ in range(5):
        engine.tick()
    before = dict(engine.devices["pump"].state)
    engine.activate_scenario("two_steps")
    for _ in range(25):
        engine.tick()
    assert engine.devices["pump"].state["mode"] == 2

    engine.reset_scenario()

    pump = engine.devices["pump"]
    assert pump.state == before
    assert getattr(pump.telemetry_generators["pressure"], "target") == 20
    assert engine.active_scenario is None
    assert engine.applied_scenario_steps == 0


def test_reset_restores_the_random_stream(tmp_path: Path) -> None:
    engine = Engine()
    engine.load_path(_project(tmp_path, TWO_STEPS))
    engine.activate_scenario("two_steps")
    expected = [engine.tick()["pump"]["pressure"] for _ in range(5)]
    engine.reset_scenario()
    engine.activate_scenario("two_steps")
    assert [engine.tick()["pump"]["pressure"] for _ in range(5)] == expected


def test_rest_reset_restores_unless_told_not_to(tmp_path: Path) -> None:
    engine = Engine()
    engine.load_path(_project(tmp_path, TWO_STEPS))
    client = TestClient(create_app(engine))

    client.post("/scenarios/two_steps/start")
    for _ in range(25):
        engine.tick()
    status = client.post("/scenarios/reset?restore=false").json()
    assert status["active"] is None
    assert engine.devices["pump"].state["mode"] == 2

    client.post("/scenarios/two_steps/start")
    for _ in range(15):
        engine.tick()
    assert engine.devices["pump"].state["mode"] == 1
    client.post("/scenarios/reset")
    assert engine.devices["pump"].state["mode"] == 2


UNALIGNED = """
schema: dkoi.scenario/v1
name: unaligned
timeline:
  - at: 0.25s
    set:
      pump.mode: 1
"""


def test_validate_warns_about_a_time_between_ticks(tmp_path: Path) -> None:
    project = _project(tmp_path, UNALIGNED)
    result = CliRunner().invoke(app, ["validate", str(project)])
    assert result.exit_code == 0, result.stdout
    assert "0.25s is not a whole number of 0.1s ticks; it runs at tick 3" in result.stdout

    strict = CliRunner().invoke(app, ["validate", str(project), "--strict"])
    assert strict.exit_code == 1


def test_project_validation_strict_turns_warnings_into_errors(tmp_path: Path) -> None:
    project = _project(tmp_path, UNALIGNED, extra="validation: strict\n")
    result = CliRunner().invoke(app, ["validate", str(project)])
    assert result.exit_code == 1
    assert "(error)" in result.stdout


def test_a_time_between_ticks_runs_at_the_nearest_tick(tmp_path: Path) -> None:
    engine = Engine()
    engine.load_path(_project(tmp_path, UNALIGNED))
    engine.activate_scenario("unaligned")
    engine.tick()
    engine.tick()
    assert engine.devices["pump"].state["mode"] == 0
    engine.tick()
    assert engine.devices["pump"].state["mode"] == 1
