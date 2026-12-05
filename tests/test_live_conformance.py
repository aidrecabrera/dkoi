"""`dkoi test-adapters --live` reads every transport with a real client and compares it with REST.

Each test that expects a failure breaks one encoder on purpose, the way a real bug would, and
checks that the run fails and names the register, node or device.
"""

import getpass
import shutil
import socket
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

import dkoi.core.modbus as modbus
import dkoi.shell.mqtt_client as mqtt_client
import dkoi.shell.opcua_server as opcua_server
from dkoi.core.engine import Engine
from dkoi.shell.conformance import AdapterConformanceFinding
from dkoi.shell.live_conformance import run_live_conformance
from dkoi.shell.mqtt_client import MqttSettings

EXAMPLES = Path(__file__).resolve().parent.parent / "schemas"


def _examples() -> Engine:
    engine = Engine()
    engine.load_path(EXAMPLES)
    engine.configure_runtime(seed=1)
    return engine


def _failed(findings: list[AdapterConformanceFinding], surface: str) -> list[AdapterConformanceFinding]:
    return [f for f in findings if f.surface == f"live {surface}" and not f.passed]


async def test_a_live_run_over_the_six_examples_passes() -> None:
    findings = await run_live_conformance(_examples(), 3)
    assert [f for f in findings if not f.passed] == []
    surfaces = {f.surface for f in findings}
    assert surfaces == {"live modbus", "live opcua"}
    assert sum(1 for f in findings if f.surface == "live modbus") == 27


async def test_a_word_swap_in_the_modbus_encoder_fails_and_names_the_register(monkeypatch: pytest.MonkeyPatch) -> None:
    real = modbus._order

    def swapped(data: bytes, word_order: str) -> list[int]:
        return list(reversed(real(data, word_order)))

    monkeypatch.setattr(modbus, "_order", swapped)
    findings = await run_live_conformance(_examples(), 1, opcua=False)
    failed = {f.subject for f in _failed(findings, "modbus")}
    assert "fleet_vehicle_01.battery_soc (input_register 30001)" in failed


async def test_a_wrong_opcua_value_fails_and_names_the_node(monkeypatch: pytest.MonkeyPatch) -> None:
    real = opcua_server.OpcUaServer._read

    def off_by_one(self: opcua_server.OpcUaServer, item: object) -> object:
        value = real(self, item)  # type: ignore[arg-type]
        return value + 1 if isinstance(value, float) else value

    monkeypatch.setattr(opcua_server.OpcUaServer, "_read", off_by_one)
    findings = await run_live_conformance(_examples(), 1)
    assert "nsu=urn:dkoi;s=dkoi/fleet_vehicle_01/Telemetry/battery_soc" in {
        f.subject for f in _failed(findings, "opcua")
    }
    assert _failed(findings, "modbus") == []


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port: int = probe.getsockname()[1]
        return port


@pytest.fixture
def broker(tmp_path: Path) -> Iterator[int]:
    if not shutil.which("mosquitto"):
        pytest.skip("needs mosquitto")
    port = _free_port()
    (tmp_path / "mosquitto.conf").write_text(
        f"listener {port} 127.0.0.1\nallow_anonymous true\nuser {getpass.getuser()}\n"
    )
    process = subprocess.Popen(
        ["mosquitto", "-c", str(tmp_path / "mosquitto.conf")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    try:
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            try:
                socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
                break
            except OSError:
                time.sleep(0.05)
        yield port
    finally:
        process.terminate()
        process.wait(timeout=10)


async def test_mqtt_messages_match_rest_for_the_same_seq(broker: int) -> None:
    findings = await run_live_conformance(_examples(), 2, mqtt=MqttSettings(host="127.0.0.1", port=broker), opcua=False)
    mqtt = [f for f in findings if f.surface == "live mqtt"]
    assert len(mqtt) == 6 and all(f.passed for f in mqtt), mqtt


async def test_a_wrong_mqtt_payload_fails_and_names_the_device(broker: int, monkeypatch: pytest.MonkeyPatch) -> None:
    real = mqtt_client.serialize

    def stale(payload: dict[str, object], fmt: str = "json") -> bytes:
        return real({k: (0.0 if isinstance(v, float) else v) for k, v in payload.items()}, fmt)

    monkeypatch.setattr(mqtt_client, "serialize", stale)
    findings = await run_live_conformance(_examples(), 1, mqtt=MqttSettings(host="127.0.0.1", port=broker), opcua=False)
    assert "fleet_vehicle_01" in {f.subject for f in _failed(findings, "mqtt")}
