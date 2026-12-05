from pathlib import Path

import pytest

from dkoi.core.engine import Engine
from dkoi.shell.influx_writer import InfluxWriter

SCHEMA = """\
schema: dkoi.device/v1
id: pump
interval: 1s
telemetry:
  speed:
    type: float
    generator: target_walk
    min: 0
    max: 100
    speed: 1
    initial: 10
controls:
  set_speed:
    type: float
    target: speed.target
    max: 100
"""


@pytest.fixture
def engine(tmp_path: Path) -> Engine:
    (tmp_path / "pump.yaml").write_text(SCHEMA)
    engine = Engine()
    engine.load_path(tmp_path)
    return engine


def test_influx_writer_posts_line_protocol_with_the_token(engine: Engine) -> None:
    sent: list[tuple[str, bytes, dict[str, str]]] = []
    writer = InfluxWriter(
        engine, "http://db/api/v2/write?bucket=b", token="t", poster=lambda u, b, h, _: sent.append((u, b, h))
    )

    writer.write_once()

    url, body, headers = sent[0]
    assert url == "http://db/api/v2/write?bucket=b"
    assert body.startswith(b"dkoi_telemetry,device=pump speed=10.0 ")
    assert headers["Authorization"] == "Token t"


def test_kafka_control_records_apply_and_bad_records_are_dropped(engine: Engine) -> None:
    pytest.importorskip("aiokafka")
    from dkoi.shell.kafka_client import KafkaAdapter

    adapter = KafkaAdapter(engine, "localhost:9092")
    assert [topic.name for topic in adapter.topics] == ["dkoi.pump.telemetry", "dkoi.pump.controls"]

    for bad in (b"not json", b"[1]", b'{"value": 5}', b'{"control": "set_speed", "value": 500}'):
        adapter.apply_control_record("dkoi.pump.controls", bad)
    adapter.apply_control_record("dkoi.pump.controls", b'{"control": "set_speed", "value": 42}')

    assert engine.devices["pump"].telemetry_generators["speed"].target == 42.0  # type: ignore[attr-defined]
