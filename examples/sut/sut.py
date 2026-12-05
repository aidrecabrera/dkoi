"""A reference system under test for dkoi's observe channels.

It polls the pump's pressure over REST. Above THRESHOLD bar it posts one alert to the dkoi sink and
writes a lower setpoint to the pump's holding register over Modbus. Run it with
`dkoi test examples/sut --sut "python sut.py"`; dkoi sets DKOI_REST_URL and DKOI_MODBUS_PORT.
"""

import json
import os
import struct
import time
import urllib.request

from pymodbus.client import ModbusTcpClient

REST = os.environ.get("DKOI_REST_URL", "http://127.0.0.1:18321")
MODBUS_PORT = int(os.environ.get("DKOI_MODBUS_PORT", "15321"))
THRESHOLD = float(os.environ.get("SUT_THRESHOLD", "8"))
SAFE_SETPOINT = 5.0


def pressure() -> float | None:
    try:
        with urllib.request.urlopen(f"{REST}/devices/pump_01/telemetry", timeout=1) as response:
            return float(json.load(response)["pressure"])
    except (OSError, ValueError, KeyError):
        return None  # dkoi is starting, or the pump is in a dropout


def alert(value: float) -> None:
    body = json.dumps({"device": "pump_01", "level": "HIGH", "pressure": value}).encode()
    request = urllib.request.Request(f"{REST}/sink/alerts", body, {"Content-Type": "application/json"})
    urllib.request.urlopen(request, timeout=1).close()


def lower_setpoint() -> None:
    client = ModbusTcpClient("127.0.0.1", port=MODBUS_PORT)
    client.connect()
    high, low = struct.unpack(">HH", struct.pack(">f", SAFE_SETPOINT))
    client.write_registers(0, [high, low])  # set_pressure: float32, high word first
    client.close()


def main() -> None:
    alerted = False
    while True:
        value = pressure()
        if value is not None and value > THRESHOLD and not alerted:
            alert(value)
            lower_setpoint()
            alerted = True
        elif value is not None and value < THRESHOLD - 1:
            alerted = False
        time.sleep(0.05)


if __name__ == "__main__":
    main()
