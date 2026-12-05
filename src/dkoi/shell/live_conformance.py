import asyncio
import json
import math
import socket
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import httpx

from dkoi.core.engine import Engine
from dkoi.core.modbus import BIT_TABLES, ModbusMapRow, project_modbus_map
from dkoi.shell.app import create_app
from dkoi.shell.conformance import AdapterConformanceFinding
from dkoi.shell.modbus_server import ModbusServer
from dkoi.shell.mqtt_client import MqttClient, MqttSettings

_WAIT = 5.0


@dataclass
class _Tally:
    checked: int = 0
    skipped: int = 0
    mismatches: list[str] = field(default_factory=list)


class _Results:
    def __init__(self) -> None:
        self.tallies: dict[tuple[str, str], _Tally] = {}

    def tally(self, surface: str, subject: str) -> _Tally:
        return self.tallies.setdefault((surface, subject), _Tally())

    def findings(self) -> list[AdapterConformanceFinding]:
        findings = []
        for (surface, subject), tally in sorted(self.tallies.items()):
            if tally.mismatches:
                message = f"{len(tally.mismatches)} mismatch(es); {tally.mismatches[0]}"
            else:
                message = f"{tally.checked} value(s) match REST"
                if tally.skipped:
                    message += f", {tally.skipped} gap(s) not compared"
            findings.append(AdapterConformanceFinding(f"live {surface}", subject, not tally.mismatches, message))
        return findings


def _close(actual: Any, expected: Any, rel: float) -> bool:
    if isinstance(expected, bool) or isinstance(actual, bool):
        return bool(actual) == bool(expected)
    if isinstance(expected, int | float) and isinstance(actual, int | float):
        return math.isclose(float(actual), float(expected), rel_tol=rel, abs_tol=1e-9)
    return bool(actual == expected)


def _swap_bytes(registers: list[int]) -> list[int]:
    return [((r & 0xFF) << 8) | (r >> 8) for r in registers]


def _modbus_decode(client: Any, registers: list[int], row: ModbusMapRow) -> Any:
    encoding = row.encoding
    if encoding.type == "string":
        return client.convert_from_registers(registers, client.DATATYPE.STRING).rstrip("\0")
    if encoding.word_order in ("BADC", "DCBA"):
        registers = _swap_bytes(registers)
    word_order = "little" if encoding.word_order in ("CDAB", "DCBA") else "big"
    data_type = "UINT16" if encoding.type == "bitfield" else encoding.type.upper()
    raw = client.convert_from_registers(registers, client.DATATYPE[data_type], word_order=word_order)
    if encoding.enum:
        return {number: name for name, number in encoding.enum}.get(raw, raw)
    return raw * encoding.scale + encoding.offset


def _modbus_expected(value: Any, row: ModbusMapRow) -> tuple[Any, float]:
    """The value a client should read back, and the relative tolerance of the comparison."""
    encoding = row.encoding
    if encoding.type == "string":
        return str(value).encode("utf-8")[: 2 * encoding.length].decode("utf-8", errors="ignore"), 0.0
    if encoding.type == "float32":
        return value, 1e-6
    if encoding.type in ("int16", "uint16", "int32", "uint32", "int64", "uint64") and not encoding.enum:
        # an integer register holds the value to the nearest step of scale
        return value, abs(encoding.scale) / 2 / max(abs(float(value)), 1e-9) + 1e-12
    return value, 1e-12


async def _check_modbus(client: Any, server: ModbusServer, rest: dict[str, dict[str, Any]], results: _Results) -> None:
    for row in server.rows:
        if server.engine.is_offline(row.device):
            continue
        subject = f"{row.path} ({row.table} {row.address}" + (f", unit {row.unit_id})" if row.unit_id else ")")
        tally = results.tally("modbus", subject)
        device = server.engine.devices[row.device]
        expected = device.control_value(row.name) if row.kind == "control" else rest[row.device].get(row.name)
        if expected is None:
            tally.skipped += 1
            continue
        unit = row.unit_id or 1
        if row.table in BIT_TABLES:
            read = client.read_coils if row.table == "coil" else client.read_discrete_inputs
            reply = await read(row.register, count=1, device_id=unit)
            actual: Any = None if reply.isError() else bool(reply.bits[0])
            rel = 0.0
        else:
            read = client.read_holding_registers if row.kind == "control" else client.read_input_registers
            reply = await read(row.register, count=row.width, device_id=unit)
            actual = None if reply.isError() else _modbus_decode(client, reply.registers, row)
            expected, rel = _modbus_expected(expected, row)
        tally.checked += 1
        if reply.isError():
            tally.mismatches.append(f"seq {server.engine.tick_count}: exception {reply.exception_code}")
        elif not _close(actual, expected, rel):
            tally.mismatches.append(f"seq {server.engine.tick_count}: read {actual!r}, REST has {expected!r}")


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port: int = probe.getsockname()[1]
        return port


async def _check_opcua(client: Any, server: Any, rest: dict[str, dict[str, Any]], results: _Results) -> None:
    from asyncua import ua

    index = await client.get_namespace_index(server.namespace)
    for item in server.nodes:
        if item.node_class != "variable" or not item.source or ".controls." in item.source:
            continue
        device, _, name = item.source.partition(".")
        if server.engine.is_offline(device):
            continue
        tally = results.tally("opcua", item.node_id)
        if name.startswith("alarms."):
            expected: Any = (
                server.engine.devices[device].alarm_state.get(name.removeprefix("alarms."), {}).get("active")
            )
        else:
            expected = rest[device].get(name)
        if expected is None:
            tally.skipped += 1
            continue
        node = client.get_node(ua.NodeId(ua.String(item.path), ua.Int16(index)))
        actual = await node.read_value()
        tally.checked += 1
        rel = 1e-6 if item.data_type == "Float" else 1e-12
        if not _close(actual, expected, rel):
            tally.mismatches.append(f"seq {server.engine.tick_count}: read {actual!r}, REST has {expected!r}")


def _mqtt_decode(payload: bytes, fmt: str) -> dict[str, Any] | None:
    if fmt == "json":
        decoded: dict[str, Any] = json.loads(payload)
        return decoded
    if fmt == "cbor":
        import cbor2

        decoded = cbor2.loads(payload)
        return decoded
    if fmt == "msgpack":
        import msgpack

        decoded = msgpack.unpackb(payload)
        return decoded
    return None  # protobuf payloads use google.protobuf.Struct; the runtime check covers them


async def _wait_for(condition: Callable[[], bool]) -> None:
    async with asyncio.timeout(_WAIT):
        while not condition():
            await asyncio.sleep(0.005)


async def run_live_conformance(
    engine: Engine, ticks: int, *, mqtt: MqttSettings | None = None, opcua: bool = True
) -> list[AdapterConformanceFinding]:
    """Serve Modbus, OPC UA (with the opcua extra) and MQTT (when a broker is configured) for ticks
    ticks and compare what their clients read with REST."""
    from pymodbus.client import AsyncModbusTcpClient

    results = _Results()
    engine.clock_mode = "manual"  # nothing ticks but this check
    project_modbus_map(engine)
    modbus = ModbusServer(engine, "127.0.0.1", 0)
    tasks = [asyncio.create_task(modbus.start())]
    opcua_server, opcua_client = None, None
    mqtt_client: Any = None
    received: dict[tuple[str, Any], dict[str, Any]] = {}
    rest = httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(engine)), base_url="http://dkoi")
    try:
        await _wait_for(lambda: modbus._server is not None and bool(modbus._server.sockets))
        assert modbus._server is not None
        modbus_client = AsyncModbusTcpClient(
            "127.0.0.1", port=modbus._server.sockets[0].getsockname()[1], timeout=_WAIT
        )
        await modbus_client.connect()

        if opcua:
            try:
                from asyncua.client.client import Client

                from dkoi.shell.opcua_server import OpcUaServer
            except ImportError:
                results.tally("opcua", "server").mismatches.append("needs the opcua extra: uv sync --extra opcua")
            else:
                endpoint = f"opc.tcp://127.0.0.1:{_free_port()}"
                namespace = str(engine.transport_capabilities.get("opcua", {}).get("namespace", "urn:dkoi"))
                opcua_server = OpcUaServer(engine, endpoint, namespace)
                tasks.append(asyncio.create_task(opcua_server.start()))
                await asyncio.wait_for(opcua_server.ready.wait(), _WAIT * 4)
                opcua_client = Client(endpoint)
                await opcua_client.connect()

        if mqtt is not None:
            mqtt_adapter = MqttClient(engine, mqtt)
            tasks.append(asyncio.create_task(mqtt_adapter.start()))
            mqtt_client = mqtt.client()
            await mqtt_client.__aenter__()
            for device_id in engine.devices:
                await mqtt_client.subscribe(mqtt_adapter.telemetry_topic(device_id))
            topics = {mqtt_adapter.telemetry_topic(device_id): device_id for device_id in engine.devices}

            async def listen() -> None:
                async for message in mqtt_client.messages:
                    device_id = topics.get(str(message.topic))
                    payload = _mqtt_decode(bytes(message.payload), mqtt.fmt)
                    if device_id and payload is not None:
                        received[(device_id, payload.get("seq"))] = payload

            tasks.append(asyncio.create_task(listen()))
            await _wait_for(lambda: bool(engine.bus.stats("mqtt").connected))
            await asyncio.sleep(0.2)

        watch = engine.bus.subscribe("live-check", maxsize=ticks + 1)
        for _ in range(ticks):
            served = {name: engine.bus.stats(name).messages for name in ("opcua", "mqtt")}
            engine.tick()
            event = watch.get_nowait()
            published = len(event.samples) if event else 0
            rest_values: dict[str, dict[str, Any]] = {}
            for device_id in engine.devices:
                response = await rest.get(f"/devices/{device_id}/telemetry")
                rest_values[device_id] = response.json() if response.status_code == 200 else {}
            await _check_modbus(modbus_client, modbus, rest_values, results)
            if opcua_server is not None and published:
                await _wait_for(lambda: engine.bus.stats("opcua").messages >= served["opcua"] + published)
                await _check_opcua(opcua_client, opcua_server, rest_values, results)
            if mqtt is not None and event is not None:
                for device_id in event.samples:
                    key = (device_id, event.seq)
                    tally = results.tally("mqtt", device_id)
                    try:
                        await _wait_for(lambda: key in received)
                    except TimeoutError:
                        tally.mismatches.append(f"seq {event.seq}: no message within {_WAIT:g} s")
                        continue
                    payload = received.pop(key)
                    for name, expected in rest_values[device_id].items():
                        if name in ("ts", "seq"):
                            continue
                        tally.checked += 1
                        if not _close(payload.get(name), expected, 1e-12):
                            tally.mismatches.append(
                                f"seq {event.seq}: {name} is {payload.get(name)!r}, REST has {expected!r}"
                            )
        watch.close()
        modbus_client.close()
    finally:
        if opcua_client is not None:
            await opcua_client.disconnect()
        if mqtt_client is not None:
            await mqtt_client.__aexit__(None, None, None)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await modbus.stop()
        await rest.aclose()
    return results.findings()
