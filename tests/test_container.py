"""The container image through the Testcontainers module.

It needs Docker and an image: CI builds it and sets DKOI_TEST_IMAGE; without it the test is skipped.
"""

import os
import shutil
import struct
from pathlib import Path

import pytest

IMAGE = os.environ.get("DKOI_TEST_IMAGE")
pytestmark = pytest.mark.skipif(not IMAGE, reason="set DKOI_TEST_IMAGE to an image of dkoi")

ROOT = Path(__file__).resolve().parent.parent


def test_the_container_serves_the_project_and_its_modbus_registers(tmp_path: Path) -> None:
    from pymodbus.client import ModbusTcpClient

    from dkoi.testcontainers import DkoiContainer

    project = tmp_path / "sut"
    shutil.copytree(ROOT / "examples" / "sut", project)
    assert IMAGE is not None
    with DkoiContainer(project, image=IMAGE) as dkoi:
        client = ModbusTcpClient(dkoi.get_container_host_ip(), port=dkoi.get_modbus_port())
        assert client.connect()
        reply = client.read_holding_registers(0, count=2)
        client.close()
        assert struct.unpack(">f", struct.pack(">HH", *reply.registers))[0] == 6.0
