import asyncio
import signal
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path

import pytest

from dkoi.core.adapters import AdapterManager
from dkoi.core.engine import Engine
from dkoi.shell.modbus_server import ModbusServer

SCHEMA = """\
schema: dkoi.device/v1
id: pump
interval: 1s
telemetry:
  pressure:
    type: float
    generator: constant
    value: 4.5
  starts:
    type: int
    generator: constant
    value: -3
  running:
    type: bool
    generator: constant
    value: true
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
"""


@pytest.fixture
def engine(tmp_path: Path) -> Engine:
    (tmp_path / "pump.yaml").write_text(SCHEMA)
    engine = Engine()
    engine.load_path(tmp_path)
    return engine


def test_map_addresses_are_served(engine: Engine) -> None:
    server = ModbusServer(engine)
    reply = server.handle(struct.pack(">BHH", 4, 0, 5))
    assert reply[:2] == bytes([4, 10])
    words = struct.unpack(">5H", reply[2:])
    assert struct.unpack(">f", struct.pack(">HH", *words[:2]))[0] == 4.5
    assert struct.unpack(">h", struct.pack(">H", words[4]))[0] == -3
    assert server.handle(struct.pack(">BHH", 2, 0, 1)) == bytes([2, 1, 1])


def test_register_write_applies_the_control(engine: Engine) -> None:
    server = ModbusServer(engine)
    high, low = struct.unpack(">HH", struct.pack(">f", 42.0))
    request = struct.pack(">BHHBHH", 16, 0, 2, 4, high, low)
    assert server.handle(request) == request[:5]
    assert engine.devices["pump"].telemetry_generators["speed"].target == 42.0  # type: ignore[attr-defined]
    assert server.handle(struct.pack(">BHH", 3, 0, 2)) == bytes([3, 4]) + struct.pack(">HH", high, low)


def test_errors_use_modbus_exception_codes(engine: Engine) -> None:
    server = ModbusServer(engine)
    assert server.handle(struct.pack(">BHH", 4, 99, 1)) == bytes([0x84, 2])
    assert server.handle(bytes([0x2B])) == bytes([0xAB, 1])
    high, low = struct.unpack(">HH", struct.pack(">f", 500.0))
    assert server.handle(struct.pack(">BHHBHH", 16, 0, 2, 4, high, low)) == bytes([0x90, 3])


async def test_tcp_round_trip(engine: Engine) -> None:
    server = ModbusServer(engine, "127.0.0.1", 0)
    task = asyncio.create_task(server.start())
    while server._server is None or not server._server.sockets:
        await asyncio.sleep(0.01)
    port = server._server.sockets[0].getsockname()[1]
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    writer.write(struct.pack(">HHHBBHH", 7, 0, 6, 1, 4, 0, 2))
    header = await reader.readexactly(7)
    assert struct.unpack(">HHHB", header) == (7, 0, 7, 1)
    body = await reader.readexactly(6)
    assert struct.unpack(">f", body[2:])[0] == 4.5
    writer.close()
    task.cancel()
    await server.stop()


async def test_stopping_the_transports_closes_a_modbus_client_that_stays_connected(engine: Engine) -> None:
    server = ModbusServer(engine, "127.0.0.1", 0)
    adapters = AdapterManager(engine.bus.stats)
    adapters.add(server)
    adapters.start()
    while server._server is None or not server._server.sockets:
        await asyncio.sleep(0.01)
    port = server._server.sockets[0].getsockname()[1]
    _reader, writer = await asyncio.open_connection("127.0.0.1", port)

    stopping = asyncio.create_task(adapters.stop())
    await asyncio.wait({stopping}, timeout=5)
    stopped_with_client_connected = stopping.done()
    writer.close()  # frees a stop that still waits, so a failure does not hang the run
    await stopping

    assert stopped_with_client_connected


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def test_serve_exits_on_ctrl_c_while_a_modbus_client_stays_connected(tmp_path: Path) -> None:
    (tmp_path / "pump.yaml").write_text(SCHEMA)
    modbus_port, http_port = _free_port(), _free_port()
    dkoi = Path(sys.executable).with_name("dkoi")
    command = [str(dkoi), "serve", str(tmp_path), "--host", "127.0.0.1", "--port", str(http_port)]
    command += ["--modbus-host", "127.0.0.1", "--modbus-port", str(modbus_port)]
    server = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.monotonic() + 20
    client = None
    while client is None and time.monotonic() < deadline:
        try:
            client = socket.create_connection(("127.0.0.1", modbus_port))
        except OSError:
            time.sleep(0.1)
    assert client is not None
    time.sleep(0.5)

    server.send_signal(signal.SIGINT)
    try:
        exit_code = server.wait(timeout=10)
    finally:
        server.kill()
        client.close()

    assert exit_code == 0
