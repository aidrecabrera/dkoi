"""Scenario traces and resets across a state save and load. The tick is 1 s."""

from pathlib import Path

from fastapi.testclient import TestClient

from dkoi.core.engine import Engine
from dkoi.shell.app import create_app

DEVICE = """\
schema: dkoi.device/v1
id: tank
interval: 1s
telemetry:
  temp:
    type: float
    generator: constant
    value: 20
"""
CHECK_AT_ZERO = """\
schema: dkoi.scenario/v1
name: zero
timeline:
  - at: 3s
    set: {tank.temp: 80}
assertions:
  - at: 0s
    expect: {tank.temp: 99}
"""
HEAT = """\
schema: dkoi.scenario/v1
name: heat
timeline:
  - at: 3s
    set: {tank.temp: 80}
"""


def _client(tmp_path: Path) -> TestClient:
    (tmp_path / "devices").mkdir()
    (tmp_path / "scenarios").mkdir()
    (tmp_path / "devices" / "tank.yaml").write_text(DEVICE)
    (tmp_path / "scenarios" / "zero.yaml").write_text(CHECK_AT_ZERO)
    (tmp_path / "scenarios" / "heat.yaml").write_text(HEAT)
    (tmp_path / "dkoi.yaml").write_text(
        "schema: dkoi.project/v1\nname: plant\nruntime: {tick: 1s, clock: manual}\n"
        "devices: {path: ./devices}\nscenarios: {path: ./scenarios}\n"
    )
    engine = Engine()
    engine.load_path(tmp_path)
    return TestClient(create_app(engine))


def _temp(client: TestClient) -> float:
    return client.get("/devices/tank/telemetry/temp").json()["temp"]


def test_a_check_that_fails_at_start_has_a_trace_at_once(tmp_path: Path) -> None:
    client = _client(tmp_path)
    client.post("/scenarios/zero/start")

    response = client.get("/scenarios/trace/0")

    assert response.status_code == 200


def test_loading_a_state_drops_the_traces_of_the_replaced_run(tmp_path: Path) -> None:
    client = _client(tmp_path)
    saved = client.post("/state/save").json()
    client.post("/scenarios/zero/start")
    client.post("/clock/advance", json={"ticks": 1})

    loaded = client.post("/state/load", json=saved)

    assert loaded.status_code == 200
    assert client.get("/scenarios/status").json()["traces"] == {}
    assert client.get("/scenarios/trace/0").status_code == 404


def test_a_load_puts_back_the_values_of_the_saved_run(tmp_path: Path) -> None:
    client = _client(tmp_path)
    client.post("/scenarios/heat/start")
    client.post("/clock/advance", json={"ticks": 3})
    saved = client.post("/state/save").json()
    client.post("/scenarios/reset")

    client.post("/state/load", json=saved)

    assert _temp(client) == 80


def test_reset_after_a_load_puts_back_the_values_from_the_scenario_start(tmp_path: Path) -> None:
    client = _client(tmp_path)
    client.post("/scenarios/heat/start")
    client.post("/clock/advance", json={"ticks": 3})
    saved = client.post("/state/save").json()
    client.post("/scenarios/reset")
    client.post("/state/load", json=saved)

    client.post("/scenarios/reset")

    assert _temp(client) == 20


def test_a_state_load_ignores_engine_fields_that_a_save_does_not_hold(tmp_path: Path) -> None:
    client = _client(tmp_path)
    saved = client.post("/state/save").json()
    saved["engine"]["devices"] = {"__dict__": []}
    saved["engine"]["clock_mode"] = "realtime"

    response = client.post("/state/load", json=saved)

    assert response.status_code == 200
    assert client.get("/devices").json() == ["tank"]
    assert client.get("/clock").json()["mode"] == "manual"


def test_a_state_load_that_writes_a_generator_method_is_refused(tmp_path: Path) -> None:
    client = _client(tmp_path)
    saved = client.post("/state/save").json()
    saved["devices"]["tank"]["generators"]["temp"]["__object__"]["evaluate"] = 1

    response = client.post("/state/load", json=saved)

    assert response.status_code == 422
    assert client.post("/clock/advance", json={"ticks": 1}).status_code == 200


def test_a_failed_state_load_leaves_the_simulation_unchanged(tmp_path: Path) -> None:
    client = _client(tmp_path)
    client.post("/scenarios/heat/start")
    saved = client.post("/state/save").json()
    client.post("/clock/advance", json={"ticks": 4})
    saved["results"] = [{"no_such_field": 1}]

    response = client.post("/state/load", json=saved)

    assert response.status_code == 422
    assert client.get("/clock").json()["tick"] == 4
    assert _temp(client) == 80
