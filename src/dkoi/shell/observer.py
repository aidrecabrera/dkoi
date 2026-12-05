import json
from typing import Any

from dkoi.core.adapters import TransportDocs
from dkoi.core.engine import Engine
from dkoi.shell.mqtt_client import MqttSettings


def _decode(payload: Any) -> Any:
    raw = bytes(payload) if isinstance(payload, bytes | bytearray) else str(payload).encode()
    try:
        return json.loads(raw)
    except ValueError:
        return raw.decode("utf-8", errors="replace")


class MqttObserver:
    name = "mqtt-observe"
    connects = True

    def __init__(self, engine: Engine, settings: MqttSettings) -> None:
        self.engine = engine
        self.settings = settings

    def channels(self) -> dict[str, str]:
        scenario = self.engine.active_scenario
        if scenario is None:
            return {}
        return {name: channel.mqtt["subscribe"] for name, channel in scenario.observe.items() if channel.mqtt}

    def docs(self) -> TransportDocs:
        return TransportDocs(name=self.name, transport="mqtt", details={"subscriptions": self.channels()})

    async def start(self) -> None:
        stats = self.engine.bus.stats(self.name)
        channels = self.channels()
        try:
            async with self.settings.client() as client:
                for topic in channels.values():
                    await client.subscribe(topic, qos=1)
                stats.connected = True
                async for message in client.messages:
                    for name, pattern in channels.items():
                        if message.topic.matches(pattern):
                            self.engine.record_message(name, _decode(message.payload), str(message.topic))
                            stats.messages += 1
        finally:
            stats.connected = False

    async def stop(self) -> None:
        return None
