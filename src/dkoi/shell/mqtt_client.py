import asyncio
import json
import contextlib
import re
import logging
import os
import secrets
import ssl
from dataclasses import dataclass, field, replace
from typing import Any
from urllib.parse import unquote, urlparse

import aiomqtt

from dkoi.core.adapters import TransportDocs
from dkoi.core.engine import Engine
from dkoi.serializers import serialize
from dkoi.core.topics import render_mqtt_topic_template  # noqa: F401

logger = logging.getLogger("dkoi.mqtt")

MQTT_DEFAULT_PORT = 1883
MQTTS_DEFAULT_PORT = 8883
USERNAME_ENV = "DKOI_MQTT_USERNAME"
PASSWORD_ENV = "DKOI_MQTT_PASSWORD"


@dataclass(frozen=True)
class MqttSettings:
    host: str
    port: int = MQTT_DEFAULT_PORT
    fmt: str = "json"
    topic_prefix: str = "dkoi"
    telemetry_topic_template: str = "{prefix}/{device}/telemetry"
    qos: int = 0
    retain: bool = False
    tls: bool = False
    username: str | None = None
    password: str | None = field(default=None, repr=False)
    ca_file: str | None = None
    cert_file: str | None = None
    key_file: str | None = None
    insecure: bool = False
    control_topic_template: str | None = None
    status: bool = False
    keepalive: int = 60
    version: str = "3.1.1"
    report: str = "interval"
    deadband: float = 0.0

    def tls_context(self) -> ssl.SSLContext | None:
        """Build the TLS context, or raise ValueError when TLS was asked for and cannot be set up."""
        if not self.tls:
            if self.ca_file or self.cert_file or self.key_file or self.insecure:
                raise ValueError("MQTT TLS options need an mqtts:// broker URL")
            return None
        try:
            context = ssl.create_default_context(cafile=self.ca_file)
            if self.cert_file:
                context.load_cert_chain(self.cert_file, self.key_file)
        except (OSError, ssl.SSLError) as exc:
            raise ValueError(f"cannot set up MQTT TLS: {exc}") from exc
        if self.key_file and not self.cert_file:
            raise ValueError("an MQTT client key needs a client certificate")
        if self.insecure:
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
        return context

    def client(self, will: aiomqtt.Will | None = None, identifier: str | None = None) -> aiomqtt.Client:
        """A client for one connection; with no identifier, the client ID is new for each connection."""
        return aiomqtt.Client(
            self.host,
            self.port,
            identifier=identifier,
            username=self.username,
            password=self.password,
            tls_context=self.tls_context(),
            keepalive=self.keepalive,
            will=will,
            protocol=aiomqtt.ProtocolVersion.V5 if self.version == "5" else None,
        )

    def with_overrides(
        self,
        *,
        fmt: str | None = None,
        topic_prefix: str | None = None,
        telemetry_topic_template: str | None = None,
        qos: int | None = None,
        retain: bool | None = None,
    ) -> "MqttSettings":
        return replace(
            self,
            fmt=fmt if fmt is not None else self.fmt,
            topic_prefix=_normalize_topic_prefix(topic_prefix) if topic_prefix is not None else self.topic_prefix,
            telemetry_topic_template=telemetry_topic_template
            if telemetry_topic_template is not None
            else self.telemetry_topic_template,
            qos=qos if qos is not None else self.qos,
            retain=retain if retain is not None else self.retain,
        )


def parse_mqtt_url(raw: str, default_port: int = MQTT_DEFAULT_PORT) -> tuple[str, int]:
    settings = mqtt_settings_from_url(raw, default_port=default_port, environ={})
    return settings.host, settings.port


def mqtt_settings_from_url(
    raw: str,
    *,
    default_port: int = MQTT_DEFAULT_PORT,
    environ: dict[str, str] | None = None,
) -> MqttSettings:
    """Read host, port, TLS and credentials from mqtt://[user[:password]@]host[:port] or mqtts://.

    An mqtts URL without a port uses 8883. Credentials missing from the URL come from
    DKOI_MQTT_USERNAME and DKOI_MQTT_PASSWORD.
    """
    value = raw if "://" in raw else f"mqtt://{raw}"
    parsed = urlparse(value)
    if parsed.scheme not in {"mqtt", "mqtts"}:
        raise ValueError(f"Unsupported MQTT URL scheme '{parsed.scheme}'")
    if not parsed.hostname:
        raise ValueError("MQTT URL must include a host")
    tls = parsed.scheme == "mqtts"
    env = os.environ if environ is None else environ
    username = unquote(parsed.username) if parsed.username else env.get(USERNAME_ENV) or None
    password = unquote(parsed.password) if parsed.password else env.get(PASSWORD_ENV) or None
    return MqttSettings(
        host=parsed.hostname,
        port=parsed.port or (MQTTS_DEFAULT_PORT if tls else default_port),
        tls=tls,
        username=username,
        password=password,
    )


async def check_mqtt_connection(settings: MqttSettings, timeout: float = 10.0) -> None:
    async with asyncio.timeout(timeout):
        async with settings.client():
            pass


def _normalize_topic_prefix(raw: str) -> str:
    return raw.strip("/") or "dkoi"


class MqttClient:
    name = "mqtt"
    connects = True

    def __init__(self, engine: Engine, settings: MqttSettings) -> None:
        self.engine = engine
        self.settings = settings.with_overrides(topic_prefix=settings.topic_prefix)
        self._tasks: list[asyncio.Task[None]] = []
        self._reported: dict[str, dict[str, Any]] = {}
        self._held: dict[str, list[bytes]] = {}
        self._numbers: dict[str, dict[str, int]] | None = None
        # One client ID per connection, kept for the life of this client. A reconnect then takes
        # over the old session, so the broker sends the old will before the new online status.
        # The random part keeps two dkoi processes on one broker apart.
        suffix = secrets.token_hex(6)
        self._client_ids = {"publish": f"dkoipub{suffix}", "subscribe": f"dkoisub{suffix}"}

    async def start(self) -> None:
        self._tasks = [
            asyncio.create_task(self.publish_loop(), name="dkoi-mqtt-publish"),
            asyncio.create_task(self.subscribe_loop(), name="dkoi-mqtt-subscribe"),
        ]
        try:
            await asyncio.gather(*self._tasks)
        finally:
            for task in self._tasks:
                task.cancel()
            await asyncio.gather(*self._tasks, return_exceptions=True)
            self._tasks = []

    async def stop(self) -> None:
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks = []

    def docs(self) -> TransportDocs:
        return TransportDocs(
            name=self.name,
            transport="mqtt",
            details={
                "host": self.settings.host,
                "port": self.settings.port,
                "format": self.settings.fmt,
                "topic_prefix": self.settings.topic_prefix,
                "telemetry_topic_template": self.settings.telemetry_topic_template,
                "qos": self.settings.qos,
                "retain": self.settings.retain,
                "tls": self.settings.tls,
            },
        )

    def _interval(self) -> float:
        return self.engine.step_interval()

    def telemetry_topic(self, device_id: str) -> str:
        device = self.engine.get_device(device_id)
        return render_mqtt_topic_template(
            self.settings.telemetry_topic_template,
            prefix=self.settings.topic_prefix,
            device=device,
            device_id=device_id,
        )

    def control_subscription_topic(self) -> str:
        return f"{self.settings.topic_prefix}/+/controls/+/set"

    def control_topic_template(self) -> str:
        """The control topic of a device, with {control}: derived from the telemetry template."""
        if self.settings.control_topic_template:
            return self.settings.control_topic_template
        levels = self.settings.telemetry_topic_template.split("/")
        return "/".join([*levels[:-1], "controls", "{control}", "set"])

    def control_topic(self, device_id: str, control: str = "+") -> str:
        template = self.control_topic_template().replace("{control}", "\x00")
        rendered = render_mqtt_topic_template(
            template, prefix=self.settings.topic_prefix, device=self.engine.get_device(device_id), device_id=device_id
        )
        return rendered.replace("\x00", control)

    def status_topic(self) -> str:
        return f"{self.settings.topic_prefix}/status"

    def subscriptions(self) -> list[str]:
        topics = {self.control_subscription_topic()} | {
            self.control_topic(device_id) for device_id in self.engine.devices
        }
        if self.settings.status:
            topics.add(f"{self.settings.topic_prefix}/+/alarms/+/ack")
        return sorted(topics)

    def parse_control_topic(self, topic: str) -> tuple[str, str] | None:
        legacy = self._parse_legacy(topic)
        if legacy is not None:
            return legacy
        for device_id in self.engine.devices:
            pattern = re.escape(self.control_topic(device_id, "\x00")).replace("\x00", "([^/]+)")
            match = re.fullmatch(pattern, topic)
            if match:
                return device_id, match.group(1)
        return None

    def _parse_legacy(self, topic: str) -> tuple[str, str] | None:
        prefix_parts = self.settings.topic_prefix.split("/")
        parts = topic.split("/")
        expected_len = len(prefix_parts) + 4
        if len(parts) != expected_len or parts[: len(prefix_parts)] != prefix_parts:
            return None
        device_id, controls, ctrl_name, suffix = parts[len(prefix_parts) :]
        if controls != "controls" or suffix != "set":
            return None
        return device_id, ctrl_name

    @staticmethod
    def result_topic(control_topic: str) -> str:
        return control_topic.removesuffix("/set") + "/result"

    @staticmethod
    def parse_control_payload(payload: bytes) -> Any:
        raw = payload.decode()
        parsed = json.loads(raw) if raw.startswith("{") else raw
        if isinstance(parsed, dict) and "value" in parsed:
            return parsed["value"]
        return parsed

    def encode(self, device_id: str, payload: dict[str, Any]) -> bytes:
        if self.settings.fmt == "protobuf-typed":
            from dkoi.core.protobuf_typed import encode_typed, field_numbers

            if self._numbers is None:
                self._numbers = field_numbers(self.engine)
            return encode_typed(self.engine, device_id, payload, self._numbers)
        return serialize(payload, self.settings.fmt)

    def _changed(self, device_id: str, values: dict[str, Any]) -> bool:
        """Report by exception: whether a value moved by more than the deadband since the last report."""
        last = self._reported.get(device_id)
        if last is None or last.keys() != values.keys():
            return True
        for name, value in values.items():
            before = last[name]
            numbers = all(isinstance(v, int | float) and not isinstance(v, bool) for v in (value, before))
            if (abs(value - before) > self.settings.deadband) if numbers else value != before:
                return True
        return False

    async def publish_loop(self) -> None:
        subscription = self.engine.bus.subscribe(self.name)
        offline = json.dumps({"state": "offline"})
        will = aiomqtt.Will(self.status_topic(), offline, qos=1, retain=True) if self.settings.status else None
        subscription.stats.connected = False
        try:
            async with self.settings.client(will=will, identifier=self._client_ids["publish"]) as client:
                subscription.stats.connected = True
                if self.settings.status:
                    await client.publish(self.status_topic(), json.dumps({"state": "online"}), qos=1, retain=True)
                try:
                    while True:
                        event = await subscription.get()
                        await self._publish_event(client, event, subscription)
                finally:
                    if self.settings.status:  # a clean stop says so; a crash leaves it to the will
                        with contextlib.suppress(Exception):
                            await client.publish(self.status_topic(), offline, qos=1, retain=True)
        finally:
            subscription.stats.connected = False
            subscription.close()

    async def _publish_event(self, client: aiomqtt.Client, event: Any, subscription: Any) -> None:
        for device_id, sample in event.samples.items():
            if device_id in event.mqtt_dropped:
                continue
            if self.settings.report == "exception":
                if not self._changed(device_id, sample.values):
                    continue
                self._reported[device_id] = dict(sample.values)
            payload = self.encode(device_id, event.payload(device_id))
            if "out_of_order" in event.faults.get(device_id, ()) and self.engine.fault_roll(
                device_id, "out_of_order", event.seq
            ):
                self._held.setdefault(device_id, []).append(payload)
                continue
            copies = (
                2
                if "duplicate" in event.faults.get(device_id, ())
                and self.engine.fault_roll(device_id, "duplicate", event.seq)
                else 1
            )
            for message in [payload] * copies + self._held.pop(device_id, []):
                await client.publish(
                    self.telemetry_topic(device_id), payload=message, qos=self.settings.qos, retain=self.settings.retain
                )
                subscription.stats.messages += 1
        if self.settings.status:
            for alarm in event.alarm_events:
                topic = f"{self.settings.topic_prefix}/{alarm['device']}/alarms/{alarm['alarm']}/events"
                await client.publish(topic, json.dumps(alarm), qos=self.settings.qos)

    async def subscribe_loop(self) -> None:
        async with self.settings.client(identifier=self._client_ids["subscribe"]) as client:
            for topic in self.subscriptions():
                await client.subscribe(topic, qos=self.settings.qos)
            async for message in client.messages:
                topic = message.topic.value
                if self.settings.status and topic.endswith("/ack"):
                    self.apply_ack_message(topic)
                    continue
                reason = self.apply_control_message(topic, message.payload)
                await self._answer(client, message, reason)

    async def _answer(self, client: aiomqtt.Client, message: Any, reason: str | None) -> None:
        """Publish the result of a write on its result topic, with status on, and on an MQTT v5 response topic."""
        if self.parse_control_topic(message.topic.value) is None:
            return
        result = json.dumps({"status": "rejected" if reason else "ok", "reason": reason, "seq": self.engine.tick_count})
        properties = getattr(message, "properties", None)
        response_topic = getattr(properties, "ResponseTopic", None)
        if response_topic:
            from paho.mqtt.packettypes import PacketTypes
            from paho.mqtt.properties import Properties

            reply = Properties(PacketTypes.PUBLISH)  # type: ignore[no-untyped-call]
            correlation = getattr(properties, "CorrelationData", None)
            if correlation is not None:
                reply.CorrelationData = correlation
            await client.publish(response_topic, result, qos=self.settings.qos, properties=reply)
        if self.settings.status:
            await client.publish(self.result_topic(message.topic.value), result, qos=self.settings.qos)

    def apply_ack_message(self, topic: str) -> None:
        parts = topic.split("/")
        if len(parts) < 4:
            return
        device_id, alarm = parts[-4], parts[-2]
        device = self.engine.get_device(device_id)
        if device is not None and alarm in device.alarms:
            self.engine.ack_alarm(device_id, alarm)

    def apply_control_message(self, topic: str, payload: Any) -> str | None:
        """Apply one control message and return the reason it was rejected, or None.

        A rejected message is logged and skipped, so one bad message cannot stop the subscriber loop.
        """
        control_target = self.parse_control_topic(topic)
        if control_target is None:
            return None
        device_id, ctrl_name = control_target
        dev = self.engine.get_device(device_id)
        if not dev:
            return "unknown device"
        try:
            dev.apply_control(ctrl_name, self.parse_control_payload(payload))
        except (ValueError, TypeError) as exc:  # json.JSONDecodeError is a ValueError
            logger.warning("rejected control write on %s: %s", topic, exc)
            return str(exc)
        return None
