import asyncio
import json
from importlib.metadata import version as pkg_version
from pathlib import Path
from typing import Annotated, Any, Literal

from aiomqtt import MqttError
import typer
import yaml
from rich.console import Console

from dkoi.core.versions import key_uses, minimum_version
from dkoi.core.schema import parse_duration_seconds
from dkoi.core.validation import validate_path
from dkoi.shell.scaffold import scaffold
from dkoi.shell.mqtt_client import mqtt_settings_from_url

from dkoi.shell.cli.root import (
    app,
    import_app,
)


@import_app.command("nodeset")
def import_nodeset(
    file: Annotated[Path, typer.Argument(exists=True, dir_okay=False, readable=True, help="A NodeSet2 XML file.")],
    out: Annotated[
        Path | None, typer.Option("--out", help="Folder to write one schema per device into; stdout by default.")
    ] = None,
    force: Annotated[bool, typer.Option("--force", help="Overwrite files that exist.")] = False,
) -> None:
    """Write a v1 device skeleton for each object of a NodeSet2 file, with constant generators to edit."""
    from xml.etree.ElementTree import ParseError

    from dkoi.core.nodeset_import import parse_nodeset

    try:
        result = parse_nodeset(file.read_text(encoding="utf-8"))
    except ParseError as error:
        typer.echo(f"error: {file} is not XML: {error}", err=True)
        raise typer.Exit(1) from None
    for note in result.notes:
        typer.echo(f"note: {note}", err=True)
    if not result.devices:
        typer.echo(f"error: {file} has no object with variables in its first namespace", err=True)
        raise typer.Exit(1)
    documents = {f"{device['id']}.yaml": yaml.safe_dump(device, sort_keys=False) for device in result.devices}
    if out is None:
        typer.echo("---\n".join(documents.values()), nl=False)
        return
    existing = [name for name in documents if (out / name).exists()]
    if existing and not force:
        typer.echo(f"error: these files exist; pass --force to overwrite them: {', '.join(existing)}", err=True)
        raise typer.Exit(1)
    out.mkdir(parents=True, exist_ok=True)
    for name, text in documents.items():
        (out / name).write_text(text, encoding="utf-8")
        typer.echo(f"wrote {out / name}")


def _github_annotation(issue: Any, level: str) -> str:
    """A GitHub Actions workflow command that puts the issue on its file and line in a pull request."""
    try:
        path = issue.path.resolve().relative_to(Path.cwd().resolve())
    except ValueError:
        path = issue.path
    where = f"file={path}" + (f",line={issue.line},col={issue.column}" if issue.line is not None else "")
    text = f"{issue.location}: {issue.message}".replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    return f"::{level} {where},title=dkoi validate::{text}"


@app.command("init")
def init_cmd(
    folder: Annotated[Path, typer.Argument(help="Folder of the new project; created when missing.")] = Path("."),
    name: Annotated[str | None, typer.Option("--name", help="Project name; the folder name by default.")] = None,
    force: Annotated[bool, typer.Option("--force", help="Overwrite files that exist.")] = False,
) -> None:
    """Create a project with one device, one scenario and a CI workflow."""
    project_name = name or (folder.resolve().name.replace("-", "_") or "plant")
    try:
        written = scaffold(folder, project_name, pkg_version("dkoi"), force)
    except FileExistsError as error:
        typer.echo(f"error: these files exist; pass --force to overwrite them: {error}", err=True)
        raise typer.Exit(1) from None
    for path in written:
        typer.echo(f"wrote {path}")
    typer.echo(f"next: dkoi validate {folder} && dkoi test {folder}")


@app.command("record")
def record_cmd(
    mqtt: Annotated[
        list[str], typer.Option("--mqtt", help="MQTT topic filter to record, such as dkoi/+/telemetry; repeatable.")
    ],
    duration: Annotated[str, typer.Option("--duration", help="How long to record, such as 90s or 1h.")],
    url: Annotated[str, typer.Option("--url", help="Broker URL.")] = "mqtt://localhost:1883",
    out: Annotated[Path, typer.Option("--out", help="JSON lines file to write.")] = Path("recording.jsonl"),
) -> None:
    """Record MQTT messages to JSON lines, for dkoi fit. The file stays on this machine."""
    from dkoi.shell.recorder import record_mqtt

    try:
        seconds = parse_duration_seconds(duration)
        settings = mqtt_settings_from_url(url)
    except ValueError as error:
        typer.echo(f"error: {error}", err=True)
        raise typer.Exit(2) from None
    try:
        count = asyncio.run(record_mqtt(settings, mqtt, seconds, out))
    except MqttError as error:
        typer.echo(f"error: cannot record from {url}: {error}", err=True)
        raise typer.Exit(1) from None
    typer.echo(f"recorded {count} message(s) to {out}")


@app.command("fit")
def fit_cmd(
    recording: Annotated[
        Path, typer.Argument(exists=True, dir_okay=False, readable=True, help="JSON lines from dkoi record.")
    ],
    out: Annotated[
        Path | None, typer.Option("--out", help="Folder to write one schema per device into; stdout by default.")
    ] = None,
    force: Annotated[bool, typer.Option("--force", help="Overwrite files that exist.")] = False,
) -> None:
    """Fit a v1 device to each recorded topic: ranges, sigma, noise and state rates.

    The fit report goes to standard error. It does not model correlations between fields."""
    from dkoi.core.fit import fit_device, group_records

    records = []
    for number, line in enumerate(recording.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            records.append(json.loads(line))
        except ValueError:
            typer.echo(f"error: {recording}:{number} is not JSON", err=True)
            raise typer.Exit(1) from None
    fits = [fit_device(device_id, rows) for device_id, rows in sorted(group_records(records).items())]
    if not fits:
        typer.echo(f"error: {recording} holds no JSON object payloads", err=True)
        raise typer.Exit(1)
    for fit in fits:
        for line in fit.report():
            typer.echo(line, err=True)
    documents = {f"{fit.device_id}.yaml": yaml.safe_dump(fit.schema(), sort_keys=False) for fit in fits}
    if out is None:
        typer.echo("---\n".join(documents.values()), nl=False)
        return
    existing = [name for name in documents if (out / name).exists()]
    if existing and not force:
        typer.echo(f"error: these files exist; pass --force to overwrite them: {', '.join(existing)}", err=True)
        raise typer.Exit(1)
    out.mkdir(parents=True, exist_ok=True)
    for name, text in documents.items():
        (out / name).write_text(text, encoding="utf-8")
        typer.echo(f"wrote {out / name}")


@app.command("validate")
def validate_cmd(
    target: Annotated[
        Path,
        typer.Argument(
            exists=True,
            readable=True,
            help="Project directory, project YAML, or directory containing device schema files.",
        ),
    ],
    strict: Annotated[
        bool,
        typer.Option(
            "--strict",
            help="Fail on warnings as well as errors. The project setting `validation: strict` does the same.",
        ),
    ] = False,
    profile: Annotated[
        str | None,
        typer.Option(
            "--profile",
            help="Validate the project as if profiles.active named this profile.",
        ),
    ] = None,
    output: Annotated[
        Literal["text", "github"],
        typer.Option(
            "--format",
            help="github prints each problem as a GitHub Actions annotation on its file and line (since 1.6).",
        ),
    ] = "text",
) -> None:
    """Validate project and device schemas without starting the simulator."""
    result = validate_path(target, profile)
    console = Console()
    strict = strict or (result.project is not None and result.project.validation == "strict")

    if output == "github":
        for issue, level in [(i, "error") for i in result.issues] + [
            (w, "error" if strict else "warning") for w in result.warnings
        ]:
            typer.echo(_github_annotation(issue, level))

    for issue in result.issues:
        console.print(f"[red]{issue.format()}[/]")
    for warning in result.warnings:
        label = "error" if strict else "warning"
        console.print(f"[{'red' if strict else 'yellow'}]{warning.format()} ({label})[/]")

    if result.passes(strict=strict):
        profile_name = profile or (result.project.profiles.active if result.project else "none")
        mode = "strict" if strict else "standard"
        warned = f", {len(result.warnings)} warning(s)" if result.warnings else ""
        version, needed = minimum_version(key_uses(result.project, result.devices, result.scenarios, result.sources))
        console.print(
            f"[green]OK[/] validated {len(result.devices)} device schema(s) ({mode}, profile={profile_name}{warned})"
        )
        if version != "1.0":  # an older install rejects these keys, or ignores them in a telemetry field
            console.print(f"requires dkoi {version} or later, for these keys:")
        for use in needed[:3]:
            console.print(f"  {use.key}" + (f" in {use.path.name}" if use.path else ""))
        if len(needed) > 3:
            console.print(f"  and {len(needed) - 3} more")
        return
    raise typer.Exit(1)
