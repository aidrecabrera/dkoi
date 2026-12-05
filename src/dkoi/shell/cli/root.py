from importlib.metadata import version as pkg_version
from pathlib import Path
from typing import Annotated, Any

import click
import typer
from typer._completion_classes import completion_init

from dkoi.core.engine import Engine
from dkoi.core.plugins import default_registry, load_entrypoint_plugins
from dkoi.core.schema import parse_duration_seconds


COMPLETION_VAR = "_DKOI_COMPLETE"
# typer bundles its own copy of Click, and registers its completion classes only with add_completion;
# dkoi registers them so that `dkoi completion` scripts and the _DKOI_COMPLETE requests they make work
completion_init()
PROG = "dkoi"


TargetPath = Annotated[
    Path,
    typer.Argument(
        exists=True,
        readable=True,
        help="Project file, project directory, or directory containing device schema files.",
    ),
]


def load_target(target: Path) -> Engine:
    engine = Engine()
    engine.load_path(target)
    return engine


app = typer.Typer(
    name=PROG,
    help="Queryable telemetry API for emulated devices",
    invoke_without_command=True,
    rich_markup_mode="rich",
    # custom completion scripts call this binary via `_DKOI_COMPLETE`, so we
    # keep typer's installer off to avoid a second completion path.
    add_completion=False,
)
export_app = typer.Typer(help="Export generated simulator contracts.")
app.add_typer(export_app, name="export")
examples_app = typer.Typer(help="Find the examples that ship with dkoi (since 1.4).")
app.add_typer(examples_app, name="examples")


import_app = typer.Typer(help="Create device schemas from other formats (since 1.6).")
app.add_typer(import_app, name="import")


@app.callback()
def _main_callback(
    ctx: typer.Context,
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            "-V",
            help="Show the program version and exit.",
            is_eager=True,
        ),
    ] = False,
) -> None:
    if version:
        typer.echo(pkg_version("dkoi"))
        raise typer.Exit(0)
    if ctx.invoked_subcommand is None:
        typer.echo(ctx.get_help())
        raise typer.Exit(0)
    load_plugins()


plugins_preloaded: list[bool] = []


def load_plugins() -> None:
    """Load installed plugins; a plugin that fails or does nothing prints a warning."""
    if plugins_preloaded:
        return
    registry = default_registry()
    registry.warnings.clear()
    load_entrypoint_plugins(registry)
    for message in registry.warnings:
        typer.echo(f"warning: {message}", err=True)
    register_exporter_commands()


def register_exporter_commands() -> None:
    for name, target in default_registry()._catalog["exporter"].items():
        if name not in {command.name for command in export_app.registered_commands}:
            export_app.command(name, help=f"Print the export of the {name} plugin.")(_exporter_command(target))


def _exporter_command(target: Any) -> Any:
    def command(target_path: TargetPath) -> None:
        typer.echo(run_exporter(target, load_target(target_path)), nl=False)

    return command


def run_exporter(target: Any, engine: Engine) -> str:
    run = getattr(target, "export", target)
    text = str(run(engine))
    return text if text.endswith("\n") else text + "\n"


def validate_scale(_ctx: click.Context, _param: click.Parameter, value: int | None) -> int | None:
    if value is None:
        return None
    if value < 1:
        raise typer.BadParameter("scale must be at least 1")
    return value


def parse_tick_option(value: str | None) -> float | None:
    if value is None:
        return None
    try:
        tick = parse_duration_seconds(value)
    except (TypeError, ValueError) as exc:
        raise typer.BadParameter("tick must be a duration such as 500ms, 1s, 2m, or 1h") from exc
    if tick <= 0:
        raise typer.BadParameter("tick must be greater than 0")
    return tick
