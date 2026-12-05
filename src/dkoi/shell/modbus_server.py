import asyncio
import struct
from typing import Any

from dkoi.core.adapters import TransportDocs
from dkoi.core.engine import Engine
from dkoi.core.modbus import (
    BIT_TABLES,
    ModbusMapRow,
    ModbusTable,
    decode_value,
    default_encoding,
    encode_value,
    project_modbus_map,
)

_READ_TABLES: dict[int, ModbusTable] = {1: "coil", 2: "discrete_input", 3: "holding_register", 4: "input_register"}
_MAX_BITS, _MAX_REGISTERS = 2000, 125

ILLEGAL_FUNCTION, ILLEGAL_ADDRESS, ILLEGAL_VALUE = 1, 2, 3
GATEWAY_PATH_UNAVAILABLE = 0x0A  # no device answers on this unit id
GATEWAY_TARGET_FAILED = 0x0B  # the gateway path is up, but the device behind it does not answer


class _DeviceOffline(Exception):
    """A request touches a device in a scenario dropout; mode says whether to answer at all."""

    def __init__(self, mode: str) -> None:
        super().__init__(mode)
        self.mode = mode


class ModbusError(Exception):
    def __init__(self, code: int) -> None:
        super().__init__(code)
        self.code = code


def encode(value: Any, data_type: str) -> list[int]:
    return encode_value(value, default_encoding(data_type)) or [0] * default_encoding(data_type).width


def decode(words: list[int], data_type: str) -> float | int:
    value: float | int = decode_value(words, default_encoding(data_type))
    return value


class ModbusServer:
    name = "modbus"
    connects = True

    def __init__(self, engine: Engine, host: str = "0.0.0.0", port: int = 5020) -> None:
        self.engine = engine
        self.host = host
        self.port = port
        self.partial_write = engine.modbus_settings.partial_write
        self.rows = project_modbus_map(engine).rows
        self.unit_ids = {row.unit_id for row in self.rows if row.unit_id is not None}
        self._cells: dict[tuple[int | None, ModbusTable, int], tuple[ModbusMapRow, int]] = {}
        for row in self.rows:
            for index in range(row.width):
                self._cells[(row.unit_id, row.table, row.register + index)] = (row, index)
        self._last: dict[str, list[int]] = {}
        self._pending: dict[str, dict[int, int]] = {}
        self._delay = 0.0
        self._server: asyncio.Server | None = None
        self._clients: set[asyncio.StreamWriter] = set()
        self._closing = False
        self._stop_requested = asyncio.Event()

    async def start(self) -> None:
        self._closing = False
        self._stop_requested.clear()
        self._server = await asyncio.start_server(self._serve_client, self.host, self.port)
        stats = self.engine.bus.stats(self.name)
        stats.connected = True
        try:
            # serve until stop() or a cancel. Not serve_forever(): a cancel there waits for
            # every client to hang up before this task can close them
            await self._stop_requested.wait()
        finally:
            stats.connected = False
            self._close()

    async def stop(self) -> None:
        if self._server:
            self._stop_requested.set()
            self._close()
            # since Python 3.12.1 wait_closed waits for every connection
            await self._server.wait_closed()

    def _close(self) -> None:
        if self._server is None:
            return
        self._closing = True
        self._server.close()
        for writer in list(self._clients):
            writer.close()

    def docs(self) -> TransportDocs:
        return TransportDocs(
            name=self.name,
            transport="modbus-tcp",
            details={"host": self.host, "port": self.port, "rows": len(self.rows)},
        )

    async def _serve_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        if self._closing:
            # accepted just before stop(), which did not see this client: close it here
            writer.close()
            return
        self._clients.add(writer)
        try:
            while True:
                transaction, _protocol, length, unit = struct.unpack(">HHHB", await reader.readexactly(7))
                if length < 2:
                    break
                self._delay = 0.0
                reply = self.handle(await reader.readexactly(length - 1), unit)
                if self._delay > 0:
                    await asyncio.sleep(self._delay)
                if reply is None:
                    continue
                writer.write(struct.pack(">HHHB", transaction, 0, len(reply) + 1, unit) + reply)
                await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            self._clients.discard(writer)
            writer.close()

    def handle(self, pdu: bytes, unit: int | None = None) -> bytes | None:
        """Answer one request PDU (function code and data) with a response PDU, or None for no answer.

        unit is the unit id of the request. With `units: per_device` it selects the device's address space;
        otherwise every unit id reads the same shared space.
        """
        function = pdu[0]
        try:
            if self.unit_ids and unit not in self.unit_ids:
                raise ModbusError(GATEWAY_PATH_UNAVAILABLE)
            space = unit if self.unit_ids else None
            return bytes([function]) + self._dispatch(function, pdu[1:], space)
        except ModbusError as error:
            return bytes([function | 0x80, error.code])
        except _DeviceOffline as offline:
            if offline.mode == "gateway_target_failed":
                return bytes([function | 0x80, GATEWAY_TARGET_FAILED])
            return None
        except (struct.error, IndexError):
            return bytes([function | 0x80, ILLEGAL_VALUE])

    def _dispatch(self, function: int, body: bytes, unit: int | None) -> bytes:
        if function in _READ_TABLES:
            start, count = struct.unpack(">HH", body[:4])
            table = _READ_TABLES[function]
            if table in BIT_TABLES:
                if not 1 <= count <= _MAX_BITS:
                    raise ModbusError(ILLEGAL_VALUE)
                return _pack_bits([self._read_bit(unit, table, start + i) for i in range(count)])
            if not 1 <= count <= _MAX_REGISTERS:
                raise ModbusError(ILLEGAL_VALUE)
            words = [self._read_word(unit, table, start + i) for i in range(count)]
            return bytes([2 * count]) + struct.pack(f">{count}H", *words)
        if function == 5:
            address, raw = struct.unpack(">HH", body[:4])
            if raw not in (0xFF00, 0x0000):
                raise ModbusError(ILLEGAL_VALUE)
            self._write_coils(unit, address, [raw == 0xFF00])
            return body[:4]
        if function == 6:
            address, raw = struct.unpack(">HH", body[:4])
            self._write_registers(unit, address, [raw])
            return body[:4]
        if function == 15:
            start, count, size = struct.unpack(">HHB", body[:5])
            if not 1 <= count <= 1968 or size != (count + 7) // 8 or len(body) < 5 + size:
                raise ModbusError(ILLEGAL_VALUE)
            self._write_coils(unit, start, [bool(body[5 + i // 8] >> (i % 8) & 1) for i in range(count)])
            return body[:4]
        if function == 16:
            start, count, size = struct.unpack(">HHB", body[:5])
            if not 1 <= count <= 123 or size != 2 * count:
                raise ModbusError(ILLEGAL_VALUE)
            self._write_registers(unit, start, list(struct.unpack(f">{count}H", body[5 : 5 + size])))
            return body[:4]
        raise ModbusError(ILLEGAL_FUNCTION)

    def _cell(self, unit: int | None, table: ModbusTable, address: int) -> tuple[ModbusMapRow, int]:
        cell = self._cells.get((unit, table, address))
        if cell is None:
            raise ModbusError(ILLEGAL_ADDRESS)
        device = cell[0].device
        if self.engine.is_offline(device):
            raise _DeviceOffline(self.engine.dropout_modbus(device))
        for fault in self.engine.active_faults(device):
            if fault.kind == "modbus_no_response":
                raise _DeviceOffline("silent")
            if fault.kind == "modbus_exception" and isinstance(fault.code, int):
                raise ModbusError(fault.code)
            if fault.kind == "modbus_delay":
                self._delay = max(self._delay, fault.delay)
        return cell

    def _value(self, row: ModbusMapRow) -> Any:
        device = self.engine.devices[row.device]
        if row.kind == "control":
            return device.control_value(row.name)
        return device.state.get(row.name)

    def _read_bit(self, unit: int | None, table: ModbusTable, address: int) -> bool:
        row, _ = self._cell(unit, table, address)
        return bool(self._value(row))

    def _read_word(self, unit: int | None, table: ModbusTable, address: int) -> int:
        row, index = self._cell(unit, table, address)
        words = encode_value(self._value(row), row.encoding)
        if words is None:
            words = self._last.get(row.path, [0] * row.width)
        self._last[row.path] = words
        return words[index]

    def _write_coils(self, unit: int | None, start: int, bits: list[bool]) -> None:
        rows = [self._cell(unit, "coil", start + i)[0] for i in range(len(bits))]
        for row, bit in zip(rows, bits, strict=True):
            self._apply(row, bit)

    def _write_registers(self, unit: int | None, start: int, words: list[int]) -> None:
        """Apply each control that the write covers. A write to part of a value is refused (exception 3),
        or under partial_write: buffer is held until every word of the value has been written."""
        touched: dict[str, tuple[ModbusMapRow, dict[int, int]]] = {}
        for offset, word in enumerate(words):
            row, index = self._cell(unit, "holding_register", start + offset)
            touched.setdefault(row.path, (row, {}))[1][index] = word
        complete: list[tuple[ModbusMapRow, list[int]]] = []
        for path, (row, written) in touched.items():
            if len(written) < row.width and self.partial_write == "reject":
                raise ModbusError(ILLEGAL_VALUE)
        for path, (row, written) in touched.items():
            merged = self._pending.pop(path, {}) | written
            if len(merged) < row.width:
                self._pending[path] = merged
            else:
                complete.append((row, [merged[i] for i in range(row.width)]))
        for row, value_words in sorted(complete, key=lambda item: item[0].register):
            self._apply(row, decode_value(value_words, row.encoding))

    def _apply(self, row: ModbusMapRow, value: Any) -> None:
        try:
            self.engine.devices[row.device].apply_control(row.name, value)
        except (ValueError, TypeError) as error:
            raise ModbusError(ILLEGAL_VALUE) from error
        write = {"table": row.table, "register": row.register, "address": row.address, "control": row.name}
        self.engine.record_write("modbus_writes", row.device, write | {"value": value})


def _pack_bits(bits: list[bool]) -> bytes:
    packed = bytearray((len(bits) + 7) // 8)
    for i, bit in enumerate(bits):
        if bit:
            packed[i // 8] |= 1 << (i % 8)
    return bytes([len(packed)]) + bytes(packed)
