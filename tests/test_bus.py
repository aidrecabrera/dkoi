import asyncio
import json
import struct
from pathlib import Path

from fastapi.testclient import TestClient
from typer.testing import CliRunner

from dkoi.core.bus import DeviceSample, TickBus, TickEvent
from dkoi.core.engine import FIXED_EPOCH, Engine
from dkoi.shell.app import create_app
from dkoi.shell.cli import app
from dkoi.shell.file_output import FileOutputAdapter
from dkoi.shell.modbus_server import ModbusServer

runner = CliRunner()


def _device(name: str, interval: str) -> str:
    return f"device: {name}\ninterval: {interval}\ntelemetry:\n  v: {{type: float, generator: counter}}\n"


def _project(tmp_path: Path, tick: str, devices: dict[str, str], scenario: str = "", runtime: str = "") -> Path:
    (tmp_path / "devices").mkdir(parents=True)
    (tmp_path / "scenarios").mkdir()
    for name, interval in devices.items():
        (tmp_path / "devices" / f"{name}.yaml").write_text(_device(name, interval))
    if scenario:
        (tmp_path / "scenarios" / "s.yaml").write_text(scenario)
    (tmp_path / "dkoi.yaml").write_text(
        f"schema: dkoi.project/v1\nname: p\nruntime:\n  tick: {tick}\n  seed: 1\n{runtime}"
        "devices:\n  path: ./devices\nscenarios:\n  path: ./scenarios\n"
    )
    return tmp_path


def _lines(path: Path) -> list[dict[str, object]]:
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_step_out_writes_one_line_per_device_and_tick_and_repeats(tmp_path: Path) -> None:
    project = _project(tmp_path, "0.1s", {"a": "0.1s", "b": "0.1s"})
    for name in ("one", "two"):
        result = runner.invoke(app, ["step", str(project), "--ticks", "100", "--out", str(tmp_path / f"{name}.jsonl")])
        assert result.exit_code == 0, result.output
    assert (tmp_path / "one.jsonl").read_bytes() == (tmp_path / "two.jsonl").read_bytes()
    rows = _lines(tmp_path / "one.jsonl")
    for device in ("a", "b"):
        assert [row["seq"] for row in rows if row["device"] == device] == list(range(1, 101))
    assert rows[0]["ts"] == FIXED_EPOCH + 0.1


def test_each_device_publishes_once_per_interval(tmp_path: Path) -> None:
    project = _project(tmp_path, "1s", {"fast": "1s", "slow": "5s"})
    runner.invoke(app, ["step", str(project), "--ticks", "100", "--out", str(tmp_path / "out.jsonl")])
    rows = _lines(tmp_path / "out.jsonl")
    assert sum(row["device"] == "fast" for row in rows) == 100
    assert [row["seq"] for row in rows if row["device"] == "slow"] == list(range(5, 101, 5))


def test_every_tick_keeps_the_1_0_publication(tmp_path: Path) -> None:
    project = _project(tmp_path, "1s", {"fast": "1s", "slow": "5s"}, runtime="  publish: every_tick\n")
    runner.invoke(app, ["step", str(project), "--ticks", "10", "--out", str(tmp_path / "out.jsonl")])
    assert sum(row["device"] == "slow" for row in _lines(tmp_path / "out.jsonl")) == 10


DROPOUT = """schema: dkoi.scenario/v1
name: lost
timeline:
  - at: 5s
    dropout:
      device: a
      duration: 10s
      modbus: {mode}
"""


def test_a_dropped_device_publishes_nothing(tmp_path: Path) -> None:
    project = _project(tmp_path, "0.1s", {"a": "0.1s", "b": "0.1s"}, DROPOUT.format(mode="silent"))
    runner.invoke(
        app, ["step", str(project), "--scenario", "lost", "--ticks", "200", "--out", str(tmp_path / "out.jsonl")]
    )
    seqs = [row["seq"] for row in _lines(tmp_path / "out.jsonl") if row["device"] == "a"]
    assert not set(range(50, 150)) & set(seqs)
    assert {49, 150} <= set(seqs)


def test_the_stream_goes_quiet_exactly_while_rest_says_lost(tmp_path: Path) -> None:
    engine = Engine()
    engine.load_path(_project(tmp_path, "0.1s", {"a": "0.1s"}, DROPOUT.format(mode="silent")))
    engine.activate_scenario("lost")
    stream = engine.bus.subscribe("test", maxsize=1)

    observed = []
    for _ in range(200):
        engine.tick()
        observed.append((stream.get_nowait(), engine.is_offline("a")))

    assert all(event is not None for event, _ in observed)
    assert all(("a" in event.samples) is not offline for event, offline in observed if event is not None)


def _engine_in_dropout(tmp_path: Path, mode: str) -> Engine:
    engine = Engine()
    engine.load_path(_project(tmp_path, "0.1s", {"a": "0.1s"}, DROPOUT.format(mode=mode)))
    engine.activate_scenario("lost")
    for _ in range(60):
        engine.tick()
    assert engine.is_offline("a")
    return engine


def test_rest_answers_503_for_a_dropped_device(tmp_path: Path) -> None:
    client = TestClient(create_app(_engine_in_dropout(tmp_path, "silent")))
    assert client.get("/devices/a/telemetry").status_code == 503
    assert client.get("/devices/a/telemetry/v").status_code == 503
    assert client.get("/devices").status_code == 200


def test_modbus_stays_silent_or_answers_gateway_target_failed(tmp_path: Path) -> None:
    silent = ModbusServer(_engine_in_dropout(tmp_path / "s", "silent"), "127.0.0.1", 0)
    assert silent.handle(struct.pack(">BHH", 4, 0, 2)) is None
    gateway = ModbusServer(_engine_in_dropout(tmp_path / "g", "gateway_target_failed"), "127.0.0.1", 0)
    assert gateway.handle(struct.pack(">BHH", 4, 0, 2)) == bytes([0x84, 0x0B])


def test_the_realtime_epoch_follows_the_wall_clock_and_an_explicit_epoch_wins(tmp_path: Path) -> None:
    import time

    realtime = Engine()
    realtime.load_path(_project(tmp_path / "r", "1s", {"a": "1s"}))
    assert abs(realtime.ts - time.time()) < 5
    fixed = Engine()
    fixed.load_path(_project(tmp_path / "f", "1s", {"a": "1s"}, runtime="  epoch: 2030-01-01T00:00:00Z\n"))
    fixed.tick()
    assert fixed.ts == 1893456000.0 + 1


def test_a_slow_subscriber_loses_its_oldest_events_and_counts_them() -> None:
    bus = TickBus()
    subscription = bus.subscribe("slow", maxsize=3)
    for seq in range(1, 6):
        bus.publish(TickEvent(seq, float(seq), float(seq), {"d": DeviceSample("d", {}, {}, frozenset())}))
    assert [subscription.get_nowait().seq for _ in range(3)] == [3, 4, 5]  # type: ignore[union-attr]
    assert bus.stats("slow").dropped == 2


def test_the_file_transport_writes_from_the_bus_without_repeating_lines(tmp_path: Path) -> None:
    engine = Engine()
    engine.load_path(_project(tmp_path, "0.1s", {"a": "0.1s"}))
    out = tmp_path / "file.jsonl"

    async def run() -> None:
        writer = asyncio.create_task(FileOutputAdapter(engine, out).run_loop())
        await asyncio.sleep(0)
        for _ in range(10):
            engine.tick()
            await asyncio.sleep(0)
        await asyncio.sleep(0.01)
        writer.cancel()

    asyncio.run(run())
    assert [row["seq"] for row in _lines(out)] == list(range(1, 11))
