import asyncio
import io
import tempfile
import tarfile
import subprocess
import json
from pathlib import Path
from typing import Annotated, Literal

import typer
from rich.console import Console

from dkoi.core.engine import Engine
from dkoi.core.diff import diff_engines, render_json as render_diff_json, render_markdown
from dkoi.core.state import load_state, save_state
from dkoi.shell.file_output import FileOutputAdapter
from dkoi.shell.testing import (
    ScenarioRun,
    SeedMatrix,
    json_report,
    junit_xml,
    parse_seeds,
    run_observed_scenario,
    run_scenario,
    write_trace,
)
from dkoi.shell.transports import (
    TransportSetupError,
)

from dkoi.shell.cli.root import (
    TargetPath,
    app,
    parse_tick_option,
    validate_scale,
)


@app.command("step")
def step_cmd(
    target: TargetPath,
    ticks: Annotated[
        int,
        typer.Option(
            "--ticks",
            min=1,
            help="Number of simulation ticks to run.",
            rich_help_panel="Simulation",
        ),
    ] = 1,
    scenario: Annotated[
        str | None,
        typer.Option(
            "--scenario",
            help="Scenario name to activate before stepping.",
            rich_help_panel="Simulation",
        ),
    ] = None,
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
    out: Annotated[
        Path | None,
        typer.Option(
            "--out",
            help="Write each published sample as one JSON line, as the file transport does.",
            rich_help_panel="Output",
        ),
    ] = None,
    from_state: Annotated[
        Path | None,
        typer.Option(
            "--from-state", help="Start from a state that --save-state or POST /state/save wrote (since 1.6)."
        ),
    ] = None,
    save_state_to: Annotated[
        Path | None,
        typer.Option(
            "--save-state", help="Write the state after the last tick, to start a later run from (since 1.6)."
        ),
    ] = None,
) -> None:
    """Run a headless deterministic simulation step sequence."""
    engine = Engine()
    engine.load_path(target, scale)
    engine.configure_runtime(seed=seed, tick_interval=parse_tick_option(tick))
    engine.use_fixed_epoch()  # step advances by hand, so its timestamps repeat from run to run
    if scenario:
        engine.activate_scenario(scenario)
    if from_state:
        load_state(engine, json.loads(from_state.read_text(encoding="utf-8")))

    recorder = FileOutputAdapter(engine, out) if out else None
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("")
    subscription = engine.bus.subscribe("step") if recorder else None
    for _ in range(ticks):
        engine.tick()
        while recorder and subscription and (event := subscription.get_nowait()) is not None:
            recorder.write_event(event)

    if save_state_to:
        save_state_to.parent.mkdir(parents=True, exist_ok=True)
        save_state_to.write_text(json.dumps(save_state(engine)), encoding="utf-8")
    console = Console()
    for result in engine.scenario_assertion_results:
        if result.passed:
            console.print(f"[green]PASS[/] {result.scenario} assertion {result.index} at {result.at:g}s")
        else:
            console.print(f"[red]FAIL[/] {result.scenario} assertion {result.index} at {result.at:g}s")
            for failure in result.failures:
                console.print(f"[red]  {failure}[/]")

    if not engine.scenario_assertions_passed() or not engine.scenario_assertions_complete():
        if not engine.scenario_assertions_complete() and engine.active_scenario is not None:
            pending = len(engine.active_scenario.assertions) - len(engine.scenario_assertion_results)
            console.print(f"[red]FAIL[/] {pending} scenario assertion(s) were not reached")
        raise typer.Exit(1)

    console.print(f"[green]OK[/] ran {ticks} tick(s), elapsed={engine.elapsed:g}s")


def _base_target(target: Path, base: str, scratch: Path) -> Path:
    """The target as it is in base: a folder, or a git ref of the repository that holds target."""
    if Path(base).is_dir():
        return Path(base)
    root_run = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        cwd=target if target.is_dir() else target.parent,
        capture_output=True,
        text=True,
    )
    if root_run.returncode != 0:
        raise ValueError(f"'{base}' is not a folder, and {target} is not in a git repository")
    root = Path(root_run.stdout.strip())
    archive = subprocess.run(["git", "archive", "--format=tar", base], cwd=root, capture_output=True)
    if archive.returncode != 0:
        raise ValueError(f"git cannot read '{base}': {archive.stderr.decode().strip()}")
    with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as tar:
        tar.extractall(scratch, filter="data")
    return scratch / target.resolve().relative_to(root.resolve())


@app.command("diff")
def diff_cmd(
    target: TargetPath,
    base: Annotated[
        str, typer.Option("--base", help="A git ref, such as main or v1.4.0, or a folder that holds the base.")
    ],
    fail_on: Annotated[
        Literal["breaking", "none"],
        typer.Option("--fail-on", help="Exit 1 when a change of this kind is found."),
    ] = "none",
    output: Annotated[Literal["markdown", "json"], typer.Option("--format", help="Report format.")] = "markdown",
) -> None:
    """Classify the contract changes from base to the target as breaking or additive."""
    with tempfile.TemporaryDirectory(prefix="dkoi-diff-") as scratch:
        try:
            base_path = _base_target(target, base, Path(scratch))
        except ValueError as error:
            typer.echo(f"error: {error}", err=True)
            raise typer.Exit(2) from None
        if not base_path.exists():
            typer.echo(f"error: {target} does not exist in {base}", err=True)
            raise typer.Exit(2)
        base_engine, head_engine = Engine(), Engine()
        base_engine.load_path(base_path)
        head_engine.load_path(target)
        changes = diff_engines(base_engine, head_engine)
    if output == "json":
        typer.echo(json.dumps(render_diff_json(changes), indent=2))
    else:
        typer.echo(render_markdown(changes), nl=False)
    if fail_on == "breaking" and any(change.kind == "breaking" for change in changes):
        raise typer.Exit(1)


@app.command("test")
def test_cmd(
    target: TargetPath,
    scenario: Annotated[
        list[str] | None,
        typer.Option("--scenario", help="Scenario to run; repeat for more. Without it, every scenario runs."),
    ] = None,
    seed: Annotated[
        int | None,
        typer.Option("--seed", help="Seed of every run. Without it: the scenario's seed, the project's, or a new one."),
    ] = None,
    junit: Annotated[Path | None, typer.Option("--junit", help="Write a JUnit XML report to this file.")] = None,
    json_out: Annotated[Path | None, typer.Option("--json", help="Write a JSON report to this file.")] = None,
    failures: Annotated[
        Path,
        typer.Option("--failures", help="Folder for the trace of each failed scenario."),
    ] = Path(".dkoi/failures"),
    sut: Annotated[
        str | None,
        typer.Option(
            "--sut",
            help="Command that starts the system under test, run from the project folder for each scenario "
            "that observes it, and stopped after it.",
        ),
    ] = None,
    seeds: Annotated[
        str | None,
        typer.Option(
            "--seeds",
            help="Run each scenario once per seed, such as 1..20 or 1..5,9, and report each assertion that "
            "passes under some seeds and fails under others (since 1.6).",
        ),
    ] = None,
) -> None:
    """Run scenarios to their last assertion and report them.

    A scenario with observe channels runs in real time, runtime.speed times faster, with the project's
    transports served, so the system under test can talk to it."""
    engine = Engine()
    project = engine.load_path(target)
    names = scenario or sorted(engine.scenarios)
    unknown = [name for name in names if name not in engine.scenarios]
    if unknown:
        typer.echo(f"error: unknown scenario '{unknown[0]}'", err=True)
        raise typer.Exit(2)
    if not names:
        typer.echo("error: the target has no scenarios", err=True)
        raise typer.Exit(2)

    console = Console()
    if seeds is not None:
        if seed is not None:
            typer.echo("error: --seed and --seeds do not go together", err=True)
            raise typer.Exit(2)
        _seed_matrix(target, engine, names, seeds, console, junit, json_out, project.name if project else "dkoi")
        return
    runs = []
    for name in names:
        if engine.scenarios[name].observe:
            try:
                run = asyncio.run(run_observed_scenario(target, name, seed, sut))
            except TransportSetupError as error:
                typer.echo(str(error), err=True)
                raise typer.Exit(1) from None
        else:
            run = run_scenario(target, name, seed)
        runs.append(run)
        status = "[green]PASS[/]" if run.passed else "[red]FAIL[/]"
        console.print(f"{status} {name} (seed {run.seed}, {run.ticks} tick(s))")
        for line in run.failures():
            console.print(f"[red]  {line}[/]")
        if not run.passed and run.trace:
            console.print(f"  trace: {write_trace(run, failures)}")
    if junit:
        junit.parent.mkdir(parents=True, exist_ok=True)
        junit.write_text(junit_xml(runs, project.name if project else "dkoi"), encoding="utf-8")
    if json_out:
        json_out.parent.mkdir(parents=True, exist_ok=True)
        json_out.write_text(json_report(runs) + "\n", encoding="utf-8")
    passed = sum(1 for run in runs if run.passed)
    console.print(f"{passed} of {len(runs)} scenario(s) passed")
    if passed != len(runs):
        raise typer.Exit(1)


def _seed_matrix(
    target: Path,
    engine: Engine,
    names: list[str],
    seeds_text: str,
    console: Console,
    junit: Path | None,
    json_out: Path | None,
    suite: str,
) -> None:
    try:
        seeds = parse_seeds(seeds_text)
    except ValueError as error:
        typer.echo(f"error: --seeds: {error}", err=True)
        raise typer.Exit(2) from None
    runs: list[ScenarioRun] = []
    stable = True
    for name in names:
        config = engine.scenarios[name]
        if config.observe:
            console.print(f"[yellow]SKIP[/] {name}: it observes the system under test, so --seeds does not run it")
            continue
        scenario_runs = [run_scenario(target, name, seed) for seed in seeds]
        runs += scenario_runs
        matrix = SeedMatrix.from_runs(name, len(config.assertions), scenario_runs)
        stable = stable and matrix.stable
        if matrix.stable:
            console.print(f"[green]PASS[/] {name} under {len(seeds)} seed(s)")
            continue
        console.print(f"[red]FAIL[/] {name} under {len(seeds)} seed(s)")
        for index in matrix.seed_dependent():
            failing = matrix.failing_seeds(index)
            console.print(
                f"[red]  assertion {index}: seed-dependent, fails under {len(failing)} of {len(seeds)} "
                f"seed(s): {', '.join(str(seed) for seed in failing)}[/]"
            )
        for index in matrix.always_failing():
            console.print(f"[red]  assertion {index}: fails under every seed[/]")
    for run in runs:
        run.scenario = f"{run.scenario}[seed={run.seed}]"
    if junit:
        junit.parent.mkdir(parents=True, exist_ok=True)
        junit.write_text(junit_xml(runs, suite), encoding="utf-8")
    if json_out:
        json_out.parent.mkdir(parents=True, exist_ok=True)
        json_out.write_text(json_report(runs) + "\n", encoding="utf-8")
    if not stable:
        raise typer.Exit(1)
