from pathlib import Path

from typer.testing import CliRunner

from dkoi.shell.cli import app

runner = CliRunner()
DEVICE = "device: d\ninterval: 1\ntelemetry:\n  pressure: {type: float, generator: constant, value: 1}\n"


def test_a_failing_check_prints_the_changed_lines_and_update_accepts_them(tmp_path: Path) -> None:
    schemas = tmp_path / "schemas"
    schemas.mkdir()
    (schemas / "d.yaml").write_text(DEVICE)
    out = tmp_path / "snap"
    assert runner.invoke(app, ["snapshot", str(schemas), "--out", str(out)]).exit_code == 0

    (schemas / "d.yaml").write_text(DEVICE.replace("pressure", "pressure_bar"))
    result = runner.invoke(app, ["snapshot", "check", str(schemas), "--out", str(out)], env={"COLUMNS": "200"})
    assert result.exit_code == 1
    assert "--- snapshot/modbus.csv" in result.output
    assert "+d,pressure_bar," in result.output
    assert "-d,pressure," in result.output
    assert "dkoi snapshot update" in result.output

    assert runner.invoke(app, ["snapshot", "update", str(schemas), "--out", str(out)]).exit_code == 0
    assert runner.invoke(app, ["snapshot", "check", str(schemas), "--out", str(out)]).exit_code == 0
