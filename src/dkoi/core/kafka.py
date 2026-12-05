from dataclasses import dataclass
from typing import Literal

from dkoi.core.engine import Engine

KafkaDirection = Literal["publish", "consume"]


@dataclass(frozen=True)
class KafkaTopic:
    name: str
    direction: KafkaDirection
    key: str
    payload_format: str
    device: str
    fields: list[str]
    controls: list[str]


SHARED = "*"


def build_kafka_topic_map(
    engine: Engine,
    *,
    topic_prefix: str = "dkoi",
    payload_format: str = "json",
    strategy: str | None = None,
) -> list[KafkaTopic]:
    normalized_prefix = topic_prefix.strip(".") or "dkoi"
    rows: list[KafkaTopic] = []
    if (strategy or engine.kafka_topic_strategy) == "shared":
        devices = sorted(engine.devices.values(), key=lambda item: item.id)
        rows.append(
            KafkaTopic(
                name=f"{normalized_prefix}.telemetry",
                direction="publish",
                key="device id",
                payload_format=payload_format,
                device=SHARED,
                fields=sorted({name for device in devices for name in device.telemetry}),
                controls=[],
            )
        )
        if any(device.controls for device in devices):
            rows.append(
                KafkaTopic(
                    name=f"{normalized_prefix}.controls",
                    direction="consume",
                    key="device id",
                    payload_format=payload_format,
                    device=SHARED,
                    fields=[],
                    controls=sorted({name for device in devices for name in device.controls}),
                )
            )
        return rows

    for device in sorted(engine.devices.values(), key=lambda item: item.id):
        rows.append(
            KafkaTopic(
                name=f"{normalized_prefix}.{device.id}.telemetry",
                direction="publish",
                key=device.id,
                payload_format=payload_format,
                device=device.id,
                fields=sorted(device.telemetry),
                controls=[],
            )
        )
        if device.controls:
            rows.append(
                KafkaTopic(
                    name=f"{normalized_prefix}.{device.id}.controls",
                    direction="consume",
                    key=device.id,
                    payload_format=payload_format,
                    device=device.id,
                    fields=[],
                    controls=sorted(device.controls),
                )
            )

    return rows


def render_kafka_topic_map(topics: list[KafkaTopic]) -> list[dict[str, str | list[str]]]:
    return [
        {
            "name": topic.name,
            "direction": topic.direction,
            "key": topic.key,
            "payload_format": topic.payload_format,
            "device": topic.device,
            "fields": topic.fields,
            "controls": topic.controls,
        }
        for topic in topics
    ]
