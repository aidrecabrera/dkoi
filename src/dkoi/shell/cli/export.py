import json
from typing import Annotated, Literal

import typer

from dkoi.core.asyncapi import build_asyncapi3_document, build_asyncapi_document
from dkoi.core.influx import render_influx_line_protocol
from dkoi.core.kafka import build_kafka_topic_map, render_kafka_topic_map
from dkoi.core.schema import JSON_SCHEMA_KINDS, v1_json_schema
from dkoi.core.modbus import project_modbus_map, render_modbus_map_csv
from dkoi.core.opcua import build_opcua_nodes, render_opcua_nodes
from dkoi.shell.app import create_app
from dkoi.shell.capabilities import build_capabilities_document
from dkoi.shell.protocols import build_protocol_map

from dkoi.shell.cli.root import (
    TargetPath,
    export_app,
    load_target,
)


@export_app.command("asyncapi")
def export_asyncapi(
    target: TargetPath,
    asyncapi_version: Annotated[
        Literal["2.6", "3.0"],
        typer.Option("--asyncapi-version", help="AsyncAPI version of the document. 2.6 stays the default in 1.x."),
    ] = "2.6",
) -> None:
    """Print the generated AsyncAPI contract."""
    engine = load_target(target)
    document = build_asyncapi3_document(engine) if asyncapi_version == "3.0" else build_asyncapi_document(engine)
    typer.echo(json.dumps(document, indent=2))


@export_app.command("openapi")
def export_openapi(
    target: TargetPath,
) -> None:
    """Print the generated OpenAPI contract."""
    engine = load_target(target)
    typer.echo(json.dumps(create_app(engine).openapi(), indent=2))


@export_app.command("capabilities")
def export_capabilities(
    target: TargetPath,
) -> None:
    """Print the generated console capabilities contract."""
    engine = load_target(target)
    typer.echo(json.dumps(build_capabilities_document(engine), indent=2))


@export_app.command("protocols")
def export_protocols(
    target: TargetPath,
) -> None:
    """Print the generated console protocol map."""
    engine = load_target(target)
    typer.echo(json.dumps(build_protocol_map(engine), indent=2))


@export_app.command("proto")
def export_proto(target: TargetPath) -> None:
    """Print a .proto file with one message per device, for the protobuf-typed format."""
    from dkoi.core.protobuf_typed import render_proto

    typer.echo(render_proto(load_target(target)), nl=False)


@export_app.command("nodeset2")
def export_nodeset2(
    target: TargetPath,
    namespace: Annotated[str, typer.Option("--namespace", help="Namespace URI of the nodes.")] = "urn:dkoi",
) -> None:
    """Print the OPC UA node map as NodeSet2 XML, for another OPC UA stack to import."""
    from dkoi.core.standards import build_nodeset2

    typer.echo(build_nodeset2(load_target(target), namespace), nl=False)


@export_app.command("wot-td")
def export_wot_td(
    target: TargetPath,
    base_url: Annotated[
        str, typer.Option("--base-url", help="Base URL of the REST API in the forms.")
    ] = "http://localhost:8000",
) -> None:
    """Print a W3C WoT Thing Description 1.1 for each device, as a JSON list."""
    from dkoi.core.standards import build_thing_description

    engine = load_target(target)
    typer.echo(json.dumps([build_thing_description(engine, d, base_url) for d in sorted(engine.devices)], indent=2))


@export_app.command("json-schema")
def export_json_schema(
    kind: Annotated[
        str,
        typer.Argument(help="The file kind: device, scenario or project."),
    ],
) -> None:
    """Print the JSON Schema of a v1 file, for editor completion."""
    if kind not in JSON_SCHEMA_KINDS:
        typer.echo(f"error: kind must be one of {', '.join(JSON_SCHEMA_KINDS)}", err=True)
        raise typer.Exit(2)
    typer.echo(json.dumps(v1_json_schema(kind), indent=2))


@export_app.command("modbus-map")
def export_modbus_map(
    target: TargetPath,
    extended: Annotated[
        bool,
        typer.Option(
            "--extended",
            help="Add the unit id, 0-based register and encoding columns, which are otherwise added only when "
            "the map uses bindings or per-device units (since 1.3).",
        ),
    ] = False,
) -> None:
    """Print a generated Modbus register map as CSV.

    A project keeps its addresses in dkoi.lock.yaml, which this command writes on the first run."""
    engine = load_target(target)
    modbus_map = project_modbus_map(engine)
    for problem in modbus_map.problems:
        typer.echo(f"warning: {problem}", err=True)
    typer.echo(render_modbus_map_csv(modbus_map.rows, extended=True if extended else None), nl=False)


@export_app.command("kafka-topics")
def export_kafka_topics(
    target: TargetPath,
    topic_prefix: Annotated[
        str,
        typer.Option(
            "--topic-prefix",
            help="Kafka topic prefix for generated topic names.",
        ),
    ] = "dkoi",
    payload_format: Annotated[
        str,
        typer.Option(
            "--payload-format",
            help="Payload format label to include in the generated map.",
        ),
    ] = "json",
) -> None:
    """Print a generated Kafka topic map as JSON."""
    engine = load_target(target)
    topics = build_kafka_topic_map(engine, topic_prefix=topic_prefix, payload_format=payload_format)
    typer.echo(json.dumps(render_kafka_topic_map(topics), indent=2))


@export_app.command("opcua-nodes")
def export_opcua_nodes(
    target: TargetPath,
    namespace: Annotated[
        str,
        typer.Option(
            "--namespace",
            help="OPC UA namespace URI for generated node ids.",
        ),
    ] = "urn:dkoi",
) -> None:
    """Print a generated OPC UA node map as JSON."""
    engine = load_target(target)
    typer.echo(json.dumps(render_opcua_nodes(build_opcua_nodes(engine, namespace=namespace)), indent=2))


@export_app.command("influx-lines")
def export_influx_lines(
    target: TargetPath,
    measurement: Annotated[
        str,
        typer.Option(
            "--measurement",
            help="InfluxDB measurement name for generated line protocol.",
        ),
    ] = "dkoi_telemetry",
) -> None:
    """Print a current telemetry snapshot as InfluxDB line protocol."""
    engine = load_target(target)
    typer.echo(render_influx_line_protocol(engine, measurement=measurement), nl=False)
