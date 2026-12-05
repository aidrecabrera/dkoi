import asyncio
import json
import logging
import time
from collections.abc import Awaitable
from typing import Any

import aiomqtt

from dkoi.core.adapters import TransportDocs
from dkoi.core.engine import Engine
from dkoi.core.sparkplug import (
    BOOLEAN,
    INT64,
    Metric,
    datatype_of,
    decode_payload,
    encode_payload,
    state_topic,
    topic,
)
from dkoi.shell.mqtt_client import MqttSettings

logger = logging.getLogger("dkoi.sparkplug")
REBIRTH = "Node Control/Rebirth"
DEATH_TIMEOUT = 2.0


def metric_names(engine: Engine, device_id: str) -> dict[str, int]:
    """Each metric of a device and its datatype: telemetry fields, controls/NAME and alarms/NAME/active."""
    device = engine.devices[device_id]
    names = {name: datatype_of(field.type) for name, field in sorted(device.telemetry.items())}
    names |= {f"controls/{name}": datatype_of(control.type) for name, control in sorted(device.controls.items())}
    names |= {f"alarms/{name}/active": BOOLEAN for name in sorted(device.alarms)}
    return names


def assign_aliases(engine: Engine, locked: dict[str, int]) -> dict[str, int]:
    """DEVICE/METRIC -> alias. A locked alias never changes; a new metric takes the next free one."""
    aliases = dict(locked)
    for device_id in sorted(engine.devices):
        for name in metric_names(engine, device_id):
            key = f"{device_id}/{name}"
            if key not in aliases:
                aliases[key] = max(aliases.values(), default=0) + 1
    return aliases


class SparkplugClient:
    name = "sparkplug"
    connects = True

    def __init__(
        self, engine: Engine, settings: MqttSettings, group: str, edge_node: str, primary_host: str | None = None
    ) -> None:
        self.engine = engine
        self.settings = settings
        self.group = group
        self.edge_node = edge_node
        self.primary_host = primary_host
        self.bd_seq = -1
        self.seq = 0
        self.aliases = assign_aliases(engine, self._locked_aliases())
        self._last: dict[str, dict[str, Any]] = {}
        self._dead: set[str] = set()
        self._host_online = asyncio.Event()
        # held for a whole birth sequence and for each data send, so no DDATA goes between NBIRTH and DBIRTH
        self._sending = asyncio.Lock()

    def _locked_aliases(self) -> dict[str, int]:
        from dkoi.core.modbus import lock_path, read_lock

        try:
            lock = read_lock(lock_path(self.engine)) or {}
        except (OSError, ValueError):
            return {}
        return dict((lock.get("sparkplug") or {}).get("aliases") or {})

    def _save_aliases(self) -> None:
        from dkoi.core.modbus import lock_path, read_lock, render_lock

        path = lock_path(self.engine)
        if path is None:
            return
        try:
            lock = read_lock(path) or {"schema": "dkoi.lock/v1"}
            if (lock.get("sparkplug") or {}).get("aliases") != self.aliases:
                lock["sparkplug"] = {"aliases": dict(sorted(self.aliases.items()))}
                path.write_text(render_lock(lock), encoding="utf-8")
        except (OSError, ValueError) as error:
            logger.warning("could not record the Sparkplug aliases in %s: %s", path, error)

    def docs(self) -> TransportDocs:
        return TransportDocs(
            name=self.name, transport="sparkplug-b", details={"group": self.group, "edge_node": self.edge_node}
        )

    def _next_seq(self) -> int:
        value = self.seq
        self.seq = (self.seq + 1) % 256
        return value

    @staticmethod
    def _now_ms(ts: float | None = None) -> int:
        return int(round((ts if ts is not None else time.time()) * 1000))

    def _death_payload(self) -> bytes:
        return encode_payload([Metric("bdSeq", None, INT64, self.bd_seq)], None, self._now_ms())

    def _values(self, device_id: str) -> dict[str, Any]:
        device = self.engine.devices[device_id]
        values: dict[str, Any] = {name: device.state.get(name) for name in device.telemetry}
        values |= {f"controls/{name}": device.control_value(name) for name in device.controls}
        values |= {f"alarms/{name}/active": state.get("active") for name, state in device.alarm_state.items()}
        return values

    async def start(self) -> None:
        self.bd_seq = (self.bd_seq + 1) % 256
        will = aiomqtt.Will(topic(self.group, "NDEATH", self.edge_node), self._death_payload(), qos=1, retain=False)
        stats = self.engine.bus.stats(self.name)
        subscription = self.engine.bus.subscribe(self.name)
        self._save_aliases()
        try:
            async with self.settings.client(will=will) as client:
                await client.subscribe(topic(self.group, "NCMD", self.edge_node), qos=1)
                await client.subscribe(topic(self.group, "DCMD", self.edge_node, "+"), qos=1)
                if self.primary_host:
                    await client.subscribe(state_topic(self.primary_host), qos=1)
                listener = asyncio.create_task(self._listen(client))
                try:
                    if self.primary_host:
                        await self._while_listening(self._host_online.wait(), listener)
                    async with self._sending:
                        await self._births(client)
                    stats.connected = True
                    while True:
                        event = await self._while_listening(subscription.get(), listener)
                        async with self._sending:
                            await self._publish_event(client, event)
                        stats.messages += len(event.samples)
                except asyncio.CancelledError:
                    # a planned stop: the clean disconnect makes the broker drop the will, so send NDEATH now
                    listener.cancel()
                    await asyncio.gather(listener, return_exceptions=True)
                    await self._publish_death(client)
                    raise
                finally:
                    listener.cancel()
                    await asyncio.gather(listener, return_exceptions=True)
        finally:
            stats.connected = False
            subscription.close()

    async def stop(self) -> None:
        return None

    @staticmethod
    async def _while_listening[T](waiting: Awaitable[T], listener: asyncio.Task[None]) -> T:
        """Await waiting; raise when the listener ends first, as it does when the connection drops."""
        waiter = asyncio.ensure_future(waiting)
        try:
            await asyncio.wait({waiter, listener}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            if not waiter.done():
                waiter.cancel()
                await asyncio.gather(waiter, return_exceptions=True)
        if listener.done():
            listener.result()
            raise aiomqtt.MqttError("the Sparkplug listener stopped")
        return waiter.result()

    async def _publish_death(self, client: aiomqtt.Client) -> None:
        try:
            async with asyncio.timeout(DEATH_TIMEOUT):
                await client.publish(topic(self.group, "NDEATH", self.edge_node), self._death_payload(), qos=1)
        except (aiomqtt.MqttError, TimeoutError) as error:
            logger.warning("could not publish the Sparkplug NDEATH: %s", error)

    async def _births(self, client: aiomqtt.Client) -> None:
        self.seq = 0
        node = [Metric("bdSeq", None, INT64, self.bd_seq), Metric(REBIRTH, None, BOOLEAN, False)]
        await client.publish(
            topic(self.group, "NBIRTH", self.edge_node), encode_payload(node, self._next_seq(), self._now_ms()), qos=0
        )
        for device_id in sorted(self.engine.devices):
            if self.engine.is_offline(device_id):
                self._dead.add(device_id)
                continue
            await self._device_birth(client, device_id)

    async def _device_birth(self, client: aiomqtt.Client, device_id: str) -> None:
        values = self._values(device_id)
        metrics = [
            Metric(name, self.aliases[f"{device_id}/{name}"], datatype, values.get(name))
            for name, datatype in metric_names(self.engine, device_id).items()
        ]
        payload = encode_payload(metrics, self._next_seq(), self._now_ms(self.engine.ts))
        await client.publish(topic(self.group, "DBIRTH", self.edge_node, device_id), payload, qos=0)
        self._last[device_id] = values
        self._dead.discard(device_id)

    async def _publish_event(self, client: aiomqtt.Client, event: Any) -> None:
        stamp = self._now_ms(event.ts)
        for device_id in sorted(self.engine.devices):
            if device_id in event.offline:
                if device_id not in self._dead:
                    payload = encode_payload([], self._next_seq(), stamp)
                    await client.publish(topic(self.group, "DDEATH", self.edge_node, device_id), payload, qos=0)
                    self._dead.add(device_id)
                continue
            if device_id in self._dead:
                await self._device_birth(client, device_id)
                continue
            if device_id not in event.samples:
                continue
            values, last = self._values(device_id), self._last.get(device_id, {})
            types = metric_names(self.engine, device_id)
            changed = [
                Metric(None, self.aliases[f"{device_id}/{name}"], types[name], value)
                for name, value in values.items()
                if last.get(name, object()) != value
            ]
            if changed:
                payload = encode_payload(changed, self._next_seq(), stamp)
                await client.publish(topic(self.group, "DDATA", self.edge_node, device_id), payload, qos=0)
                self._last[device_id] = values

    async def _listen(self, client: aiomqtt.Client) -> None:
        async for message in client.messages:
            name = str(message.topic)
            try:
                if self.primary_host and name == state_topic(self.primary_host):
                    state = json.loads(bytes(message.payload))
                    if not isinstance(state, dict):
                        raise ValueError("STATE is not a JSON object")
                    if state.get("online"):
                        self._host_online.set()
                    else:
                        self._host_online.clear()
                    continue
                _, metrics, _ = decode_payload(bytes(message.payload))
                if name == topic(self.group, "NCMD", self.edge_node):
                    if any(m.name == REBIRTH and m.value for m in metrics):
                        async with self._sending:
                            await self._births(client)
                    continue
                device_id = name.rsplit("/", 1)[-1]
                self._apply_command(device_id, metrics)
            except (ValueError, IndexError, KeyError) as error:
                logger.warning("ignored Sparkplug command on %s: %s", name, error)

    def _apply_command(self, device_id: str, metrics: list[Metric]) -> None:
        device = self.engine.get_device(device_id)
        if device is None:
            return
        by_alias = {
            alias: key.split("/", 1)[1] for key, alias in self.aliases.items() if key.startswith(f"{device_id}/")
        }
        for metric in metrics:
            name = metric.name or by_alias.get(metric.alias or -1)
            if name and name.startswith("controls/"):
                device.apply_control(name.removeprefix("controls/"), metric.value)
