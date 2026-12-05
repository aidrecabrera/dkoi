import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def wheel(tmp_path_factory: pytest.TempPathFactory) -> Path:
    uv = shutil.which("uv")
    if uv is None:
        pytest.skip("needs uv to build the wheel")
    out = tmp_path_factory.mktemp("wheel")
    subprocess.run([uv, "build", "--wheel", "-q", "-o", str(out)], cwd=ROOT, check=True)
    [built] = out.glob("*.whl")
    return built


def test_the_wheel_holds_the_examples_and_the_json_schemas(wheel: Path) -> None:
    names = set(zipfile.ZipFile(wheel).namelist())
    for example in sorted((ROOT / "schemas").glob("*.yaml")):
        assert f"dkoi/examples/schemas/{example.name}" in names
    assert {"dkoi/examples/sut/dkoi.yaml", "dkoi/examples/sut/sut.py", "dkoi/jsonschema/dkoi.device.v1.json"} <= names


def test_an_installed_wheel_resolves_the_examples_inside_the_package(wheel: Path, tmp_path: Path) -> None:
    zipfile.ZipFile(wheel).extractall(tmp_path)
    code = (
        f"import sys; sys.path.insert(0, {str(tmp_path)!r}); from dkoi.bundled import example_path; "
        "print(example_path('devices')); print(example_path('sut'))"
    )
    found = subprocess.run([sys.executable, "-I", "-c", code], cwd=tmp_path, capture_output=True, text=True)
    devices, sut = (Path(line) for line in found.stdout.split())
    assert devices == tmp_path / "dkoi" / "examples" / "schemas" and sut == tmp_path / "dkoi" / "examples" / "sut"
    assert len(list(devices.glob("*.yaml"))) == 6
