"""Protocol and signal faults on the scenario timeline. The tick is 0.1 s."""

import asyncio
import json
import struct
import time
from pathlib import Path
from typing import Any

from dkoi.core.engine import Engine
from dkoi.shell.modbus_server import ModbusServer
from dkoi.shell.mqtt_client import MqttClient, MqttSettings

DEVICE = """\
schema: dkoi.device/v1
id: pump
interval: 0.1s
telemetry:
  level:
    type: float
    generator: counter
    start: 0
    step: 10  # per second, so 1 per tick
  noisy:
    type: float
    generator: constant
    value: 5
"""


def _engine(tmp_path: Path, fault: str, seed: int = 1) -> Engine:
    (tmp_path / "devices").mkdir(parents=True, exist_ok=True)
    (tmp_path / "scenarios").mkdir(exist_ok=True)
    (tmp_path / "devices" / "pump.yaml").write_text(DEVICE)
    (tmp_path / "scenarios" / "s.yaml").write_text(
        f"schema: dkoi.scenario/v1\nname: s\ntimeline:\n  - at: 10s\n    fault: {fault}\n"
    )
    (tmp_path / "dkoi.yaml").write_text(f"schema: dkoi.project/v1\nname: p\nruntime:\n  tick: 0.1s\n  seed: {seed}\n")
    engine = Engine()
    engine.load_path(tmp_path)
    engine.activate_scenario("s")
    return engine


def test_a_modbus_exception_answers_its_code_for_seq_101_to_150(tmp_path: Path) -> None:
    engine = _engine(tmp_path, "{device: pump, kind: modbus_exception, code: 4, duration: 5s}")
    server = ModbusServer(engine)
    answers = {}
    for _ in range(160):
        engine.tick()
        answers[engine.tick_count] = server.handle(struct.pack(">BHH", 4, 0, 2))
    failed = sorted(seq for seq, reply in answers.items() if reply == bytes([0x84, 4]))
    assert failed == list(range(101, 151))
    assert answers[151] is not None and answers[151][0] == 4


def test_no_response_and_delay(tmp_path: Path) -> None:
    silent = _engine(tmp_path / "a", "{device: pump, kind: modbus_no_response, duration: 1s}")
    for _ in range(101):
        silent.tick()
    assert ModbusServer(silent).handle(struct.pack(">BHH", 4, 0, 2)) is None

    slow = _engine(tmp_path / "b", "{device: pump, kind: modbus_delay, delay: 300ms, duration: 1s}")
    for _ in range(101):
        slow.tick()

    async def timed_read() -> float:
        server = ModbusServer(slow, "127.0.0.1", 0)
        task = asyncio.create_task(server.start())
        while server._server is None or not server._server.sockets:
            await asyncio.sleep(0.01)
        reader, writer = await asyncio.open_connection("127.0.0.1", server._server.sockets[0].getsockname()[1])
        started = time.perf_counter()
        writer.write(struct.pack(">HHHBBHH", 1, 0, 6, 1, 4, 0, 2))
        await reader.readexactly(13)
        elapsed = time.perf_counter() - started
        writer.close()
        task.cancel()
        await server.stop()
        return elapsed

    assert asyncio.run(timed_read()) >= 0.3


def test_stuck_holds_the_value_across_its_window(tmp_path: Path) -> None:
    engine = _engine(tmp_path, "{device: pump, kind: stuck, field: level, duration: 2s}")
    seen = {}
    for _ in range(125):
        engine.tick()
        seen[engine.tick_count] = engine.devices["pump"].state["level"]
    assert {seen[seq] for seq in range(101, 121)} == {seen[100]}
    assert seen[121] == 121


def test_drift_and_quantize(tmp_path: Path) -> None:
    drift = _engine(tmp_path / "d", "{device: pump, kind: drift, field: noisy, rate: 2, duration: 5s}")
    for _ in range(110):
        drift.tick()
    assert drift.devices["pump"].state["noisy"] == 5 + 2 * 1.0
    quantized = _engine(tmp_path / "q", "{device: pump, kind: quantize, field: level, step: 7, duration: 5s}")
    for _ in range(103):
        quantized.tick()
    assert quantized.devices["pump"].state["level"] == 105


def test_a_lost_device_holds_still_under_a_signal_fault(tmp_path: Path) -> None:
    engine = _engine(tmp_path, "{device: pump, kind: drift, field: noisy, rate: 2, duration: 5s}")
    (tmp_path / "scenarios" / "s.yaml").write_text(
        "schema: dkoi.scenario/v1\nname: s\ntimeline:\n  - at: 10s\n"
        "    fault: {device: pump, kind: drift, field: noisy, rate: 2, duration: 5s}\n"
        "    dropout: {device: pump, duration: 2s}\n"
    )
    engine.load_path(tmp_path)
    engine.activate_scenario("s")

    for _ in range(115):
        engine.tick()

    assert engine.is_offline("pump")
    assert engine.devices["pump"].state["noisy"] == 5


def _noise(tmp_path: Path, seed: int) -> list[float]:
    engine = _engine(tmp_path, "{device: pump, kind: noise_burst, field: noisy, sigma: 0.5, duration: 1s}", seed)
    values = []
    for _ in range(110):
        engine.tick()
        values.append(engine.devices["pump"].state["noisy"])
    return values


def test_a_noise_burst_draws_from_the_seeded_stream(tmp_path: Path) -> None:
    first, again, other = _noise(tmp_path / "a", 1), _noise(tmp_path / "b", 1), _noise(tmp_path / "c", 2)
    assert first == again and first != other
    assert set(first[:100]) == {5} and len(set(first[100:])) == 10


def test_timestamp_skew_shifts_ts_by_exactly_30_s(tmp_path: Path) -> None:
    engine = _engine(tmp_path, "{device: pump, kind: timestamp_skew, skew: 30, duration: 1s}")
    subscription = engine.bus.subscribe("t", maxsize=200)
    for _ in range(102):
        engine.tick()
    events = list(iter(subscription.get_nowait, None))
    by_seq = {event.seq: event for event in events}
    assert by_seq[100].payload("pump")["ts"] == by_seq[100].ts
    assert by_seq[101].payload("pump")["ts"] == by_seq[101].ts + 30
    assert by_seq[101].faults == {"pump": ("timestamp_skew",)}


class _Recorder:
    def __init__(self) -> None:
        self.messages: list[int] = []

    async def publish(self, _topic: str, payload: bytes, **_: Any) -> None:
        self.messages.append(json.loads(payload)["seq"])


def _published(tmp_path: Path, fault: str) -> list[int]:
    """The seq of each MQTT message for ticks 1 to 104, under a fault on seq 101 and 102."""
    engine = _engine(tmp_path, fault)
    adapter = MqttClient(engine, MqttSettings(host="unused"))
    subscription = engine.bus.subscribe("t", maxsize=500)
    recorder = _Recorder()
    for _ in range(104):
        engine.tick()
    for event in iter(subscription.get_nowait, None):
        asyncio.run(adapter._publish_event(recorder, event, subscription))  # type: ignore[arg-type]
    return recorder.messages[99:]


def test_duplicate_sends_each_message_twice(tmp_path: Path) -> None:
    assert _published(tmp_path, "{device: pump, kind: duplicate, duration: 0.2s}") == [
        100,
        101,
        101,
        102,
        102,
        103,
        104,
    ]


def test_out_of_order_holds_messages_back_until_the_next_one(tmp_path: Path) -> None:
    assert _published(tmp_path, "{device: pump, kind: out_of_order, duration: 0.2s}") == [100, 103, 101, 102, 104]


def test_mqtt_disconnect_drops_the_devices_messages(tmp_path: Path) -> None:
    assert _published(tmp_path, "{device: pump, kind: mqtt_disconnect, duration: 0.2s}") == [100, 103, 104]
