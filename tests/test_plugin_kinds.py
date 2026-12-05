"""Transport, codec, exporter and scenario action plugins, and plugins that fail.

The tests install plugins the way pip does, with a .dist-info folder on the import path, so
dkoi finds them through the dkoi.plugins entry point group.
"""

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from typer.testing import CliRunner

from dkoi.core.engine import Engine
from dkoi.core.plugins import PluginRegistry, default_registry, load_entrypoint_plugins
from dkoi.serializers import serialize
from dkoi.shell import cli
from dkoi.shell.cli.contracts import contract_artifacts
from dkoi.shell.cli.root import register_exporter_commands

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "docs" / "how-to" / "samples" / "write-an-adapter"
runner = CliRunner()


def _install(site: Path, name: str, entry: str, files: dict[str, str] | None = None) -> None:
    info = site / f"{name}-0.1.0.dist-info"
    info.mkdir(parents=True)
    (info / "METADATA").write_text(f"Metadata-Version: 2.1\nName: {name}\nVersion: 0.1.0\n")
    (info / "entry_points.txt").write_text(f"[dkoi.plugins]\n{name} = {entry}\n")
    for path, text in (files or {}).items():
        (site / path).parent.mkdir(parents=True, exist_ok=True)
        (site / path).write_text(text)


def _dkoi(site: Path, *args: str, timeout: float = 60) -> subprocess.CompletedProcess[str]:
    env = os.environ | {"PYTHONPATH": str(site)}
    command = [sys.executable, "-c", "from dkoi.shell.cli import entrypoint; entrypoint()", *args]
    return subprocess.run(command, capture_output=True, text=True, env=env, timeout=timeout)


def test_the_docs_csv_adapter_runs_under_dkoi_serve_from_its_project_section(tmp_path: Path) -> None:
    site = tmp_path / "site"
    shutil.copytree(SAMPLE / "dkoi_csv", site / "dkoi_csv", ignore=shutil.ignore_patterns("__pycache__"))
    _install(site, "csv", "dkoi_csv:CsvPlugin")
    project = tmp_path / "project"
    shutil.copytree(SAMPLE / "devices", tmp_path / "devices")
    shutil.copytree(SAMPLE / "project", project)
    env = os.environ | {"PYTHONPATH": str(site)}
    serve = subprocess.Popen(
        [sys.executable, "-c", "from dkoi.shell.cli import entrypoint; entrypoint()", "serve", str(project)],
        cwd=project, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
    )  # fmt: skip
    try:
        output = project / "telemetry.csv"
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline and not (output.exists() and output.read_text().count("\n") >= 3):
            time.sleep(0.1)
    finally:
        serve.terminate()
        serve.wait(timeout=10)
    rows = output.read_text().splitlines()
    assert rows and rows[0].split(",")[1] == "pump_01"


def test_a_plugin_that_raises_is_a_warning_and_validate_still_works(tmp_path: Path) -> None:
    site = tmp_path / "site"
    _install(site, "broken", "broken_plugin:Plugin", {"broken_plugin.py": "raise RuntimeError('boom')\n"})
    result = _dkoi(site, "validate", str(ROOT / "schemas"))
    assert result.returncode == 0, result.stderr
    assert "warning: skipped plugin 'broken': RuntimeError: boom" in result.stderr


def test_an_unused_kind_warns_and_dkoi_plugins_marks_it(tmp_path: Path) -> None:
    site = tmp_path / "site"
    plugin = "class Plugin:\n    name = 'v'\n    def register(self, registry):\n        registry.register_validator('v', object())\n"
    _install(site, "v", "v_plugin:Plugin", {"v_plugin.py": plugin})
    result = _dkoi(site, "plugins")
    assert "the validator plugin 'v' has no effect" in result.stderr
    assert "(no effect)" in result.stdout


def test_a_plugin_for_a_newer_api_is_skipped() -> None:
    class Future:
        name = "future"
        api_version = 2

        def register(self, _registry: PluginRegistry) -> None:
            raise AssertionError("must not register")

    class Entry:
        name = "future"

        def load(self) -> object:
            return Future

    registry = PluginRegistry()
    assert load_entrypoint_plugins(registry, entry_points=[Entry()]) == []
    assert registry.warnings == ["skipped plugin 'future': TypeError: it needs plugin API 2, and this dkoi has 1"]


def test_a_codec_plugin_serves_as_a_format(tmp_path: Path) -> None:
    default_registry().register_codec("upper", lambda payload: json.dumps(payload).upper().encode())
    try:
        assert serialize({"a": "b"}, "upper") == b'{"A": "B"}'
        (tmp_path / "dkoi.yaml").write_text(
            "schema: dkoi.project/v1\nname: p\ntransports:\n  mqtt:\n    format: upper\n"
        )
        (tmp_path / "devices").mkdir()
        shutil.copy(ROOT / "schemas" / "example_pump.yaml", tmp_path / "devices")
        assert runner.invoke(cli.app, ["validate", str(tmp_path)]).exit_code == 0
        (tmp_path / "dkoi.yaml").write_text(
            "schema: dkoi.project/v1\nname: p\ntransports:\n  mqtt:\n    format: nope\n"
        )
        assert runner.invoke(cli.app, ["validate", str(tmp_path)]).exit_code == 1
    finally:
        default_registry()._catalog["codec"].pop("upper")


def test_an_exporter_plugin_is_a_command_and_a_snapshot_artifact() -> None:
    def count(engine: Engine) -> str:
        return f"{len(engine.devices)} devices"

    default_registry().register_exporter("device-count", count)
    try:
        register_exporter_commands()
        result = runner.invoke(cli.app, ["export", "device-count", str(ROOT / "schemas")])
        assert result.output == "6 devices\n"
        engine = Engine()
        engine.load_path(ROOT / "schemas")
        assert contract_artifacts(engine)["device-count.txt"] == "6 devices\n"
    finally:
        default_registry()._catalog["exporter"].pop("device-count")


def test_a_scenario_action_plugin_runs_at_its_step(tmp_path: Path) -> None:
    calls: list[tuple[int, dict[str, object]]] = []

    def stamp(engine: Engine, **options: object) -> None:
        calls.append((engine.scenario_tick, options))

    default_registry().register_scenario_action("stamp", stamp)
    try:
        (tmp_path / "devices").mkdir()
        (tmp_path / "scenarios").mkdir()
        shutil.copy(ROOT / "schemas" / "example_pump.yaml", tmp_path / "devices")
        (tmp_path / "scenarios" / "s.yaml").write_text(
            "schema: dkoi.scenario/v1\nname: s\ntimeline:\n  - at: 3s\n    action: {name: stamp, label: here}\n"
        )
        (tmp_path / "dkoi.yaml").write_text("schema: dkoi.project/v1\nname: p\n")
        engine = Engine()
        engine.load_path(tmp_path)
        engine.activate_scenario("s")
        for _ in range(5):
            engine.tick()
        assert calls == [(3, {"label": "here"})]
    finally:
        default_registry()._catalog["scenario_action"].pop("stamp")
