from typing import Any
from urllib.parse import urlsplit, urlunsplit

from dkoi.core.schema import TransportsConfig

Capability = dict[str, Any]

REST_BASE_URL = "/"
WEBSOCKET_EVENTS = "/events"
WEBSOCKET_DEVICE_STREAM = "/devices/{id}/stream"
DEFAULT_REST_HOST = "0.0.0.0"
DEFAULT_REST_PORT = 8000
DEFAULT_KAFKA_TOPIC_PREFIX = "dkoi"
DEFAULT_KAFKA_FORMAT = "json"


def redact_url_password(url: str) -> str:
    """Replace the password in scheme://user:password@host with ***, so a document can show the URL."""
    parsed = urlsplit(url)
    if parsed.password is None:
        return url
    host = parsed.netloc.rpartition("@")[2]
    return urlunsplit(parsed._replace(netloc=f"{parsed.username}:***@{host}"))


def disabled_capability() -> Capability:
    return {"enabled": False}


def rest_capability(*, enabled: bool, host: str, port: int) -> Capability:
    return {"enabled": enabled, "baseUrl": REST_BASE_URL, "host": host, "port": port}


def websocket_capability(*, enabled: bool) -> Capability:
    return {"enabled": enabled, "events": WEBSOCKET_EVENTS, "deviceStream": WEBSOCKET_DEVICE_STREAM}


def mqtt_capability(
    *,
    enabled: bool,
    broker: Capability,
    topic_prefix: str,
    telemetry_topic: str,
    fmt: str,
    qos: int,
    retain: bool,
) -> Capability:
    """broker is {url} for a project's settings, or {host, port, tls} for the broker that a run connects to."""
    return {
        "enabled": enabled,
        **broker,
        "topicPrefix": topic_prefix,
        "telemetryTopic": telemetry_topic,
        "format": fmt,
        "qos": qos,
        "retain": retain,
        "supportsControlTopics": True,
    }


def disabled_mqtt_capability(topic_prefix: str) -> Capability:
    return {"enabled": False, "topicPrefix": topic_prefix, "supportsControlTopics": True}


def opcua_capability(*, enabled: bool, endpoint: str, namespace: str) -> Capability:
    return {"enabled": enabled, "endpoint": endpoint, "namespace": namespace}


def modbus_capability(*, enabled: bool, host: str, port: int) -> Capability:
    return {"enabled": enabled, "host": host, "port": port}


def kafka_capability(*, enabled: bool, topic_prefix: str, fmt: str) -> Capability:
    return {"enabled": enabled, "topicPrefix": topic_prefix, "format": fmt}


def file_capability(*, enabled: bool, path: str, fmt: str, include_metadata: bool) -> Capability:
    return {"enabled": enabled, "path": path, "format": fmt, "includeMetadata": include_metadata}


def webhook_capability(
    *, enabled: bool, url: str, timeout: float, include_metadata: bool, header_names: list[str]
) -> Capability:
    return {
        "enabled": enabled,
        "url": url,
        "timeout": timeout,
        "includeMetadata": include_metadata,
        "headerNames": header_names,
    }


def default_transport_capabilities(mqtt_topic_prefix: str) -> dict[str, Capability]:
    return {
        "rest": rest_capability(enabled=True, host=DEFAULT_REST_HOST, port=DEFAULT_REST_PORT),
        "websocket": websocket_capability(enabled=True),
        "mqtt": disabled_mqtt_capability(mqtt_topic_prefix),
        "opcua": disabled_capability(),
        "modbus": disabled_capability(),
        "kafka": kafka_capability(enabled=False, topic_prefix=DEFAULT_KAFKA_TOPIC_PREFIX, fmt=DEFAULT_KAFKA_FORMAT),
        "file": disabled_capability(),
        "webhook": disabled_capability(),
    }


def project_transport_capabilities(transports: TransportsConfig, mqtt_topic_prefix: str) -> dict[str, Capability]:
    mqtt = transports.mqtt
    return {
        "rest": rest_capability(enabled=transports.rest.enabled, host=transports.rest.host, port=transports.rest.port),
        "websocket": websocket_capability(enabled=transports.websocket.enabled),
        "mqtt": mqtt_capability(
            enabled=mqtt.enabled,
            broker={"url": redact_url_password(mqtt.url)},
            topic_prefix=mqtt_topic_prefix,
            telemetry_topic=mqtt.telemetry_topic,
            fmt=mqtt.format,
            qos=mqtt.qos,
            retain=mqtt.retain,
        ),
        "opcua": opcua_capability(
            enabled=transports.opcua.enabled,
            endpoint=transports.opcua.endpoint,
            namespace=transports.opcua.namespace,
        ),
        "modbus": modbus_capability(
            enabled=transports.modbus.enabled,
            host=transports.modbus.host,
            port=transports.modbus.port,
        ),
        "kafka": kafka_capability(
            enabled=transports.kafka.enabled,
            topic_prefix=transports.kafka.topic_prefix,
            fmt=transports.kafka.format,
        ),
        "file": file_capability(
            enabled=transports.file.enabled,
            path=str(transports.file.path),
            fmt=transports.file.format,
            include_metadata=transports.file.include_metadata,
        ),
        "webhook": webhook_capability(
            enabled=transports.webhook.enabled,
            url=transports.webhook.url,
            timeout=transports.webhook.timeout,
            include_metadata=transports.webhook.include_metadata,
            header_names=sorted(transports.webhook.headers),
        ),
    }
