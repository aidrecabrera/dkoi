import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from dkoi.core.bus import TransportStats

logger = logging.getLogger("dkoi.transports")


@dataclass(frozen=True)
class TransportDocs:
    name: str
    transport: str
    details: dict[str, Any] = field(default_factory=dict)


class TransportAdapter(Protocol):
    name: str

    async def start(self) -> None: ...
    async def stop(self) -> None: ...
    def docs(self) -> TransportDocs: ...


class AdapterManager:
    """Run the transports and keep them running.

    An adapter whose start() raises or returns is logged and started again after a backoff that
    doubles from 0.5 s to at most 5 s, so a broker that comes up late still receives telemetry.
    """

    def __init__(self, stats: Callable[[str], TransportStats] | None = None, *, max_backoff: float = 5.0) -> None:
        self._adapters: list[TransportAdapter] = []
        self._tasks: list[asyncio.Task[None]] = []
        self._stats = stats or (lambda name: TransportStats(name))
        self._max_backoff = max_backoff

    @property
    def adapters(self) -> tuple[TransportAdapter, ...]:
        return tuple(self._adapters)

    def add(self, adapter: TransportAdapter) -> None:
        self._adapters.append(adapter)

    def docs(self) -> list[TransportDocs]:
        return [adapter.docs() for adapter in self._adapters]

    def start(self) -> None:
        if self._tasks:
            return
        self._tasks = [
            asyncio.create_task(self._supervise(adapter), name=f"dkoi-adapter-{adapter.name}")
            for adapter in self._adapters
        ]

    async def _supervise(self, adapter: TransportAdapter) -> None:
        stats = self._stats(adapter.name)
        backoff = 0.5
        connects = getattr(adapter, "connects", False)
        while True:
            if connects:
                stats.connected = False
            try:
                await adapter.start()
                message = "stopped"
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                message = str(exc) or type(exc).__name__
            stats.connected = False
            stats.error(message)
            logger.error("%s: %s; retrying in %.1f s", adapter.name, message, backoff)
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, self._max_backoff)

    async def wait_connected(self, timeout: float) -> list[str]:
        """Wait until every connecting transport is up; return 'name: last error' for each that is not."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while True:
            down = [
                a.name for a in self._adapters if getattr(a, "connects", False) and not self._stats(a.name).connected
            ]
            if not down or loop.time() >= deadline:
                return [f"{name}: {self._stats(name).last_error or 'not connected'}" for name in down]
            await asyncio.sleep(0.1)

    async def stop(self) -> None:
        for task in self._tasks:
            task.cancel()
        # stop the adapters while their tasks wind down, not after: a cancelled task can wait
        # for something that only its adapter's stop() ends, such as a connected Modbus client
        stopping = [adapter.stop() for adapter in self._adapters]
        await asyncio.gather(*self._tasks, *stopping, return_exceptions=True)
        self._tasks = []
