from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from dkoi.core.engine import Engine
from dkoi.shell.app import create_app

ROOT = Path(__file__).resolve().parent.parent


def _client(**options: object) -> TestClient:
    engine = Engine()
    engine.load_path(ROOT / "schemas")
    return TestClient(create_app(engine, **options))  # type: ignore[arg-type]


def test_with_a_token_a_request_without_it_gets_401() -> None:
    client = _client(token="s3cret")
    refused = client.get("/devices")
    assert refused.status_code == 401 and refused.headers["www-authenticate"] == "Bearer"
    assert client.get("/devices", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.get("/devices", headers={"Authorization": "Bearer s3cret"}).status_code == 200


def test_plain_http_does_not_take_the_token_from_the_url() -> None:
    client = _client(token="s3cret")

    response = client.get("/devices?token=s3cret")

    assert response.status_code == 401


def test_health_stays_open_for_container_checks() -> None:
    assert _client(token="s3cret").get("/health").status_code == 200


def test_a_websocket_without_the_token_is_closed_with_1008() -> None:
    client = _client(token="s3cret")
    with pytest.raises(WebSocketDisconnect) as closed:
        with client.websocket_connect("/events") as socket:
            socket.receive_json()
    assert closed.value.code == 1008
    with client.websocket_connect("/events?token=s3cret") as socket:
        assert socket.receive_json()["type"] == "device.telemetry.updated"


def test_without_a_token_nothing_changes() -> None:
    assert _client().get("/devices").status_code == 200


def test_a_configured_origin_may_call_the_api() -> None:
    client = _client(cors_origins=["https://hmi.example.com"])
    allowed = client.get("/devices", headers={"Origin": "https://hmi.example.com"})
    assert allowed.headers["access-control-allow-origin"] == "https://hmi.example.com"
    other = client.get("/devices", headers={"Origin": "https://evil.example.com"})
    assert "access-control-allow-origin" not in other.headers


def test_a_non_ascii_bearer_header_is_refused_not_an_error() -> None:
    client = _client(token="s3cret")

    response = client.get("/devices", headers={"Authorization": "Bearer é".encode()})

    assert response.status_code == 401


def test_a_non_ascii_bearer_header_is_accepted_when_it_matches_the_token() -> None:
    client = _client(token="sécret")

    response = client.get("/devices", headers={"Authorization": "Bearer sécret".encode()})

    assert response.status_code == 200
