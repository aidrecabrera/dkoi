import json
import logging
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from dkoi.core.engine import Engine
from dkoi.core.schema import ProjectConfig
from dkoi.shell.app import create_app
from dkoi.shell.transports import resolve_http_settings
from dkoi.shell.logs import JsonFormatter

DEVICE = "device: d\ninterval: 0.2\ntelemetry:\n  v: {type: int, generator: constant, value: 1}\n"


def _project(**sections: object) -> ProjectConfig:
    return ProjectConfig(**{"schema": "dkoi.project/v1", "name": "p", **sections})


def test_project_http_settings_apply_and_the_command_line_wins() -> None:
    project = _project(transports={"rest": {"host": "127.0.0.1", "port": 9000}, "websocket": {"enabled": False}})
    settings = resolve_http_settings(project, host=None, port=None)
    assert (settings.host, settings.port, settings.websocket) == ("127.0.0.1", 9000, False)
    override = resolve_http_settings(project, host="0.0.0.0", port=9100)
    assert (override.host, override.port) == ("0.0.0.0", 9100)


def test_without_a_project_the_defaults_match_1_0() -> None:
    settings = resolve_http_settings(None, host=None, port=None)
    assert (settings.host, settings.port, settings.rest, settings.websocket) == ("0.0.0.0", 8000, True, True)
    assert settings.asyncapi and settings.openapi


def test_a_docs_flag_gates_only_when_the_project_sets_it() -> None:
    assert resolve_http_settings(_project(), host=None, port=None).asyncapi is True
    assert resolve_http_settings(_project(docs={"asyncapi": False}), host=None, port=None).asyncapi is False
    assert resolve_http_settings(_project(docs={"openapi": False}), host=None, port=None).openapi is False


def test_disabled_routes_answer_404() -> None:
    client = TestClient(create_app(Engine(), websocket=False, openapi=False, asyncapi=False))
    assert client.get("/devices").status_code == 200
    assert client.get("/openapi.json").status_code == 404
    assert client.get("/asyncapi.json").status_code == 404
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/events"):
            pass

    no_rest = TestClient(create_app(Engine(), rest=False))
    assert no_rest.get("/devices").status_code == 404
    with no_rest.websocket_connect("/events"):
        pass


def test_the_json_formatter_writes_one_object_per_line() -> None:
    record = logging.LogRecord("dkoi.mqtt", logging.WARNING, __file__, 1, "rejected %s", ("x",), None)
    entry = json.loads(JsonFormatter().format(record))
    assert entry["level"] == "warning" and entry["logger"] == "dkoi.mqtt" and entry["message"] == "rejected x"


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def test_serve_listens_on_the_project_port_and_logs_json(tmp_path: Path) -> None:
    port = _free_port()
    (tmp_path / "devices").mkdir()
    (tmp_path / "devices" / "d.yaml").write_text(DEVICE)
    (tmp_path / "dkoi.yaml").write_text(
        f"""
schema: dkoi.project/v1
name: settings
devices:
  path: ./devices
transports:
  rest:
    host: 127.0.0.1
    port: {port}
  websocket:
    enabled: false
observability:
  logs: json
"""
    )
    dkoi = Path(sys.executable).with_name("dkoi")
    server = subprocess.Popen(
        [str(dkoi), "serve", str(tmp_path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env={**os.environ, "COLUMNS": "200"},
    )
    try:
        deadline = time.monotonic() + 20
        body = None
        while time.monotonic() < deadline and body is None:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/devices", timeout=1) as response:
                    body = json.loads(response.read())
            except OSError:
                time.sleep(0.1)
        assert body == ["d"]
        caps = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/capabilities", timeout=2).read())
        assert caps["transports"]["websocket"]["enabled"] is False
        assert caps["transports"]["rest"]["port"] == port
    finally:
        server.send_signal(signal.SIGINT)
        _, stderr = server.communicate(timeout=20)

    log_lines = [line for line in stderr.splitlines() if line.startswith("{")]
    assert log_lines, stderr
    entries = [json.loads(line) for line in log_lines]
    assert any(entry["logger"].startswith("uvicorn") for entry in entries)
    assert all(not line.startswith("INFO:") for line in stderr.splitlines())
