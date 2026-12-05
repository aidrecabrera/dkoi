from importlib.metadata import version as pkg_version
from typing import Annotated, Any, Literal

import typer
from typer._click.shell_completion import get_completion_class
from rich.console import Console
from rich.table import Table

from dkoi.bundled import NAMES as EXAMPLE_NAMES, example_path
from dkoi.core.plugins import WIRED_KINDS, default_registry, plugin_kinds
from dkoi.core.profiles import PROFILE_DEFAULTS, profile_names

from dkoi.shell.cli.root import (
    COMPLETION_VAR,
    PROG,
    app,
    examples_app,
)


@examples_app.command("path")
def examples_path(
    name: Annotated[
        str,
        typer.Argument(help="devices: the six example devices; sut: the system-under-test project."),
    ] = "devices",
) -> None:
    """Print the folder of an example, such as: dkoi validate $(dkoi examples path)."""
    if name not in EXAMPLE_NAMES:
        typer.echo(f"error: the examples are {', '.join(EXAMPLE_NAMES)}", err=True)
        raise typer.Exit(2)
    typer.echo(str(example_path(name)))


@app.command("version")
def version_cmd() -> None:
    """Print the installed package version."""
    typer.echo(pkg_version("dkoi"))


@app.command("completion")
def completion_cmd(
    shell: Annotated[
        Literal["bash", "zsh", "fish"],
        typer.Argument(help="Shell to emit a completion script for."),
    ] = "bash",
) -> None:
    """Print a shell completion script. It is Click's own, which calls `dkoi` on PATH."""
    completion_class = get_completion_class(shell)
    assert completion_class is not None
    source = completion_class(typer.main.get_command(app), {}, PROG, COMPLETION_VAR).source()
    typer.echo(source)
    typer.secho(
        f"Save and source, e.g.: {PROG} completion {shell} > ~/.{PROG}-complete.{shell}; then source that file",
        fg=typer.colors.CYAN,
        err=True,
    )


@app.command("plugins")
def plugins_cmd(
    load_entry_points: Annotated[  # noqa: ARG001 - kept so existing scripts still run
        bool,
        typer.Option(
            "--load-entry-points",
            hidden=True,
            help="No effect. Every command loads installed plugins.",
        ),
    ] = False,
) -> None:
    """List registered extension points and plugins."""

    registry = default_registry()
    table = Table(title="dkoi plugins", show_header=True, border_style="blue")
    table.add_column("Kind")
    table.add_column("Name")

    for kind in plugin_kinds():
        names = registry.names(kind)
        if kind not in WIRED_KINDS:
            for name in names:
                table.add_row(kind, f"{name} [yellow](no effect)[/]")
            continue
        if not names:
            table.add_row(kind, "[dim](none)[/]")
            continue
        for name in names:
            table.add_row(kind, name)

    Console().print(table)


@app.command("profiles")
def profiles_cmd() -> None:
    """List built-in project profiles and the defaults they apply."""
    table = Table(title="dkoi profiles", show_header=True, border_style="blue")
    table.add_column("Profile")
    table.add_column("Defaults")
    for name in profile_names():
        defaults = PROFILE_DEFAULTS[name]
        summary = ", ".join(_profile_summary(defaults))
        table.add_row(name, summary)
    Console().print(table)


def _profile_summary(defaults: dict[str, Any]) -> list[str]:
    items: list[str] = []
    runtime = defaults.get("runtime")
    if isinstance(runtime, dict):
        items.extend(f"runtime.{key}={value}" for key, value in sorted(runtime.items()))
    transports = defaults.get("transports")
    if isinstance(transports, dict):
        transport_order = {"mqtt": 0, "modbus": 1, "opcua": 2, "rest": 3, "websocket": 4}
        enabled = [
            name
            for name, config in sorted(transports.items(), key=lambda item: (transport_order.get(item[0], 99), item[0]))
            if isinstance(config, dict) and config.get("enabled") is True
        ]
        if enabled:
            items.append(f"transports={'+'.join(enabled)}")
    docs = defaults.get("docs")
    if isinstance(docs, dict):
        enabled_docs = [name for name, value in sorted(docs.items()) if value is True]
        if enabled_docs:
            items.append(f"docs={'+'.join(enabled_docs)}")
    observability = defaults.get("observability")
    if isinstance(observability, dict):
        logs = observability.get("logs")
        if logs:
            items.append(f"logs={logs}")
        if observability.get("metrics") is True:
            items.append("metrics")
    return items or ["no defaults"]
