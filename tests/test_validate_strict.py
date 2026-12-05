from pathlib import Path

from typer.testing import CliRunner

from dkoi.shell.cli import app

runner = CliRunner()


def _project(tmp_path: Path, device: str, scenario: str = "", profile_block: str = "") -> Path:
    (tmp_path / "devices").mkdir()
    (tmp_path / "devices" / "d.yaml").write_text(device)
    (tmp_path / "scenarios").mkdir()
    if scenario:
        (tmp_path / "scenarios" / "s.yaml").write_text(scenario)
    (tmp_path / "dkoi.yaml").write_text(
        "schema: dkoi.project/v1\nname: p\ndevices:\n  path: ./devices\nscenarios:\n  path: ./scenarios\n"
        + profile_block
    )
    return tmp_path


MACHINE = """
id: d
interval: 1
telemetry:
  status:
    type: enum
    generator: state_machine
    states: [RUN, IDLE, LOST]
    transitions:
      RUN: {IDLE: 0.1}
      IDLE: {RUN: 0.5}
"""


def _strict(path: Path) -> tuple[int, str]:
    result = runner.invoke(app, ["validate", str(path), "--strict"])
    return result.exit_code, " ".join(result.stdout.split())


def test_an_unreachable_state_is_a_strict_error(tmp_path: Path) -> None:
    code, out = _strict(_project(tmp_path, MACHINE))
    assert code == 1
    assert "state 'LOST' is never reached" in out
    assert runner.invoke(app, ["validate", str(tmp_path)]).exit_code == 0


def test_a_state_that_a_scenario_sets_counts_as_reached(tmp_path: Path) -> None:
    scenario = "schema: dkoi.scenario/v1\nname: s\ntimeline:\n  - at: 1\n    set:\n      d.status: LOST\n"
    assert _strict(_project(tmp_path, MACHINE, scenario))[0] == 0


def test_a_state_that_a_control_writes_counts_as_reached(tmp_path: Path) -> None:
    device = MACHINE + "controls:\n  mode:\n    type: enum\n    allowed: [LOST]\n    targets: status\n"
    assert _strict(_project(tmp_path, device))[0] == 0


def test_an_ordering_alarm_on_a_text_field_is_a_strict_error(tmp_path: Path) -> None:
    device = (
        MACHINE.replace("LOST]", "LOST]\n    initial: LOST")
        + "alarms:\n  odd:\n    condition: status > 3\n    severity: low\n"
    )
    code, out = _strict(_project(tmp_path, device))
    assert code == 1 and "compares a enum field; the alarm is never active" in out


def test_a_step_after_the_last_assertion_is_a_strict_error(tmp_path: Path) -> None:
    device = "device: d\ninterval: 1\ntelemetry:\n  v: {type: int, generator: constant, value: 0}\n"
    scenario = (
        "schema: dkoi.scenario/v1\nname: s\ntimeline:\n  - at: 5\n    set:\n      d.v: 1\n"
        "assertions:\n  - at: 1\n    expect:\n      d.v: 0\n"
    )
    code, out = _strict(_project(tmp_path, device, scenario))
    assert code == 1 and "comes after the last assertion at 1s" in out


def test_profile_validates_as_if_the_profile_were_active(tmp_path: Path) -> None:
    project = _project(tmp_path, MACHINE.replace(", LOST]", "]"))
    ok = runner.invoke(app, ["validate", str(project), "--profile", "qa"])
    assert ok.exit_code == 0 and "profile=qa" in ok.stdout
    bad = runner.invoke(app, ["validate", str(project), "--profile", "nope"])
    assert bad.exit_code == 1 and "unknown profile 'nope'" in bad.stdout
