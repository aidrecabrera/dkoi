import asyncio
import socket
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("asyncua")

from asyncua import Client, ua  # noqa: E402

from dkoi.core.engine import Engine  # noqa: E402
from dkoi.shell.opcua_server import OpcUaServer  # noqa: E402

SCHEMA = """\
schema: dkoi.device/v1
id: pump
interval: 1s
telemetry:
  pressure:
    type: float
    unit: bar
    generator: random_walk
    min: 0
    max: 12
    sigma: 0.5
    bindings:
      opcua: {type: AnalogItemType, data_type: Float}
  running:
    type: bool
    generator: constant
    value: true
    bindings:
      opcua: {type: TwoStateDiscreteType, true_state: Running, false_state: Stopped}
  mode:
    type: string
    generator: state_machine
    states: [idle, run, fault]
    rates: {}
    initial: run
    bindings:
      opcua: {type: MultiStateDiscreteType}
  plain:
    type: float
    generator: constant
    value: 1
controls:
  set_limit:
    type: float
    target: pressure.current
    min: 0
    max: 12
"""


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port: int = sock.getsockname()[1]
        return port


@pytest.fixture
async def served(tmp_path: Path) -> AsyncIterator[tuple[Engine, Any]]:
    (tmp_path / "pump.yaml").write_text(SCHEMA)
    engine = Engine()
    engine.load_path(tmp_path)
    engine.configure_runtime(seed=1)
    url = f"opc.tcp://127.0.0.1:{_free_port()}"
    server = OpcUaServer(engine, url)
    task = asyncio.create_task(server.start())
    await asyncio.wait_for(server.ready.wait(), 10)
    try:
        async with Client(url) as client:
            index = await client.get_namespace_index("urn:dkoi")

            def node(path: str) -> Any:
                return client.get_node(ua.NodeId(f"dkoi/pump/{path}", index))

            yield engine, node
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


async def _type_of(node: Any) -> int:
    definition = await node.read_type_definition()
    return int(definition.Identifier)


async def test_an_analog_item_has_its_unit_range_and_data_type(served: tuple[Engine, Any]) -> None:
    _, node = served
    pressure = node("Telemetry/pressure")
    assert await _type_of(pressure) == ua.ObjectIds.AnalogItemType
    units = await (await pressure.get_child("0:EngineeringUnits")).read_value()
    assert units.DisplayName.Text == "bar"
    span = await (await pressure.get_child("0:EURange")).read_value()
    assert (span.Low, span.High) == (0.0, 12.0)
    assert (await pressure.read_data_value()).Value.VariantType == ua.VariantType.Float


async def test_discrete_types_carry_their_states(served: tuple[Engine, Any]) -> None:
    _, node = served
    running = node("Telemetry/running")
    assert await _type_of(running) == ua.ObjectIds.TwoStateDiscreteType
    assert (await (await running.get_child("0:TrueState")).read_value()).Text == "Running"
    mode = node("Telemetry/mode")
    assert await _type_of(mode) == ua.ObjectIds.MultiStateDiscreteType
    names = [text.Text for text in await (await mode.get_child("0:EnumStrings")).read_value()]
    assert names == ["idle", "run", "fault"]
    assert await mode.read_value() == 1
    assert await _type_of(node("Telemetry/plain")) == ua.ObjectIds.BaseDataVariableType


async def test_the_source_timestamp_is_the_simulated_time_of_the_tick(served: tuple[Engine, Any]) -> None:
    engine, node = served
    subscription = engine.bus.subscribe("test")
    engine.use_fixed_epoch()
    engine.tick()
    event = subscription.get_nowait()
    assert event is not None
    for _ in range(100):
        value = await node("Telemetry/plain").read_data_value()
        if value.SourceTimestamp == datetime.fromtimestamp(event.ts, UTC):
            break
        await asyncio.sleep(0.02)
    assert value.SourceTimestamp == datetime.fromtimestamp(event.ts, UTC)


async def test_writes_fail_with_the_status_of_the_reason(served: tuple[Engine, Any]) -> None:
    engine, node = served
    control = node("Controls/set_limit")
    assert await control.read_value() == pytest.approx(engine.devices["pump"].state["pressure"])
    with pytest.raises(ua.uaerrors.BadOutOfRange):
        await control.write_value(ua.DataValue(ua.Variant(50.0, ua.VariantType.Double)))
    with pytest.raises(ua.uaerrors.BadTypeMismatch):
        await control.write_value(ua.DataValue(ua.Variant("high", ua.VariantType.String)))
    await control.write_value(ua.DataValue(ua.Variant(7.0, ua.VariantType.Double)))
    assert engine.devices["pump"].state["pressure"] == 7.0
