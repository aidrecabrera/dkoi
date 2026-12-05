import asyncio
import json
import shutil
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("aiokafka")

from dkoi.core.engine import Engine  # noqa: E402
from dkoi.core.kafka import build_kafka_topic_map  # noqa: E402
from dkoi.core.schema import KafkaTransportConfig  # noqa: E402
from dkoi.shell.transports import kafka_security  # noqa: E402
from dkoi.shell.kafka_client import KafkaAdapter  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def _engine(tmp_path: Path, strategy: str, scale: int = 1) -> Engine:
    shutil.copytree(ROOT / "schemas", tmp_path / "devices", ignore=shutil.ignore_patterns("*.md"))
    (tmp_path / "dkoi.yaml").write_text(
        f"schema: dkoi.project/v1\nname: p\nruntime:\n  scale: {scale}\n"
        f"transports:\n  kafka:\n    topic_strategy: {strategy}\n  modbus:\n    lock: false\n"
    )
    engine = Engine()
    engine.load_path(tmp_path)
    return engine


def test_the_shared_strategy_lists_two_topics_at_scale_1000(tmp_path: Path) -> None:
    engine = _engine(tmp_path, "shared", scale=1000)
    assert [(t.name, t.direction) for t in build_kafka_topic_map(engine)] == [
        ("dkoi.telemetry", "publish"),
        ("dkoi.controls", "consume"),
    ]


def test_per_device_stays_the_default(tmp_path: Path) -> None:
    assert len(build_kafka_topic_map(_engine(tmp_path, "per_device"))) == 12


class _Producer:
    def __init__(self) -> None:
        self.records: list[tuple[str, bytes | None, list[tuple[str, bytes]]]] = []

    async def send(self, topic: str, _value: bytes, key: bytes | None = None, headers: Any = None) -> None:
        self.records.append((topic, key, headers))


def test_records_are_keyed_by_device_and_carry_headers(tmp_path: Path) -> None:
    engine = _engine(tmp_path, "shared")
    adapter = KafkaAdapter(engine, "unused:9092")
    producer = _Producer()
    engine.tick()

    async def publish_one_tick() -> None:
        task = asyncio.create_task(adapter._publish(producer))  # type: ignore[arg-type]
        await asyncio.sleep(0.05)
        engine.tick()
        await asyncio.sleep(0.05)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    asyncio.run(publish_one_tick())
    assert {topic for topic, _, _ in producer.records} == {"dkoi.telemetry"}
    assert {key for _, key, _ in producer.records} == {device.encode() for device in engine.devices}
    _, key, headers = producer.records[0]
    assert dict(headers)["dkoi-device"] == key and dict(headers)["dkoi-seq"] == b"2"


def test_a_shared_control_record_names_its_device_by_key(tmp_path: Path) -> None:
    engine = _engine(tmp_path, "shared")
    adapter = KafkaAdapter(engine, "unused:9092")
    device = next(d for d in engine.devices.values() if d.controls)
    control, config = next(iter(device.controls.items()))
    value = config.allowed[0] if config.allowed else (config.min if config.min is not None else 1)
    adapter.apply_control_record(
        "dkoi.controls", json.dumps({"control": control, "value": value}).encode(), device.id.encode()
    )
    assert device.control_values[control] == value


def test_sasl_and_tls_reach_the_client_options(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DKOI_KAFKA_USERNAME", "dkoi")
    monkeypatch.setenv("DKOI_KAFKA_PASSWORD", "pw")
    settings = KafkaTransportConfig(security_protocol="SASL_SSL", sasl_mechanism="SCRAM-SHA-256")
    options = kafka_security(settings, tmp_path)
    assert (options["sasl_plain_username"], options["sasl_plain_password"], options["sasl_mechanism"]) == (
        "dkoi",
        "pw",
        "SCRAM-SHA-256",
    )
    assert options["ssl_context"].verify_mode.name == "CERT_REQUIRED"
