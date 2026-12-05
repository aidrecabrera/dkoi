from pathlib import Path

from typer.testing import CliRunner

from dkoi.shell.cli import app

runner = CliRunner()


def test_a_fresh_project_passes_strict_validation_and_its_scenario(tmp_path: Path) -> None:
    project = tmp_path / "plant"
    assert runner.invoke(app, ["init", str(project)]).exit_code == 0
    validated = runner.invoke(app, ["validate", str(project)])
    assert validated.exit_code == 0, validated.output
    assert "strict" in validated.output
    tested = runner.invoke(app, ["test", str(project), "--failures", str(tmp_path / "f")])
    assert tested.exit_code == 0, tested.output
    assert (project / ".github" / "workflows" / "dkoi.yml").is_file()


def test_init_does_not_overwrite_a_project(tmp_path: Path) -> None:
    (tmp_path / "dkoi.yaml").write_text("mine\n")
    result = runner.invoke(app, ["init", str(tmp_path)])
    assert result.exit_code == 1
    assert (tmp_path / "dkoi.yaml").read_text() == "mine\n"
