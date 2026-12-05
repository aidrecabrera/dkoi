from pathlib import Path

from dkoi.core.engine import Engine
from dkoi.core.validation import validate_path

DEVICE = "schema: dkoi.device/v1\nid: pump\ninterval: 1s\ntelemetry:\n  flow:\n    type: float\n    generator: constant\n    value: 1\n"


def test_a_yml_device_that_declares_its_schema_loads(tmp_path: Path) -> None:
    (tmp_path / "pump.yml").write_text(DEVICE)
    engine = Engine()
    engine.load_path(tmp_path)
    assert list(engine.devices) == ["pump"]


def test_a_stray_yml_file_is_not_read(tmp_path: Path) -> None:
    (tmp_path / "pump.yaml").write_text(DEVICE)
    (tmp_path / "docker-compose.yml").write_text("services:\n  db:\n    image: postgres\n")
    engine = Engine()
    engine.load_path(tmp_path)
    assert list(engine.devices) == ["pump"]
    assert validate_path(tmp_path).ok


def test_two_files_with_one_name_are_an_error(tmp_path: Path) -> None:
    (tmp_path / "pump.yaml").write_text(DEVICE)
    (tmp_path / "pump.yml").write_text(DEVICE)
    [issue] = validate_path(tmp_path).issues
    assert issue.message == "pump.yaml and pump.yml share a name; rename one"


def test_an_issue_names_the_line_and_column_of_its_location(tmp_path: Path) -> None:
    (tmp_path / "pump.yaml").write_text(DEVICE.replace("generator: constant", "generator: constnt"))
    [issue] = validate_path(tmp_path).issues
    assert (issue.line, issue.column) == (7, 5)
    assert issue.format().startswith(f"{tmp_path / 'pump.yaml'}:7:5:telemetry.flow.generator:")


def test_a_schema_error_points_at_the_key(tmp_path: Path) -> None:
    (tmp_path / "pump.yaml").write_text(DEVICE.replace("interval: 1s", "interval: soon"))
    [issue] = validate_path(tmp_path).issues
    assert (issue.location, issue.line, issue.column) == ("interval", 3, 1)
