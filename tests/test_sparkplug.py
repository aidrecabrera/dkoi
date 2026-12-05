"""The Sparkplug B edge node, against a real Mosquitto broker.

Payloads are decoded and built with the protobuf library from a descriptor that this test writes
from the Sparkplug B specification, not with dkoi's own codec.
"""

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
from google.protobuf import descriptor_pb2, descriptor_pool, message_factory

from dkoi.core.engine import Engine
from dkoi.shell.mqtt_client import MqttSettings
from dkoi.shell.sparkplug_client import SparkplugClient

DEVICE = """\
schema: dkoi.device/v1
id: pump_01
interval: 1s
telemetry:
  pressure:
    type: float
    generator: constant
    value: 6
  starts:
    type: int
    generator: constant
    value: -3
controls:
  sp:
    type: float
    target: pressure.value
alarms:
  high:
    condition: pressure > 8
    severity: high
"""


def _sparkplug_classes() -> tuple[Any, Any]:
    proto = descriptor_pb2.FileDescriptorProto(name="sparkplug_test.proto", package="sptest", syntax="proto2")
    F = descriptor_pb2.FieldDescriptorProto
    metric = proto.message_type.add(name="Metric")
    for name, number, kind in [
        ("name", 1, F.TYPE_STRING), ("alias", 2, F.TYPE_UINT64), ("timestamp", 3, F.TYPE_UINT64),
        ("datatype", 4, F.TYPE_UINT32), ("is_null", 7, F.TYPE_BOOL), ("int_value", 10, F.TYPE_UINT32),
        ("long_value", 11, F.TYPE_UINT64), ("float_value", 12, F.TYPE_FLOAT), ("double_value", 13, F.TYPE_DOUBLE),
        ("boolean_value", 14, F.TYPE_BOOL), ("string_value", 15, F.TYPE_STRING),
    ]:  # fmt: skip
        metric.field.add(name=name, number=number, type=kind, label=F.LABEL_OPTIONAL)
    payload = proto.message_type.add(name="Payload")
    payload.field.add(name="timestamp", number=1, type=F.TYPE_UINT64, label=F.LABEL_OPTIONAL)
    payload.field.add(name="metrics", number=2, type=F.TYPE_MESSAGE, label=F.LABEL_REPEATED, type_name=".sptest.Metric")
    payload.field.add(name="seq", number=3, type=F.TYPE_UINT64, label=F.LABEL_OPTIONAL)
    pool = descriptor_pool.DescriptorPool()
    pool.Add(proto)
    return (
        message_factory.GetMessageClass(pool.FindMessageTypeByName("sptest.Payload")),
        message_factory.GetMessageClass(pool.FindMessageTypeByName("sptest.Metric")),
    )


Payload, _Metric = _sparkplug_classes()


def _decode(data: bytes) -> Any:
    message = Payload()
    message.ParseFromString(data)
    return message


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


def _engine(folder: Path) -> Engine:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "pump.yaml").write_text(DEVICE)
    engine = Engine()
    engine.load_path(folder)
    engine.configure_runtime(seed=1)
    return engine


@pytest.fixture
async def host(broker: int) -> AsyncIterator[aiomqtt.Client]:
    async with aiomqtt.Client("127.0.0.1", broker) as client:
        await client.subscribe("spBv1.0/#", qos=1)
        yield client


async def _messages(client: aiomqtt.Client, count: int) -> list[tuple[str, Any]]:
    found = []
    async with asyncio.timeout(5):
        async for message in client.messages:
            if "/STATE/" in str(message.topic):
                continue
            found.append((str(message.topic), _decode(bytes(message.payload))))  # type: ignore[arg-type]
            if len(found) == count:
                return found
    return found


class Node:
    def __init__(self, engine: Engine, broker: int, **options: Any) -> None:
        self.client = SparkplugClient(engine, MqttSettings(host="127.0.0.1", port=broker), "plant", "edge1", **options)
        self.task: asyncio.Task[None] | None = None

    async def __aenter__(self) -> SparkplugClient:
        self.task = asyncio.create_task(self.client.start())
        return self.client

    async def __aexit__(self, *_: object) -> None:
        assert self.task is not None
        self.task.cancel()
        await asyncio.gather(self.task, return_exceptions=True)


def _metrics(payload: Any) -> dict[str, Any]:
    return {metric.name: metric for metric in payload.metrics}


async def test_births_carry_bdseq_aliases_datatypes_and_values(
    tmp_path: Path, broker: int, host: aiomqtt.Client
) -> None:
    async with Node(_engine(tmp_path), broker):
        (node_topic, nbirth), (device_topic, dbirth) = await _messages(host, 2)
    assert node_topic == "spBv1.0/plant/NBIRTH/edge1" and nbirth.seq == 0
    node = _metrics(nbirth)
    assert node["bdSeq"].long_value == 0 and node["Node Control/Rebirth"].boolean_value is False
    assert device_topic == "spBv1.0/plant/DBIRTH/edge1/pump_01" and dbirth.seq == 1
    metrics = _metrics(dbirth)
    assert (metrics["pressure"].datatype, metrics["pressure"].double_value) == (10, 6.0)
    assert metrics["starts"].datatype == 4 and metrics["starts"].long_value == 2**64 - 3
    assert metrics["controls/sp"].double_value == 6.0 and metrics["alarms/high/active"].datatype == 11
    assert len({metric.alias for metric in dbirth.metrics}) == 4


async def test_ddata_reports_only_changes_by_alias(tmp_path: Path, broker: int, host: aiomqtt.Client) -> None:
    engine = _engine(tmp_path)
    async with Node(engine, broker) as node:
        births = await _messages(host, 2)
        aliases = {metric.name: metric.alias for metric in births[1][1].metrics}
        engine.tick()
        engine.devices["pump_01"].apply_target("pressure", 9.0)
        engine.tick()
        [(data_topic, ddata)] = await _messages(host, 1)
    assert data_topic == "spBv1.0/plant/DDATA/edge1/pump_01" and ddata.seq == 2
    changed = {metric.alias: metric for metric in ddata.metrics}
    assert set(changed) == {aliases["pressure"], aliases["controls/sp"], aliases["alarms/high/active"]}
    assert all(not metric.name for metric in ddata.metrics)
    assert changed[aliases["pressure"]].double_value == 9.0
    assert node.seq == 3


async def test_dcmd_applies_a_control_by_name_or_alias(tmp_path: Path, broker: int, host: aiomqtt.Client) -> None:
    engine = _engine(tmp_path)
    async with Node(engine, broker):
        births = await _messages(host, 2)
        alias = {metric.name: metric.alias for metric in births[1][1].metrics}["controls/sp"]
        for metric_name, metric_alias, value in (("controls/sp", None, 7.5), (None, alias, 3.25)):
            command = Payload(timestamp=1)
            metric = command.metrics.add(datatype=10, double_value=value)
            if metric_name:
                metric.name = metric_name
            else:
                metric.alias = metric_alias
            await host.publish("spBv1.0/plant/DCMD/edge1/pump_01", command.SerializeToString(), qos=1)
            for _ in range(100):
                if engine.devices["pump_01"].state["pressure"] == value:
                    break
                await asyncio.sleep(0.02)
            assert engine.devices["pump_01"].state["pressure"] == value


async def test_rebirth_on_ncmd(tmp_path: Path, broker: int, host: aiomqtt.Client) -> None:
    async with Node(_engine(tmp_path), broker):
        await _messages(host, 2)
        command = Payload(timestamp=1)
        command.metrics.add(name="Node Control/Rebirth", datatype=11, boolean_value=True)
        await host.publish("spBv1.0/plant/NCMD/edge1", command.SerializeToString(), qos=1)
        topics = [(name, payload.seq) for name, payload in await _messages(host, 3)]
    assert topics[1:] == [("spBv1.0/plant/NBIRTH/edge1", 0), ("spBv1.0/plant/DBIRTH/edge1/pump_01", 1)]


async def test_births_wait_for_the_primary_host_state(tmp_path: Path, broker: int, host: aiomqtt.Client) -> None:
    async with Node(_engine(tmp_path), broker, primary_host="scada"):
        with pytest.raises(TimeoutError):
            async with asyncio.timeout(0.8):
                await _messages(host, 1)
        await host.publish("spBv1.0/STATE/scada", json.dumps({"online": True, "timestamp": 1}), qos=1, retain=True)
        found = [name for name, _ in await _messages(host, 2)]
    assert found == ["spBv1.0/plant/NBIRTH/edge1", "spBv1.0/plant/DBIRTH/edge1/pump_01"]


def test_aliases_are_pinned_in_the_lockfile(tmp_path: Path) -> None:
    (tmp_path / "devices").mkdir()
    (tmp_path / "devices" / "pump.yaml").write_text(DEVICE)
    (tmp_path / "dkoi.yaml").write_text("schema: dkoi.project/v1\nname: p\n")

    def aliases() -> dict[str, int]:
        engine = Engine()
        engine.load_path(tmp_path)
        client = SparkplugClient(engine, MqttSettings(host="unused"), "g", "e")
        client._save_aliases()
        return client.aliases

    before = aliases()
    grown = DEVICE.replace(
        "telemetry:\n", "telemetry:\n  aaa:\n    type: float\n    generator: constant\n    value: 1\n"
    )
    (tmp_path / "devices" / "pump.yaml").write_text(grown)
    after = aliases()
    assert {key: after[key] for key in before} == before
    assert after["pump_01/aaa"] == max(before.values()) + 1


def test_ndeath_is_the_will_with_the_births_bdseq(tmp_path: Path, broker: int) -> None:
    (tmp_path / "devices").mkdir()
    (tmp_path / "devices" / "pump.yaml").write_text(DEVICE)
    (tmp_path / "dkoi.yaml").write_text(
        "schema: dkoi.project/v1\nname: p\ntransports:\n  rest:\n    enabled: false\n  websocket:\n    enabled: false\n"
        f"  sparkplug:\n    enabled: true\n    url: mqtt://127.0.0.1:{broker}\n    group_id: plant\n    edge_node_id: edge1\n"
    )

    async def run() -> tuple[Any, Any]:
        async with aiomqtt.Client("127.0.0.1", broker) as client:
            await client.subscribe("spBv1.0/plant/+/edge1", qos=1)
            serve = subprocess.Popen(
                [sys.executable, "-c", "from dkoi.shell.cli import entrypoint; entrypoint()", "serve", str(tmp_path)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=os.environ,
            )  # fmt: skip
            try:
                birth = None
                async with asyncio.timeout(20):
                    async for message in client.messages:
                        if str(message.topic).endswith("NBIRTH/edge1"):
                            birth = _decode(bytes(message.payload))  # type: ignore[arg-type]
                            break
            finally:
                serve.send_signal(signal.SIGKILL)
                serve.wait(timeout=10)
            async with asyncio.timeout(10):
                async for message in client.messages:
                    if str(message.topic).endswith("NDEATH/edge1"):
                        return birth, _decode(bytes(message.payload))  # type: ignore[arg-type]
        raise AssertionError("no NDEATH")

    birth, death = asyncio.run(run())
    assert _metrics(death)["bdSeq"].long_value == _metrics(birth)["bdSeq"].long_value


class _Message:
    def __init__(self, topic: str, payload: bytes) -> None:
        self.topic = topic
        self.payload = payload


class _FakeClient:
    """An MQTT client with no broker. Its publish yields to the event loop once, as aiomqtt's QoS 0 publish does."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, Any]] = []
        self.inbox: asyncio.Queue[_Message | None] = asyncio.Queue()
        self.alive = True

    async def __aenter__(self) -> "_FakeClient":
        return self

    async def __aexit__(self, *_: object) -> None:
        return None

    async def subscribe(self, *_: object, **__: object) -> None:
        return None

    async def publish(self, topic: str, payload: bytes, **_: object) -> None:
        if not self.alive:
            raise aiomqtt.MqttCodeError(4, "Could not publish message")
        self.sent.append((topic, _decode(payload)))
        await asyncio.sleep(0)

    @property
    def messages(self) -> AsyncIterator[_Message]:
        return self._messages()

    async def _messages(self) -> AsyncIterator[_Message]:
        while True:
            item = await self.inbox.get()
            if item is None:
                raise aiomqtt.MqttError("Disconnected during message iteration")
            yield item

    def drop(self) -> None:
        self.alive = False
        self.inbox.put_nowait(None)


class _FakeSettings:
    def __init__(self) -> None:
        self.fake = _FakeClient()

    def client(self, **_: object) -> _FakeClient:
        return self.fake


def _fake_node(engine: Engine, **options: Any) -> tuple[SparkplugClient, _FakeClient]:
    settings = _FakeSettings()
    node = SparkplugClient(engine, settings, "plant", "edge1", **options)  # type: ignore[arg-type]
    return node, settings.fake


async def _until(check: Any) -> None:
    async with asyncio.timeout(2):
        while not check():
            await asyncio.sleep(0.01)


def _kinds(fake: _FakeClient) -> list[str]:
    return [name.split("/")[2] for name, _ in fake.sent]


async def test_no_device_data_goes_out_between_a_rebirth_and_its_device_birth(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    node, fake = _fake_node(engine)
    task = asyncio.create_task(node.start())
    await _until(lambda: engine.bus.stats("sparkplug").connected)
    fake.sent.clear()
    rebirth = Payload(timestamp=1)
    rebirth.metrics.add(name="Node Control/Rebirth", datatype=11, boolean_value=True)
    # the rebirth command and a changed value arrive in the same loop pass
    fake.inbox.put_nowait(_Message("spBv1.0/plant/NCMD/edge1", rebirth.SerializeToString()))
    engine.devices["pump_01"].apply_target("pressure", 9.0)

    engine.tick()
    await _until(lambda: "DBIRTH" in _kinds(fake))
    await asyncio.sleep(0.05)
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)

    kinds = _kinds(fake)
    after_birth = kinds[kinds.index("NBIRTH") + 1 :]
    assert after_birth[0] == "DBIRTH"
    seqs = [payload.seq for name, payload in fake.sent if "DEATH" not in name]
    assert seqs[seqs.index(0) :] == list(range(len(seqs) - seqs.index(0)))


async def test_a_dropped_connection_ends_the_session_even_when_no_value_changes(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    node, fake = _fake_node(engine)
    task = asyncio.create_task(node.start())
    await _until(lambda: engine.bus.stats("sparkplug").connected)

    fake.drop()
    with pytest.raises(aiomqtt.MqttError):
        async with asyncio.timeout(2):
            await task

    assert engine.bus.stats("sparkplug").connected is False


async def test_a_state_message_that_is_not_a_json_object_is_ignored(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    node, fake = _fake_node(engine, primary_host="scada")
    task = asyncio.create_task(node.start())
    fake.inbox.put_nowait(_Message("spBv1.0/STATE/scada", b"[1]"))
    fake.inbox.put_nowait(_Message("spBv1.0/STATE/scada", json.dumps({"online": True}).encode()))

    try:
        await _until(lambda: engine.bus.stats("sparkplug").connected)
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    assert _kinds(fake)[:2] == ["NBIRTH", "DBIRTH"]


async def test_a_planned_stop_publishes_ndeath_with_the_births_bdseq(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    node, fake = _fake_node(engine)
    task = asyncio.create_task(node.start())
    await _until(lambda: engine.bus.stats("sparkplug").connected)

    task.cancel()
    await asyncio.gather(task, return_exceptions=True)

    (birth_topic, birth), (death_topic, death) = fake.sent[0], fake.sent[-1]
    assert birth_topic == "spBv1.0/plant/NBIRTH/edge1"
    assert death_topic == "spBv1.0/plant/NDEATH/edge1"
    assert _metrics(death)["bdSeq"].long_value == _metrics(birth)["bdSeq"].long_value


@pytest.mark.parametrize("payload", [b"\x10\x05", b"\x12\x03\x65\x00\x00"])
def test_a_malformed_command_payload_is_refused_as_invalid(payload: bytes) -> None:
    from dkoi.core.sparkplug import decode_payload

    with pytest.raises(ValueError) as raised:
        decode_payload(payload)

    assert "malformed" in str(raised.value)
