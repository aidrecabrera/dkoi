import asyncio
import shutil
import socket
import subprocess
import time
from pathlib import Path
from typing import Any

import aiomqtt
import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from dkoi.core.adapters import AdapterManager
from dkoi.core.engine import Engine
from dkoi.shell.app import create_app
from dkoi.shell.cli import app
from dkoi.shell.mqtt_client import MqttClient, MqttSettings
from dkoi.shell.tick_task import run_tick_loop

DEVICE = "device: d\ninterval: 0.1\ntelemetry:\n  v: {type: int, generator: constant, value: 7}\n"


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def test_fail_fast_exits_1_and_names_the_transport(tmp_path: Path) -> None:
    (tmp_path / "d.yaml").write_text(DEVICE)
    started = time.monotonic()
    result = CliRunner().invoke(
        app, ["serve", str(tmp_path), "--mqtt", f"localhost:{_free_port()}", "--fail-fast", "--startup-timeout", "2"]
    )
    assert result.exit_code == 1
    assert "mqtt: [Errno 111] Connection refused" in result.output
    assert time.monotonic() - started < 10


def test_health_reports_a_transport_that_cannot_connect(tmp_path: Path) -> None:
    (tmp_path / "d.yaml").write_text(DEVICE)
    engine = Engine()
    engine.load_schemas(tmp_path)

    async def run() -> None:
        adapters = AdapterManager(engine.bus.stats)
        adapters.add(MqttClient(engine, MqttSettings(host="127.0.0.1", port=_free_port())))
        adapters.start()
        await asyncio.sleep(0.5)
        await adapters.stop()

    asyncio.run(run())
    body = TestClient(create_app(engine)).get("/health").json()
    assert body["status"] == "degraded" and body["down"] == ["mqtt"]
    assert "Connection refused" in body["transports"]["mqtt"]["lastError"]
    assert body["transports"]["mqtt"]["errorsTotal"] >= 1


@pytest.mark.skipif(shutil.which("mosquitto") is None, reason="needs mosquitto")
def test_mqtt_reconnects_when_the_broker_comes_up_late(tmp_path: Path) -> None:
    (tmp_path / "d.yaml").write_text(DEVICE)
    engine = Engine()
    engine.load_schemas(tmp_path)
    port = _free_port()
    (tmp_path / "m.conf").write_text(f"listener {port} 127.0.0.1\nallow_anonymous true\n")

    async def run() -> bytes:
        adapters = AdapterManager(engine.bus.stats, max_backoff=0.5)
        adapters.add(MqttClient(engine, MqttSettings(host="127.0.0.1", port=port)))
        adapters.start()
        ticker = asyncio.create_task(run_tick_loop(engine))
        await asyncio.sleep(1.0)
        assert engine.bus.stats("mqtt").connected is False
        broker = subprocess.Popen(["mosquitto", "-c", str(tmp_path / "m.conf")], stderr=subprocess.DEVNULL)
        try:
            async with asyncio.timeout(10):
                while True:
                    try:
                        async with aiomqtt.Client("127.0.0.1", port) as client:
                            await client.subscribe("dkoi/d/telemetry")
                            async for message in client.messages:
                                assert engine.bus.stats("mqtt").connected is True
                                return bytes(message.payload)  # type: ignore[arg-type]
                    except aiomqtt.MqttError:
                        await asyncio.sleep(0.1)
        finally:
            ticker.cancel()
            await adapters.stop()
            broker.terminate()
            broker.wait(timeout=10)

    assert b'"v"' in asyncio.run(run())


def test_health_is_degraded_while_the_first_mqtt_connect_waits_for_the_broker(tmp_path: Path) -> None:
    (tmp_path / "d.yaml").write_text(DEVICE)
    engine = Engine()
    engine.load_schemas(tmp_path)

    async def silent(_reader: asyncio.StreamReader, _writer: asyncio.StreamWriter) -> None:
        await asyncio.sleep(3600)  # accepts the connection and never sends CONNACK

    async def run() -> dict[str, Any]:
        broker = await asyncio.start_server(silent, "127.0.0.1", 0)
        port = broker.sockets[0].getsockname()[1]
        adapters = AdapterManager(engine.bus.stats)
        adapters.add(MqttClient(engine, MqttSettings(host="127.0.0.1", port=port)))
        adapters.start()
        await asyncio.sleep(0.5)
        body: dict[str, Any] = TestClient(create_app(engine)).get("/health").json()
        await adapters.stop()
        broker.close()
        return body

    body = asyncio.run(run())

    assert body["status"] == "degraded"
    assert body["down"] == ["mqtt"]
