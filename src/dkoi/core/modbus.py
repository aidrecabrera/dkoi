import csv
import io
import math
import struct
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

import yaml

if TYPE_CHECKING:
    from dkoi.core.engine import Engine
    from dkoi.core.schema import ModbusBindingConfig

ModbusTable = Literal["input_register", "holding_register", "discrete_input", "coil"]

# reference number of protocol address 0 in each table, as the map's address column writes them
BASE: dict[ModbusTable, int] = {"coil": 1, "discrete_input": 10001, "input_register": 30001, "holding_register": 40001}
TABLE_NAMES: dict[str, ModbusTable] = {
    "input": "input_register",
    "holding": "holding_register",
    "discrete": "discrete_input",
    "coil": "coil",
    "input_register": "input_register",
    "holding_register": "holding_register",
    "discrete_input": "discrete_input",
}
BIT_TABLES = frozenset({"coil", "discrete_input"})
LOCK_FILENAME = "dkoi.lock.yaml"
LOCK_SCHEMA = "dkoi.lock/v1"

_WIDTHS = {
    "int16": 1,
    "uint16": 1,
    "bitfield": 1,
    "int32": 2,
    "uint32": 2,
    "float32": 2,
    "int64": 4,
    "uint64": 4,
    "float64": 4,
    "bool": 1,
}
_INT_FORMATS = {"int16": "h", "uint16": "H", "int32": "i", "uint32": "I", "int64": "q", "uint64": "Q"}
_NUMERIC_TYPES = {"float", "double", "number", "int", "integer"}
_FLOAT_TYPES = {"float", "double", "number"}
_BOOL_TYPES = {"bool", "boolean"}


@dataclass(frozen=True)
class Encoding:
    """How one value maps to registers. engineering value = register value x scale + offset."""

    type: str = "int16"
    word_order: str = "ABCD"
    scale: float = 1.0
    offset: float = 0.0
    length: int = 1
    missing: str = "zero"
    sentinel: float | None = None
    enum: tuple[tuple[str, int], ...] = ()
    overflow: str = "clamp"

    @property
    def width(self) -> int:
        return self.length if self.type == "string" else _WIDTHS[self.type]


@dataclass(frozen=True)
class ModbusMapRow:
    device: str
    name: str
    path: str
    kind: Literal["telemetry", "control"]
    table: ModbusTable
    address: int
    data_type: str
    unit: str
    access: Literal["read", "write"]
    unit_id: int | None = None
    register: int = 0
    encoding: Encoding = field(default_factory=Encoding)

    @property
    def width(self) -> int:
        return 1 if self.table in BIT_TABLES else self.encoding.width


@dataclass
class ModbusMap:
    rows: list[ModbusMapRow]
    lock: dict[str, Any]
    problems: list[str] = field(default_factory=list)


def default_encoding(type_name: str) -> Encoding:
    kind = type_name.lower()
    if kind in _BOOL_TYPES:
        return Encoding(type="bool")
    return Encoding(type="float32" if kind in _FLOAT_TYPES else "int16")


def register_width(type_name: str) -> int:
    """Registers of a field without a binding: 2 for a float and 1 otherwise."""
    return default_encoding(type_name).width


def encoding_from_binding(type_name: str, binding: "ModbusBindingConfig | None") -> Encoding:
    base = default_encoding(type_name)
    if binding is None:
        return base
    return replace(
        base,
        type=binding.type or base.type,
        word_order=binding.word_order,
        scale=binding.scale,
        offset=binding.offset,
        length=binding.length or 1,
        missing=binding.missing,
        sentinel=binding.sentinel,
        enum=tuple(sorted((binding.enum or {}).items(), key=lambda item: item[1])),
        overflow=binding.overflow,
    )


def _order(data: bytes, word_order: str) -> list[int]:
    """Split big-endian bytes into registers in the given order: A is the most significant byte."""
    words = [data[i : i + 2] for i in range(0, len(data), 2)]
    if word_order in ("BADC", "DCBA"):
        words = [word[::-1] for word in words]
    if word_order in ("CDAB", "DCBA"):
        words.reverse()
    return [int.from_bytes(word, "big") for word in words]


def _unorder(registers: list[int], word_order: str) -> bytes:
    words = [(register & 0xFFFF).to_bytes(2, "big") for register in registers]
    if word_order in ("CDAB", "DCBA"):
        words.reverse()
    if word_order in ("BADC", "DCBA"):
        words = [word[::-1] for word in words]
    return b"".join(words)


def _integer(number: float, encoding: Encoding) -> int:
    fmt = _INT_FORMATS[encoding.type]
    bits = struct.calcsize(fmt) * 8
    signed = fmt.islower()
    low, high = (-(1 << (bits - 1)), (1 << (bits - 1)) - 1) if signed else (0, (1 << bits) - 1)
    if isinstance(number, int):
        value = number
    else:  # half away from zero, as for type: int
        value = int(math.copysign(math.floor(abs(number) + 0.5), number))
    if encoding.overflow == "wrap":
        value %= 1 << bits
        return value - (1 << bits) if signed and value > high else value
    return max(low, min(high, value))


def encode_value(value: Any, encoding: Encoding) -> list[int] | None:
    """The registers for a value, or None when the value is missing and the policy is hold."""
    if encoding.type == "string":
        data = (value if isinstance(value, str) else "" if value is None else str(value)).encode("utf-8")
        return _order(data[: 2 * encoding.length].ljust(2 * encoding.length, b"\0"), "ABCD")
    if isinstance(value, str) and encoding.enum:
        value = dict(encoding.enum).get(value)
    if isinstance(value, bool):
        value = int(value)
    if encoding.type == "bitfield" and isinstance(value, list | tuple):
        value = sum(1 << i for i, bit in enumerate(value) if bit)
    if not isinstance(value, int | float) or (isinstance(value, float) and not math.isfinite(value)):
        return _encode_missing(encoding)
    return _encode_number(_raw(value, encoding), encoding)


def _unscaled(encoding: Encoding) -> bool:
    return encoding.scale == 1 and encoding.offset == 0


def _raw(value: float, encoding: Encoding) -> float:
    if encoding.type == "bitfield" or _unscaled(encoding):
        return value  # an int stays exact: a float has 53 bits, a uint64 has 64
    return (value - encoding.offset) / encoding.scale


def _encode_missing(encoding: Encoding) -> list[int] | None:
    if encoding.missing == "hold":
        return None
    if encoding.missing == "sentinel" and encoding.sentinel is not None:
        return _encode_number(encoding.sentinel, encoding)
    if encoding.missing == "nan" and encoding.type in ("float32", "float64"):
        return _encode_number(math.nan, encoding)
    return [0] * encoding.width


def _encode_number(raw: float, encoding: Encoding) -> list[int]:
    if encoding.type == "float32":
        return _order(struct.pack(">f", raw), encoding.word_order)
    if encoding.type == "float64":
        return _order(struct.pack(">d", raw), encoding.word_order)
    if encoding.type in ("bool",):
        return [1 if raw else 0]
    kind = "uint16" if encoding.type == "bitfield" else encoding.type
    integer = _integer(raw, replace(encoding, type=kind))
    return _order(struct.pack(">" + _INT_FORMATS[kind], integer), encoding.word_order)


def decode_value(registers: list[int], encoding: Encoding) -> Any:
    if encoding.type == "string":
        return _unorder(registers, "ABCD").rstrip(b"\0").decode("utf-8", errors="replace")
    data = _unorder(registers, encoding.word_order)
    if encoding.type == "float32":
        raw: float = struct.unpack(">f", data)[0]
    elif encoding.type == "float64":
        raw = struct.unpack(">d", data)[0]
    else:
        kind = "uint16" if encoding.type == "bitfield" else encoding.type
        raw = struct.unpack(">" + _INT_FORMATS[kind], data)[0]
        if encoding.type == "bitfield":
            return raw
        names = {number: name for name, number in encoding.enum}
        if names:
            return names.get(int(raw), raw)
    if _unscaled(encoding):
        return raw
    return raw * encoding.scale + encoding.offset


@dataclass
class _Point:
    device: str
    name: str
    path: str
    kind: Literal["telemetry", "control"]
    table: ModbusTable
    data_type: str
    unit: str
    encoding: Encoding
    binding: "ModbusBindingConfig | None"


def _points(engine: "Engine") -> list[_Point]:
    points: list[_Point] = []
    for device in sorted(engine.devices.values(), key=lambda item: item.id):
        for name in sorted(device.telemetry):
            signal = device.telemetry[name]
            binding = signal.bindings.modbus if signal.bindings else None
            point = _point(device.id, name, f"{device.id}.{name}", "telemetry", signal.type, binding)
            if point:
                points.append(replace(point, unit=signal.unit or ""))
        for name in sorted(device.controls):
            control = device.controls[name]
            binding = control.bindings.modbus if control.bindings else None
            point = _point(device.id, name, f"{device.id}.controls.{name}", "control", control.type, binding)
            if point:
                points.append(point)
    return points


def _point(
    device: str,
    name: str,
    path: str,
    kind: Literal["telemetry", "control"],
    type_name: str,
    binding: "ModbusBindingConfig | None",
) -> _Point | None:
    lowered = type_name.lower()
    if binding is not None and binding.table:
        table = TABLE_NAMES[binding.table]
        if (table in ("input_register", "discrete_input")) != (kind == "telemetry"):
            return None
    elif lowered in _BOOL_TYPES:
        table = "discrete_input" if kind == "telemetry" else "coil"
    elif lowered in _NUMERIC_TYPES or (binding is not None and binding.type):
        table = "input_register" if kind == "telemetry" else "holding_register"
    else:
        return None
    encoding = Encoding(type="bool") if table in BIT_TABLES else encoding_from_binding(type_name, binding)
    return _Point(device, name, path, kind, table, type_name, "", encoding, binding)


def build_modbus_map(engine: "Engine", lock: dict[str, Any] | None = None) -> list[ModbusMapRow]:
    return allocate(engine, lock).rows


def allocate(engine: "Engine", lock: dict[str, Any] | None = None) -> ModbusMap:
    """Place every mapped field: pinned bindings first, then the locked addresses, then new fields after them."""
    settings = engine.modbus_settings
    per_device = settings.units == "per_device"
    mode = "per_device" if per_device else "shared"
    previous = lock.get("modbus", {}) if lock else {}
    if previous.get("units", "shared") != mode:
        previous = {}  # a lock from the other unit mode describes other address spaces
    locked_points: dict[str, dict[str, Any]] = dict(previous.get("points") or {})
    units: dict[str, int] = dict(previous.get("unit_ids") or {})
    points = _points(engine)
    problems: list[str] = []

    if per_device:
        for device in sorted({point.device for point in points}):
            if device not in units:
                units[device] = max(units.values(), default=0) + 1

    def unit_of(point: _Point) -> int | None:
        if not per_device:
            return None
        if point.binding is not None and point.binding.unit is not None:
            return point.binding.unit
        return units[point.device]

    occupied: dict[tuple[int | None, ModbusTable], dict[int, str]] = {}

    def free(space: tuple[int | None, ModbusTable], start: int, width: int) -> bool:
        cells = occupied.setdefault(space, {})
        return start >= 0 and start + width <= 0x10000 and all(a not in cells for a in range(start, start + width))

    def take(space: tuple[int | None, ModbusTable], start: int, width: int, owner: str) -> None:
        cells = occupied.setdefault(space, {})
        for address in range(start, start + width):
            cells[address] = owner

    placed: dict[str, tuple[int | None, ModbusTable, int]] = {}
    width_of = {point.path: (1 if point.table in BIT_TABLES else point.encoding.width) for point in points}

    for point in points:
        if point.binding is None or point.binding.address is None:
            continue
        space, start, width = (unit_of(point), point.table), point.binding.address, width_of[point.path]
        cells = occupied.get(space, {})
        clash = sorted({cells[a] for a in range(start, start + width) if a in cells})
        if clash or start + width > 0x10000:
            where = f"overlaps {', '.join(str(c) for c in clash)}" if clash else "runs past address 65535"
            problems.append(f"{point.path}: {point.table} address {start} {where}")
            continue
        take(space, start, width, point.path)
        placed[point.path] = (space[0], point.table, start)

    paths = {point.path for point in points}
    for path, entry in sorted(locked_points.items()):
        if path in placed:
            continue
        table = entry.get("table")
        if table not in BASE:
            continue
        space = (entry.get("unit"), table)
        width = width_of.get(path, int(entry.get("width", 1)))
        current = next((p for p in points if p.path == path), None)
        if current is not None and (current.table != table or unit_of(current) != entry.get("unit")):
            continue
        if free(space, int(entry["address"]), width):
            take(space, int(entry["address"]), width, path)
            if path in paths:
                placed[path] = (space[0], table, int(entry["address"]))

    for point in points:
        if point.path in placed:
            continue
        if point.binding is not None and point.binding.address is not None:
            continue
        space = (unit_of(point), point.table)
        cells = occupied.setdefault(space, {})
        start = max(cells, default=-1) + 1
        if not free(space, start, width_of[point.path]):
            problems.append(f"{point.path}: no free {point.table} address on unit {space[0]}")
            continue
        take(space, start, width_of[point.path], point.path)
        placed[point.path] = (space[0], point.table, start)

    rows = []
    for point in points:
        if point.path not in placed:
            continue
        unit_id, table, register = placed[point.path]
        rows.append(
            ModbusMapRow(
                device=point.device,
                name=point.name,
                path=point.path,
                kind=point.kind,
                table=table,
                address=BASE[table] + register,
                data_type=point.data_type,
                unit=point.unit,
                access="read" if point.kind == "telemetry" else "write",
                unit_id=unit_id,
                register=register,
                encoding=point.encoding,
            )
        )

    new_points = {path: entry for path, entry in locked_points.items() if path not in paths}
    for row in rows:
        new_points[row.path] = {"unit": row.unit_id, "table": row.table, "address": row.register, "width": row.width}
    section: dict[str, Any] = {"units": mode}
    if per_device:
        section["unit_ids"] = dict(sorted(units.items()))
    section["points"] = dict(sorted(new_points.items()))
    others = {key: value for key, value in (lock or {}).items() if key not in ("schema", "modbus")}
    return ModbusMap(rows=rows, lock={"schema": LOCK_SCHEMA, "modbus": section, **others}, problems=problems)


_LOCK_HEADER = (
    "# Written by dkoi. Commit this file with the schemas: it keeps Modbus addresses from moving\n"
    "# when a field or a device is added. A removed field keeps its address; delete its line to free it.\n"
)


def lock_path(engine: "Engine") -> Path | None:
    if engine.project_file is None or not engine.modbus_settings.lock:
        return None
    return engine.project_file.parent / LOCK_FILENAME


def read_lock(path: Path | None) -> dict[str, Any] | None:
    if path is None or not path.is_file():
        return None
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("schema") != LOCK_SCHEMA:
        raise ValueError(f"{path} is not a {LOCK_SCHEMA} file")
    return data


def render_lock(lock: dict[str, Any]) -> str:
    return _LOCK_HEADER + yaml.safe_dump(lock, sort_keys=False, default_flow_style=None, width=120)


def project_modbus_map(engine: "Engine", *, write: bool = True) -> ModbusMap:
    """The map of a loaded engine, keeping the addresses in the project's lockfile and recording new ones.

    A device folder without a project file has no lockfile; its addresses follow the default allocation.
    """
    path = lock_path(engine)
    lock = read_lock(path)
    result = allocate(engine, lock)
    if write and path is not None and result.lock != lock:
        try:
            path.write_text(render_lock(result.lock), encoding="utf-8")
        except OSError as error:
            result.problems.append(f"could not write {path}: {error.strerror}; addresses are not pinned")
    return result


_COLUMNS = ["device", "name", "path", "kind", "table", "address", "data_type", "unit", "access"]
# written only for a map that uses bindings or per-device units, so an older map stays byte for byte
_EXTENDED_COLUMNS = ["unit_id", "register", "encoding", "word_order", "scale", "offset"]


def is_extended(rows: list[ModbusMapRow]) -> bool:
    """True when some row has a unit id or an encoding other than the default."""
    return any(row.unit_id is not None or row.encoding != default_encoding(row.data_type) for row in rows)


def extended_fields(row: ModbusMapRow) -> dict[str, Any]:
    encoding = row.encoding
    return {
        "unit_id": "" if row.unit_id is None else row.unit_id,
        "register": row.register,
        "encoding": f"string({encoding.length})" if encoding.type == "string" else encoding.type,
        "word_order": encoding.word_order if row.width > 1 and encoding.type != "string" else "",
        "scale": _number(encoding.scale),
        "offset": _number(encoding.offset),
    }


def render_modbus_map_csv(rows: list[ModbusMapRow], extended: bool | None = None) -> str:
    """The register map as CSV. extended adds the unit id, the 0-based register and the encoding;
    by default they are added only when the map uses them."""
    if extended is None:
        extended = is_extended(rows)
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=_COLUMNS + (_EXTENDED_COLUMNS if extended else []), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        values = {name: getattr(row, name) for name in _COLUMNS}
        writer.writerow(values | (extended_fields(row) if extended else {}))
    return output.getvalue()


def _number(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else repr(value)
