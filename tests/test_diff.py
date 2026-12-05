import json
import shutil
import subprocess
from pathlib import Path

from typer.testing import CliRunner

from dkoi.shell.cli import app

runner = CliRunner()

PUMP = """\
schema: dkoi.device/v1
id: pump
interval: 1s
telemetry:
  pressure:
    type: float
    unit: bar
    generator: constant
    value: 6
  flow:
    type: float
    generator: constant
    value: 3
controls:
  set_pressure:
    type: float
    target: pressure.value
"""


def _project(folder: Path, device: str) -> Path:
    (folder / "devices").mkdir(parents=True, exist_ok=True)
    (folder / "devices" / "pump.yaml").write_text(device)
    (folder / "dkoi.yaml").write_text("schema: dkoi.project/v1\nname: p\n")
    return folder


def _changes(base: Path, head: Path, *extra: str) -> tuple[int, list[dict[str, str]]]:
    result = runner.invoke(app, ["diff", str(head), "--base", str(base), "--format", "json", *extra])
    return result.exit_code, json.loads(result.output) if result.output.strip().startswith("[") else []


def _base_and_head(tmp_path: Path, head_device: str) -> tuple[Path, Path]:
    base = _project(tmp_path / "base", PUMP)
    runner.invoke(app, ["export", "modbus-map", str(base)])
    head = tmp_path / "head"
    shutil.copytree(base, head)
    (head / "devices" / "pump.yaml").write_text(head_device)
    return base, head


def test_renaming_a_field_lists_each_breaking_change_and_fails(tmp_path: Path) -> None:
    base, head = _base_and_head(tmp_path, PUMP.replace("pressure", "pressure_bar"))
    code, changes = _changes(base, head, "--fail-on", "breaking")
    assert code == 1
    breaking = {(c["contract"], c["location"]) for c in changes if c["kind"] == "breaking"}
    assert {
        ("modbus", "pump.pressure"),
        ("opcua", "nsu=urn:dkoi;s=dkoi/pump/Telemetry/pressure"),
        ("payload", "pump.pressure"),
    } <= breaking


def test_adding_a_field_is_additive_only(tmp_path: Path) -> None:
    grown = PUMP.replace(
        "telemetry:\n", "telemetry:\n  aaa_new:\n    type: float\n    generator: constant\n    value: 1\n"
    )
    base, head = _base_and_head(tmp_path, grown)
    code, changes = _changes(base, head, "--fail-on", "breaking")
    assert code == 0
    assert {c["kind"] for c in changes} == {"additive"}
    assert ("modbus", "pump.aaa_new") in {(c["contract"], c["location"]) for c in changes}


def test_a_type_change_breaks_the_register_and_the_payload(tmp_path: Path) -> None:
    base, head = _base_and_head(tmp_path, PUMP.replace("  flow:\n    type: float", "  flow:\n    type: int"))
    _, changes = _changes(base, head)
    details = {(c["contract"], c["location"], c["detail"]) for c in changes if c["kind"] == "breaking"}
    assert ("modbus", "pump.flow", "type float32 -> int16") in details
    assert ("payload", "pump.flow", "type number -> integer") in details


def test_the_base_can_be_a_git_ref(tmp_path: Path) -> None:
    repo = _project(tmp_path / "repo", PUMP)
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com"]
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run([*git, "add", "."], cwd=repo, check=True)
    subprocess.run([*git, "commit", "-q", "-m", "base"], cwd=repo, check=True)
    (repo / "devices" / "pump.yaml").write_text(
        PUMP.replace("  flow:\n    type: float\n    generator: constant\n    value: 3\n", "")
    )
    result = runner.invoke(app, ["diff", str(repo), "--base", "HEAD"])
    assert result.exit_code == 0, result.output
    assert "| breaking | payload | `pump.flow` | field removed |" in result.output
