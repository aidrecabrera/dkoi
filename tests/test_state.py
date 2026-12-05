import json
from pathlib import Path

from fastapi.testclient import TestClient
from typer.testing import CliRunner

from dkoi.core.engine import Engine
from dkoi.core.state import load_state, save_state
from dkoi.shell.app import create_app
from dkoi.shell.cli import app

ROOT = Path(__file__).resolve().parent.parent

DEVICE = """\
schema: dkoi.device/v1
id: pump
interval: 1s
telemetry:
  pressure:
    type: float
    generator: random_walk
    min: 0
    max: 10
    sigma: 0.5
  level:
    type: float
    generator: first_order
    input: $.pressure
    tau: 30
  mode:
    type: string
    generator: state_machine
    states: [idle, run]
    rates: {idle: {run: 0.05}, run: {idle: 0.05}}
alarms:
  high:
    condition: pressure > 8
    severity: high
    on_delay: 5s
"""
SCENARIO = """\
schema: dkoi.scenario/v1
name: s
timeline:
  - at: 1500s
    fault: {device: pump, kind: noise_burst, field: pressure, sigma: 1, duration: 100s}
  - at: 1700s
    set:
      pump.pressure: 9
assertions:
  - during: [1700s, 1900s]
    expect:
      pump.pressure: {lt: 100}
"""


def _project(tmp_path: Path) -> Path:
    (tmp_path / "devices").mkdir(parents=True)
    (tmp_path / "scenarios").mkdir()
    (tmp_path / "devices" / "pump.yaml").write_text(DEVICE)
    (tmp_path / "scenarios" / "s.yaml").write_text(SCENARIO)
    (tmp_path / "dkoi.yaml").write_text("schema: dkoi.project/v1\nname: p\nruntime:\n  seed: 5\n")
    return tmp_path


def _engine(project: Path) -> Engine:
    engine = Engine()
    engine.load_path(project)
    engine.activate_scenario("s")
    return engine


def _run(engine: Engine, ticks: int) -> list[str]:
    lines = []
    for _ in range(ticks):
        snapshot = engine.tick()
        lines.append(json.dumps([engine.tick_count, snapshot, engine.devices["pump"].alarm_state], sort_keys=True))
    return lines


def test_a_run_from_a_saved_state_repeats_the_original(tmp_path: Path) -> None:
    project = _project(tmp_path)
    original = _engine(project)
    _run(original, 1000)
    saved = json.loads(json.dumps(save_state(original)))
    first = _run(original, 1000) + [json.dumps([r.passed for r in original.scenario_assertion_results])]

    restored = _engine(project)
    load_state(restored, saved)
    second = _run(restored, 1000) + [json.dumps([r.passed for r in restored.scenario_assertion_results])]
    assert first == second
    assert first[-1] == "[true]"


def test_state_from_other_files_is_refused(tmp_path: Path) -> None:
    saved = save_state(_engine(_project(tmp_path / "a")))
    other = Engine()
    other.load_path(ROOT / "schemas")
    try:
        load_state(other, saved)
    except ValueError as error:
        assert "devices differ" in str(error)
    else:
        raise AssertionError("loaded a state of other devices")


def test_rest_saves_and_loads(tmp_path: Path) -> None:
    engine = _engine(_project(tmp_path))
    client = TestClient(create_app(engine))
    _run(engine, 10)
    saved = client.post("/state/save").json()
    after = _run(engine, 5)
    assert client.post("/state/load", json=saved).json()["tick"] == 10
    assert _run(engine, 5) == after
    assert client.post("/state/load", json={"schema": "nope"}).status_code == 422


def test_step_saves_and_starts_from_a_state(tmp_path: Path) -> None:
    project = _project(tmp_path / "p")
    runner = CliRunner()
    state = tmp_path / "state.json"
    whole, rest = tmp_path / "whole.jsonl", tmp_path / "rest.jsonl"
    assert (
        runner.invoke(app, ["step", str(project), "--ticks", "40", "--scenario", "s", "--out", str(whole)]).exit_code
        == 1
    )
    runner.invoke(app, ["step", str(project), "--ticks", "25", "--scenario", "s", "--save-state", str(state)])
    runner.invoke(app, ["step", str(project), "--ticks", "15", "--from-state", str(state), "--out", str(rest)])
    assert rest.read_text().splitlines() == whole.read_text().splitlines()[25:]
