import json
from pathlib import Path
from typing import Any

from dkoi.core.adapters import TransportDocs
from dkoi.core.bus import TickEvent
from dkoi.core.engine import Engine


class FileOutputAdapter:
    name = "file"

    def __init__(self, engine: Engine, path: Path, *, include_metadata: bool = False) -> None:
        self.engine = engine
        self.path = path
        self.include_metadata = include_metadata

    async def run_loop(self) -> None:
        subscription = self.engine.bus.subscribe(self.name)
        try:
            while True:
                self.write_event(await subscription.get())
        finally:
            subscription.close()

    def write_event(self, event: TickEvent) -> None:
        if not event.samples:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as output:
            for device_id, sample in event.samples.items():
                payload: dict[str, Any] = {
                    "ts": event.device_ts(device_id),
                    "seq": event.seq,
                    "device": device_id,
                    "telemetry": sample.values,
                }
                if self.include_metadata:
                    payload["metadata"] = self.engine.devices[device_id].metadata
                output.write(json.dumps(payload, separators=(",", ":"), default=str))
                output.write("\n")
                self.engine.bus.stats(self.name).messages += 1

    async def start(self) -> None:
        await self.run_loop()

    async def stop(self) -> None:
        return None

    def docs(self) -> TransportDocs:
        return TransportDocs(
            name=self.name,
            transport="file",
            details={
                "path": str(self.path),
                "format": "jsonl",
                "include_metadata": self.include_metadata,
            },
        )

    def write_once(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as output:
            for device in self.engine.devices.values():
                output.write(json.dumps(self._payload(device.id), separators=(",", ":"), default=str))
                output.write("\n")

    def _payload(self, device_id: str) -> dict[str, Any]:
        device = self.engine.devices[device_id]
        payload: dict[str, Any] = {
            "ts": device.last_tick_time,
            "seq": self.engine.tick_count,
            "device": device.id,
            "telemetry": device.state,
        }
        if self.include_metadata:
            payload["metadata"] = device.metadata
        return payload
