import json
import math
import random
import time
import xml.etree.ElementTree as ET
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from dkoi.core.engine import Engine, ScenarioAssertionResult
from dkoi.core.schema import ProjectConfig

if TYPE_CHECKING:
    from dkoi.shell.transports import TransportOverrides

TRACE_TICKS = 50
LOCAL_HOST = "127.0.0.1"


@dataclass
class ScenarioRun:
    scenario: str
    seed: int
    ticks: int
    seconds: float
    results: list[ScenarioAssertionResult]
    unreached: int
    trace: list[dict[str, Any]] = field(default_factory=list)
    unreached_reasons: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return self.unreached == 0 and all(result.passed for result in self.results)

    @property
    def failure_tick(self) -> int | None:
        return next((result.tick for result in self.results if not result.passed), None)

    def failures(self) -> list[str]:
        lines = [
            f"assertion {result.index}: {failure}"
            for result in self.results
            if not result.passed
            for failure in result.failures
        ]
        lines += self.unreached_reasons
        if self.unreached and not self.unreached_reasons:
            lines.append(f"{self.unreached} assertion(s) were not reached")
        return lines


def _seed(engine: Engine, scenario: str, seed: int | None) -> int:
    """--seed, else the scenario's seed, else the project's, else a new one that the report prints."""
    if seed is not None:
        return seed
    configured = engine.scenarios[scenario].seed
    if configured is not None:
        return configured
    if engine.seed is not None:
        return engine.seed
    return random.SystemRandom().randrange(1, 2**31)


class _Progress:
    """Ticks a scenario until its assertions are decided; after a failure, 50 more ticks for the trace."""

    def __init__(self, engine: Engine, scenario: str, trace_ticks: int) -> None:
        self.engine = engine
        self.trace_ticks = trace_ticks
        self.config = engine.scenarios[scenario]
        self.history: deque[dict[str, Any]] = deque(maxlen=trace_ticks + 1)
        self.after: list[dict[str, Any]] = []
        self.failed_at: int | None = None

    @property
    def last(self) -> int:
        """The tick by which every assertion is decided. An alarm-anchored window ends within its length
        after the alarm fires; one whose alarm has not fired waits that long after the fixed windows."""
        engine = self.engine
        fixed = [a.window[1] for a in self.config.assertions if math.isfinite(a.window[1])]
        end = max(fixed, default=0.0)
        for assertion in self.config.assertions:
            alarm = assertion.anchor_alarm
            if alarm is not None and assertion.within is not None:
                fired = engine._alarm_fired.get(alarm)
                end = max(end, (fired if fired is not None else max(fixed, default=0.0)) + assertion.within)
        return engine.scenario_ticks(end)

    def done(self) -> bool:
        engine = self.engine
        if self.failed_at is None:
            failed = [r.tick for r in engine.scenario_assertion_results if not r.passed]
            self.failed_at = failed[0] if failed else None
        if self.failed_at is not None:
            return len(self.after) >= self.trace_ticks or engine.scenario_tick >= self.last + self.trace_ticks
        return engine.scenario_assertions_complete() or engine.scenario_tick >= self.last

    def record(self, snapshot: dict[str, dict[str, Any]]) -> None:
        engine = self.engine
        line: dict[str, Any] = {
            "tick": engine.scenario_tick,
            "seq": engine.tick_count,
            "ts": engine.ts,
            "devices": snapshot,
        }
        faults = {d: [f.kind for f in engine.active_faults(d)] for d in engine.devices if engine.active_faults(d)}
        if faults:
            line["faults"] = faults
        (self.history if self.failed_at is None else self.after).append(line)

    def trace(self) -> list[dict[str, Any]]:
        return [*self.history, *self.after] if self.failed_at is not None else []


def _prepare(target: Path, scenario: str, seed: int | None) -> tuple[Engine, int, ProjectConfig | None]:
    engine = Engine()
    project = engine.load_path(target)
    used = _seed(engine, scenario, seed)
    engine.configure_runtime(seed=used)
    engine.use_fixed_epoch()
    return engine, used, project


def _unreached(engine: Engine, scenario: str) -> list[str]:
    decided = {result.index for result in engine.scenario_assertion_results}
    reasons = []
    for index, assertion in enumerate(engine.scenarios[scenario].assertions):
        if index in decided:
            continue
        alarm = assertion.anchor_alarm
        if alarm is not None and alarm not in engine._alarm_fired:
            reasons.append(f"assertion {index}: not reached, because alarm {alarm} never became active")
        else:
            reasons.append(f"assertion {index}: not reached in {engine.scenario_seconds():g}s")
    return reasons


def _finish(engine: Engine, scenario: str, used: int, progress: _Progress, started: float) -> ScenarioRun:
    results = list(engine.scenario_assertion_results)
    return ScenarioRun(
        scenario=scenario,
        seed=used,
        ticks=engine.scenario_tick,
        seconds=time.perf_counter() - started,
        results=results,
        unreached=len(engine.scenarios[scenario].assertions) - len(results),
        trace=progress.trace(),
        unreached_reasons=_unreached(engine, scenario),
    )


def run_scenario(target: Path, scenario: str, seed: int | None = None, trace_ticks: int = TRACE_TICKS) -> ScenarioRun:
    """Run as fast as the engine ticks, with no transports: for scenarios that observe nothing."""
    engine, used, _ = _prepare(target, scenario, seed)
    engine.activate_scenario(scenario)
    engine.seed_random(used)
    progress = _Progress(engine, scenario, trace_ticks)
    started = time.perf_counter()
    while not progress.done():
        progress.record(engine.tick())
    return _finish(engine, scenario, used, progress, started)


def write_trace(run: ScenarioRun, folder: Path) -> Path:
    path = folder / run.scenario / "trace.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(line, sort_keys=True) + "\n" for line in run.trace), encoding="utf-8")
    return path


def junit_xml(runs: list[ScenarioRun], suite: str) -> str:
    failures = sum(1 for run in runs if not run.passed)
    root = ET.Element(
        "testsuite",
        name=suite,
        tests=str(len(runs)),
        failures=str(failures),
        errors="0",
        time=f"{sum(run.seconds for run in runs):.3f}",
    )
    for run in runs:
        case = ET.SubElement(root, "testcase", classname=suite, name=run.scenario, time=f"{run.seconds:.3f}")
        properties = ET.SubElement(case, "properties")
        ET.SubElement(properties, "property", name="seed", value=str(run.seed))
        ET.SubElement(properties, "property", name="ticks", value=str(run.ticks))
        if not run.passed:
            lines = run.failures()
            failure = ET.SubElement(case, "failure", message=lines[0], type="AssertionError")
            failure.text = "\n".join(lines)
    ET.indent(root)
    return ET.tostring(root, encoding="unicode", xml_declaration=True) + "\n"


def json_report(runs: list[ScenarioRun]) -> str:
    return json.dumps(
        [
            {
                "scenario": run.scenario,
                "passed": run.passed,
                "seed": run.seed,
                "ticks": run.ticks,
                "failures": run.failures(),
                "assertions": [
                    {"index": r.index, "at": r.at, "tick": r.tick, "passed": r.passed, "failures": r.failures}
                    for r in run.results
                ],
            }
            for run in runs
        ],
        indent=2,
    )


async def run_observed_scenario(
    target: Path,
    scenario: str,
    seed: int | None = None,
    sut: str | None = None,
    trace_ticks: int = TRACE_TICKS,
) -> ScenarioRun:
    """Run a scenario that observes the system under test: serve the project's transports, start the
    system under test (sut, a shell command) and tick in real time, runtime.speed times faster."""
    import asyncio
    import os
    import shlex
    import subprocess

    import uvicorn

    from dkoi.shell.app import create_app
    from dkoi.shell.observer import MqttObserver
    from dkoi.shell.transports import DEFAULT_MODBUS_PORT, build_transport_plan, project_mqtt_settings

    engine, used, project = _prepare(target, scenario, seed)
    project_file = engine.project_file
    config = engine.scenarios[scenario]
    sources = {channel.source for channel in config.observe.values()}
    engine.clock_mode = "manual"  # the app's own tick loop stays idle; this function ticks

    plan = build_transport_plan(engine, project, target, _observed_overrides(project, sources))
    plan.configure_engine(engine)
    adapters = plan.build_adapters(engine)
    transports = project.transports if project else None

    engine.activate_scenario(scenario)
    engine.seed_random(used)
    observed_mqtt = plan.mqtt
    if observed_mqtt is None and transports:
        observed_mqtt = project_mqtt_settings(transports.mqtt, plan.project_root)
    if observed_mqtt is not None and "mqtt" in sources:
        adapters.add(MqttObserver(engine, observed_mqtt))
    rest_port = plan.http.port
    http_app = create_app(engine, token=plan.rest_token, cors_origins=plan.cors_origins)
    server = uvicorn.Server(uvicorn.Config(http_app, host=plan.http.host, port=rest_port, log_level="warning"))

    progress = _Progress(engine, scenario, trace_ticks)
    process: subprocess.Popen[bytes] | None = None
    serving = asyncio.create_task(server.serve())
    adapters.start()
    started = time.perf_counter()
    try:
        down = await adapters.wait_connected(10.0)
        if down:
            raise RuntimeError("; ".join(down))
        while not server.started:
            if serving.done():
                serving.result()
            await asyncio.sleep(0.01)
        if sut:
            env = os.environ | {
                "DKOI_REST_URL": f"http://127.0.0.1:{rest_port}",
                "DKOI_MODBUS_PORT": str(transports.modbus.port if transports else DEFAULT_MODBUS_PORT),
            }
            process = subprocess.Popen(shlex.split(sut), cwd=project_file.parent if project_file else None, env=env)
        loop = asyncio.get_running_loop()
        step = engine.step_interval()
        start, count = loop.time(), 0
        while not progress.done():
            count += 1
            delay = start + count * step / engine.speed - loop.time()
            if delay > 0:
                await asyncio.sleep(delay)
            progress.record(engine.tick(step))
    finally:
        if process is not None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
        server.should_exit = True
        await adapters.stop()
        await asyncio.gather(serving, return_exceptions=True)
    return _finish(engine, scenario, used, progress, started)


def _observed_overrides(project: ProjectConfig | None, sources: set[str]) -> "TransportOverrides":
    """serve's transports, plus each server that an observe channel needs and the project leaves off."""
    from dkoi.shell.transports import DEFAULT_MODBUS_PORT, TransportOverrides

    if project is None:
        if "modbus_writes" in sources:
            return TransportOverrides(host=LOCAL_HOST, modbus_host=LOCAL_HOST, modbus_port=DEFAULT_MODBUS_PORT)
        return TransportOverrides(host=LOCAL_HOST)
    transports = project.transports
    modbus_needed = "modbus_writes" in sources and not transports.modbus.enabled
    opcua_needed = "opcua_writes" in sources and not transports.opcua.enabled
    return TransportOverrides(
        modbus_host=transports.modbus.host if modbus_needed else None,
        modbus_port=transports.modbus.port if modbus_needed else None,
        opcua_endpoint=transports.opcua.endpoint if opcua_needed else None,
    )


def parse_seeds(text: str) -> list[int]:
    """Seeds from ranges and lists, such as 1..20 or 1..5,9,12. A range includes both ends."""
    seeds: list[int] = []
    for part in text.split(","):
        part = part.strip()
        first, dots, last = part.partition("..")
        try:
            low, high = (int(first), int(last)) if dots else (int(part), int(part))
        except ValueError:
            raise ValueError(f"'{part}' is not a seed or a range such as 1..20") from None
        if high < low:
            raise ValueError(f"the range {part} ends before it starts")
        seeds += [seed for seed in range(low, high + 1) if seed not in seeds]
    return seeds


@dataclass
class SeedMatrix:
    """The outcome of each assertion of one scenario under each seed."""

    scenario: str
    seeds: list[int]
    passed: dict[int, dict[int, bool]]

    @classmethod
    def from_runs(cls, scenario: str, assertions: int, runs: list[ScenarioRun]) -> "SeedMatrix":
        passed: dict[int, dict[int, bool]] = {index: {} for index in range(assertions)}
        for run in runs:
            outcome = {result.index: result.passed for result in run.results}
            for index in passed:
                passed[index][run.seed] = outcome.get(index, False)
        return cls(scenario, [run.seed for run in runs], passed)

    def failing_seeds(self, index: int) -> list[int]:
        return [seed for seed in self.seeds if not self.passed[index][seed]]

    def seed_dependent(self) -> list[int]:
        return [index for index in self.passed if 0 < len(self.failing_seeds(index)) < len(self.seeds)]

    def always_failing(self) -> list[int]:
        return [index for index in self.passed if self.seeds and len(self.failing_seeds(index)) == len(self.seeds)]

    @property
    def stable(self) -> bool:
        return not self.seed_dependent() and not self.always_failing()
