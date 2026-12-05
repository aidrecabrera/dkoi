from pathlib import Path

from dkoi.core.engine import Engine
from dkoi.core.kafka import build_kafka_topic_map, render_kafka_topic_map


def test_build_kafka_topic_map_includes_telemetry_and_control_topics(tmp_path: Path) -> None:
    (tmp_path / "pump.yaml").write_text(
        """
id: pump_01
interval: 1.0
telemetry:
  pressure:
    type: float
    generator: constant
    value: 4.0
  status:
    type: string
    generator: constant
    value: RUNNING
controls:
  set_pressure:
    type: float
    target: pressure.current
metadata: {}
"""
    )
    engine = Engine()
    engine.load_schemas(tmp_path)

    topics = build_kafka_topic_map(engine, topic_prefix="plant.sim", payload_format="msgpack")

    assert [(topic.name, topic.direction) for topic in topics] == [
        ("plant.sim.pump_01.telemetry", "publish"),
        ("plant.sim.pump_01.controls", "consume"),
    ]
    assert topics[0].fields == ["pressure", "status"]
    assert topics[0].payload_format == "msgpack"
    assert topics[1].controls == ["set_pressure"]


def test_render_kafka_topic_map_returns_jsonable_dicts(tmp_path: Path) -> None:
    (tmp_path / "sensor.yaml").write_text(
        """
id: sensor
interval: 1.0
telemetry:
  temp:
    type: float
    generator: constant
    value: 10.0
controls: {}
metadata: {}
"""
    )
    engine = Engine()
    engine.load_schemas(tmp_path)

    rendered = render_kafka_topic_map(build_kafka_topic_map(engine))

    assert rendered == [
        {
            "name": "dkoi.sensor.telemetry",
            "direction": "publish",
            "key": "sensor",
            "payload_format": "json",
            "device": "sensor",
            "fields": ["temp"],
            "controls": [],
        }
    ]
