import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from dkoi.core.engine import Engine
from dkoi.core.validation import validate_path
from dkoi.shell.cli import app

ROOT = Path(__file__).resolve().parent.parent
runner = CliRunner()


def test_a_complete_definition_gets_no_parameter_findings(tmp_path: Path) -> None:
    (tmp_path / "d.yaml").write_text(
        "id: d\ninterval: 1\ntelemetry:\n"
        "  w: {type: float, generator: random_walk, min: 0, max: 1, sigma: 0.1}\n"
        "  s: {type: float, generator: spike, base: 0, spike: 9, probability: 0.1, duration: 2}\n"
    )
    result = validate_path(tmp_path)
    assert result.issues == [] and result.warnings == []


def test_a_misspelled_parameter_is_a_warning_with_a_suggestion_and_the_missing_one_an_error(tmp_path: Path) -> None:
    (tmp_path / "d.yaml").write_text(
        "id: d\ninterval: 1\ntelemetry:\n  pressure:\n    type: float\n"
        "    generator: random_walk\n    min: 0\n    max: 10\n    stpe: 1\n"
    )
    result = validate_path(tmp_path)
    assert [f"{i.location}: {i.message}" for i in result.warnings] == [
        "telemetry.pressure.stpe: unknown parameter of random_walk (did you mean step?)"
    ]
    assert [f"{i.location}: {i.message}" for i in result.issues] == [
        "telemetry.pressure: random_walk needs one of step, sigma"
    ]
    assert runner.invoke(app, ["validate", str(tmp_path)]).exit_code == 1


def test_a_load_error_that_no_check_names_is_reported(tmp_path: Path) -> None:
    (tmp_path / "d.yaml").write_text(
        "id: d\ninterval: 1\ntelemetry:\n  base: {type: float, generator: constant, value: 1}\n"
        "  twice:\n    type: float\n    generator: formula\n    expression: base * 2\n"
    )
    result = validate_path(tmp_path)
    assert any("does not load" in issue.message for issue in result.issues), result.issues


def _yaml_folders() -> list[Path]:
    tracked = subprocess.run(["git", "ls-files", "*.yaml"], cwd=ROOT, capture_output=True, text=True).stdout.split()
    folders = {
        (ROOT / path).parent for path in tracked if path.startswith(("schemas/", "docs/")) and "/out/" not in path
    }
    return sorted(folders)


@pytest.mark.parametrize("folder", _yaml_folders(), ids=lambda p: str(p.relative_to(ROOT)))
def test_a_folder_that_validates_also_loads(folder: Path) -> None:
    if not validate_path(folder).ok:
        pytest.skip("does not validate, by design")
    Engine().load_path(folder)
