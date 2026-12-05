"""The Modbus server against its contract: setpoints, partial writes, pinned addresses, units and encodings.

The round trips decode with pymodbus, an independent implementation, so a bug in dkoi's encoder
cannot be cancelled out by the same bug in a decoder.
"""

import asyncio
import csv
import io
import math
import struct
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from pymodbus.client import AsyncModbusTcpClient

from dkoi.core.engine import Engine
from dkoi.core.modbus import project_modbus_map, render_modbus_map_csv
from dkoi.shell.modbus_server import ModbusServer

PUMP = """\
schema: dkoi.device/v1
id: pump
interval: 1s
telemetry:
  speed:
    type: float
    generator: target_walk
    min: 0
    max: 100
    speed: 1
    target: 60
  running:
    type: bool
    generator: constant
    value: true
controls:
  set_speed:
    type: float
    target: speed.target
    min: 0
    max: 100
  run:
    type: bool
    target: running.current
"""


def _engine(folder: Path, schemas: dict[str, str], project: str | None = None) -> Engine:
    folder.mkdir(parents=True, exist_ok=True)
    devices = folder / "devices" if project else folder
    devices.mkdir(exist_ok=True)
    for name, text in schemas.items():
        (devices / name).write_text(text)
    if project:
        (folder / "dkoi.yaml").write_text(project)
    engine = Engine()
    engine.load_path(folder)
    return engine


def _float(reply: bytes | None) -> float:
    assert reply is not None
    value: float = struct.unpack(">f", reply[2:6])[0]
    return value


def test_holding_registers_read_the_setpoint_before_any_write(tmp_path: Path) -> None:
    server = ModbusServer(_engine(tmp_path, {"pump.yaml": PUMP}))
    assert _float(server.handle(struct.pack(">BHH", 3, 0, 2))) == 60.0
    assert server.handle(struct.pack(">BHH", 1, 0, 1)) == bytes([1, 1, 1])


def test_holding_registers_follow_a_write_from_another_transport(tmp_path: Path) -> None:
    engine = _engine(tmp_path, {"pump.yaml": PUMP})
    server = ModbusServer(engine)
    engine.devices["pump"].apply_control("set_speed", 25)
    engine.devices["pump"].apply_control("run", False)
    assert _float(server.handle(struct.pack(">BHH", 3, 0, 2))) == 25.0
    assert server.handle(struct.pack(">BHH", 1, 0, 1)) == bytes([1, 1, 0])


def test_a_write_to_half_of_a_float_is_refused_and_changes_nothing(tmp_path: Path) -> None:
    engine = _engine(tmp_path, {"pump.yaml": PUMP})
    server = ModbusServer(engine)
    high, _low = struct.unpack(">HH", struct.pack(">f", 42.0))
    assert server.handle(struct.pack(">BHH", 6, 0, high)) == bytes([0x86, 3])
    assert engine.devices["pump"].telemetry_generators["speed"].target == 60.0  # type: ignore[attr-defined]


def test_partial_write_buffer_applies_once_every_word_is_written(tmp_path: Path) -> None:
    project = "schema: dkoi.project/v1\nname: p\ntransports:\n  modbus:\n    partial_write: buffer\n"
    engine = _engine(tmp_path, {"pump.yaml": PUMP}, project)
    server = ModbusServer(engine)
    high, low = struct.unpack(">HH", struct.pack(">f", 42.0))
    generator = engine.devices["pump"].telemetry_generators["speed"]
    assert server.handle(struct.pack(">BHH", 6, 0, high)) == struct.pack(">BHH", 6, 0, high)
    assert generator.target == 60.0  # type: ignore[attr-defined]
    assert server.handle(struct.pack(">BHH", 6, 1, low)) == struct.pack(">BHH", 6, 1, low)
    assert generator.target == 42.0  # type: ignore[attr-defined]


def _rows(engine: Engine) -> dict[str, dict[str, str]]:
    text = render_modbus_map_csv(project_modbus_map(engine).rows)
    return {row["path"]: row for row in csv.DictReader(io.StringIO(text))}


def test_adding_a_field_moves_no_existing_address(tmp_path: Path) -> None:
    project = "schema: dkoi.project/v1\nname: p\n"
    before = _rows(_engine(tmp_path, {"pump.yaml": PUMP}, project))
    assert (tmp_path / "dkoi.lock.yaml").is_file()

    grown = PUMP.replace(
        "telemetry:\n", "telemetry:\n  aaa_new:\n    type: float\n    generator: constant\n    value: 1\n"
    )
    after = _rows(_engine(tmp_path, {"pump.yaml": grown}, project))
    assert {path: after[path] for path in before} == before
    # sorted first, so an allocation without the lockfile would give it 30001 and move speed
    assert after["pump.aaa_new"]["address"] == "30003"


def test_without_a_project_the_allocation_is_the_1_0_one(tmp_path: Path) -> None:
    grown = PUMP.replace(
        "telemetry:\n", "telemetry:\n  aaa_new:\n    type: float\n    generator: constant\n    value: 1\n"
    )
    rows = _rows(_engine(tmp_path, {"pump.yaml": grown}))
    assert rows["pump.aaa_new"]["address"] == "30001"
    assert not (tmp_path / "dkoi.lock.yaml").exists()


def test_a_pinned_address_is_served_where_the_binding_puts_it(tmp_path: Path) -> None:
    pinned = PUMP.replace(
        "    target: 60\n", "    target: 60\n    bindings:\n      modbus: {address: 100, word_order: CDAB}\n"
    )
    engine = _engine(tmp_path, {"pump.yaml": pinned})
    engine.tick()
    server = ModbusServer(engine)
    reply = server.handle(struct.pack(">BHH", 4, 100, 2))
    assert reply is not None
    low, high = struct.unpack(">HH", reply[2:])
    speed = engine.devices["pump"].state["speed"]
    assert struct.pack(">HH", high, low) == struct.pack(">f", speed)
    assert server.handle(struct.pack(">BHH", 4, 0, 2)) == bytes([0x84, 2])


def test_two_pinned_fields_that_overlap_are_reported(tmp_path: Path) -> None:
    clash = PUMP.replace("    target: 60\n", "    target: 60\n    bindings:\n      modbus: {address: 0}\n").replace(
        "    value: true\n",
        "    value: true\n  load:\n    type: int\n    generator: constant\n    value: 3\n"
        "    bindings:\n      modbus: {address: 1}\n",
    )
    problems = project_modbus_map(_engine(tmp_path, {"pump.yaml": clash})).problems
    assert problems == ["pump.speed: input_register address 0 overlaps pump.load"]


@pytest.fixture
async def two_units(tmp_path: Path) -> AsyncIterator[AsyncModbusTcpClient]:
    def device(name: str, value: float) -> str:
        return (
            f"schema: dkoi.device/v1\nid: {name}\ninterval: 1s\ntelemetry:\n"
            f"  level:\n    type: float\n    generator: constant\n    value: {value}\n"
        )

    project = "schema: dkoi.project/v1\nname: p\ntransports:\n  modbus:\n    units: per_device\n"
    engine = _engine(tmp_path, {"a.yaml": device("tank_a", 1.5), "b.yaml": device("tank_b", 2.5)}, project)
    async with _serving(engine) as client:
        yield client


async def test_two_devices_on_units_1_and_2_at_address_0_answer_with_their_own_values(
    two_units: AsyncModbusTcpClient,
) -> None:
    a = await two_units.read_input_registers(0, count=2, device_id=1)
    b = await two_units.read_input_registers(0, count=2, device_id=2)
    decode = two_units.convert_from_registers
    assert decode(a.registers, two_units.DATATYPE.FLOAT32) == 1.5
    assert decode(b.registers, two_units.DATATYPE.FLOAT32) == 2.5
    unknown = await two_units.read_input_registers(0, count=2, device_id=3)
    assert unknown.isError() and unknown.exception_code == 0x0A


TYPES = [
    ("int16", "int", -1234, "INT16"),
    ("uint16", "int", 54321, "UINT16"),
    ("int32", "int", -123456789, "INT32"),
    ("uint32", "int", 3000000000, "UINT32"),
    ("int64", "int", -(2**40) - 7, "INT64"),
    ("uint64", "int", 2**63 + 5, "UINT64"),
    ("float32", "float", 1.5, "FLOAT32"),
    ("float64", "float", math.pi, "FLOAT64"),
]
ORDERS = ["ABCD", "CDAB", "BADC", "DCBA"]


def _typed_device() -> str:
    lines = ["schema: dkoi.device/v1", "id: typed", "interval: 1s", "telemetry:"]
    for binding_type, schema_type, value, _ in TYPES:
        for order in ORDERS:
            lines += [
                f"  {binding_type}_{order}:",
                f"    type: {schema_type}",
                "    generator: constant",
                f"    value: {value}",
                "    bindings:",
                f"      modbus: {{type: {binding_type}, word_order: {order}}}",
            ]
    lines += [
        "  label:",
        "    type: string",
        "    generator: constant",
        "    value: PUMP-7",
        "    bindings:",
        "      modbus: {type: string, length: 4}",
        "controls:",
    ]
    for binding_type, schema_type, _, _ in TYPES:
        for order in ORDERS:
            lines += [
                f"  set_{binding_type}_{order}:",
                f"    type: {schema_type}",
                f"    target: {binding_type}_{order}.value",
                "    bindings:",
                f"      modbus: {{type: {binding_type}, word_order: {order}}}",
            ]
    return "\n".join(lines) + "\n"


class _Serving:
    def __init__(self, engine: Engine) -> None:
        self.server = ModbusServer(engine, "127.0.0.1", 0)
        self.task: asyncio.Task[None] | None = None
        self.client: AsyncModbusTcpClient | None = None

    async def __aenter__(self) -> AsyncModbusTcpClient:
        self.task = asyncio.create_task(self.server.start())
        while self.server._server is None or not self.server._server.sockets:
            await asyncio.sleep(0.01)
        port = self.server._server.sockets[0].getsockname()[1]
        self.client = AsyncModbusTcpClient("127.0.0.1", port=port, timeout=2, retries=0)
        await self.client.connect()
        return self.client

    async def __aexit__(self, *_exc: object) -> None:
        assert self.client is not None and self.task is not None
        self.client.close()
        self.task.cancel()
        await self.server.stop()


def _serving(engine: Engine) -> _Serving:
    return _Serving(engine)


def _to_client_order(registers: list[int], order: str) -> tuple[list[int], str]:
    """pymodbus knows word order big (ABCD) and little (CDAB); BADC and DCBA also swap the bytes."""
    if order in ("BADC", "DCBA"):
        registers = [((r & 0xFF) << 8) | (r >> 8) for r in registers]
    return registers, "little" if order in ("CDAB", "DCBA") else "big"


async def test_every_type_and_word_order_reads_back_with_pymodbus(tmp_path: Path) -> None:
    engine = _engine(tmp_path, {"typed.yaml": _typed_device()})
    rows = {row.name: row for row in project_modbus_map(engine).rows}
    async with _serving(engine) as client:
        for binding_type, _, value, data_type in TYPES:
            for order in ORDERS:
                row = rows[f"{binding_type}_{order}"]
                reply = await client.read_input_registers(row.register, count=row.width)
                registers, word_order = _to_client_order(reply.registers, order)
                decoded = client.convert_from_registers(
                    registers,
                    client.DATATYPE[data_type],
                    word_order=word_order,  # type: ignore[arg-type]
                )
                assert decoded == value, (binding_type, order)
        label = await client.read_input_registers(rows["label"].register, count=4)
        assert client.convert_from_registers(label.registers, client.DATATYPE.STRING).rstrip("\0") == "PUMP-7"


async def test_every_type_and_word_order_writes_with_pymodbus(tmp_path: Path) -> None:
    engine = _engine(tmp_path, {"typed.yaml": _typed_device()})
    rows = {row.name: row for row in project_modbus_map(engine).rows}
    device = engine.devices["typed"]
    async with _serving(engine) as client:
        for binding_type, _, value, data_type in TYPES:
            new = value / 2 if isinstance(value, float) else value // 3
            for order in ORDERS:
                registers = client.convert_to_registers(
                    new, client.DATATYPE[data_type], word_order="little" if order in ("CDAB", "DCBA") else "big"
                )
                if order in ("BADC", "DCBA"):
                    registers = [((r & 0xFF) << 8) | (r >> 8) for r in registers]
                row = rows[f"set_{binding_type}_{order}"]
                assert not (await client.write_registers(row.register, registers)).isError()
                assert device.state[f"{binding_type}_{order}"] == new, (binding_type, order)


def _one_field(field: str) -> str:
    return f"schema: dkoi.device/v1\nid: d\ninterval: 1s\ntelemetry:\n{field}"


def _served(engine: Engine, count: int = 1) -> list[int]:
    reply = ModbusServer(engine).handle(struct.pack(">BHH", 4, 0, count))
    assert reply is not None
    return list(struct.unpack(f">{count}H", reply[2:]))


def test_scale_and_offset_give_the_register_value(tmp_path: Path) -> None:
    field = (
        "  temperature:\n    type: float\n    generator: constant\n    value: 21.5\n"
        "    bindings:\n      modbus: {type: int16, scale: 0.1, offset: -40}\n"
    )
    assert _served(_engine(tmp_path, {"d.yaml": _one_field(field)})) == [615]


@pytest.mark.parametrize(("overflow", "expected"), [("wrap", [65535, 0, 1]), ("clamp", [65535, 65535, 65535])])
def test_a_uint16_counter_rolls_over_only_under_wrap(tmp_path: Path, overflow: str, expected: list[int]) -> None:
    field = (
        "  strokes:\n    type: int\n    generator: counter\n    start: 65534\n    step: 1\n"
        f"    bindings:\n      modbus: {{type: uint16, overflow: {overflow}}}\n"
    )
    engine = _engine(tmp_path, {"d.yaml": _one_field(field)})
    served = []
    for _ in range(3):
        engine.tick()
        served += _served(engine)
    assert served == expected


@pytest.mark.parametrize(
    ("policy", "expected"),
    [
        ("missing: zero", [0, 0]),
        ("missing: nan", list(struct.unpack(">HH", struct.pack(">f", math.nan)))),
        ("{missing: sentinel, sentinel: -1}", list(struct.unpack(">HH", struct.pack(">f", -1.0)))),
        ("missing: hold", list(struct.unpack(">HH", struct.pack(">f", 5.0)))),
    ],
)
def test_a_gap_is_served_as_the_missing_policy_says(tmp_path: Path, policy: str, expected: list[int]) -> None:
    field = (
        "  flow:\n    type: float\n    generator: dropout\n    normal: 5\n    probability: 1\n    duration: 10\n"
        f"    bindings:\n      modbus: {{type: float32, {policy.strip('{}')}}}\n"
    )
    engine = _engine(tmp_path, {"d.yaml": _one_field(field)})
    server = ModbusServer(engine)
    first = server.handle(struct.pack(">BHH", 4, 0, 2))
    assert first is not None and struct.unpack(">f", first[2:])[0] == 5.0
    engine.tick()
    assert engine.devices["d"].state["flow"] is None
    reply = server.handle(struct.pack(">BHH", 4, 0, 2))
    assert reply is not None and list(struct.unpack(">HH", reply[2:])) == expected


def test_an_enum_field_is_served_as_its_number_and_written_by_number(tmp_path: Path) -> None:
    device = (
        "schema: dkoi.device/v1\nid: d\ninterval: 1s\ntelemetry:\n"
        "  mode:\n    type: string\n    generator: constant\n    value: auto\n"
        "    bindings:\n      modbus: {type: uint16, enum: {stopped: 0, manual: 1, auto: 2}}\n"
        "controls:\n  set_mode:\n    type: string\n    target: mode.value\n    allowed: [stopped, manual, auto]\n"
        "    bindings:\n      modbus: {type: uint16, enum: {stopped: 0, manual: 1, auto: 2}}\n"
    )
    engine = _engine(tmp_path, {"d.yaml": device})
    server = ModbusServer(engine)
    assert _served(engine) == [2]
    assert server.handle(struct.pack(">BHH", 6, 0, 1)) == struct.pack(">BHH", 6, 0, 1)
    assert engine.devices["d"].state["mode"] == "manual"
    assert server.handle(struct.pack(">BHH", 6, 0, 9)) == bytes([0x86, 3])


def test_validate_reports_overlapping_pins_and_a_wrong_table(tmp_path: Path) -> None:
    from dkoi.core.validation import validate_path

    device = PUMP.replace("    target: 60\n", "    target: 60\n    bindings:\n      modbus: {address: 0}\n").replace(
        "    value: true\n",
        "    value: true\n  load:\n    type: int\n    generator: constant\n    value: 3\n"
        "    bindings:\n      modbus: {address: 1}\n"
        "  label:\n    type: string\n    generator: constant\n    value: x\n"
        "    bindings:\n      modbus: {table: holding, type: string, length: 2}\n",
    )
    (tmp_path / "pump.yaml").write_text(device)
    result = validate_path(tmp_path)
    messages = sorted(issue.message for issue in result.issues)
    assert messages == ["a telemetry is served from the input or discrete table"]
    (tmp_path / "pump.yaml").write_text(device.replace("table: holding, ", ""))
    assert [issue.message for issue in validate_path(tmp_path).issues] == [
        "pump.speed: input_register address 0 overlaps pump.load"
    ]


def test_the_csv_keeps_the_1_2_columns_until_the_map_uses_a_binding(tmp_path: Path) -> None:
    plain = render_modbus_map_csv(project_modbus_map(_engine(tmp_path / "a", {"pump.yaml": PUMP})).rows)
    assert plain.splitlines()[0] == "device,name,path,kind,table,address,data_type,unit,access"
    bound = PUMP.replace("    target: 60\n", "    target: 60\n    bindings:\n      modbus: {word_order: CDAB}\n")
    rows = _rows(_engine(tmp_path / "b", {"pump.yaml": bound}))
    assert (rows["pump.speed"]["encoding"], rows["pump.speed"]["word_order"]) == ("float32", "CDAB")
    assert rows["pump.controls.run"]["word_order"] == ""
