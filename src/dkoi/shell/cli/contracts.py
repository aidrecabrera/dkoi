import asyncio
import difflib
import hashlib
import json
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from dkoi.core.asyncapi import build_asyncapi_document
from dkoi.core.engine import Engine
from dkoi.core.influx import render_influx_line_protocol
from dkoi.core.kafka import build_kafka_topic_map, render_kafka_topic_map
from dkoi.core.modbus import project_modbus_map, render_modbus_map_csv
from dkoi.core.opcua import build_opcua_nodes, render_opcua_nodes
from dkoi.core.plugins import default_registry
from dkoi.shell.app import create_app
from dkoi.shell.capabilities import build_capabilities_document
from dkoi.shell.conformance import conformance_passed, run_adapter_conformance, run_runtime_conformance
from dkoi.shell.protocols import build_protocol_map
from dkoi.shell.transports import (
    DEFAULT_MQTT_PORT,
    project_root,
    resolve_mqtt_settings,
)

from dkoi.shell.cli.root import (
    TargetPath,
    app,
    load_target,
    run_exporter,
)


@app.command("docs")
def docs_cmd(
    target: TargetPath,
    out: Annotated[
        Path,
        typer.Option(
            "--out",
            help="Directory to write generated simulator contracts into.",
        ),
    ] = Path("docs"),
    force: Annotated[
        bool,
        typer.Option(
            "--force",
            help="Overwrite files in the folder that dkoi did not write, or that changed since it wrote them.",
        ),
    ] = False,
) -> None:
    """Write generated OpenAPI, AsyncAPI, protocol maps, and a short contract index."""
    engine = load_target(target)

    artifacts = {
        **contract_artifacts(engine),
        "influx-lines.lp": render_influx_line_protocol(engine),
        "README.md": _docs_index(engine),
    }

    manifest = _read_docs_manifest(out)
    blocked = [
        name for name, content in artifacts.items() if not force and not _may_replace(out, name, content, manifest)
    ]
    if blocked:
        for name in blocked:
            typer.echo(f"{out / name}: exists and dkoi did not write it, or it changed since", err=True)
        typer.echo(
            f"Nothing written. Pass --out with another folder, or --force to overwrite. "
            f"dkoi records the files it writes in {out / DOCS_MANIFEST}.",
            err=True,
        )
        raise typer.Exit(1)

    out.mkdir(parents=True, exist_ok=True)
    for filename, content in artifacts.items():
        (out / filename).write_text(content, encoding="utf-8")
    manifest_files = {name: _sha256(content) for name, content in artifacts.items()}
    (out / DOCS_MANIFEST).write_text(json.dumps({"files": manifest_files}, indent=2, sort_keys=True) + "\n")

    console = Console()
    console.print(f"[green]OK[/] wrote {len(artifacts)} contract artifact(s) to {out}")


DOCS_MANIFEST = ".dkoi-docs.json"
_DOCS_INDEX_TITLE = "# dkoi Contracts"


def _read_docs_manifest(out: Path) -> dict[str, str]:
    try:
        raw = json.loads((out / DOCS_MANIFEST).read_text())
    except (OSError, ValueError):
        return {}
    files = raw.get("files") if isinstance(raw, dict) else None
    return {str(k): str(v) for k, v in files.items()} if isinstance(files, dict) else {}


def _may_replace(out: Path, name: str, content: str, manifest: dict[str, str]) -> bool:
    """True when writing the file loses nothing that dkoi did not write itself."""
    path = out / name
    if not path.exists():
        return True
    try:
        current = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False
    if current == content or manifest.get(name) == _sha256(current):
        return True
    # an older dkoi wrote no manifest; its contract index is the file most likely to collide
    return name == "README.md" and not manifest and current.startswith(_DOCS_INDEX_TITLE + "\n")


def contract_artifacts(engine: Engine) -> dict[str, str]:
    return {
        "openapi.json": json.dumps(create_app(engine).openapi(), indent=2),
        "asyncapi.json": json.dumps(build_asyncapi_document(engine), indent=2),
        "capabilities.json": json.dumps(build_capabilities_document(engine), indent=2),
        "protocols.json": json.dumps(build_protocol_map(engine), indent=2),
        "modbus.csv": render_modbus_map_csv(project_modbus_map(engine).rows),
        "opcua-nodes.json": json.dumps(render_opcua_nodes(build_opcua_nodes(engine)), indent=2),
        "kafka-topics.json": json.dumps(render_kafka_topic_map(build_kafka_topic_map(engine)), indent=2),
    } | {
        str(getattr(target, "filename", f"{name}.txt")): run_exporter(target, engine)
        for name, target in sorted(default_registry()._catalog["exporter"].items())
    }


def _docs_index(engine: Engine) -> str:
    devices = sorted(engine.devices.values(), key=lambda item: item.id)
    lines = [
        _DOCS_INDEX_TITLE,
        "",
        f"Devices: {len(devices)}",
        f"Scenarios: {len(engine.scenarios)}",
        "",
        "## Artifacts",
        "",
        "- `openapi.json`: REST API contract.",
        "- `asyncapi.json`: MQTT and WebSocket event contract.",
        "- `modbus.csv`: generated Modbus register map.",
        "- `opcua-nodes.json`: generated OPC UA node map.",
        "- `kafka-topics.json`: generated Kafka topic map.",
        "- `influx-lines.lp`: current telemetry snapshot as InfluxDB line protocol.",
        "",
        "## Devices",
        "",
    ]
    for device in devices:
        lines.append(
            f"- `{device.id}`: {len(device.telemetry)} telemetry field(s), "
            f"{len(device.controls)} control(s), {len(device.alarms)} alarm(s)"
        )
    return "\n".join(lines) + "\n"


@app.command("snapshot")
def snapshot_cmd(
    target_or_action: Annotated[
        str,
        typer.Argument(
            help="Project path to snapshot, 'check' to verify an existing snapshot, or 'update' to rewrite it.",
        ),
    ],
    target: Annotated[
        Path | None,
        typer.Argument(
            help="Project path when the first argument is 'check' or 'update'.",
        ),
    ] = None,
    out: Annotated[
        Path,
        typer.Option(
            "--out",
            help="Snapshot directory.",
        ),
    ] = Path(".dkoi/snapshots"),
) -> None:
    """Create or check stable generated contract snapshots."""
    if target_or_action in ("check", "update"):
        if target is None:
            typer.secho(f"snapshot {target_or_action} requires a project path", fg=typer.colors.RED, err=True)
            raise typer.Exit(2)
        if target_or_action == "check":
            _check_snapshot(target, out)
        else:
            _write_snapshot(target, out)
        return

    if target is not None:
        typer.secho("snapshot accepts either PROJECT_PATH or 'check PROJECT_PATH'", fg=typer.colors.RED, err=True)
        raise typer.Exit(2)
    _write_snapshot(Path(target_or_action), out)


def _write_snapshot(target: Path, out: Path) -> None:
    if not target.exists():
        raise typer.BadParameter(f"'{target}' does not exist")
    engine = load_target(target)
    artifacts = contract_artifacts(engine)
    out.mkdir(parents=True, exist_ok=True)

    for filename, content in artifacts.items():
        (out / filename).write_text(content, encoding="utf-8")

    manifest = {
        "version": 1,
        "artifacts": {filename: _sha256(content) for filename, content in sorted(artifacts.items())},
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    Console().print(f"[green]OK[/] wrote {len(artifacts)} snapshot artifact(s) to {out}")


def _check_snapshot(target: Path, out: Path) -> None:
    if not target.exists():
        raise typer.BadParameter(f"'{target}' does not exist")
    manifest_path = out / "manifest.json"
    if not manifest_path.is_file():
        typer.secho(f"snapshot manifest not found at {manifest_path}", fg=typer.colors.RED, err=True)
        raise typer.Exit(1)

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected = manifest.get("artifacts", {})
    if not isinstance(expected, dict):
        typer.secho("snapshot manifest is invalid: artifacts must be an object", fg=typer.colors.RED, err=True)
        raise typer.Exit(1)

    engine = load_target(target)
    current = contract_artifacts(engine)
    results = _snapshot_check_results(out, expected, current)

    table = Table(title="dkoi contract snapshot", show_header=True, border_style="blue")
    table.add_column("Status")
    table.add_column("Artifact")
    table.add_column("Check")
    for artifact, passed, message in results:
        table.add_row("[green]PASS[/]" if passed else "[red]FAIL[/]", artifact, message)
    console = Console()
    console.print(table)

    if not all(passed for _, passed, _ in results):
        for artifact, passed, message in results:
            if passed or message != "generated artifact changed":
                continue
            diff = _snapshot_diff(artifact, (out / artifact).read_text(encoding="utf-8"), current[artifact])
            console.print(diff, markup=False, highlight=False, soft_wrap=True)
        console.print(f"Accept the change with: dkoi snapshot update {target} --out {out}", markup=False)
        raise typer.Exit(1)


_DIFF_LINES = 50


def _snapshot_diff(artifact: str, snapshot: str, current: str) -> str:
    lines = list(
        difflib.unified_diff(
            snapshot.splitlines(), current.splitlines(), f"snapshot/{artifact}", f"current/{artifact}", lineterm=""
        )
    )
    if len(lines) > _DIFF_LINES:
        lines = lines[:_DIFF_LINES] + [f"... {len(lines) - _DIFF_LINES} more diff lines"]
    return "\n".join(lines)


def _snapshot_check_results(
    out: Path,
    expected: dict[str, str],
    current: dict[str, str],
) -> list[tuple[str, bool, str]]:
    results: list[tuple[str, bool, str]] = []
    for filename, expected_hash in sorted(expected.items()):
        path = out / filename
        if not path.is_file():
            results.append((filename, False, "snapshot artifact is missing"))
            continue
        snapshot_content = path.read_text(encoding="utf-8")
        if _sha256(snapshot_content) != expected_hash:
            results.append((filename, False, "snapshot artifact does not match manifest"))
            continue
        current_content = current.get(filename)
        if current_content is None:
            results.append((filename, False, "artifact is no longer generated"))
            continue
        if _sha256(current_content) != expected_hash:
            results.append((filename, False, "generated artifact changed"))
            continue
        results.append((filename, True, "generated artifact matches snapshot"))

    for filename in sorted(set(current) - set(expected)):
        results.append((filename, False, "new generated artifact is not in snapshot"))
    return results


def _sha256(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


@app.command("test-adapters")
def test_adapters_cmd(
    target: TargetPath,
    runtime: Annotated[
        bool,
        typer.Option(
            "--runtime",
            help="Also run the engine and check every payload of every transport against the contracts.",
        ),
    ] = False,
    ticks: Annotated[
        int,
        typer.Option("--ticks", min=1, help="Ticks that --runtime runs."),
    ] = 1000,
    seed: Annotated[
        int | None,
        typer.Option("--seed", help="Seed for --runtime and --live."),
    ] = None,
    live: Annotated[
        bool,
        typer.Option(
            "--live",
            help="Also serve Modbus, OPC UA and the configured MQTT broker, read every point with a real client "
            "and compare it with REST (since 1.3).",
        ),
    ] = False,
    live_ticks: Annotated[
        int,
        typer.Option("--live-ticks", min=1, help="Ticks that --live runs."),
    ] = 10,
) -> None:
    """Run local conformance checks across generated adapter surfaces."""
    engine = Engine()
    project = engine.load_path(target)
    findings = run_adapter_conformance(engine)
    if runtime:
        engine.configure_runtime(seed=seed)
        findings += run_runtime_conformance(engine, ticks)
    if live:
        from dkoi.shell.live_conformance import run_live_conformance

        try:
            import pymodbus  # noqa: F401
        except ImportError:
            typer.echo("error: --live needs the live extra: uv sync --extra live", err=True)
            raise typer.Exit(2) from None
        live_engine = Engine()
        live_engine.load_path(target)
        live_engine.configure_runtime(seed=seed)
        mqtt = resolve_mqtt_settings(
            project=project,
            mqtt_url=None,
            mqtt_host=None,
            mqtt_port=DEFAULT_MQTT_PORT,
            fmt=None,
            topic_prefix=None,
            telemetry_topic_template=None,
            qos=None,
            retain=None,
            project_root=project_root(target) if project else None,
        )
        findings += asyncio.run(run_live_conformance(live_engine, live_ticks, mqtt=mqtt))

    table = Table(title="dkoi adapter conformance", show_header=True, border_style="blue")
    table.add_column("Status")
    table.add_column("Surface")
    table.add_column("Subject")
    table.add_column("Check")
    for finding in findings:
        table.add_row(
            "[green]PASS[/]" if finding.passed else "[red]FAIL[/]",
            finding.surface,
            finding.subject,
            finding.message,
        )
    Console().print(table)

    if not conformance_passed(findings):
        raise typer.Exit(1)
