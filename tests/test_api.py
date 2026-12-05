import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pathlib import Path
from typing import Any
from httpx import AsyncClient, ASGITransport
from dkoi.core.engine import Engine
from dkoi.shell.app import create_app


@pytest.fixture
def engine(tmp_path: Path) -> Engine:
    schema = tmp_path / "pump.yaml"
    schema.write_text(
        """
id: pump_01
interval: 1.0
telemetry:
  temperature:
    type: float
    generator: target_walk
    min: 0.0
    max: 100.0
    speed: 1.0
    initial: 25.0
  status:
    type: enum
    generator: state_machine
    states: [RUNNING, IDLE]
    transitions:
      RUNNING: {IDLE: 0.0}
      IDLE: {RUNNING: 0.0}
    initial: RUNNING
controls:
  set_temp:
    type: float
    targets: temperature.target
alarms:
  running_alarm:
    condition: status == "RUNNING"
    severity: info
metadata:
  version: "1.0"
"""
    )
    e = Engine()
    e.load_schemas(tmp_path)
    return e


@pytest.fixture
def app(engine: Engine) -> FastAPI:
    return create_app(engine)


@pytest.fixture
def transport(app: FastAPI) -> ASGITransport:
    return ASGITransport(app=app)


@pytest.mark.asyncio
async def test_list_devices(transport: ASGITransport) -> None:
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.get("/devices")
        assert r.status_code == 200
        assert "pump_01" in r.json()


@pytest.mark.asyncio
async def test_get_device(transport: ASGITransport) -> None:
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.get("/devices/pump_01")
        assert r.status_code == 200
        body = r.json()
        assert "metadata" in body
        assert "telemetry" in body
        assert "alarms" in body


@pytest.mark.asyncio
async def test_get_telemetry(transport: ASGITransport) -> None:
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.get("/devices/pump_01/telemetry")
        assert r.status_code == 200
        body = r.json()
        assert "temperature" in body
        assert "status" in body


@pytest.mark.asyncio
async def test_get_telemetry_field(transport: ASGITransport) -> None:
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.get("/devices/pump_01/telemetry/temperature")
        assert r.status_code == 200
        body = r.json()
        assert "temperature" in body


@pytest.mark.asyncio
async def test_get_telemetry_field_not_found(transport: ASGITransport) -> None:
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.get("/devices/pump_01/telemetry/ghost")
        assert r.status_code == 404


@pytest.mark.asyncio
async def test_get_controls(transport: ASGITransport) -> None:
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.get("/devices/pump_01/controls")
        assert r.status_code == 200
        body = r.json()
        assert "set_temp" in body
        assert body["set_temp"]["min"] is None
        assert body["set_temp"]["max"] is None


@pytest.mark.asyncio
async def test_get_alarms(transport: ASGITransport) -> None:
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.get("/devices/pump_01/alarms")
        assert r.status_code == 200
        body = r.json()
        assert body["running_alarm"]["active"] is True
        assert body["running_alarm"]["severity"] == "info"


@pytest.mark.asyncio
async def test_post_control(transport: ASGITransport, engine: Engine) -> None:
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.post("/devices/pump_01/controls/set_temp", json={"value": 99.0})
        assert r.status_code == 200
        body = r.json()
        assert body["ok"] is True
        assert body["status"] == "accepted"
        assert body["deviceId"] == "pump_01"
        assert body["control"] == "set_temp"
        assert body["value"] == 99.0
    gen = engine.devices["pump_01"].telemetry_generators["temperature"]
    assert gen.target == 99.0  # type: ignore


@pytest.mark.asyncio
async def test_post_control_changes_observable_telemetry(transport: ASGITransport, engine: Engine) -> None:
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        before_response = await client.get("/devices/pump_01/telemetry/temperature")
        control_response = await client.post("/devices/pump_01/controls/set_temp", json={"value": 30.0})

        engine.tick()
        after_response = await client.get("/devices/pump_01/telemetry/temperature")

    assert before_response.status_code == 200
    assert control_response.status_code == 200
    assert after_response.status_code == 200
    assert after_response.json()["temperature"] > before_response.json()["temperature"]


@pytest.mark.asyncio
async def test_post_control_invalid(transport: ASGITransport) -> None:
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.post("/devices/pump_01/controls/ghost", json={"value": 1})
        assert r.status_code == 400


@pytest.mark.asyncio
async def test_device_not_found(transport: ASGITransport) -> None:
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.get("/devices/nobody/telemetry")
        assert r.status_code == 404


@pytest.mark.asyncio
async def test_asyncapi_contract_documents_stream_surfaces(transport: ASGITransport) -> None:
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.get("/asyncapi.json")
        assert r.status_code == 200

    body = r.json()
    assert body["asyncapi"] == "2.6.0"
    assert set(body["servers"]) == {"mqtt", "websocket"}
    assert "dkoi/{deviceId}/telemetry" in body["channels"]
    assert "dkoi/{deviceId}/controls/{controlName}/set" in body["channels"]
    assert "/events" in body["channels"]
    assert "/devices/{deviceId}/stream" in body["channels"]
    assert body["channels"]["dkoi/{deviceId}/telemetry"]["parameters"]["deviceId"]["schema"]["enum"] == ["pump_01"]
    assert "subscribe" in body["channels"]["/devices/{deviceId}/stream"]
    assert "publish" in body["channels"]["dkoi/{deviceId}/controls/{controlName}/set"]
    assert body["channels"]["/events"]["subscribe"]["message"]["$ref"] == "#/components/messages/DkoiEvent"
    assert "Pump01Telemetry" in body["components"]["messages"]
    assert body["components"]["schemas"]["DkoiEvent"]["required"] == ["type", "version", "ts", "payload"]

    payload_schema = body["components"]["schemas"]["Pump01TelemetryPayload"]
    assert payload_schema["properties"]["temperature"]["type"] == "number"
    assert payload_schema["properties"]["temperature"]["minimum"] == 0.0
    assert payload_schema["properties"]["temperature"]["maximum"] == 100.0
    assert payload_schema["properties"]["status"]["type"] == "string"
    assert body["x-dkoi"]["deviceCount"] == 1


@pytest.mark.asyncio
async def test_capabilities_documents_running_backend_features(transport: ASGITransport) -> None:
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/capabilities")

    assert response.status_code == 200
    body = response.json()
    assert body["schemaVersion"] == "dkoi.project/v1"
    assert body["consoleApiVersion"] == "1.0.0"
    assert body["features"]["devices"] is True
    assert body["features"]["telemetry"] is True
    assert body["features"]["controls"] is True
    assert body["features"]["alarms"] is True
    assert body["features"]["scenarios"] is False
    assert body["features"]["metrics"] is False
    assert body["features"]["fileOutput"] is False
    assert body["features"]["webhooks"] is False
    assert body["runtime"]["scale"] == 1
    assert body["transports"]["rest"]["enabled"] is True
    assert body["transports"]["websocket"]["deviceStream"] == "/devices/{id}/stream"
    assert body["transports"]["mqtt"]["enabled"] is False
    assert body["transports"]["mqtt"]["supportsControlTopics"] is True
    assert body["transports"]["kafka"]["enabled"] is False
    assert body["transports"]["kafka"]["topicPrefix"] == "dkoi"
    assert body["transports"]["file"]["enabled"] is False
    assert body["transports"]["webhook"]["enabled"] is False
    assert "json" in body["payloadFormats"]


@pytest.mark.asyncio
async def test_protocols_document_backend_protocol_maps(transport: ASGITransport) -> None:
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/protocols")

    assert response.status_code == 200
    body = response.json()
    assert body["transports"]["rest"]["enabled"] is True
    assert body["transports"]["mqtt"]["enabled"] is False
    assert len(body["devices"]) == 1
    device = body["devices"][0]
    assert device["deviceId"] == "pump_01"
    assert device["rest"]["telemetryUrl"] == "/devices/pump_01/telemetry"
    assert device["rest"]["controlUrls"]["set_temp"] == "/devices/pump_01/controls/set_temp"
    assert device["websocket"]["deviceStream"] == "/devices/pump_01/stream"
    assert device["mqtt"]["telemetryTopic"] == "dkoi/pump_01/telemetry"
    assert device["mqtt"]["controlTopics"]["set_temp"] == "dkoi/pump_01/controls/set_temp/set"
    assert device["modbus"]["registers"]
    assert device["opcua"]["nodes"]
    assert device["kafka"]["topics"]


@pytest.mark.asyncio
async def test_project_configuration_is_reported_to_console_contracts(tmp_path: Path) -> None:
    devices = tmp_path / "devices"
    devices.mkdir()
    (devices / "pump.yaml").write_text(
        """
schema: dkoi.device/v1
id: pump_01
site: plant_a
interval: 1s
telemetry:
  pressure:
    type: float
    generator: constant
    value: 4.0
controls:
  set_pressure:
    type: float
    target: pressure.current
"""
    )
    project = tmp_path / "dkoi.yaml"
    project.write_text(
        """
schema: dkoi.project/v1
name: configured-console
runtime:
  clock: manual
  seed: 7
  tick: 250ms
  scale: 2
devices:
  path: ./devices
transports:
  mqtt:
    enabled: true
    url: mqtt://broker.local:1884
    topic_prefix: plant
    telemetry_topic: "{prefix}/{site}/{device}/telemetry"
    qos: 1
    retain: true
    format: msgpack
  file:
    enabled: true
    path: ./telemetry.jsonl
    include_metadata: true
  webhook:
    enabled: true
    url: https://example.test/hooks/dkoi
    timeout: 2s
    include_metadata: true
    headers:
      X-Test: dkoi
  opcua:
    enabled: true
    endpoint: opc.tcp://0.0.0.0:4841
    namespace: urn:plant
  modbus:
    enabled: true
    host: 127.0.0.1
    port: 1502
  kafka:
    enabled: true
    topic_prefix: plant.events
    format: cbor
observability:
  metrics: true
  logs: json
"""
    )

    configured = Engine()
    configured.load_project(project)
    configured_app = create_app(configured)
    configured_transport = ASGITransport(app=configured_app)

    async with AsyncClient(transport=configured_transport, base_url="http://test") as client:
        capabilities_response = await client.get("/capabilities")
        protocols_response = await client.get("/protocols")

    capabilities = capabilities_response.json()
    assert capabilities["runtime"] == {"clock": "manual", "tick": 0.25, "scale": 2, "seed": 7, "speed": 1.0}
    assert capabilities["features"]["metrics"] is True
    assert capabilities["features"]["fileOutput"] is True
    assert capabilities["features"]["webhooks"] is True
    assert capabilities["transports"]["mqtt"]["enabled"] is True
    assert capabilities["transports"]["mqtt"]["topicPrefix"] == "plant"
    assert capabilities["transports"]["mqtt"]["format"] == "msgpack"
    assert capabilities["transports"]["file"]["path"] == "telemetry.jsonl"
    assert capabilities["transports"]["webhook"]["headerNames"] == ["X-Test"]
    assert capabilities["transports"]["opcua"]["namespace"] == "urn:plant"
    assert capabilities["transports"]["modbus"]["port"] == 1502
    assert capabilities["transports"]["kafka"]["enabled"] is True
    assert capabilities["transports"]["kafka"]["topicPrefix"] == "plant.events"
    assert capabilities["transports"]["kafka"]["format"] == "cbor"
    assert capabilities["observability"] == {"metrics": True, "logs": "json"}

    device = protocols_response.json()["devices"][0]
    assert device["mqtt"]["telemetryTopic"] == "plant/plant_a/pump_01_0001/telemetry"
    assert device["file"]["enabled"] is True
    assert device["file"]["includeMetadata"] is True
    assert device["webhook"]["url"] == "https://example.test/hooks/dkoi"
    assert device["webhook"]["deviceHeader"] == "X-Dkoi-Device"
    assert device["modbus"]["registers"][0]["name"] == "pressure"
    assert any(node["nodeId"].startswith("nsu=urn:plant;") for node in device["opcua"]["nodes"])
    assert device["kafka"]["topics"][0]["name"] == "plant.events.pump_01_0001.telemetry"
    assert device["kafka"]["topics"][0]["payloadFormat"] == "cbor"


def test_events_websocket_emits_versioned_event(app: FastAPI) -> None:
    with TestClient(app) as client:
        with client.websocket_connect("/events") as websocket:
            message = websocket.receive_json()

    assert message["type"] == "device.telemetry.updated"
    assert message["version"] == 1
    assert message["deviceId"] == "pump_01"
    assert "ts" in message
    assert message["payload"]["telemetry"]["status"] == "RUNNING"


@pytest.mark.asyncio
async def test_scenarios_report_disabled_without_scenarios(transport: ASGITransport) -> None:
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/scenarios")

    assert response.status_code == 200
    body = response.json()
    assert body["enabled"] is False
    assert body["scenarios"] == []
    assert body["status"]["active"] is None


@pytest.mark.asyncio
async def test_scenario_can_start_and_reset(engine: Engine) -> None:
    scenario_dir = Path("tests/fixtures/scenarios")
    engine.load_scenarios(scenario_dir)
    app = create_app(engine)
    transport = ASGITransport(app=app)

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        list_response = await client.get("/scenarios")
        start_response = await client.post("/scenarios/pump_fault/start")
        reset_response = await client.post("/scenarios/reset")

    assert list_response.status_code == 200
    assert list_response.json()["enabled"] is True
    assert list_response.json()["scenarios"][0]["name"] == "pump_fault"
    assert start_response.status_code == 200
    assert start_response.json()["active"] == "pump_fault"
    assert reset_response.status_code == 200
    assert reset_response.json()["active"] is None


@pytest.mark.asyncio
async def test_asyncapi_contract_uses_mqtt_telemetry_topic_template(engine: Engine) -> None:
    engine.mqtt_telemetry_topic_template = "{prefix}/{site}/{line}/{device}/telemetry"
    app = create_app(engine)
    transport = ASGITransport(app=app)

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/asyncapi.json")
    body: dict[str, Any] = response.json()

    assert "dkoi/{site}/{line}/{deviceId}/telemetry" in body["channels"]


@pytest.mark.asyncio
async def test_metrics_not_mounted_by_default(transport: ASGITransport) -> None:
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.get("/metrics")
        assert r.status_code == 404


@pytest.mark.asyncio
async def test_metrics_endpoint_when_enabled(engine: Engine) -> None:
    engine.metrics_enabled = True
    app = create_app(engine)
    transport = ASGITransport(app=app)

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.get("/metrics")

    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/plain")
    assert "dkoi_devices_total 1" in r.text


@pytest.mark.asyncio
async def test_unknown_format_is_a_client_error(transport: ASGITransport) -> None:
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/devices/pump_01/telemetry?format=xml")

    assert response.status_code == 400
    assert "Unknown format 'xml'" in response.text


def test_events_websocket_still_answers_pings_after_a_bad_message(app: FastAPI) -> None:
    with TestClient(app) as client:
        with client.websocket_connect("/events") as websocket:
            websocket.send_text("not json")
            websocket.send_json([1])
            websocket.send_json({"type": "ping"})
            # the pong arrives after at most one round of telemetry events
            types = [websocket.receive_json()["type"] for _ in range(3)]

    assert "connection.pong" in types


@pytest.mark.asyncio
async def test_an_unknown_field_is_named_in_the_404(transport: ASGITransport) -> None:
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        field = await client.get("/devices/pump_01/telemetry/pressure")
        device = await client.get("/devices/pump_02/telemetry/temperature")
    assert (field.status_code, field.json()["detail"]) == (404, "device 'pump_01' has no telemetry field 'pressure'")
    assert (device.status_code, device.json()["detail"]) == (404, "no device has that id")
