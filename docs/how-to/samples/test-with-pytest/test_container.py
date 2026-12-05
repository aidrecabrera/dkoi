from pymodbus.client import ModbusTcpClient

from dkoi.testcontainers import DkoiContainer


def test_modbus_in_a_container():
    with DkoiContainer("examples/sut") as dkoi:
        host = dkoi.get_container_host_ip()
        port = dkoi.get_modbus_port()
        client = ModbusTcpClient(host, port=port)
        assert client.connect()
        client.close()
