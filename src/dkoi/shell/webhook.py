import asyncio
import json
import logging
from collections.abc import Callable, Mapping
from typing import Any
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request, urlopen

from dkoi.core.adapters import TransportDocs
from dkoi.core.bus import TickEvent
from dkoi.core.engine import Engine

logger = logging.getLogger("dkoi.webhook")

WebhookPoster = Callable[[str, bytes, dict[str, str], float], None]


class WebhookOutputAdapter:
    name = "webhook"

    def __init__(
        self,
        engine: Engine,
        url: str,
        *,
        include_metadata: bool = False,
        headers: Mapping[str, str] | None = None,
        timeout: float = 5.0,
        poster: WebhookPoster | None = None,
    ) -> None:
        self.engine = engine
        self.url = url
        self.include_metadata = include_metadata
        self.headers = dict(headers or {})
        self.timeout = timeout
        self.poster = poster or _post_json
        self.last_error: str | None = None

    async def run_loop(self) -> None:
        subscription = self.engine.bus.subscribe(self.name)
        stats = subscription.stats
        try:
            while True:
                event = await subscription.get()
                try:
                    await asyncio.to_thread(self.send_event, event)
                    self.last_error = None
                    stats.connected = True
                except Exception as exc:
                    self.last_error = str(exc)
                    stats.connected = False
                    stats.error(str(exc))
                    logger.warning("webhook POST to %s failed: %s", self.url, exc)
        finally:
            subscription.close()

    def send_event(self, event: TickEvent) -> None:
        """POST one message for each device that publishes at this tick, up to 16 at a time;
        the next tick waits for them all, so each device's messages stay in order."""
        bodies = {
            device_id: self._payload(device_id)
            | {
                "ts": event.device_ts(device_id),
                "seq": event.seq,
                "telemetry": sample.values,
                "alarms": sample.alarms,
            }
            for device_id, sample in sorted(event.samples.items())
        }
        with ThreadPoolExecutor(max_workers=min(16, max(1, len(bodies)))) as pool:
            for _ in pool.map(lambda item: self._post(*item), bodies.items()):
                self.engine.bus.stats(self.name).messages += 1

    def _post(self, device_id: str, body: dict[str, Any]) -> None:
        headers = {"Content-Type": "application/json", "User-Agent": "dkoi/1.0", **self.headers}
        payload = json.dumps(body, separators=(",", ":"), default=str).encode()
        self.poster(self.url, payload, {**headers, "X-Dkoi-Device": device_id}, self.timeout)

    async def start(self) -> None:
        await self.run_loop()

    async def stop(self) -> None:
        return None

    def docs(self) -> TransportDocs:
        return TransportDocs(
            name=self.name,
            transport="webhook",
            details={
                "url": self.url,
                "include_metadata": self.include_metadata,
                "timeout": self.timeout,
                "headers": sorted(self.headers),
            },
        )

    def send_once(self) -> None:
        for device in sorted(self.engine.devices.values(), key=lambda item: item.id):
            self._post(device.id, self._payload(device.id))

    def _payload(self, device_id: str) -> dict[str, Any]:
        device = self.engine.devices[device_id]
        payload: dict[str, Any] = {
            "ts": device.last_tick_time,
            "seq": self.engine.tick_count,
            "device": device.id,
            "telemetry": device.state,
            "alarms": device.alarm_state,
        }
        if device.site:
            payload["site"] = device.site
        if device.area:
            payload["area"] = device.area
        if device.line:
            payload["line"] = device.line
        if self.include_metadata:
            payload["metadata"] = device.metadata
        return payload


def _post_json(url: str, payload: bytes, headers: dict[str, str], timeout: float) -> None:
    request = Request(url, data=payload, headers=headers, method="POST")
    with urlopen(request, timeout=timeout) as response:
        response.read()
