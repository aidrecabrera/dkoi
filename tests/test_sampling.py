from pathlib import Path

import pytest
from typer.testing import CliRunner

from dkoi.shell.cli import app


def _write(tmp_path: Path, telemetry: str, interval: str = "1s") -> Path:
    (tmp_path / "d.yaml").write_text(f"id: d\ninterval: {interval}\ntelemetry:\n{telemetry}")
    return tmp_path


SINE_60 = "  v:\n    type: float\n    generator: sine_wave\n    amplitude: 1\n    frequency: 60\n"


def test_a_sine_above_the_nyquist_limit_is_a_warning(tmp_path: Path) -> None:
    folder = _write(tmp_path, SINE_60)
    result = CliRunner().invoke(app, ["validate", str(folder)])
    assert result.exit_code == 0, result.stdout
    assert "frequency 60 Hz exceeds the 0.5 Hz Nyquist limit of tick 1 s" in " ".join(result.stdout.split())
    assert CliRunner().invoke(app, ["validate", str(folder), "--strict"]).exit_code == 1


@pytest.mark.parametrize(
    "telemetry",
    [
        "  v:\n    type: float\n    generator: sawtooth\n    period: 0.5\n",
        "  v:\n    type: bool\n    generator: square_wave\n    period: 1s\n",
    ],
)
def test_a_period_shorter_than_two_ticks_is_a_warning(tmp_path: Path, telemetry: str) -> None:
    result = CliRunner().invoke(app, ["validate", str(_write(tmp_path, telemetry)), "--strict"])
    assert result.exit_code == 1
    assert "Nyquist" in result.stdout


def test_a_sine_at_the_limit_passes(tmp_path: Path) -> None:
    telemetry = "  v:\n    type: float\n    generator: sine_wave\n    amplitude: 1\n    frequency: 0.5\n"
    assert CliRunner().invoke(app, ["validate", str(_write(tmp_path, telemetry)), "--strict"]).exit_code == 0


def test_the_project_tick_sets_the_limit(tmp_path: Path) -> None:
    (tmp_path / "devices").mkdir()
    _write(tmp_path / "devices", SINE_60)
    (tmp_path / "dkoi.yaml").write_text(
        "schema: dkoi.project/v1\nname: fast\nruntime:\n  tick: 5ms\ndevices:\n  path: ./devices\n"
    )
    assert CliRunner().invoke(app, ["validate", str(tmp_path), "--strict"]).exit_code == 0
