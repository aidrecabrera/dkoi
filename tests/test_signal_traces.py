import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_readme_signal_plots_match_the_engine() -> None:
    """The README generator plots use saved values; a new run must give the same values."""
    result = subprocess.run(
        [sys.executable, str(ROOT / "docs/tools/signal_traces.py"), "--check"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
