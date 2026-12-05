import shutil
import time
from pathlib import Path

import pytest

pytest_plugins = ["pytester"]

ROOT = Path(__file__).resolve().parent.parent


def test_a_test_advances_60_simulated_seconds_and_reads_modbus(pytester: pytest.Pytester, tmp_path: Path) -> None:
    project = tmp_path / "sut"
    shutil.copytree(ROOT / "examples" / "sut", project)
    pytester.makepyfile(
        f"""
        import struct
        import time

        from pymodbus.client import ModbusTcpClient


        def test_overpressure(dkoi_sim):
            sim = dkoi_sim({str(project)!r}, seed=1)
            started = time.perf_counter()
            assert sim.value("pump_01.alarms.high_pressure.active") is False
            sim.control("pump_01", "set_pressure", 11)
            sim.advance("60s")
            assert sim.elapsed == 60
            assert sim.value("pump_01.alarms.high_pressure.active") is True
            assert time.perf_counter() - started < 2

            client = ModbusTcpClient("127.0.0.1", port=sim.modbus_port)
            client.connect()
            reply = client.read_holding_registers(0, count=2)
            client.close()
            assert struct.unpack(">f", struct.pack(">HH", *reply.registers))[0] == 11.0
        """
    )
    result = pytester.runpytest("-p", "no:cacheprovider")
    result.assert_outcomes(passed=1)


def test_the_fixture_closes_the_modbus_server(pytester: pytest.Pytester, tmp_path: Path) -> None:
    project = tmp_path / "sut"
    shutil.copytree(ROOT / "examples" / "sut", project)
    pytester.makepyfile(
        f"""
        import socket

        PORT = []


        def test_open(dkoi_sim):
            PORT.append(dkoi_sim({str(project)!r}).modbus_port)


        def test_closed_afterwards():
            with socket.socket() as probe:
                assert probe.connect_ex(("127.0.0.1", PORT[0])) != 0
        """
    )
    pytester.runpytest("-p", "no:cacheprovider").assert_outcomes(passed=2)


def test_the_fixture_closes_even_with_a_client_still_connected(pytester: pytest.Pytester, tmp_path: Path) -> None:
    project = tmp_path / "sut"
    shutil.copytree(ROOT / "examples" / "sut", project)
    pytester.makepyfile(
        f"""
        import socket

        LEFT_OPEN = []


        def test_leaves_a_client_connected(dkoi_sim):
            sim = dkoi_sim({str(project)!r})
            client = socket.create_connection(("127.0.0.1", sim.modbus_port))
            LEFT_OPEN.append(client)  # still open when the fixture closes the server
        """
    )
    started = time.perf_counter()
    pytester.runpytest("-p", "no:cacheprovider").assert_outcomes(passed=1)
    assert time.perf_counter() - started < 10
