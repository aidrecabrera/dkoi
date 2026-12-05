import asyncio
import logging
from collections.abc import Callable, Collection
from urllib.request import Request, urlopen

from dkoi.core.adapters import TransportDocs
from dkoi.core.engine import Engine
from dkoi.core.influx import render_influx_line_protocol

logger = logging.getLogger("dkoi.influx")

InfluxPoster = Callable[[str, bytes, dict[str, str], float], None]


class InfluxWriter:
    name = "influx"

    def __init__(
        self,
        engine: Engine,
        url: str,
        *,
        token: str | None = None,
        measurement: str = "dkoi_telemetry",
        timeout: float = 5.0,
        poster: InfluxPoster | None = None,
    ) -> None:
        self.engine = engine
        self.url = url
        self.token = token
        self.measurement = measurement
        self.timeout = timeout
        self.poster = poster or _post
        self.last_error: str | None = None

    def docs(self) -> TransportDocs:
        return TransportDocs(
            name=self.name,
            transport="influx",
            details={"url": self.url, "measurement": self.measurement, "token": bool(self.token)},
        )

    async def start(self) -> None:
        subscription = self.engine.bus.subscribe(self.name)
        stats = subscription.stats
        try:
            while True:
                event = await subscription.get()
                try:
                    await asyncio.to_thread(self.write_once, event.samples.keys())
                    self.last_error = None
                    stats.connected = True
                    stats.messages += len(event.samples)
                except Exception as exc:
                    self.last_error = str(exc)
                    stats.connected = False
                    stats.error(str(exc))
                    logger.warning("InfluxDB write to %s failed: %s", self.url, exc)
        finally:
            subscription.close()

    async def stop(self) -> None:
        return None

    def write_once(self, device_ids: Collection[str] | None = None) -> None:
        lines = render_influx_line_protocol(self.engine, measurement=self.measurement, device_ids=device_ids)
        if not lines:
            return
        headers = {"Content-Type": "text/plain; charset=utf-8", "User-Agent": "dkoi/1.0"}
        if self.token:
            headers["Authorization"] = f"Token {self.token}"
        self.poster(self.url, lines.encode(), headers, self.timeout)


def _post(url: str, body: bytes, headers: dict[str, str], timeout: float) -> None:
    with urlopen(Request(url, data=body, headers=headers, method="POST"), timeout=timeout) as response:
        response.read()
