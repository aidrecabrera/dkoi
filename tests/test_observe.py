import asyncio
import getpass
import os
import shutil
import socket
import struct
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from dkoi.core.adapters import AdapterManager
from dkoi.core.engine import Engine, ScenarioAssertionResult
from dkoi.shell.app import create_app
from dkoi.shell.cli import app as cli
from dkoi.shell.modbus_server import ModbusServer
from dkoi.shell.mqtt_client import MqttClient, MqttSettings
from dkoi.shell.opcua_server import OpcUaServer
from dkoi.shell.testing import run_observed_scenario

ROOT = Path(__file__).resolve().parent.parent

PUMP = """\
schema: dkoi.device/v1
id: pump
interval: 1s
telemetry:
  pressure:
    type: float
    generator: constant
    value: 6
controls:
  set_pressure:
    type: float
    target: pressure.value
alarms:
  high:
    condition: pressure > 8
    severity: high
"""


def _engine(tmp_path: Path, scenario: str, project: str = "") -> Engine:
    (tmp_path / "devices").mkdir(parents=True)
    (tmp_path / "scenarios").mkdir()
    (tmp_path / "devices" / "pump.yaml").write_text(PUMP)
    (tmp_path / "scenarios" / "s.yaml").write_text("schema: dkoi.scenario/v1\nname: s\n" + scenario)
    (tmp_path / "dkoi.yaml").write_text("schema: dkoi.project/v1\nname: p\nruntime:\n  tick: 1s\n" + project)
    engine = Engine()
    engine.load_path(tmp_path)
    engine.activate_scenario("s")
    return engine


ALERTS = """\
observe:
  alerts:
    http: {}
timeline:
  - at: 2s
    set:
      pump.pressure: 9
assertions:
  - message: alerts
    match: {$.device: pump, $.level: HIGH}
    within: 3s
    after: alarm:pump.high
"""


def _ticks(engine: Engine, count: int) -> list[ScenarioAssertionResult]:
    for _ in range(count):
        engine.tick()
    return engine.scenario_assertion_results


def test_a_matching_message_after_the_alarm_passes(tmp_path: Path) -> None:
    engine = _engine(tmp_path, ALERTS)
    _ticks(engine, 3)
    engine.record_message("alerts", {"device": "pump", "level": "HIGH"})
    [result] = _ticks(engine, 1)
    assert result.passed


def test_no_matching_message_fails_with_what_was_expected_and_how_many_arrived(tmp_path: Path) -> None:
    engine = _engine(tmp_path, ALERTS)
    _ticks(engine, 3)
    engine.record_message("alerts", {"device": "pump", "level": "LOW"})
    [result] = _ticks(engine, 3)
    assert result.failures == [
        "no message on alerts matching $.device == 'pump' and $.level == 'HIGH' "
        "within 3s after alarm:pump.high (1 messages observed)"
    ]


def test_a_message_before_the_alarm_does_not_count(tmp_path: Path) -> None:
    engine = _engine(tmp_path, ALERTS)
    engine.record_message("alerts", {"device": "pump", "level": "HIGH"})
    [result] = _ticks(engine, 6)
    assert not result.passed


def test_never_fails_on_the_first_matching_message(tmp_path: Path) -> None:
    scenario = ALERTS.replace("    within: 3s\n", "    never: true\n    within: 3s\n")
    engine = _engine(tmp_path, scenario)
    _ticks(engine, 3)
    engine.record_message("alerts", {"device": "pump", "level": "HIGH"})
    [result] = _ticks(engine, 1)
    assert result.failures[0].startswith("a message on alerts matching")


def test_never_passes_at_the_end_of_a_quiet_window(tmp_path: Path) -> None:
    engine = _engine(tmp_path, ALERTS.replace("    within: 3s\n", "    never: true\n    within: 3s\n"))
    assert _ticks(engine, 4) == []
    [result] = _ticks(engine, 1)
    assert result.passed and result.tick == 5


WRITES = """\
observe:
  writes:
    modbus_writes: {device: pump}
timeline:
  - at: 1s
    name: start
    set:
      pump.pressure: 6
assertions:
  - write: writes
    register: {table: holding, address: 0}
    value: {lt: 8}
    within: 5s
    after: start
"""


def _write_float(server: ModbusServer, value: float) -> None:
    high, low = struct.unpack(">HH", struct.pack(">f", value))
    request = struct.pack(">BHHBHH", 16, 0, 2, 4, high, low)
    assert server.handle(request) == request[:5]


def test_a_modbus_write_with_a_matching_value_passes(tmp_path: Path) -> None:
    engine = _engine(tmp_path, WRITES)
    server = ModbusServer(engine)
    _ticks(engine, 2)
    _write_float(server, 9.0)
    assert _ticks(engine, 1) == []
    _write_float(server, 5.0)
    [result] = _ticks(engine, 1)
    assert result.passed
    assert engine.devices["pump"].state["pressure"] == 5.0


def test_without_a_write_the_assertion_fails_and_counts_the_writes(tmp_path: Path) -> None:
    engine = _engine(tmp_path, WRITES)
    _ticks(engine, 2)
    _write_float(ModbusServer(engine), 9.0)
    [result] = _ticks(engine, 4)
    assert result.failures == [
        "no write on writes matching holding 0 with value {'lt': 8} within 5s after start (1 writes observed)"
    ]


def test_the_http_sink_records_on_an_http_channel_and_refuses_other_names(tmp_path: Path) -> None:
    engine = _engine(tmp_path, ALERTS)
    client = TestClient(create_app(engine))
    assert client.post("/sink/alerts", json={"device": "pump", "level": "HIGH"}).status_code == 204
    assert [item.payload for item in engine.observations.channels["alerts"]] == [{"device": "pump", "level": "HIGH"}]
    missing = client.post("/sink/other", json={})
    assert missing.status_code == 404 and missing.headers["content-type"] == "application/problem+json"


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port: int = probe.getsockname()[1]
        return port


@pytest.fixture
def sut_project(tmp_path: Path) -> Path:
    project = tmp_path / "sut"
    shutil.copytree(ROOT / "examples" / "sut", project)
    (project / "dkoi.lock.yaml").unlink(missing_ok=True)
    text = (project / "dkoi.yaml").read_text()
    text = text.replace("port: 18321", f"port: {_free_port()}").replace("port: 15321", f"port: {_free_port()}")
    (project / "dkoi.yaml").write_text(text)
    return project


def test_the_reference_system_under_test_passes(sut_project: Path, tmp_path: Path) -> None:
    report = tmp_path / "r.xml"
    result = CliRunner().invoke(
        cli, ["test", str(sut_project), "--sut", f"{sys.executable} sut.py", "--junit", str(report)]
    )
    assert result.exit_code == 0, result.output
    assert ET.parse(report).getroot().get("failures") == "0"


def test_a_system_under_test_with_a_higher_threshold_fails_and_says_why(
    sut_project: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SUT_THRESHOLD", "9")
    result = CliRunner().invoke(
        cli,
        ["test", str(sut_project), "--sut", f"{sys.executable} sut.py", "--failures", str(tmp_path / "f")],
        env={"COLUMNS": "400", **os.environ},
    )
    assert result.exit_code == 1
    assert (
        "no message on alerts matching $.device == 'pump_01' and $.level == 'HIGH' "
        "within 5s after alarm:pump_01.high_pressure (0 messages observed)" in result.output
    )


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


async def test_an_mqtt_channel_records_what_the_system_under_test_publishes(tmp_path: Path, broker: int) -> None:
    scenario = (
        "observe:\n  alerts:\n    mqtt: {subscribe: plant/alerts/#}\ntimeline:\n  - at: 1s\n    name: go\n"
        "    set:\n      pump.pressure: 6\nassertions:\n  - message: alerts\n    match: {$.level: HIGH}\n"
        "    within: 20s\n    after: go\n"
    )
    project = (
        f"  speed: 20\ntransports:\n  rest:\n    port: {_free_port()}\n  mqtt:\n    url: mqtt://127.0.0.1:{broker}\n"
    )
    _engine(tmp_path, scenario, project)

    async def publish() -> None:
        settings = MqttSettings(host="127.0.0.1", port=broker)
        await asyncio.sleep(0.5)
        async with settings.client() as client:
            await client.publish("plant/alerts/pump", b'{"level": "HIGH"}', qos=1)

    publisher = asyncio.create_task(publish())
    run = await run_observed_scenario(tmp_path, "s")
    await publisher
    assert run.passed, run.failures()


class _AdaptersBuilt(Exception):
    def __init__(self, adapters: list[object]) -> None:
        super().__init__()
        self.adapters = adapters


def _raise_the_built_adapters(manager: AdapterManager) -> None:
    raise _AdaptersBuilt(list(manager._adapters))


async def _stop_nothing(_manager: AdapterManager) -> None:
    return None


SECURED_TRANSPORTS = """\
transports:
  rest:
    port: {rest_port}
  opcua:
    enabled: true
    endpoint: opc.tcp://127.0.0.1:{opcua_port}
    security: [basic256sha256_sign]
    users: {{operator: DKOI_TEST_OPCUA_PASSWORD}}
    anonymous: false
    certificate_dir: certs
  mqtt:
    enabled: true
    url: mqtt://127.0.0.1:1
    qos: 1
    status: true
"""


async def test_a_sut_run_serves_opcua_and_mqtt_with_the_settings_of_serve(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _engine(tmp_path, ALERTS, SECURED_TRANSPORTS.format(rest_port=_free_port(), opcua_port=_free_port()))
    monkeypatch.setenv("DKOI_TEST_OPCUA_PASSWORD", "secret")
    monkeypatch.setattr(AdapterManager, "start", _raise_the_built_adapters)
    monkeypatch.setattr(AdapterManager, "stop", _stop_nothing)

    with pytest.raises(_AdaptersBuilt) as stopped:
        await run_observed_scenario(tmp_path, "s")

    built = stopped.value.adapters
    [opcua] = [adapter for adapter in built if isinstance(adapter, OpcUaServer)]
    assert opcua.security == ["basic256sha256_sign"]
    assert opcua.users == {"operator": "secret"}
    assert opcua.anonymous is False
    assert opcua.certificate_dir == tmp_path / "certs"
    [mqtt] = [adapter for adapter in built if isinstance(adapter, MqttClient)]
    assert mqtt.settings.qos == 1
    assert mqtt.settings.status is True
