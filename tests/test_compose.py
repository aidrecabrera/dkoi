from pathlib import Path

import pytest
from typer.testing import CliRunner

from dkoi.core.engine import Engine
from dkoi.core.validation import validate_path
from dkoi.shell.cli import app
from dkoi.shell.testing import parse_seeds, run_scenario

runner = CliRunner()

DEVICE = """\
schema: dkoi.device/v1
id: tank
interval: 1s
telemetry:
  setpoint:
    type: int
    generator: constant
    value: 0
  sensor:
    type: float
    generator: noise
    mean: 50
    stddev: 1
"""

RAISE = """\
schema: dkoi.scenario/v1
name: raise
params: {device: tank, to: 5}
timeline:
  - at: 2s
    name: raised
    set: {"${device}.setpoint": "${to}"}
assertions:
  - at: 3s
    expect: {"${device}.setpoint": "${to}"}
  - within: 2s
    after: raised
    expect: {"${device}.setpoint": {ge: "${to}"}}
"""

TWICE = """\
schema: dkoi.scenario/v1
name: twice
include:
  - {scenario: raise, at: 10s, as: first, params: {to: 8}}
  - {scenario: raise, at: 20s, as: second, params: {to: 9}}
"""


def _project(root: Path, scenarios: dict[str, str]) -> Path:
    (root / "devices").mkdir(parents=True)
    (root / "scenarios").mkdir()
    (root / "devices" / "tank.yaml").write_text(DEVICE)
    for name, text in scenarios.items():
        (root / "scenarios" / f"{name}.yaml").write_text(text)
    (root / "dkoi.yaml").write_text("schema: dkoi.project/v1\nname: plant\n")
    return root


def test_an_included_scenario_runs_at_its_offset_with_its_parameters(tmp_path: Path) -> None:
    project = _project(tmp_path, {"raise": RAISE, "twice": TWICE})
    engine = Engine()
    engine.load_path(project)
    config = engine.scenarios["twice"]
    assert [(step.name, step.at, step.set_values) for step in config.timeline] == [
        ("first.raised", 12.0, {"tank.setpoint": 8}),
        ("second.raised", 22.0, {"tank.setpoint": 9}),
    ]
    engine.activate_scenario("twice")
    seen = {}
    while engine.scenario_seconds() < 25:
        engine.tick()
        seen[round(engine.scenario_seconds())] = engine.devices["tank"].state["setpoint"]
    assert (seen[11], seen[12], seen[21], seen[22]) == (0, 8, 8, 9)
    run = run_scenario(project, "twice", seed=1)
    assert run.passed, run.failures()
    assert len(run.results) == 4


def test_a_whole_placeholder_keeps_the_parameter_type(tmp_path: Path) -> None:
    project = _project(tmp_path, {"raise": RAISE})
    engine = Engine()
    engine.load_path(project)
    assert engine.scenarios["raise"].timeline[0].set_values == {"tank.setpoint": 5}
    assert run_scenario(project, "raise", seed=1).passed


@pytest.mark.parametrize(
    ("scenarios", "message"),
    [
        ({"loop_a": "schema: dkoi.scenario/v1\nname: loop_a\ninclude: [loop_b]\n",
          "loop_b": "schema: dkoi.scenario/v1\nname: loop_b\ninclude: [loop_a]\n"}, "cycle"),
        ({"raise": RAISE, "bad": "schema: dkoi.scenario/v1\nname: bad\ninclude: [{scenario: raise, params: {level: 1}}]\n"},
         "has no parameter 'level'"),
        ({"bad": "schema: dkoi.scenario/v1\nname: bad\nparams: {y: 1}\ntimeline: [{at: 1s, set: {tank.setpoint: '${x}'}}]\n"},
         "${x}, which is not in its params"),
        ({"bad": "schema: dkoi.scenario/v1\nname: bad\ninclude: [missing]\n"}, "'missing', which is not in the folder"),
    ],
    ids=["cycle", "unknown-param", "undeclared-placeholder", "missing-include"],
)  # fmt: skip
def test_validate_reports_a_broken_composition(tmp_path: Path, scenarios: dict[str, str], message: str) -> None:
    result = validate_path(_project(tmp_path, scenarios))
    assert not result.ok
    assert any(message in issue.message for issue in result.issues), [i.message for i in result.issues]


def test_a_single_scenario_file_validates_with_its_includes_from_the_same_folder(tmp_path: Path) -> None:
    project = _project(tmp_path, {"raise": RAISE, "twice": TWICE})
    result = validate_path(project / "scenarios" / "twice.yaml")
    assert result.ok, [issue.message for issue in result.issues]
    assert [len(s.timeline) for s in result.scenarios] == [2]


NEAR_NOISE = """\
schema: dkoi.scenario/v1
name: near_noise
assertions:
  - at: 1s
    expect: {tank.sensor: {lt: 100}}
  - at: 2s
    expect: {tank.sensor: {lt: 50.5}}
"""


def test_a_scenario_without_params_keeps_placeholder_text_as_in_1_0(tmp_path: Path) -> None:
    text = "schema: dkoi.scenario/v1\nname: plain\ntimeline: [{at: 1s, set: {tank.setpoint: '${x}'}}]\n"
    engine = Engine()
    engine.load_path(_project(tmp_path, {"plain": text}))
    assert engine.scenarios["plain"].timeline[0].set_values == {"tank.setpoint": "${x}"}


def test_seeds_report_an_assertion_near_the_noise_band_as_seed_dependent(tmp_path: Path) -> None:
    project = _project(tmp_path, {"near_noise": NEAR_NOISE})
    result = runner.invoke(app, ["test", str(project), "--seeds", "1..20"])
    assert result.exit_code == 1, result.output
    lines = [line for line in result.output.splitlines() if "seed-dependent" in line]
    assert len(lines) == 1 and lines[0].strip().startswith("assertion 1:"), result.output
    failing = [int(seed) for seed in lines[0].split(":")[-1].split(",")]
    assert 0 < len(failing) < 20
    passing = sorted(set(range(1, 21)) - set(failing))
    assert not run_scenario(project, "near_noise", seed=failing[0]).passed
    assert run_scenario(project, "near_noise", seed=passing[0]).passed


def test_seeds_pass_when_every_assertion_holds_under_every_seed(tmp_path: Path) -> None:
    project = _project(tmp_path, {"raise": RAISE})
    result = runner.invoke(app, ["test", str(project), "--seeds", "1..5,9"])
    assert result.exit_code == 0, result.output
    assert "PASS raise under 6 seed(s)" in result.output


def test_seed_lists_and_ranges() -> None:
    assert parse_seeds("1..3,7,2") == [1, 2, 3, 7]
    with pytest.raises(ValueError, match="ends before it starts"):
        parse_seeds("5..1")
    with pytest.raises(ValueError, match="not a seed"):
        parse_seeds("a..b")
