import asyncio
import json
import time
from pathlib import Path
from typing import Any

from dkoi.shell.mqtt_client import MqttSettings


def _decode(payload: Any) -> Any:
    raw = bytes(payload) if isinstance(payload, bytes | bytearray) else str(payload).encode()
    try:
        return json.loads(raw)
    except ValueError:
        return raw.decode("utf-8", errors="replace")


async def record_mqtt(settings: MqttSettings, topics: list[str], seconds: float, out: Path) -> int:
    """Write each message on the topics to out for the given seconds; return the number of messages."""
    count = 0
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as sink:
        async with settings.client() as client:
            for topic in topics:
                await client.subscribe(topic, qos=1)

            async def drain() -> None:
                nonlocal count
                async for message in client.messages:
                    line = {"t": time.time(), "topic": str(message.topic), "payload": _decode(message.payload)}
                    sink.write(json.dumps(line, sort_keys=True) + "\n")
                    count += 1

            try:
                await asyncio.wait_for(drain(), timeout=seconds)
            except TimeoutError:
                pass
    return count
