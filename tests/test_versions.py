import json
import subprocess
from pathlib import Path

import jsonschema
import pytest
import yaml
from typer.testing import CliRunner

from dkoi.core.schema import v1_json_schema
from dkoi.shell.cli import app

ROOT = Path(__file__).resolve().parent.parent
runner = CliRunner()

PUMP = """\
schema: dkoi.device/v1
id: pump
interval: 1s
telemetry:
  flow:
    type: float
    generator: constant
    value: 4
"""


def _project(tmp_path: Path, runtime: str, device: str) -> Path:
    (tmp_path / "devices").mkdir()
    (tmp_path / "devices" / "pump.yaml").write_text(device)
    (tmp_path / "dkoi.yaml").write_text(f"schema: dkoi.project/v1\nname: p\n{runtime}")
    return tmp_path


def test_validate_names_the_newest_release_and_the_keys_that_need_it(tmp_path: Path) -> None:
    bound = PUMP + "    bindings:\n      modbus: {type: uint16}\n"
    result = runner.invoke(app, ["validate", str(_project(tmp_path, "runtime:\n  rng: legacy\n", bound))])
    assert result.exit_code == 0, result.output
    lines = result.output.splitlines()
    assert lines[1:] == ["requires dkoi 1.3 or later, for these keys:", "  telemetry.flow.bindings in pump.yaml"]


def test_validate_names_a_1_2_project_key_when_it_is_the_newest(tmp_path: Path) -> None:
    result = runner.invoke(app, ["validate", str(_project(tmp_path, "runtime:\n  rng: legacy\n", PUMP))])
    assert result.output.splitlines()[1:] == [
        "requires dkoi 1.2 or later, for these keys:",
        "  runtime.rng in dkoi.yaml",
    ]


def test_a_generator_parameter_counts_as_a_key(tmp_path: Path) -> None:
    walk = PUMP.replace(
        "generator: constant\n    value: 4\n", "generator: random_walk\n    min: 0\n    max: 9\n    sigma: 1\n"
    )
    result = runner.invoke(app, ["validate", str(_project(tmp_path, "", walk))])
    assert result.output.splitlines()[1:] == [
        "requires dkoi 1.3 or later, for these keys:",
        "  telemetry.flow.sigma in pump.yaml",
    ]


def test_files_with_only_1_0_keys_print_no_requirement() -> None:
    result = runner.invoke(app, ["validate", str(ROOT / "schemas")])
    assert result.output.splitlines() == ["OK validated 6 device schema(s) (standard, profile=none)"]


KINDS = {"dkoi.device/v1": "device", "dkoi.scenario/v1": "scenario", "dkoi.project/v1": "project"}


def _v1_files() -> list[tuple[Path, str]]:
    tracked = subprocess.run(["git", "ls-files", "*.yaml"], cwd=ROOT, capture_output=True, text=True, check=True)
    found = []
    for name in tracked.stdout.splitlines():
        raw = yaml.safe_load((ROOT / name).read_text())
        if isinstance(raw, dict) and (raw.get("schema") in KINDS or "telemetry" in raw):
            found.append((ROOT / name, KINDS.get(raw.get("schema"), "device")))
    return found


def test_every_v1_file_in_the_repository_matches_the_published_schema_but_the_broken_sample() -> None:
    files = _v1_files()
    assert len(files) > 40
    failing = {}
    for path, kind in files:
        schema = json.loads((ROOT / "jsonschema" / f"dkoi.{kind}.v1.json").read_text())
        errors = list(jsonschema.Draft202012Validator(schema).iter_errors(yaml.safe_load(path.read_text())))
        if errors:
            failing[path.relative_to(ROOT).as_posix()] = errors[0].message
    # the troubleshooting guide's sample misspells a key on purpose
    assert failing == {
        "docs/how-to/samples/troubleshoot/broken/colour.yaml": "Additional properties are not allowed ('colour' was unexpected)"
    }


@pytest.mark.parametrize("kind", ["device", "scenario", "project"])
def test_the_published_schema_is_the_one_the_code_exports(kind: str) -> None:
    published = json.loads((ROOT / "jsonschema" / f"dkoi.{kind}.v1.json").read_text())
    assert published == v1_json_schema(kind), "run: dkoi export json-schema KIND > jsonschema/dkoi.KIND.v1.json"


def test_deprecated_keys_warn_with_their_replacement_and_fail_strict(tmp_path: Path) -> None:
    device = (
        PUMP
        + "relationships:\n  feeds: tank\ncontrols:\n  reset:\n    type: string\n    event: reset\n"
        + "    effects:\n      flow.value: 0\n"
    )
    (tmp_path / "pump.yaml").write_text(device)
    result = runner.invoke(app, ["validate", str(tmp_path)], env={"COLUMNS": "400"})
    assert result.exit_code == 0
    text = result.output
    assert "relationships: deprecated since 1.3; it has no effect, so remove it." in text
    assert "controls.reset.event: deprecated since 1.3; it has no effect; use effects to write a fixed value." in text
    assert runner.invoke(app, ["validate", "--strict", str(tmp_path)]).exit_code == 1


def test_the_device_alias_warns_and_names_id(tmp_path: Path) -> None:
    (tmp_path / "pump.yaml").write_text(PUMP.replace("id: pump", "device: pump"))
    result = runner.invoke(app, ["validate", str(tmp_path)], env={"COLUMNS": "400"})
    assert result.exit_code == 0
    assert "device: deprecated since 1.6; use id, which names the device." in result.output
    (tmp_path / "pump.yaml").write_text(PUMP)
    assert "deprecated" not in runner.invoke(app, ["validate", str(tmp_path)], env={"COLUMNS": "400"}).output
