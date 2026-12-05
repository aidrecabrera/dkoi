import importlib
import os
import ssl
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from fastapi import FastAPI

from dkoi.core.adapters import AdapterManager
from dkoi.core.engine import Engine
from dkoi.core.plugins import default_registry
from dkoi.core.schema import (
    KafkaTransportConfig,
    MqttTransportConfig,
    ProjectConfig,
    SparkplugTransportConfig,
)
from dkoi.core.transport_capabilities import (
    Capability,
    file_capability,
    kafka_capability,
    modbus_capability,
    mqtt_capability,
    opcua_capability,
    rest_capability,
    webhook_capability,
    websocket_capability,
)
from dkoi.shell.app import create_app
from dkoi.shell.auth import TOKEN_ENV
from dkoi.shell.file_output import FileOutputAdapter
from dkoi.shell.influx_writer import InfluxWriter
from dkoi.shell.modbus_server import ModbusServer
from dkoi.shell.mqtt_client import MqttClient, MqttSettings, mqtt_settings_from_url
from dkoi.shell.webhook import WebhookOutputAdapter

ALL_INTERFACES = "0.0.0.0"
DEFAULT_HTTP_PORT = 8000
DEFAULT_MQTT_PORT = 1883
DEFAULT_MODBUS_PORT = 5020
DEFAULT_OPCUA_NAMESPACE = "urn:dkoi"
DEFAULT_INFLUX_MEASUREMENT = "dkoi_telemetry"
DEFAULT_WEBHOOK_TIMEOUT = 5.0
FILE_OUTPUT_FORMAT = "jsonl"
INFLUX_TOKEN_ENV = "INFLUX_TOKEN"

OPCUA_EXTRA_MISSING = "OPC UA needs the opcua extra: uv sync --extra opcua, or pip install 'dkoi[opcua]'"
KAFKA_EXTRA_MISSING = "Kafka needs the kafka extra: uv sync --extra kafka, or pip install 'dkoi[kafka]'"


class TransportSetupError(Exception):
    pass


class UnknownTransportPlugin(TransportSetupError):
    pass


@dataclass(frozen=True)
class TransportOverrides:
    host: str | None = None
    port: int | None = None
    metrics: bool = False
    mqtt_url: str | None = None
    mqtt_host: str | None = None
    mqtt_port: int = DEFAULT_MQTT_PORT
    mqtt_topic_prefix: str | None = None
    mqtt_telemetry_topic: str | None = None
    mqtt_qos: int | None = None
    mqtt_retain: bool | None = None
    mqtt_ca: Path | None = None
    mqtt_cert: Path | None = None
    mqtt_key: Path | None = None
    mqtt_insecure: bool = False
    fmt: str | None = None
    file_output: Path | None = None
    webhook_url: str | None = None
    kafka_bootstrap: str | None = None
    influx_url: str | None = None
    opcua_endpoint: str | None = None
    modbus_port: int | None = None
    modbus_host: str | None = None


@dataclass(frozen=True)
class HttpSettings:
    host: str
    port: int
    rest: bool
    websocket: bool
    openapi: bool
    asyncapi: bool
    metrics: bool

    @property
    def serves(self) -> bool:
        return self.rest or self.websocket or self.metrics


@dataclass(frozen=True)
class ModbusSettings:
    host: str
    port: int

    @property
    def address(self) -> str:
        return f"{self.host}:{self.port}"


@dataclass(frozen=True)
class OpcUaSettings:
    """Without a project, security, users and certificate_dir stay None: the default of NoSecurity."""

    endpoint: str
    namespace: str
    security: list[str] | None = None
    users: dict[str, str] | None = None
    anonymous: bool = True
    certificate_dir: Path | None = None


@dataclass(frozen=True)
class InfluxSettings:
    url: str
    measurement: str


@dataclass(frozen=True)
class FileSettings:
    path: Path
    include_metadata: bool


@dataclass(frozen=True)
class WebhookSettings:
    url: str
    include_metadata: bool
    headers: dict[str, str]
    timeout: float


@dataclass(frozen=True)
class TransportPlan:
    project_root: Path
    loaded_capabilities: dict[str, Capability]
    http: HttpSettings
    rest_token: str | None
    cors_origins: list[str] | None
    mqtt: MqttSettings | None
    modbus: ModbusSettings | None
    opcua: OpcUaSettings | None
    kafka: KafkaTransportConfig | None
    influx: InfluxSettings | None
    sparkplug: SparkplugTransportConfig | None
    file: FileSettings | None
    webhook: WebhookSettings | None
    plugins: dict[str, dict[str, Any]] = field(default_factory=dict)

    @property
    def capabilities(self) -> dict[str, Capability]:
        capabilities = dict(self.loaded_capabilities)
        if self.mqtt:
            capabilities["mqtt"] = mqtt_capability(
                enabled=True,
                broker={"host": self.mqtt.host, "port": self.mqtt.port, "tls": self.mqtt.tls},
                topic_prefix=self.mqtt.topic_prefix,
                telemetry_topic=self.mqtt.telemetry_topic_template,
                fmt=self.mqtt.fmt,
                qos=self.mqtt.qos,
                retain=self.mqtt.retain,
            )
        if self.file:
            capabilities["file"] = file_capability(
                enabled=True,
                path=str(self.file.path),
                fmt=FILE_OUTPUT_FORMAT,
                include_metadata=self.file.include_metadata,
            )
        if self.webhook:
            capabilities["webhook"] = webhook_capability(
                enabled=True,
                url=self.webhook.url,
                timeout=self.webhook.timeout,
                include_metadata=self.webhook.include_metadata,
                header_names=sorted(self.webhook.headers),
            )
        if self.modbus:
            capabilities["modbus"] = modbus_capability(enabled=True, host=self.modbus.host, port=self.modbus.port)
        if self.opcua:
            capabilities["opcua"] = opcua_capability(
                enabled=True, endpoint=self.opcua.endpoint, namespace=self.opcua.namespace
            )
        if self.kafka:
            capabilities["kafka"] = kafka_capability(
                enabled=True, topic_prefix=self.kafka.topic_prefix, fmt=self.kafka.format
            )
        capabilities["rest"] = rest_capability(enabled=self.http.rest, host=self.http.host, port=self.http.port)
        capabilities["websocket"] = websocket_capability(enabled=self.http.websocket)
        return capabilities

    def configure_engine(self, engine: Engine) -> None:
        if self.mqtt:
            engine.mqtt_topic_prefix = self.mqtt.topic_prefix
            engine.mqtt_telemetry_topic_template = self.mqtt.telemetry_topic_template
        engine.transport_capabilities = self.capabilities

    def http_app(self, engine: Engine) -> FastAPI:
        return create_app(
            engine,
            rest=self.http.rest,
            websocket=self.http.websocket,
            openapi=self.http.openapi,
            asyncapi=self.http.asyncapi,
            token=self.rest_token,
            cors_origins=self.cors_origins,
        )

    def build_adapters(self, engine: Engine) -> AdapterManager:
        adapters = AdapterManager(engine.bus.stats)
        if self.mqtt:
            adapters.add(MqttClient(engine, self.mqtt))
        if self.modbus:
            adapters.add(ModbusServer(engine, self.modbus.host, self.modbus.port))
        if self.opcua:
            from dkoi.shell.opcua_server import OpcUaServer

            adapters.add(
                OpcUaServer(
                    engine,
                    self.opcua.endpoint,
                    self.opcua.namespace,
                    security=self.opcua.security,
                    users=self.opcua.users,
                    anonymous=self.opcua.anonymous,
                    certificate_dir=self.opcua.certificate_dir,
                )
            )
        if self.kafka:
            from dkoi.shell.kafka_client import KafkaAdapter

            adapters.add(
                KafkaAdapter(
                    engine,
                    self.kafka.bootstrap,
                    topic_prefix=self.kafka.topic_prefix,
                    fmt=self.kafka.format,
                    security=kafka_security(self.kafka, self.project_root),
                )
            )
        if self.influx:
            token = os.environ.get(INFLUX_TOKEN_ENV)
            adapters.add(InfluxWriter(engine, self.influx.url, token=token, measurement=self.influx.measurement))
        if self.sparkplug:
            from dkoi.shell.sparkplug_client import SparkplugClient

            spark = self.sparkplug
            settings = mqtt_settings_from_url(spark.url)
            adapters.add(SparkplugClient(engine, settings, spark.group_id, spark.edge_node_id, spark.primary_host))
        for name, options in self.plugins.items():
            factory = default_registry()._catalog["transport"].get(name)
            if factory is None:
                raise UnknownTransportPlugin(f"transports.{name} names no installed transport plugin")
            adapters.add(factory(engine, **options))  # type: ignore[operator]
        if self.file:
            adapters.add(FileOutputAdapter(engine, self.file.path, include_metadata=self.file.include_metadata))
        if self.webhook:
            adapters.add(
                WebhookOutputAdapter(
                    engine,
                    self.webhook.url,
                    include_metadata=self.webhook.include_metadata,
                    headers=self.webhook.headers,
                    timeout=self.webhook.timeout,
                )
            )
        return adapters


def project_root(project_path: Path) -> Path:
    if project_path.is_file():
        return project_path.parent
    return project_path


def build_transport_plan(
    engine: Engine,
    project: ProjectConfig | None,
    project_path: Path,
    overrides: TransportOverrides,
) -> TransportPlan:
    root = project_root(project_path)
    return TransportPlan(
        project_root=root,
        loaded_capabilities=engine.transport_capabilities,
        http=resolve_http_settings(project, host=overrides.host, port=overrides.port, metrics=overrides.metrics),
        rest_token=os.environ.get(TOKEN_ENV) or None,
        cors_origins=project.transports.rest.cors_origins if project else None,
        mqtt=resolve_mqtt_settings(
            project=project,
            mqtt_url=overrides.mqtt_url,
            mqtt_host=overrides.mqtt_host,
            mqtt_port=overrides.mqtt_port,
            fmt=overrides.fmt,
            topic_prefix=overrides.mqtt_topic_prefix,
            telemetry_topic_template=overrides.mqtt_telemetry_topic,
            qos=overrides.mqtt_qos,
            retain=overrides.mqtt_retain,
            project_root=root if project else None,
            ca_file=overrides.mqtt_ca,
            cert_file=overrides.mqtt_cert,
            key_file=overrides.mqtt_key,
            insecure=overrides.mqtt_insecure,
        ),
        modbus=_resolve_modbus(project, overrides),
        opcua=_resolve_opcua(project, overrides, root),
        kafka=_resolve_kafka(project, overrides),
        influx=_resolve_influx(project, overrides),
        sparkplug=_resolve_sparkplug(project),
        file=_resolve_file(project, overrides, root),
        webhook=_resolve_webhook(project, overrides),
        plugins=project.transports.plugins() if project else {},
    )


def resolve_http_settings(
    project: ProjectConfig | None, *, host: str | None, port: int | None, metrics: bool = False
) -> HttpSettings:
    """Apply the project's HTTP settings, with the command line options taking precedence.

    A docs flag gates its endpoint only when the project sets it: docs.asyncapi defaults to false,
    and 1.0 served /asyncapi.json in every project.
    """
    rest = project.transports.rest if project else None
    docs = project.docs if project else None
    if host is None:
        host = rest.host if rest else ALL_INTERFACES
    if port is None:
        port = rest.port if rest else DEFAULT_HTTP_PORT
    return HttpSettings(
        host=host,
        port=port,
        rest=rest.enabled if rest else True,
        websocket=project.transports.websocket.enabled if project else True,
        openapi=docs.openapi if docs and "openapi" in docs.model_fields_set else True,
        asyncapi=docs.asyncapi if docs and "asyncapi" in docs.model_fields_set else True,
        metrics=metrics,
    )


def project_mqtt_settings(mqtt: MqttTransportConfig, root: Path) -> MqttSettings:
    return replace(
        mqtt_settings_from_url(mqtt.url),
        fmt=mqtt.format,
        topic_prefix=mqtt.topic_prefix,
        telemetry_topic_template=mqtt.telemetry_topic,
        qos=mqtt.qos,
        retain=mqtt.retain,
        ca_file=str(root / mqtt.ca_file) if mqtt.ca_file else None,
        cert_file=str(root / mqtt.cert_file) if mqtt.cert_file else None,
        key_file=str(root / mqtt.key_file) if mqtt.key_file else None,
        control_topic_template=mqtt.control_topic,
        status=mqtt.status,
        keepalive=mqtt.keepalive,
        version=mqtt.version,
        report=mqtt.report,
        deadband=mqtt.deadband,
    )


def resolve_mqtt_settings(
    *,
    project: ProjectConfig | None,
    mqtt_url: str | None,
    mqtt_host: str | None,
    mqtt_port: int,
    fmt: str | None,
    topic_prefix: str | None,
    telemetry_topic_template: str | None,
    qos: int | None,
    retain: bool | None,
    project_root: Path | None = None,
    ca_file: Path | None = None,
    cert_file: Path | None = None,
    key_file: Path | None = None,
    insecure: bool = False,
) -> MqttSettings | None:
    settings: MqttSettings | None = None

    if project and project.transports.mqtt.enabled:
        settings = project_mqtt_settings(project.transports.mqtt, project_root or Path.cwd())

    if mqtt_url:
        settings = mqtt_settings_from_url(mqtt_url, default_port=mqtt_port)
    elif mqtt_host:
        settings = replace(mqtt_settings_from_url(mqtt_host, default_port=mqtt_port), port=mqtt_port)

    if settings is None:
        return None

    settings = replace(
        settings,
        ca_file=str(ca_file) if ca_file else settings.ca_file,
        cert_file=str(cert_file) if cert_file else settings.cert_file,
        key_file=str(key_file) if key_file else settings.key_file,
        insecure=insecure,
    )
    return settings.with_overrides(
        fmt=fmt,
        topic_prefix=topic_prefix,
        telemetry_topic_template=telemetry_topic_template,
        qos=qos,
        retain=retain,
    )


def kafka_security(settings: KafkaTransportConfig, root: Path) -> dict[str, Any]:
    """The aiokafka options of transports.kafka's security keys."""
    options: dict[str, Any] = {"security_protocol": settings.security_protocol}
    if settings.sasl_mechanism:
        options["sasl_mechanism"] = settings.sasl_mechanism
        options["sasl_plain_username"] = os.environ.get(settings.username_env)
        options["sasl_plain_password"] = os.environ.get(settings.password_env)
    if settings.security_protocol in ("SSL", "SASL_SSL"):
        options["ssl_context"] = ssl.create_default_context(
            cafile=str(root / settings.ca_file) if settings.ca_file else None
        )
    return options


def _require_extra(module: str, message: str) -> None:
    try:
        importlib.import_module(module)
    except ImportError:
        raise TransportSetupError(message) from None


def _resolve_modbus(project: ProjectConfig | None, overrides: TransportOverrides) -> ModbusSettings | None:
    config = project.transports.modbus if project else None
    port_given = overrides.modbus_port is not None
    enabled_in_project = config is not None and config.enabled
    if not port_given and not enabled_in_project:
        return None
    host = overrides.modbus_host
    if host is None:
        if port_given or config is None:
            host = ALL_INTERFACES
        else:
            host = config.host
    port = overrides.modbus_port
    if port is None:
        if config is None:
            port = DEFAULT_MODBUS_PORT
        else:
            port = config.port
    return ModbusSettings(host, port)


def _resolve_opcua(project: ProjectConfig | None, overrides: TransportOverrides, root: Path) -> OpcUaSettings | None:
    config = project.transports.opcua if project else None
    endpoint = overrides.opcua_endpoint
    if endpoint is None and config is not None and config.enabled:
        endpoint = config.endpoint
    if not endpoint:
        return None
    _require_extra("dkoi.shell.opcua_server", OPCUA_EXTRA_MISSING)
    if config is None:
        return OpcUaSettings(endpoint, DEFAULT_OPCUA_NAMESPACE)
    missing = [env for env in config.users.values() if env not in os.environ]
    if missing:
        raise TransportSetupError(f"error: set the OPC UA password variable {missing[0]}")
    return OpcUaSettings(
        endpoint,
        config.namespace,
        security=list(config.security),
        users={name: os.environ[env] for name, env in config.users.items()},
        anonymous=config.anonymous,
        certificate_dir=root / config.certificate_dir,
    )


def _resolve_kafka(project: ProjectConfig | None, overrides: TransportOverrides) -> KafkaTransportConfig | None:
    settings = project.transports.kafka if project else None
    if overrides.kafka_bootstrap:
        base = settings or KafkaTransportConfig()
        settings = base.model_copy(update={"enabled": True, "bootstrap": overrides.kafka_bootstrap})
    if settings is None or not settings.enabled:
        return None
    _require_extra("dkoi.shell.kafka_client", KAFKA_EXTRA_MISSING)
    return settings


def _resolve_influx(project: ProjectConfig | None, overrides: TransportOverrides) -> InfluxSettings | None:
    config = project.transports.influx if project else None
    url = overrides.influx_url
    if url is None and config is not None and config.enabled:
        url = config.url
    if not url:
        return None
    measurement = config.measurement if config else DEFAULT_INFLUX_MEASUREMENT
    return InfluxSettings(url, measurement)


def _resolve_sparkplug(project: ProjectConfig | None) -> SparkplugTransportConfig | None:
    if project and project.transports.sparkplug.enabled:
        return project.transports.sparkplug
    return None


def _resolve_file(project: ProjectConfig | None, overrides: TransportOverrides, root: Path) -> FileSettings | None:
    config = project.transports.file if project else None
    enabled_in_project = config is not None and config.enabled
    path = overrides.file_output
    if path is None and config is not None and enabled_in_project:
        path = config.path if config.path.is_absolute() else root / config.path
    if path is None:
        return None
    include_metadata = config.include_metadata if config is not None and enabled_in_project else False
    return FileSettings(path, include_metadata)


def _resolve_webhook(project: ProjectConfig | None, overrides: TransportOverrides) -> WebhookSettings | None:
    config = project.transports.webhook if project else None
    if config is None or not config.enabled:
        if not overrides.webhook_url:
            return None
        return WebhookSettings(
            url=overrides.webhook_url, include_metadata=False, headers={}, timeout=DEFAULT_WEBHOOK_TIMEOUT
        )
    return WebhookSettings(
        url=overrides.webhook_url or config.url,
        include_metadata=config.include_metadata,
        headers=config.headers,
        timeout=config.timeout,
    )
