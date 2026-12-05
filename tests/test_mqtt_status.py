"""MQTT control topics from the template, write results, status with a last will, report by exception,
the v5 response topic and alarm events. The tests run a real Mosquitto broker."""

import asyncio
import getpass
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Any

import aiomqtt
import pytest

from dkoi.core.engine import Engine
from dkoi.shell.mqtt_client import MqttClient, MqttSettings

DEVICE = """\
schema: dkoi.device/v1
id: pump_01
site: plant_a
line: line_1
interval: 1s
telemetry:
  pressure:
    type: float
    generator: constant
    value: 6
controls:
  sp:
    type: float
    target: pressure.value
    min: 0
    max: 10
alarms:
  high:
    condition: pressure > 8
    severity: high
"""
TEMPLATE = "{prefix}/{site}/{line}/{device}/telemetry"


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port: int = probe.getsockname()[1]
        return port


@pytest.fixture
def broker(tmp_path: Path) -> Iterator[int]:
    if not shutil.which("mosquitto"):
        pytest.skip("needs mosquitto")
    port = _free_port()
    (tmp_path / "mosquitto.conf").write_text(
        f"listener {port} 127.0.0.1\nallow_anonymous true\nuser {getpass.getuser()}\n"
    )
    process = subprocess.Popen(
        ["mosquitto", "-c", str(tmp_path / "mosquitto.conf")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    try:
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            try:
                socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
                break
            except OSError:
                time.sleep(0.05)
        yield port
    finally:
        process.terminate()
        process.wait(timeout=10)


def _engine(tmp_path: Path) -> Engine:
    (tmp_path / "pump.yaml").write_text(DEVICE)
    engine = Engine()
    engine.load_path(tmp_path)
    return engine


class Running:
    def __init__(self, engine: Engine, settings: MqttSettings) -> None:
        self.adapter = MqttClient(engine, settings)
        self.engine = engine
        self.task: asyncio.Task[None] | None = None

    async def __aenter__(self) -> "Running":
        self.task = asyncio.create_task(self.adapter.start())
        for _ in range(200):
            if self.engine.bus.stats("mqtt").connected:
                break
            await asyncio.sleep(0.02)
        await asyncio.sleep(0.3)
        return self

    async def __aexit__(self, *_: object) -> None:
        assert self.task is not None
        self.task.cancel()
        await asyncio.gather(self.task, return_exceptions=True)


@pytest.fixture
async def listener(broker: int) -> AsyncIterator[aiomqtt.Client]:
    async with aiomqtt.Client("127.0.0.1", broker, protocol=aiomqtt.ProtocolVersion.V5) as client:
        yield client


async def _next(client: aiomqtt.Client, timeout: float = 5.0) -> Any:
    async with asyncio.timeout(timeout):
        async for message in client.messages:
            return message


async def test_a_write_on_the_derived_topic_applies_and_reports_its_result(
    tmp_path: Path, broker: int, listener: aiomqtt.Client
) -> None:
    engine = _engine(tmp_path)
    settings = MqttSettings(host="127.0.0.1", port=broker, telemetry_topic_template=TEMPLATE, status=True)
    async with Running(engine, settings):
        await listener.subscribe("dkoi/plant_a/line_1/pump_01/controls/sp/result")
        await listener.publish("dkoi/plant_a/line_1/pump_01/controls/sp/set", '{"value": 7}')
        ok = json.loads((await _next(listener)).payload)
        assert (ok["status"], engine.devices["pump_01"].state["pressure"]) == ("ok", 7)
        await listener.publish("dkoi/plant_a/line_1/pump_01/controls/sp/set", '{"value": 70}')
        rejected = json.loads((await _next(listener)).payload)
        assert rejected["status"] == "rejected" and "above maximum" in rejected["reason"]


async def test_the_1_0_control_topic_still_works(tmp_path: Path, broker: int, listener: aiomqtt.Client) -> None:
    engine = _engine(tmp_path)
    async with Running(engine, MqttSettings(host="127.0.0.1", port=broker, telemetry_topic_template=TEMPLATE)):
        await listener.publish("dkoi/pump_01/controls/sp/set", '{"value": 3}')
        for _ in range(100):
            if engine.devices["pump_01"].state["pressure"] == 3:
                break
            await asyncio.sleep(0.02)
        assert engine.devices["pump_01"].state["pressure"] == 3


async def test_an_mqtt_v5_response_topic_gets_the_result_with_its_correlation_data(
    tmp_path: Path, broker: int, listener: aiomqtt.Client
) -> None:
    from paho.mqtt.packettypes import PacketTypes
    from paho.mqtt.properties import Properties

    engine = _engine(tmp_path)
    async with Running(engine, MqttSettings(host="127.0.0.1", port=broker, version="5")):
        await listener.subscribe("replies/me")
        request = Properties(PacketTypes.PUBLISH)  # type: ignore[no-untyped-call]
        request.ResponseTopic = "replies/me"
        request.CorrelationData = b"req-42"
        await listener.publish("dkoi/pump_01/controls/sp/set", '{"value": 5}', properties=request)
        reply = await _next(listener)
        assert json.loads(reply.payload)["status"] == "ok"
        assert reply.properties.CorrelationData == b"req-42"


async def test_report_by_exception_publishes_only_changes_past_the_deadband(
    tmp_path: Path, broker: int, listener: aiomqtt.Client
) -> None:
    engine = _engine(tmp_path)
    settings = MqttSettings(host="127.0.0.1", port=broker, report="exception", deadband=0.5)
    async with Running(engine, settings):
        await listener.subscribe("dkoi/pump_01/telemetry")
        await asyncio.sleep(0.2)
        seen = []
        for value in (6.0, 6.0, 6.3, 7.0, 7.0):
            engine.devices["pump_01"].apply_target("pressure", value)
            engine.tick()
            await asyncio.sleep(0.15)
        while True:
            try:
                seen.append(json.loads((await _next(listener, 0.5)).payload)["pressure"])
            except TimeoutError:
                break
    assert seen == [6.0, 7.0]


async def test_alarm_events_are_published_and_an_ack_topic_acknowledges(
    tmp_path: Path, broker: int, listener: aiomqtt.Client
) -> None:
    engine = _engine(tmp_path)
    async with Running(engine, MqttSettings(host="127.0.0.1", port=broker, status=True)):
        await listener.subscribe("dkoi/pump_01/alarms/high/events")
        await asyncio.sleep(0.2)
        engine.devices["pump_01"].apply_target("pressure", 9)
        engine.tick()
        raised = json.loads((await _next(listener)).payload)
        assert (raised["event"], raised["seq"]) == ("raised", 1)
        await listener.publish("dkoi/pump_01/alarms/high/ack", "")
        for _ in range(100):
            if engine.devices["pump_01"].alarm_state["high"]["acked"]:
                break
            await asyncio.sleep(0.02)
        assert engine.devices["pump_01"].alarm_state["high"]["acked"] is True


def test_killing_dkoi_leaves_a_retained_offline_status(tmp_path: Path, broker: int) -> None:
    (tmp_path / "devices").mkdir()
    (tmp_path / "devices" / "pump.yaml").write_text(DEVICE)
    (tmp_path / "dkoi.yaml").write_text(
        "schema: dkoi.project/v1\nname: p\ntransports:\n  rest:\n    enabled: false\n  websocket:\n    enabled: false\n"
        f"  mqtt:\n    enabled: true\n    url: mqtt://127.0.0.1:{broker}\n    status: true\n    keepalive: 2\n"
    )
    serve = subprocess.Popen(
        [sys.executable, "-c", "from dkoi.shell.cli import entrypoint; entrypoint()", "serve", str(tmp_path)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=os.environ | {"PYTHONUNBUFFERED": "1"},
    )  # fmt: skip

    async def retained_state(wait: float) -> str | None:
        async with aiomqtt.Client("127.0.0.1", broker) as client:
            await client.subscribe("dkoi/status", qos=1)
            try:
                return json.loads((await _next(client, wait)).payload)["state"]
            except TimeoutError:
                return None

    try:
        state = None
        for _ in range(40):
            state = asyncio.run(retained_state(0.5))
            if state == "online":
                break
        assert state == "online"
    finally:
        serve.send_signal(signal.SIGKILL)
        serve.wait(timeout=10)
    killed = time.monotonic()
    while time.monotonic() - killed < 1.5 * 2 + 1:
        if asyncio.run(retained_state(0.5)) == "offline":
            break
    assert asyncio.run(retained_state(0.5)) == "offline"
