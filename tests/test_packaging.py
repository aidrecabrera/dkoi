import subprocess
from importlib.metadata import metadata, version
from pathlib import Path

from fastapi.testclient import TestClient

from dkoi.core.engine import Engine
from dkoi.shell.app import create_app

ROOT = Path(__file__).resolve().parent.parent


def test_license_file_is_apache_2() -> None:
    text = (ROOT / "LICENSE").read_text()
    assert "Apache License" in text
    assert "Version 2.0, January 2004" in text


def test_installed_metadata_carries_the_license_expression() -> None:
    assert metadata("dkoi")["License-Expression"] == "Apache-2.0"


def test_no_stale_project_names_remain() -> None:
    tracked = subprocess.run(
        ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.splitlines()
    stale = [
        path
        for path in tracked
        if path != "tests/test_packaging.py"
        and (ROOT / path).is_file()
        and any(name in (ROOT / path).read_bytes().lower() for name in (b"synthiot", b"postgrest"))
    ]
    assert stale == []


def test_openapi_reports_the_installed_package_version() -> None:
    client = TestClient(create_app(Engine()))
    assert client.get("/openapi.json").json()["info"]["version"] == version("dkoi")
