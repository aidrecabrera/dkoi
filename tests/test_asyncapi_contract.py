from pathlib import Path

from typer.testing import CliRunner

from dkoi.core.asyncapi import build_asyncapi3_document, build_asyncapi_document
from dkoi.core.engine import Engine
from dkoi.shell.cli import app

ROOT = Path(__file__).resolve().parent.parent


def _engine(tmp_path: Path | None = None) -> Engine:
    engine = Engine()
    if tmp_path is None:
        engine.load_schemas(ROOT / "schemas")
        return engine
    (tmp_path / "devices").mkdir()
    (tmp_path / "devices" / "p.yaml").write_text(
        "device: p\nsite: north\nline: l1\ninterval: 1\ntelemetry:\n  v: {type: float, generator: constant, value: 1}\n"
        "controls:\n  speed: {type: float, min: 0, max: 10, targets: v}\n  mode: {type: enum, allowed: [A, B], targets: v}\n"
    )
    (tmp_path / "dkoi.yaml").write_text(
        "schema: dkoi.project/v1\nname: i\nprofiles:\n  active: industrial\ndevices:\n  path: ./devices\n"
    )
    engine.load_path(tmp_path)
    return engine


def test_in_2_6_every_telemetry_channel_is_subscribe_and_controls_are_publish() -> None:
    channels = build_asyncapi_document(_engine())["channels"]
    for address, channel in channels.items():
        if "/controls/" in address:
            assert set(channel) & {"publish", "subscribe"} == {"publish"}
        else:
            assert set(channel) & {"publish", "subscribe"} == {"subscribe"}, address


def test_in_3_0_dkoi_sends_telemetry_and_receives_controls() -> None:
    document = build_asyncapi3_document(_engine())
    assert document["asyncapi"] == "3.0.0"
    actions = {name: op["action"] for name, op in document["operations"].items()}
    assert actions["publishMqttTelemetry"] == "send"
    assert actions["streamWebSocketTelemetry"] == "send"
    assert actions["streamDkoiEvents"] == "send"
    assert actions["receiveMqttControl"] == "receive"


def test_every_topic_template_placeholder_is_a_declared_parameter(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    channels = build_asyncapi_document(engine)["channels"]
    (address,) = [a for a in channels if a.endswith("/telemetry") and not a.startswith("/")]
    declared = set(channels[address]["parameters"])
    placeholders = {part.strip("{}") for part in address.split("/") if part.startswith("{")}
    assert placeholders <= declared
    assert channels[address]["parameters"]["site"]["schema"]["enum"] == ["north"]


def test_each_control_has_a_typed_message(tmp_path: Path) -> None:
    messages = build_asyncapi_document(_engine(tmp_path))["components"]["messages"]
    speed = messages["PSpeedControl"]["payload"]["properties"]["value"]
    assert speed == {"type": "number", "minimum": 0, "maximum": 10}
    assert messages["PModeControl"]["payload"]["properties"]["value"] == {"type": "string", "enum": ["A", "B"]}


def test_export_takes_the_version_flag() -> None:
    result = CliRunner().invoke(app, ["export", "asyncapi", str(ROOT / "schemas"), "--asyncapi-version", "3.0"])
    assert result.exit_code == 0 and '"asyncapi": "3.0.0"' in result.stdout
