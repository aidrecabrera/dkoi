from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from dkoi.core.asyncapi import build_asyncapi_document
from dkoi.core.engine import Engine
from dkoi.core.payload_schema import schema_errors
from dkoi.shell.app import create_app

DEVICE = """\
schema: dkoi.device/v1
id: tank
interval: 1s
telemetry:
  level:
    type: float
    generator: counter
    start: 0
    step: 1
alarms:
  full:
    condition: level > 2
    severity: high
"""


def test_an_alarm_event_carries_the_seq_of_the_tick_that_raised_it(tmp_path: Path) -> None:
    (tmp_path / "devices").mkdir()
    (tmp_path / "devices" / "tank.yaml").write_text(DEVICE)
    (tmp_path / "dkoi.yaml").write_text("schema: dkoi.project/v1\nname: p\nruntime:\n  clock: manual\n")
    engine = Engine()
    engine.load_path(tmp_path)
    schema = build_asyncapi_document(engine)["components"]["schemas"]["DkoiEvent"]
    client = TestClient(create_app(engine))
    with client.websocket_connect("/events") as socket:
        socket.receive_json()
        client.post("/clock/advance", json={"ticks": 3})
        messages: list[dict[str, Any]] = [socket.receive_json() for _ in range(4)]
    assert [(m["type"], m["seq"]) for m in messages] == [
        ("device.telemetry.updated", 1),
        ("device.telemetry.updated", 2),
        ("device.telemetry.updated", 3),
        ("alarm.raised", 3),
    ]
    assert messages[3]["payload"] == {"alarm": "full", "severity": "high"}
    assert all(schema_errors(m, schema) == [] for m in messages)


def test_the_contract_refuses_an_unknown_event_type(tmp_path: Path) -> None:
    (tmp_path / "tank.yaml").write_text(DEVICE)
    engine = Engine()
    engine.load_path(tmp_path)
    schema = build_asyncapi_document(engine)["components"]["schemas"]["DkoiEvent"]
    message = {"type": "alarm.exploded", "version": 1, "ts": "2026-01-01T00:00:00Z", "payload": {}}
    assert schema_errors(message, schema) == [
        "$.type: 'alarm.exploded' is not one of ['device.telemetry.updated', 'scenario.status', "
        "'connection.pong', 'alarm.raised', 'alarm.cleared', 'alarm.acked']"
    ]
