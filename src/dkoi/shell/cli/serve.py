import asyncio
from pathlib import Path
from typing import Annotated, Literal

from aiomqtt import MqttError
import typer
import uvicorn
from rich.console import Console
from rich.table import Table

from dkoi.core.engine import Engine
from dkoi.core.versions import device_deprecations
from dkoi.core.validation import control_write_warnings
from dkoi.shell.logs import configure_logging
from dkoi.shell.mqtt_client import MqttSettings, check_mqtt_connection
from dkoi.shell.tick_task import run_tick_loop
from dkoi.shell.transports import (
    TransportOverrides,
    TransportPlan,
    TransportSetupError,
    UnknownTransportPlugin,
    build_transport_plan,
)

from dkoi.shell.cli.root import (
    app,
    parse_tick_option,
    validate_scale,
)


WireFormat = Literal["json", "cbor", "msgpack", "protobuf"]


def _check_mqtt_or_exit(settings: MqttSettings) -> None:
    """Refuse to start when the MQTT TLS settings cannot work.

    A plain mqtt:// broker that is down only logs an error. A user who asked for TLS
    gets an exit instead, so the server never runs without the protection they asked for.
    """
    try:
        settings.tls_context()
    except ValueError as exc:
        typer.echo(f"MQTT: {exc}", err=True)
        raise typer.Exit(1) from None
    if not settings.tls:
        return
    try:
        asyncio.run(check_mqtt_connection(settings))
    except (MqttError, OSError, TimeoutError) as exc:
        typer.echo(f"MQTT TLS connection to {settings.host}:{settings.port} failed: {exc}", err=True)
        raise typer.Exit(1) from None


def _print_startup_summary(console: Console, *, schemas_dir: Path, device_count: int, plan: TransportPlan) -> None:
    disabled = "[dim](disabled)[/]"
    table = Table(title="dkoi", show_header=False, border_style="blue")
    table.add_column(style="dim")
    table.add_column()
    table.add_row("Schemas", str(schemas_dir.resolve()))
    table.add_row("Devices", str(device_count))
    if plan.http.serves:
        table.add_row("HTTP", f"http://{plan.http.host}:{plan.http.port}")
    else:
        table.add_row("HTTP", disabled)
    mqtt = plan.mqtt
    if mqtt:
        table.add_row(
            "MQTT",
            (
                f"{mqtt.host}:{mqtt.port} "
                f"({mqtt.fmt}, prefix={mqtt.topic_prefix}, "
                f"telemetry={mqtt.telemetry_topic_template}, "
                f"qos={mqtt.qos}, retain={mqtt.retain})"
            ),
        )
    else:
        table.add_row("MQTT", disabled)
    table.add_row("File", str(plan.file.path) if plan.file else disabled)
    table.add_row("Webhook", plan.webhook.url if plan.webhook else disabled)
    table.add_row("Modbus", f"tcp://{plan.modbus.address}" if plan.modbus else disabled)
    table.add_row("OPC UA", plan.opcua.endpoint if plan.opcua else disabled)
    table.add_row("Kafka", plan.kafka.bootstrap if plan.kafka else disabled)
    table.add_row("InfluxDB", plan.influx.url if plan.influx else disabled)
    console.print(table)


@app.command("serve")
def serve(
    project_path: Annotated[
        Path,
        typer.Argument(
            exists=True,
            file_okay=True,
            dir_okay=True,
            readable=True,
            help="Project file, project directory, or directory containing device schema files.",
        ),
    ],
    port: Annotated[
        int | None,
        typer.Option(
            "--port",
            help="HTTP listen port. Defaults to transports.rest.port, or 8000.",
            rich_help_panel="HTTP server",
        ),
    ] = None,
    host: Annotated[
        str | None,
        typer.Option(
            "--host",
            help="HTTP listen address. Defaults to transports.rest.host, or 0.0.0.0 (all interfaces).",
            rich_help_panel="HTTP server",
        ),
    ] = None,
    mqtt_url: Annotated[
        str | None,
        typer.Option(
            "--mqtt",
            help="MQTT broker URL or host:port; enables MQTT.",
            rich_help_panel="MQTT",
        ),
    ] = None,
    mqtt_host: Annotated[
        str | None,
        typer.Option(
            "--mqtt-host",
            help="MQTT broker hostname; omit to disable MQTT.",
            rich_help_panel="MQTT",
        ),
    ] = None,
    mqtt_port: Annotated[
        int,
        typer.Option(
            "--mqtt-port",
            help="MQTT broker port.",
            rich_help_panel="MQTT",
        ),
    ] = 1883,
    mqtt_topic_prefix: Annotated[
        str | None,
        typer.Option(
            "--mqtt-topic-prefix",
            help="MQTT topic prefix for telemetry and controls.",
            rich_help_panel="MQTT",
        ),
    ] = None,
    mqtt_telemetry_topic: Annotated[
        str | None,
        typer.Option(
            "--mqtt-telemetry-topic",
            help="MQTT telemetry topic template using {prefix}, {site}, {area}, {line}, {kind}, and {device}.",
            rich_help_panel="MQTT",
        ),
    ] = None,
    mqtt_qos: Annotated[
        int | None,
        typer.Option(
            "--mqtt-qos",
            min=0,
            max=2,
            help="MQTT QoS for publish and subscribe operations.",
            rich_help_panel="MQTT",
        ),
    ] = None,
    mqtt_retain: Annotated[
        bool | None,
        typer.Option(
            "--mqtt-retain/--no-mqtt-retain",
            help="Retain MQTT telemetry messages.",
            rich_help_panel="MQTT",
        ),
    ] = None,
    mqtt_ca: Annotated[
        Path | None,
        typer.Option(
            "--mqtt-ca",
            help="CA certificate file that verifies an mqtts:// broker. Defaults to the system CAs.",
            rich_help_panel="MQTT",
        ),
    ] = None,
    mqtt_cert: Annotated[
        Path | None,
        typer.Option(
            "--mqtt-cert",
            help="Client certificate file for an mqtts:// broker that asks for one.",
            rich_help_panel="MQTT",
        ),
    ] = None,
    mqtt_key: Annotated[
        Path | None,
        typer.Option(
            "--mqtt-key",
            help="Private key file of --mqtt-cert, when the certificate file does not hold it.",
            rich_help_panel="MQTT",
        ),
    ] = None,
    mqtt_insecure: Annotated[
        bool,
        typer.Option(
            "--mqtt-insecure",
            help="Skip the broker certificate check of an mqtts:// URL. For test brokers only.",
            rich_help_panel="MQTT",
        ),
    ] = False,
    scale: Annotated[
        int | None,
        typer.Option(
            "--scale",
            help="Device replication factor; defaults to the project runtime scale or 1 for schema directories.",
            rich_help_panel="Simulation",
            callback=validate_scale,
        ),
    ] = None,
    seed: Annotated[
        int | None,
        typer.Option(
            "--seed",
            help="Seed the simulation random stream for repeatable runs.",
            rich_help_panel="Simulation",
        ),
    ] = None,
    tick: Annotated[
        str | None,
        typer.Option(
            "--tick",
            help="Override the simulation tick interval, e.g. 250ms, 1s, or 2m.",
            rich_help_panel="Simulation",
        ),
    ] = None,
    file_output: Annotated[
        Path | None,
        typer.Option(
            "--file-output",
            help="Write simulated telemetry to a local JSONL file.",
            rich_help_panel="File output",
        ),
    ] = None,
    webhook_url: Annotated[
        str | None,
        typer.Option(
            "--webhook",
            help="POST simulated telemetry JSON events to a webhook URL.",
            rich_help_panel="Webhook",
        ),
    ] = None,
    metrics: Annotated[
        bool,
        typer.Option(
            "--metrics",
            help="Expose Prometheus metrics at /metrics.",
            rich_help_panel="Observability",
        ),
    ] = False,
    kafka_bootstrap: Annotated[
        str | None,
        typer.Option(
            "--kafka-bootstrap",
            help="Send telemetry to and read controls from Kafka at HOST:PORT. Needs the kafka extra.",
            rich_help_panel="Kafka",
        ),
    ] = None,
    influx_url: Annotated[
        str | None,
        typer.Option(
            "--influx-url",
            help="Write telemetry as line protocol to this InfluxDB write URL. The token comes from INFLUX_TOKEN.",
            rich_help_panel="InfluxDB",
        ),
    ] = None,
    opcua_endpoint: Annotated[
        str | None,
        typer.Option(
            "--opcua-endpoint",
            help="Serve the OPC UA node map at this endpoint, e.g. opc.tcp://0.0.0.0:4840. Needs the opcua extra.",
            rich_help_panel="OPC UA",
        ),
    ] = None,
    modbus_port: Annotated[
        int | None,
        typer.Option(
            "--modbus-port",
            help="Serve the Modbus register map over Modbus TCP on this port, on all interfaces "
            "unless --modbus-host is given.",
            rich_help_panel="Modbus",
        ),
    ] = None,
    modbus_host: Annotated[
        str | None,
        typer.Option(
            "--modbus-host",
            help="Address the Modbus server listens on (since 1.4). Defaults to transports.modbus.host, or to "
            "0.0.0.0 with --modbus-port.",
            rich_help_panel="Modbus",
        ),
    ] = None,
    fmt: Annotated[
        WireFormat | None,
        typer.Option(
            "--fmt",
            help="Serialization format for MQTT payloads.",
            rich_help_panel="Simulation",
        ),
    ] = None,
    fail_fast: Annotated[
        bool | None,
        typer.Option(
            "--fail-fast/--no-fail-fast",
            help="Exit 1 when MQTT, Kafka, Modbus or OPC UA is not up within --startup-timeout. "
            "Defaults to runtime.fail_fast; the ci profile turns it on.",
            rich_help_panel="Transports",
        ),
    ] = None,
    startup_timeout: Annotated[
        float | None,
        typer.Option(
            "--startup-timeout",
            min=0.1,
            help="Seconds that --fail-fast waits for the transports. Defaults to runtime.startup_timeout, 10.",
            rich_help_panel="Transports",
        ),
    ] = None,
) -> None:
    """Run the HTTP API and optional MQTT client for simulated devices."""
    engine = Engine()
    project = engine.load_path(project_path, scale)
    log_config = configure_logging(project.observability.logs if project else "text")
    engine.configure_runtime(seed=seed, tick_interval=parse_tick_option(tick))
    if metrics:
        engine.metrics_enabled = True
    overrides = TransportOverrides(
        host=host,
        port=port,
        metrics=engine.metrics_enabled,
        mqtt_url=mqtt_url,
        mqtt_host=mqtt_host,
        mqtt_port=mqtt_port,
        mqtt_topic_prefix=mqtt_topic_prefix,
        mqtt_telemetry_topic=mqtt_telemetry_topic,
        mqtt_qos=mqtt_qos,
        mqtt_retain=mqtt_retain,
        mqtt_ca=mqtt_ca,
        mqtt_cert=mqtt_cert,
        mqtt_key=mqtt_key,
        mqtt_insecure=mqtt_insecure,
        fmt=fmt,
        file_output=file_output,
        webhook_url=webhook_url,
        kafka_bootstrap=kafka_bootstrap,
        influx_url=influx_url,
        opcua_endpoint=opcua_endpoint,
        modbus_port=modbus_port,
        modbus_host=modbus_host,
    )
    try:
        plan = build_transport_plan(engine, project, project_path, overrides)
    except TransportSetupError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from None
    if plan.mqtt:
        _check_mqtt_or_exit(plan.mqtt)
    plan.configure_engine(engine)
    engine.observability_capabilities = engine.observability_capabilities | {"metrics": engine.metrics_enabled}
    http = plan.http

    console = Console()
    if http.serves and http.host in {"0.0.0.0", "::", ""} and not plan.rest_token:
        console.print(
            f"[yellow]warning:[/] the HTTP server listens on all interfaces ({http.host or '0.0.0.0'}) with no "
            "authentication; pass --host 127.0.0.1 or set transports.rest.host to keep it on this machine"
        )
    for device in engine.devices.values():
        for message in control_write_warnings(device.config):
            console.print(f"[yellow]warning:[/] {message}")
        for location, deprecation in device_deprecations(device.config):
            console.print(f"[yellow]warning:[/] {device.id}: {location} is {deprecation.message()}")
    _print_startup_summary(console, schemas_dir=project_path, device_count=len(engine.devices), plan=plan)

    fastapi_app = plan.http_app(engine)

    async def run() -> None:
        try:
            adapters = plan.build_adapters(engine)
        except UnknownTransportPlugin as error:
            raise typer.BadParameter(str(error)) from None

        try:
            adapters.start()
            if fail_fast_on:
                down = await adapters.wait_connected(timeout)
                if down:
                    for line in down:
                        typer.echo(line, err=True)
                    failed.append(True)
                    return
            if http.serves:
                config = uvicorn.Config(
                    app=fastapi_app, host=http.host, port=http.port, log_level="info", log_config=log_config
                )
                await uvicorn.Server(config).serve()
            else:
                await run_tick_loop(engine)  # no HTTP server, so no lifespan runs the ticks
        finally:
            await adapters.stop()

    fail_fast_on = fail_fast if fail_fast is not None else bool(project and project.runtime.fail_fast)
    timeout = startup_timeout if startup_timeout is not None else (project.runtime.startup_timeout if project else 10.0)
    failed: list[bool] = []
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        pass
    if failed:
        raise typer.Exit(1)
