import json
import xml.etree.ElementTree as ET
from pathlib import Path

from typer.testing import CliRunner

from dkoi.shell.cli import app

runner = CliRunner()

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
  noise:
    type: float
    generator: random_walk
    min: 0
    max: 10
    sigma: 1
"""


def _project(tmp_path: Path, scenarios: dict[str, str]) -> Path:
    (tmp_path / "devices").mkdir(parents=True)
    (tmp_path / "scenarios").mkdir()
    (tmp_path / "devices" / "tank.yaml").write_text(DEVICE)
    for name, assertions in scenarios.items():
        (tmp_path / "scenarios" / f"{name}.yaml").write_text(
            f"schema: dkoi.scenario/v1\nname: {name}\ntimeline:\n  - at: 1s\n    set:\n      tank.noise: 5\n"
            f"assertions:\n{assertions}"
        )
    (tmp_path / "dkoi.yaml").write_text("schema: dkoi.project/v1\nname: plant\n")
    return tmp_path


FAILS_AT_60 = "  - at: 60s\n    expect:\n      tank.level: {lt: 10}\n"
PASSES_AT_20 = "  - at: 20s\n    expect:\n      tank.level: 20\n"


def test_a_failing_scenario_exits_1_with_a_junit_failure_and_a_101_tick_trace(tmp_path: Path) -> None:
    project = _project(tmp_path / "p", {"overflow": FAILS_AT_60, "fill": PASSES_AT_20})
    report = tmp_path / "r.xml"
    failures = tmp_path / "failures"
    result = runner.invoke(app, ["test", str(project), "--junit", str(report), "--failures", str(failures)])
    assert result.exit_code == 1, result.output

    suite = ET.parse(report).getroot()
    assert (suite.get("name"), suite.get("tests"), suite.get("failures")) == ("plant", "2", "1")
    cases = {case.get("name"): case for case in suite.iter("testcase")}
    assert cases["fill"].find("failure") is None
    failure = cases["overflow"].find("failure")
    assert failure is not None
    assert failure.get("message") == "assertion 0: tank.level=60 at tick 60 not < 10"

    trace = [json.loads(line) for line in (failures / "overflow" / "trace.jsonl").read_text().splitlines()]
    assert [line["tick"] for line in trace] == list(range(10, 111))
    assert trace[50]["devices"]["tank"]["level"] == 60
    assert not (failures / "fill").exists()


def test_a_passing_scenario_stops_at_its_last_assertion(tmp_path: Path) -> None:
    project = _project(tmp_path / "p", {"fill": PASSES_AT_20})
    result = runner.invoke(app, ["test", str(project), "--json", str(tmp_path / "r.json")])
    assert result.exit_code == 0, result.output
    [run] = json.loads((tmp_path / "r.json").read_text())
    assert (run["passed"], run["ticks"]) == (True, 20)


def test_the_printed_seed_repeats_the_run(tmp_path: Path) -> None:
    project = _project(tmp_path / "p", {"overflow": FAILS_AT_60})
    first = runner.invoke(app, ["test", str(project), "--failures", str(tmp_path / "a")])
    seed = first.output.split("(seed ")[1].split(",")[0]
    again = runner.invoke(app, ["test", str(project), "--seed", seed, "--failures", str(tmp_path / "b")])
    assert f"(seed {seed}," in again.output
    trace_a = (tmp_path / "a" / "overflow" / "trace.jsonl").read_text()
    assert trace_a == (tmp_path / "b" / "overflow" / "trace.jsonl").read_text()
    noise = {json.loads(line)["devices"]["tank"]["noise"] for line in trace_a.splitlines()}
    assert len(noise) > 50  # the random walk moved, so equal traces mean equal seeds


def test_an_unknown_scenario_is_a_usage_error(tmp_path: Path) -> None:
    project = _project(tmp_path / "p", {"fill": PASSES_AT_20})
    result = runner.invoke(app, ["test", str(project), "--scenario", "nope"])
    assert result.exit_code == 2
