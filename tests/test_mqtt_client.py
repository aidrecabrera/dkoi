from pathlib import Path
from typing import Any

import aiomqtt
import pytest

from dkoi.core.engine import Engine
from dkoi.shell.mqtt_client import MqttClient, MqttSettings, parse_mqtt_url


def test_parse_mqtt_url_accepts_url_and_host_port() -> None:
    assert parse_mqtt_url("mqtt://broker.example:1884") == ("broker.example", 1884)
    assert parse_mqtt_url("broker.example:1885") == ("broker.example", 1885)
    assert parse_mqtt_url("broker.example", default_port=1886) == ("broker.example", 1886)


def test_mqtt_client_topics_support_custom_prefix(tmp_path: Path) -> None:
    (tmp_path / "device.yaml").write_text(
        """
id: pump_01
interval: 1.0
telemetry:
  temp:
    type: float
    generator: constant
    value: 10.0
controls: {}
metadata: {}
"""
    )
    engine = Engine()
    engine.load_schemas(tmp_path)
    client = MqttClient(engine, MqttSettings(host="localhost", topic_prefix="plant/a"))

    assert client.telemetry_topic("pump_01") == "plant/a/pump_01/telemetry"
    assert client.control_subscription_topic() == "plant/a/+/controls/+/set"
    assert client.parse_control_topic("plant/a/pump_01/controls/start/set") == ("pump_01", "start")
    assert client.parse_control_topic("dkoi/pump_01/controls/start/set") is None


def test_mqtt_client_supports_telemetry_topic_templates(tmp_path: Path) -> None:
    (tmp_path / "device.yaml").write_text(
        """
schema: dkoi.device/v1
id: pump_01
kind: pump
site: plant_a
area: utilities
line: water_loop
interval: 1s
telemetry:
  temp:
    type: float
    generator: constant
    value: 10.0
"""
    )
    engine = Engine()
    engine.load_schemas(tmp_path)
    client = MqttClient(
        engine,
        MqttSettings(
            host="localhost",
            topic_prefix="dkoi",
            telemetry_topic_template="{prefix}/{site}/{line}/{device}/telemetry",
        ),
    )

    assert client.telemetry_topic("pump_01") == "dkoi/plant_a/water_loop/pump_01/telemetry"


def test_mqtt_control_payload_unwraps_value_object() -> None:
    assert MqttClient.parse_control_payload(b'{"value":42}') == 42
    assert MqttClient.parse_control_payload(b"ON") == "ON"


class RefusedClient:
    """Stands in for aiomqtt.Client: records the client ID of each connect, then refuses it."""

    identifiers: list[str | None] = []

    def __init__(self, *_args: Any, identifier: str | None = None, **_kwargs: Any) -> None:
        RefusedClient.identifiers.append(identifier)

    async def __aenter__(self) -> "RefusedClient":
        raise aiomqtt.MqttError("refused")

    async def __aexit__(self, *args: Any) -> None:
        return None


async def test_a_reconnect_uses_the_same_client_id_for_each_connection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "pump.yaml").write_text(
        "id: pump\ninterval: 1.0\ntelemetry:\n  temp: {type: float, generator: constant, value: 1.0}\n"
    )
    engine = Engine()
    engine.load_schemas(tmp_path)
    monkeypatch.setattr(aiomqtt, "Client", RefusedClient)
    settings = MqttSettings(host="127.0.0.1")
    first = MqttClient(engine, settings)
    other = MqttClient(engine, settings)
    attempts = []

    for client in (first, first, other):
        RefusedClient.identifiers = []
        with pytest.raises(aiomqtt.MqttError):
            await client.start()
        attempts.append(set(RefusedClient.identifiers))

    assert attempts[0] == attempts[1]
    assert len(attempts[0]) == 2
    assert attempts[0].isdisjoint(attempts[2])
    for identifier in attempts[0]:
        assert identifier is not None and len(identifier) <= 23 and identifier.isalnum()
