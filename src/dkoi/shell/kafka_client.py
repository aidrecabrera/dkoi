import asyncio
import json
import logging
from typing import Any

from aiokafka import AIOKafkaConsumer, AIOKafkaProducer

from dkoi.core.adapters import TransportDocs
from dkoi.core.engine import Engine
from dkoi.core.asyncapi import component_name
from dkoi.core.kafka import SHARED, build_kafka_topic_map
from dkoi.serializers import serialize

logger = logging.getLogger("dkoi.kafka")


class KafkaAdapter:
    name = "kafka"
    connects = True

    def __init__(
        self,
        engine: Engine,
        bootstrap: str,
        *,
        topic_prefix: str = "dkoi",
        fmt: str = "json",
        security: dict[str, Any] | None = None,
    ) -> None:
        """security holds aiokafka connection options, such as security_protocol, sasl_mechanism,
        sasl_plain_username, sasl_plain_password and ssl_context."""
        self.engine = engine
        self.bootstrap = bootstrap
        self.fmt = fmt
        self.security = security or {}
        self._numbers: dict[str, dict[str, int]] | None = None
        self.topics = build_kafka_topic_map(engine, topic_prefix=topic_prefix, payload_format=fmt)
        self.control_devices = {topic.name: topic.device for topic in self.topics if topic.direction == "consume"}
        self.ready = asyncio.Event()

    def docs(self) -> TransportDocs:
        return TransportDocs(
            name=self.name,
            transport="kafka",
            details={"bootstrap": self.bootstrap, "format": self.fmt, "topics": len(self.topics)},
        )

    async def start(self) -> None:
        producer = AIOKafkaProducer(bootstrap_servers=self.bootstrap, **self.security)
        consumer = (
            AIOKafkaConsumer(
                *self.control_devices, bootstrap_servers=self.bootstrap, auto_offset_reset="latest", **self.security
            )
            if self.control_devices
            else None
        )
        await producer.start()
        stats = self.engine.bus.stats(self.name)
        try:
            if consumer:
                await consumer.start()
            self.ready.set()
            stats.connected = True
            await asyncio.gather(self._publish(producer), self._consume(consumer))
        finally:
            await producer.stop()
            if consumer:
                await consumer.stop()

    async def stop(self) -> None:
        self.ready.clear()

    async def _publish(self, producer: AIOKafkaProducer) -> None:
        subscription = self.engine.bus.subscribe(self.name)
        try:
            while True:
                event = await subscription.get()
                for topic in self.topics:
                    if topic.direction != "publish":
                        continue
                    devices = sorted(event.samples) if topic.device == SHARED else [topic.device]
                    for device_id in devices:
                        if device_id not in event.samples:
                            continue
                        payload: dict[str, Any] = event.payload(device_id)
                        await producer.send(
                            topic.name,
                            self.encode(device_id, payload),
                            key=device_id.encode(),
                            headers=self.headers(device_id, event.seq),
                        )
                        subscription.stats.messages += 1
        finally:
            subscription.close()

    async def _consume(self, consumer: AIOKafkaConsumer | None) -> None:
        if consumer is None:
            return
        async for record in consumer:
            self.apply_control_record(record.topic, record.value or b"", record.key)

    def encode(self, device_id: str, payload: dict[str, Any]) -> bytes:
        if self.fmt == "protobuf-typed":
            from dkoi.core.protobuf_typed import encode_typed, field_numbers

            if self._numbers is None:
                self._numbers = field_numbers(self.engine)
            return encode_typed(self.engine, device_id, payload, self._numbers)
        return serialize(payload, self.fmt)

    def headers(self, device_id: str, seq: int) -> list[tuple[str, bytes]]:
        """The device, the tick and the payload schema of each record."""
        return [
            ("dkoi-device", device_id.encode()),
            ("dkoi-seq", str(seq).encode()),
            ("dkoi-schema", f"{component_name(device_id)}TelemetryPayload".encode()),
        ]

    def apply_control_record(self, topic: str, value: bytes, key: bytes | None = None) -> None:
        """Apply one control record; log and skip a record that is malformed or that the control rejects.

        On the shared controls topic, the record key or a device field of the body names the device."""
        try:
            body = json.loads(value)
            device_id = self.control_devices.get(topic, "")
            if device_id == SHARED:
                device_id = (key or b"").decode() or (body.get("device", "") if isinstance(body, dict) else "")
            device = self.engine.devices.get(device_id)
            if device is not None and isinstance(body, dict):
                device.apply_control(str(body["control"]), body.get("value"))
        except (ValueError, TypeError, KeyError) as exc:
            logger.warning("rejected control record on %s: %s", topic, exc)
