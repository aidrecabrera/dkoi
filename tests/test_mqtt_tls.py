"""MQTT over TLS with a password, against a real Mosquitto broker.

The broker tests need the mosquitto, mosquitto_passwd and openssl programs and are
skipped without them. CI installs Mosquitto for them.
"""

import asyncio
import getpass
import json
import shutil
import socket
import subprocess
import time
from collections.abc import Iterator
from dataclasses import dataclass, replace
from pathlib import Path

import aiomqtt
import pytest
from typer.testing import CliRunner

from dkoi.core.engine import Engine
from dkoi.core.transport_capabilities import redact_url_password
from dkoi.shell.cli import app
from dkoi.shell.tick_task import run_tick_loop
from dkoi.shell.mqtt_client import MqttClient, check_mqtt_connection, mqtt_settings_from_url

USER, PASSWORD = "plant", "s3cret:pw"


def test_an_mqtts_url_turns_on_tls_and_defaults_to_port_8883() -> None:
    settings = mqtt_settings_from_url("mqtts://broker.example", environ={})
    assert (settings.host, settings.port, settings.tls) == ("broker.example", 8883, True)
    assert mqtt_settings_from_url("mqtt://broker.example", environ={}).tls is False


def test_credentials_come_from_the_url_then_the_environment() -> None:
    settings = mqtt_settings_from_url("mqtts://plant:s3cret%3Apw@broker:8884", environ={})
    assert (settings.username, settings.password, settings.port) == (USER, PASSWORD, 8884)
    env = {"DKOI_MQTT_USERNAME": "env-user", "DKOI_MQTT_PASSWORD": "env-pw"}
    from_env = mqtt_settings_from_url("mqtt://broker", environ=env)
    assert (from_env.username, from_env.password) == ("env-user", "env-pw")


def test_the_password_is_not_in_the_settings_repr() -> None:
    assert PASSWORD not in repr(mqtt_settings_from_url("mqtts://plant:s3cret%3Apw@broker", environ={}))


def test_capabilities_show_the_url_without_its_password() -> None:
    assert redact_url_password("mqtts://plant:pw@broker:8883") == "mqtts://plant:***@broker:8883"
    assert redact_url_password("mqtt://broker:1883") == "mqtt://broker:1883"


def test_tls_options_without_an_mqtts_url_are_refused(tmp_path: Path) -> None:
    (tmp_path / "d.yaml").write_text(
        "device: d\ninterval: 1\ntelemetry:\n  v: {type: int, generator: constant, value: 1}\n"
    )
    result = CliRunner().invoke(app, ["serve", str(tmp_path), "--mqtt", "mqtt://localhost:1", "--mqtt-insecure"])
    assert result.exit_code == 1
    assert "MQTT TLS options need an mqtts:// broker URL" in result.output


def test_a_missing_ca_file_stops_the_start(tmp_path: Path) -> None:
    (tmp_path / "d.yaml").write_text(
        "device: d\ninterval: 1\ntelemetry:\n  v: {type: int, generator: constant, value: 1}\n"
    )
    result = CliRunner().invoke(
        app, ["serve", str(tmp_path), "--mqtt", "mqtts://localhost:1", "--mqtt-ca", str(tmp_path / "none.pem")]
    )
    assert result.exit_code == 1
    assert "cannot set up MQTT TLS" in result.output


needs_broker = pytest.mark.skipif(
    not all(shutil.which(tool) for tool in ("mosquitto", "mosquitto_passwd", "openssl")),
    reason="needs mosquitto, mosquitto_passwd and openssl",
)


@dataclass
class Broker:
    port: int
    ca_file: Path


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _openssl(*args: str, cwd: Path) -> None:
    subprocess.run(["openssl", *args], cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def tls_broker(tmp_path: Path) -> Iterator[Broker]:
    # Python 3.13 and later verify in strict X.509 mode, which needs these extensions
    _openssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1", "-subj", "/CN=dkoi test CA",
             "-addext", "basicConstraints=critical,CA:TRUE", "-addext", "keyUsage=critical,keyCertSign,cRLSign",
             "-keyout", "ca.key", "-out", "ca.pem", cwd=tmp_path)  # fmt: skip
    _openssl("req", "-newkey", "rsa:2048", "-nodes", "-subj", "/CN=localhost",
             "-keyout", "server.key", "-out", "server.csr", cwd=tmp_path)  # fmt: skip
    (tmp_path / "san.ext").write_text(
        "subjectAltName=DNS:localhost,IP:127.0.0.1\nkeyUsage=critical,digitalSignature,keyEncipherment\n"
        "extendedKeyUsage=serverAuth\nauthorityKeyIdentifier=keyid\nsubjectKeyIdentifier=hash\n"
    )
    _openssl("x509", "-req", "-in", "server.csr", "-CA", "ca.pem", "-CAkey", "ca.key", "-CAcreateserial",
             "-days", "1", "-extfile", "san.ext", "-out", "server.pem", cwd=tmp_path)  # fmt: skip
    subprocess.run(["mosquitto_passwd", "-b", "-c", str(tmp_path / "passwd"), USER, PASSWORD], check=True)
    port = _free_port()
    (tmp_path / "mosquitto.conf").write_text(
        f"listener {port} 127.0.0.1\n"
        f"cafile {tmp_path / 'ca.pem'}\ncertfile {tmp_path / 'server.pem'}\nkeyfile {tmp_path / 'server.key'}\n"
        f"allow_anonymous false\npassword_file {tmp_path / 'passwd'}\n"
        # as root, mosquitto drops to its own user, which cannot read the files of the test
        f"user {getpass.getuser()}\n"
    )
    broker = subprocess.Popen(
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
        yield Broker(port=port, ca_file=tmp_path / "ca.pem")
    finally:
        broker.terminate()
        broker.wait(timeout=10)


@needs_broker
def test_telemetry_reaches_a_tls_broker_with_a_password(tls_broker: Broker, tmp_path: Path) -> None:
    (tmp_path / "devices").mkdir()
    (tmp_path / "devices" / "d.yaml").write_text(
        "device: d\ninterval: 0.1\ntelemetry:\n  v: {type: int, generator: constant, value: 7}\n"
    )
    engine = Engine()
    engine.load_schemas(tmp_path / "devices")
    settings = replace(
        mqtt_settings_from_url(f"mqtts://{USER}:s3cret%3Apw@localhost:{tls_broker.port}", environ={}),
        ca_file=str(tls_broker.ca_file),
    )

    async def receive_one() -> bytes:
        async with settings.client() as subscriber:
            await subscriber.subscribe("dkoi/d/telemetry")
            publisher = asyncio.create_task(MqttClient(engine, settings).publish_loop())
            ticker = asyncio.create_task(run_tick_loop(engine))
            try:
                async with asyncio.timeout(10):
                    async for message in subscriber.messages:
                        assert isinstance(message.payload, bytes)
                        return message.payload
            finally:
                publisher.cancel()
                ticker.cancel()
        raise AssertionError("no message")

    assert json.loads(asyncio.run(receive_one()))["v"] == 7


@needs_broker
def test_a_self_signed_broker_without_the_ca_fails_with_a_certificate_error(tls_broker: Broker) -> None:
    settings = mqtt_settings_from_url(f"mqtts://{USER}:s3cret%3Apw@localhost:{tls_broker.port}", environ={})
    with pytest.raises(aiomqtt.MqttError, match="CERTIFICATE_VERIFY_FAILED"):
        asyncio.run(check_mqtt_connection(settings))


@needs_broker
def test_serve_exits_1_when_the_tls_broker_cannot_be_verified(tls_broker: Broker, tmp_path: Path) -> None:
    (tmp_path / "d.yaml").write_text(
        "device: d\ninterval: 1\ntelemetry:\n  v: {type: int, generator: constant, value: 1}\n"
    )
    result = CliRunner().invoke(
        app, ["serve", str(tmp_path), "--mqtt", f"mqtts://{USER}:s3cret%3Apw@localhost:{tls_broker.port}"]
    )
    assert result.exit_code == 1
    assert "CERTIFICATE_VERIFY_FAILED" in result.output


@needs_broker
def test_a_wrong_password_is_refused(tls_broker: Broker) -> None:
    settings = replace(
        mqtt_settings_from_url(f"mqtts://{USER}:wrong@localhost:{tls_broker.port}", environ={}),
        ca_file=str(tls_broker.ca_file),
    )
    with pytest.raises(aiomqtt.MqttError):
        asyncio.run(check_mqtt_connection(settings))
