import json
from pathlib import Path

from fastapi.testclient import TestClient

from dkoi.core.engine import Engine
from dkoi.shell.app import create_app

DEVICE = """\
schema: dkoi.device/v1
id: tank
interval: 1s
telemetry:
  level:
    type: int
    generator: counter
    start: 0
    step: 1
  temp:
    type: float
    generator: constant
    value: 20
"""

SCENARIO = """\
schema: dkoi.scenario/v1
name: overfill
observe:
  alerts: {http: {}}
timeline:
  - at: 3s
    name: heat
    set: {tank.temp: 80}
  - at: 30s
    set: {tank.temp: 20}
assertions:
  - at: 2s
    expect: {tank.level: 2}
  - at: 70s
    expect: {tank.level: {lt: 60}}
"""


def _client(tmp_path: Path) -> tuple[Engine, TestClient]:
    (tmp_path / "devices").mkdir()
    (tmp_path / "scenarios").mkdir()
    (tmp_path / "devices" / "tank.yaml").write_text(DEVICE)
    (tmp_path / "scenarios" / "overfill.yaml").write_text(SCENARIO)
    (tmp_path / "dkoi.yaml").write_text(
        "schema: dkoi.project/v1\nname: plant\nruntime: {tick: 1s, clock: manual}\n"
        "devices: {path: ./devices}\nscenarios: {path: ./scenarios}\n"
    )
    engine = Engine()
    engine.load_path(tmp_path)
    return engine, TestClient(create_app(engine))


def test_the_status_marks_each_timeline_step_once_it_applies(tmp_path: Path) -> None:
    _, client = _client(tmp_path)
    client.post("/scenarios/overfill/start")
    client.post("/clock/advance", json={"duration": "5s"})
    status = client.get("/scenarios/status").json()
    assert [(step["name"], step["at"], step["applied"]) for step in status["timeline"]] == [
        ("heat", 3.0, True),
        (None, 30.0, False),
    ]
    assert (status["scenarioSeconds"], status["assertionCount"]) == (5.0, 2)
    assert [(result["index"], result["passed"]) for result in status["assertions"]] == [(0, True)]


def test_a_failed_assertion_links_a_trace_of_the_ticks_around_it(tmp_path: Path) -> None:
    _, client = _client(tmp_path)
    client.post("/scenarios/overfill/start")
    client.post("/clock/advance", json={"duration": "100s"})
    status = client.get("/scenarios/status").json()
    failed = [result for result in status["assertions"] if not result["passed"]]
    assert [(result["index"], result["tick"]) for result in failed] == [(1, 70)]
    assert status["traces"] == {"1": "/scenarios/trace/1"}
    response = client.get(status["traces"]["1"])
    assert response.headers["content-type"].startswith("application/x-ndjson")
    lines = [json.loads(line) for line in response.text.splitlines()]
    assert [line["tick"] for line in lines] == list(range(20, 101))
    assert lines[50]["devices"]["tank"]["level"] == 70
    client.post("/clock/advance", json={"duration": "100s"})
    lines = client.get("/scenarios/trace/1").text.splitlines()
    assert json.loads(lines[-1])["tick"] == 120


def test_there_is_no_trace_for_a_passed_assertion_or_after_a_reset(tmp_path: Path) -> None:
    _, client = _client(tmp_path)
    client.post("/scenarios/overfill/start")
    client.post("/clock/advance", json={"duration": "80s"})
    assert client.get("/scenarios/trace/0").status_code == 404
    assert client.get("/scenarios/trace/1").status_code == 200
    client.post("/scenarios/reset")
    assert client.get("/scenarios/trace/1").status_code == 404


def test_a_fault_started_from_the_api_holds_the_field_for_its_duration(tmp_path: Path) -> None:
    engine, client = _client(tmp_path)
    client.post("/clock/advance", json={"duration": "3s"})
    status = client.post("/faults", json={"device": "tank", "kind": "stuck", "field": "level", "duration": "4s"}).json()
    assert status["faults"] == [{"device": "tank", "kind": "stuck", "field": "level", "startTick": 3, "endTick": 7}]
    levels = [client.post("/clock/advance", json={"ticks": 1}).json()["telemetry"]["tank"]["level"] for _ in range(6)]
    assert levels == [3, 3, 3, 3, 8, 9]
    assert client.get("/scenarios/status").json()["faults"] == []
    assert (
        client.post("/faults", json={"device": "nope", "kind": "stuck", "field": "x", "duration": 1}).status_code == 404
    )
    assert client.post("/faults", json={"device": "tank", "kind": "stuck", "duration": 1}).status_code == 422


def test_the_status_lists_what_the_system_under_test_sent(tmp_path: Path) -> None:
    _, client = _client(tmp_path)
    client.post("/scenarios/overfill/start")
    client.post("/clock/advance", json={"duration": "4s"})
    client.post("/sink/alerts", json={"alert": "high temperature"})
    observations = client.get("/scenarios/status").json()["observations"]
    assert [(item["channel"], item["t"], item["payload"]) for item in observations] == [
        ("alerts", 4.0, {"alert": "high temperature"})
    ]
