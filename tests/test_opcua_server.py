import asyncio
import socket
from pathlib import Path

import pytest

pytest.importorskip("asyncua")

from asyncua import Client, ua  # noqa: E402

from dkoi.core.engine import Engine
from dkoi.shell.tick_task import run_tick_loop  # noqa: E402
from dkoi.shell.opcua_server import OpcUaServer  # noqa: E402

SCHEMA = """\
schema: dkoi.device/v1
id: pump
interval: 1s
telemetry:
  pressure:
    type: float
    generator: constant
    value: 4.5
  speed:
    type: float
    generator: target_walk
    min: 0
    max: 100
    speed: 1
controls:
  set_speed:
    type: float
    target: speed.target
    min: 0
    max: 100
alarms:
  high_pressure:
    condition: pressure > 4
    severity: warning
"""


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port: int = sock.getsockname()[1]
        return port


async def test_opcua_server_serves_the_node_map(tmp_path: Path) -> None:
    (tmp_path / "pump.yaml").write_text(SCHEMA)
    engine = Engine()
    engine.load_path(tmp_path)
    engine.configure_runtime(tick_interval=0.05)
    url = f"opc.tcp://127.0.0.1:{_free_port()}"
    server = OpcUaServer(engine, url)
    task = asyncio.create_task(server.start())
    await asyncio.wait_for(server.ready.wait(), 10)
    ticker = asyncio.create_task(run_tick_loop(engine))
    try:
        async with Client(url) as client:
            index = await client.get_namespace_index("urn:dkoi")

            def node(path: str):  # type: ignore[no-untyped-def]
                return client.get_node(ua.NodeId(path, index))

            assert await node("dkoi/pump/Telemetry/pressure").read_value() == 4.5
            assert await node("dkoi/pump/Alarms/high_pressure").read_value() is True

            control = node("dkoi/pump/Controls/set_speed")
            await control.write_value(ua.DataValue(ua.Variant(42.0, ua.VariantType.Double)))
            await asyncio.sleep(0.3)
            assert engine.devices["pump"].telemetry_generators["speed"].target == 42.0  # type: ignore[attr-defined]

            # the client learns why: the write is refused, not accepted and reverted on the next tick
            with pytest.raises(ua.uaerrors.BadOutOfRange):
                await control.write_value(ua.DataValue(ua.Variant(500.0, ua.VariantType.Double)))
            assert await control.read_value() == 42.0
    finally:
        task.cancel()
        ticker.cancel()
        await asyncio.gather(task, ticker, return_exceptions=True)


async def test_a_dropped_device_reports_bad_communication_error(tmp_path: Path) -> None:
    (tmp_path / "pump.yaml").write_text(SCHEMA)
    engine = Engine()
    engine.load_path(tmp_path)
    url = f"opc.tcp://127.0.0.1:{_free_port()}"
    server = OpcUaServer(engine, url)
    task = asyncio.create_task(server.start())
    await asyncio.wait_for(server.ready.wait(), 10)
    try:
        await server._sync(frozenset({"pump"}))
        async with Client(url) as client:
            index = await client.get_namespace_index("urn:dkoi")
            value = await client.get_node(ua.NodeId("dkoi/pump/Telemetry/pressure", index)).read_data_value(
                raise_on_bad_status=False
            )
            assert value.StatusCode is not None
            assert value.StatusCode.value == ua.StatusCodes.BadCommunicationError
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
