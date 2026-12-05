import subprocess
import sys
from pathlib import Path

RUNNER = Path(__file__).resolve().parent.parent / "docs" / "tools" / "run_samples.py"


def _page(tmp_path: Path, command: str, output: str, extra: str = "") -> Path:
    page = tmp_path / "page.md"
    page.write_text(
        f'Text.\n\n```command id=s1 run="{command}"{extra} env="Bash"\nshown to the reader\n```\n\n'
        f"```output for=s1\n{output}\n```\n"
    )
    return page


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(RUNNER), *args], capture_output=True, text=True)


def test_a_matching_output_passes(tmp_path: Path) -> None:
    assert _run(str(_page(tmp_path, "printf 'a\\nb\\n'", "a\nb"))).returncode == 0


def test_a_changed_output_fails_with_a_diff(tmp_path: Path) -> None:
    result = _run(str(_page(tmp_path, "echo seq", "ts")))
    assert result.returncode == 1
    assert "-ts" in result.stdout and "+seq" in result.stdout


def test_an_unexpected_exit_status_fails(tmp_path: Path) -> None:
    assert _run(str(_page(tmp_path, "exit 3", ""))).returncode == 1
    assert _run(str(_page(tmp_path, "exit 3", "", extra=" exit=3"))).returncode == 0


def test_update_rewrites_the_output_fence(tmp_path: Path) -> None:
    page = _page(tmp_path, "echo new", "old")
    assert _run(str(page), "--update").returncode == 0
    assert "```output for=s1\nnew\n```" in page.read_text()
    assert _run(str(page)).returncode == 0
