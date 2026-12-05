import struct

from pymodbus.client import ModbusTcpClient

ALARM = "pump_01.alarms.high_pressure.active"


def test_overpressure_raises_the_alarm(dkoi_sim):
    sim = dkoi_sim("examples/sut", seed=1)
    sim.control("pump_01", "set_pressure", 11)
    sim.advance("60s")
    assert sim.value(ALARM) is True

    port = sim.modbus_port
    client = ModbusTcpClient("127.0.0.1", port=port)
    client.connect()
    reply = client.read_holding_registers(0, count=2)
    client.close()
    raw = struct.pack(">HH", *reply.registers)
    assert struct.unpack(">f", raw)[0] == 11.0
