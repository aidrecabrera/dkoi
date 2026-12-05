import shutil
from pathlib import Path

from fastapi.testclient import TestClient

from dkoi.core.engine import Engine
from dkoi.core.payload_schema import schema_errors
from dkoi.shell.app import create_app

ROOT = Path(__file__).resolve().parent.parent


def _engine(folder: Path) -> Engine:
    engine = Engine()
    engine.load_schemas(folder)
    engine.seed_random(1)
    return engine


def test_every_rest_response_matches_its_typed_schema_over_100_ticks() -> None:
    engine = _engine(ROOT / "schemas")
    client = TestClient(create_app(engine))
    schema = client.get("/openapi.json").json()
    components = schema["components"]["schemas"]
    for _ in range(100):
        engine.tick()
        for device_id in engine.devices:
            path = schema["paths"][f"/devices/{device_id}/telemetry"]["get"]
            ref = path["responses"]["200"]["content"]["application/json"]["schema"]["$ref"].rsplit("/", 1)[1]
            body = client.get(f"/devices/{device_id}/telemetry").json()
            assert schema_errors(body, components[ref]) == []


def test_renaming_a_field_changes_the_document(tmp_path: Path) -> None:
    folder = tmp_path / "schemas"
    shutil.copytree(ROOT / "schemas", folder)
    before = TestClient(create_app(_engine(folder))).get("/openapi.json").json()
    pump = folder / "example_pump.yaml"
    pump.write_text(pump.read_text().replace("discharge_pressure", "discharge_pressure_bar"))
    after = TestClient(create_app(_engine(folder))).get("/openapi.json").json()
    assert before != after
    assert "discharge_pressure_bar" in after["components"]["schemas"]["IndustrialPump01Telemetry"]["properties"]


def test_controls_have_typed_bodies() -> None:
    schema = TestClient(create_app(_engine(ROOT / "schemas"))).get("/openapi.json").json()
    body = schema["components"]["schemas"]["IndustrialPump01FlowSetpointBody"]
    assert body["properties"]["value"] == {"type": "number", "minimum": 0.0, "maximum": 120.0}
    assert "/devices/industrial_pump_01/controls/flow_setpoint" in schema["paths"]


def test_errors_are_problem_details() -> None:
    client = TestClient(create_app(_engine(ROOT / "schemas")))
    missing = client.get("/devices/nope/telemetry")
    assert missing.status_code == 404
    assert missing.headers["content-type"] == "application/problem+json"
    assert missing.json()["status"] == 404
    refused = client.post("/devices/industrial_pump_01/controls/flow_setpoint", json={"value": 500})
    assert refused.status_code == 400 and "above maximum" in refused.json()["detail"]
    invalid = client.post("/clock/advance", json={"ticks": "many"})
    assert invalid.status_code == 422 and invalid.json()["errors"]
