import json
from pathlib import Path

from typer.testing import CliRunner

from dkoi.shell.cli import app
from dkoi.shell.cli.contracts import DOCS_MANIFEST

DEVICE = "device: d\ninterval: 1\ntelemetry:\n  v: {type: int, generator: constant, value: 1}\n"
runner = CliRunner()


def _schemas(tmp_path: Path) -> Path:
    schemas = tmp_path / "schemas"
    schemas.mkdir()
    (schemas / "d.yaml").write_text(DEVICE)
    return schemas


def test_docs_leaves_a_users_readme_alone(tmp_path: Path) -> None:
    schemas = _schemas(tmp_path)
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "README.md").write_text("# My project handbook\n")

    result = runner.invoke(app, ["docs", str(schemas), "--out", str(docs)])

    assert result.exit_code == 1
    assert (docs / "README.md").read_text() == "# My project handbook\n"
    assert not (docs / "openapi.json").exists()
    assert "--force" in result.output


def test_docs_rewrites_its_own_files_and_records_them(tmp_path: Path) -> None:
    schemas = _schemas(tmp_path)
    docs = tmp_path / "docs"
    assert runner.invoke(app, ["docs", str(schemas), "--out", str(docs)]).exit_code == 0
    manifest = json.loads((docs / DOCS_MANIFEST).read_text())["files"]
    assert set(manifest) >= {"openapi.json", "README.md", "modbus.csv"}

    (schemas / "d.yaml").write_text(DEVICE.replace("v:", "w:"))
    assert runner.invoke(app, ["docs", str(schemas), "--out", str(docs)]).exit_code == 0
    assert "d,w," in (docs / "modbus.csv").read_text()


def test_docs_refuses_a_file_edited_after_dkoi_wrote_it(tmp_path: Path) -> None:
    schemas = _schemas(tmp_path)
    docs = tmp_path / "docs"
    runner.invoke(app, ["docs", str(schemas), "--out", str(docs)])
    (docs / "README.md").write_text("# dkoi Contracts\n\nNotes I added by hand.\n")
    (schemas / "d.yaml").write_text(DEVICE.replace("v:", "w:"))

    assert runner.invoke(app, ["docs", str(schemas), "--out", str(docs)]).exit_code == 1
    assert "Notes I added by hand." in (docs / "README.md").read_text()


def test_force_overwrites(tmp_path: Path) -> None:
    schemas = _schemas(tmp_path)
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "openapi.json").write_text("{}")
    assert runner.invoke(app, ["docs", str(schemas), "--out", str(docs), "--force"]).exit_code == 0
    assert json.loads((docs / "openapi.json").read_text())["info"]["title"] == "dkoi"


def test_the_index_that_1_0_wrote_is_taken_over(tmp_path: Path) -> None:
    schemas = _schemas(tmp_path)
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "README.md").write_text("# dkoi Contracts\n\nDevices: 3\n")
    assert runner.invoke(app, ["docs", str(schemas), "--out", str(docs)]).exit_code == 0
    assert "Devices: 1" in (docs / "README.md").read_text()


def test_other_files_in_the_folder_are_untouched(tmp_path: Path) -> None:
    schemas = _schemas(tmp_path)
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "guide.md").write_text("mine")
    assert runner.invoke(app, ["docs", str(schemas), "--out", str(docs)]).exit_code == 0
    assert (docs / "guide.md").read_text() == "mine"
