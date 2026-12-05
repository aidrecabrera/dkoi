import subprocess
import sys
import warnings
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _python(code: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-W", "error::DeprecationWarning", "-c", code], capture_output=True, text=True
    )


def test_dkoi_imports_never_load_the_deprecated_packages() -> None:
    result = _python(
        "import sys, dkoi.shell.cli, dkoi.plugins\n"
        "assert not {'core', 'shell', 'serializers'} & set(sys.modules), sorted(sys.modules)"
    )
    assert result.returncode == 0, result.stderr


def test_the_1_0_import_paths_still_work_and_warn() -> None:
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        import core.engine
        import core.plugins
        from serializers import serialize

        import dkoi.core.engine
        import dkoi.core.plugins

    assert core.engine.Engine is dkoi.core.engine.Engine
    assert core.plugins.PluginRegistry is dkoi.core.plugins.PluginRegistry
    assert callable(serialize)
    messages = [str(w.message) for w in caught if issubclass(w.category, DeprecationWarning)]
    assert any("'core' package is deprecated since dkoi 1.1; import 'dkoi.core'" in m for m in messages)


def test_a_plugin_written_against_dkoi_plugins_runs_in_the_engine(tmp_path: Path) -> None:
    from dkoi.plugins import Engine, register_generator

    class Doubler:
        def __init__(self, start: float = 1.0) -> None:
            self.current = start

        def tick(self, _time_step: float) -> float:
            self.current *= 2
            return self.current

        def mutate(self, _attribute: str, value: float) -> None:
            self.current = value

    register_generator("test_doubler", Doubler)
    (tmp_path / "d.yaml").write_text(
        "device: d\ninterval: 1\ntelemetry:\n  v: {type: float, generator: test_doubler}\n"
    )
    engine = Engine()
    engine.load_schemas(tmp_path)
    assert [engine.tick(1.0)["d"]["v"] for _ in range(3)] == [2.0, 4.0, 8.0]


@pytest.mark.skipif(not (ROOT / ".git").exists(), reason="needs the source tree")
def test_the_wheel_holds_dkoi_and_the_three_shims_only(tmp_path: Path) -> None:
    subprocess.run(["uv", "build", "--wheel", "-o", str(tmp_path), "-q"], cwd=ROOT, check=True, capture_output=True)
    (wheel,) = tmp_path.glob("dkoi-*.whl")
    tops = {name.split("/", 1)[0] for name in zipfile.ZipFile(wheel).namelist()}
    dist_info = {top for top in tops if top.endswith(".dist-info")}
    assert tops - dist_info == {"dkoi", "core", "shell", "serializers"}
    shim = zipfile.ZipFile(wheel).read("core/__init__.py").decode()
    assert 'alias_package(__name__, "dkoi.core")' in shim
    assert not any(
        name.startswith("core/") and name != "core/__init__.py" for name in zipfile.ZipFile(wheel).namelist()
    )
