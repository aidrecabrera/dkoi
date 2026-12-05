import asyncio
from collections import deque
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class DeviceSample:
    device_id: str
    values: dict[str, Any]
    alarms: dict[str, dict[str, Any]]
    changed: frozenset[str]


@dataclass(frozen=True)
class TickEvent:
    seq: int
    ts: float
    elapsed: float
    samples: dict[str, DeviceSample]
    offline: frozenset[str] = frozenset()
    alarm_events: tuple[dict[str, Any], ...] = ()
    faults: dict[str, tuple[str, ...]] = field(default_factory=dict)
    ts_skew: dict[str, float] = field(default_factory=dict)
    mqtt_dropped: frozenset[str] = frozenset()

    def device_ts(self, device_id: str) -> float:
        return self.ts + self.ts_skew.get(device_id, 0.0)

    def payload(self, device_id: str) -> dict[str, Any]:
        """The flat telemetry payload of the MQTT, Kafka and WebSocket transports."""
        return {"ts": self.device_ts(device_id), "seq": self.seq, **self.samples[device_id].values}


@dataclass
class TransportStats:
    """Counters and state of one transport, for /health and /metrics."""

    name: str
    connected: bool | None = None
    messages: int = 0
    errors: int = 0
    dropped: int = 0
    last_error: str | None = None

    def error(self, message: str) -> None:
        self.errors += 1
        self.last_error = message

    def as_dict(self) -> dict[str, Any]:
        return {
            "connected": self.connected,
            "messagesTotal": self.messages,
            "errorsTotal": self.errors,
            "droppedTotal": self.dropped,
            "lastError": self.last_error,
        }


@dataclass
class Histogram:
    buckets: tuple[float, ...] = (0.0005, 0.001, 0.0025, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0)
    counts: list[int] = field(default_factory=list)
    total: float = 0.0
    count: int = 0

    def __post_init__(self) -> None:
        self.counts = [0] * len(self.buckets)

    def observe(self, value: float) -> None:
        self.count += 1
        self.total += value
        for index, bound in enumerate(self.buckets):
            if value <= bound:
                self.counts[index] += 1


class Subscription:
    def __init__(self, bus: "TickBus", name: str, maxsize: int) -> None:
        self._bus = bus
        self.name = name
        self._queue: deque[TickEvent] = deque()
        self._maxsize = maxsize
        self._ready: asyncio.Event | None = None
        self.stats = bus.stats(name)

    def put(self, event: TickEvent) -> None:
        if len(self._queue) >= self._maxsize:
            self._queue.popleft()
            self.stats.dropped += 1
        self._queue.append(event)
        if self._ready is not None:
            self._ready.set()

    def get_nowait(self) -> TickEvent | None:
        return self._queue.popleft() if self._queue else None

    async def get(self) -> TickEvent:
        while not self._queue:
            if self._ready is None:
                self._ready = asyncio.Event()
            self._ready.clear()
            await self._ready.wait()
        return self._queue.popleft()

    def close(self) -> None:
        self._bus.unsubscribe(self)


@dataclass
class TickBus:
    _subscriptions: list[Subscription] = field(default_factory=list)
    _stats: dict[str, TransportStats] = field(default_factory=dict)

    def subscribe(self, name: str, maxsize: int = 1024) -> Subscription:
        subscription = Subscription(self, name, maxsize)
        self._subscriptions.append(subscription)
        return subscription

    def unsubscribe(self, subscription: Subscription) -> None:
        if subscription in self._subscriptions:
            self._subscriptions.remove(subscription)

    def publish(self, event: TickEvent) -> None:
        for subscription in list(self._subscriptions):
            subscription.put(event)

    def stats(self, name: str) -> TransportStats:
        """The stats of a transport; one object per name, shared by its subscriptions."""
        if name not in self._stats:
            self._stats[name] = TransportStats(name)
        return self._stats[name]

    @property
    def all_stats(self) -> dict[str, TransportStats]:
        return dict(self._stats)
