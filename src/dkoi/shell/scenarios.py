import json
from typing import Any

from fastapi import APIRouter
from fastapi.responses import Response

from dkoi.core.engine import Engine, ScenarioAssertionResult
from dkoi.core.schema import ScenarioConfig, ScenarioFaultConfig, ScenarioStepConfig
from dkoi.shell.problems import problem

OBSERVATION_LOG = 50


def build_scenarios_router(engine: Engine) -> APIRouter:
    router = APIRouter()

    @router.get("/scenarios")
    async def list_scenarios() -> dict[str, Any]:
        return build_scenario_document(engine)

    @router.get("/scenarios/status")
    async def get_scenario_status() -> dict[str, Any]:
        return build_scenario_status(engine)

    @router.post("/scenarios/{name}/start", response_model=None)
    async def start_scenario(name: str) -> Any:
        try:
            engine.activate_scenario(name)
        except ValueError as exc:
            return problem(404, str(exc))
        return build_scenario_status(engine)

    @router.post("/scenarios/reset")
    async def reset_scenario(restore: bool = True) -> dict[str, Any]:
        """Stop the active scenario. By default the devices return to their state from before it started."""
        engine.reset_scenario(restore_devices=restore)
        return build_scenario_status(engine)

    @router.get("/scenarios/trace/{index}", response_model=None)
    async def get_trace(index: int) -> Any:
        """JSON lines of the ticks around a failed assertion of the active scenario, as dkoi test
        writes them: up to 50 ticks before the failing tick and 50 after it."""
        trace = engine.scenario_traces.get(index)
        if trace is None:
            return problem(404, f"assertion {index} of the active scenario has not failed")
        body = "".join(json.dumps(line, sort_keys=True) + "\n" for line in trace)
        return Response(body, media_type="application/x-ndjson")

    @router.post("/faults", response_model=None)
    async def start_fault(fault: ScenarioFaultConfig) -> Any:
        """Start a fault now, for its duration, as a timeline step would."""
        if fault.device not in engine.devices:
            return problem(404, f"Device '{fault.device}' not found")
        engine.start_fault(fault)
        return build_scenario_status(engine)

    return router


def build_scenario_document(engine: Engine) -> dict[str, Any]:
    return {
        "enabled": bool(engine.scenarios),
        "active": engine.active_scenario.name if engine.active_scenario else None,
        "elapsed": engine.elapsed,
        "scenarios": [
            _scenario_summary(scenario) for scenario in sorted(engine.scenarios.values(), key=lambda s: s.name)
        ],
        "status": build_scenario_status(engine),
    }


def build_scenario_status(engine: Engine) -> dict[str, Any]:
    active = engine.active_scenario
    return {
        "enabled": bool(engine.scenarios),
        "active": active.name if active else None,
        "elapsed": engine.elapsed,
        "appliedSteps": engine.applied_scenario_steps,
        "totalSteps": len(active.timeline) if active else 0,
        "assertionsComplete": engine.scenario_assertions_complete(),
        "assertionsPassed": engine.scenario_assertions_passed(),
        "assertions": [assertion_result(result) for result in engine.scenario_assertion_results],
        "scenarioSeconds": engine.scenario_seconds() if active else 0.0,
        "assertionCount": len(active.assertions) if active else 0,
        "timeline": [
            _step_summary(step) | {"index": index, "applied": index in engine._applied_scenario_steps}
            for index, step in enumerate(active.timeline if active else [])
        ],
        "traces": {str(index): f"/scenarios/trace/{index}" for index in sorted(engine.scenario_traces)},
        "faults": [
            {
                "device": fault.config.device,
                "kind": fault.config.kind,
                "field": fault.config.field,
                "startTick": fault.start,
                "endTick": fault.end,
            }
            for fault in engine.faults
            if fault.end > engine.tick_count
        ],
        "observations": _observations(engine),
    }


def _observations(engine: Engine) -> list[dict[str, Any]]:
    items = [
        {"channel": channel, "t": item.t, "topic": item.topic, "payload": item.payload}
        for channel, observed in engine.observations.channels.items()
        for item in observed
    ]
    return sorted(items, key=lambda item: item["t"])[-OBSERVATION_LOG:]


def _scenario_summary(scenario: ScenarioConfig) -> dict[str, Any]:
    return {
        "name": scenario.name,
        "seed": scenario.seed,
        "timeline": [_step_summary(step) for step in scenario.timeline],
        "assertionCount": len(scenario.assertions),
    }


def _step_summary(step: ScenarioStepConfig) -> dict[str, Any]:
    actions = []
    if step.set_values:
        actions.append("set")
    if step.ramp is not None:
        actions.append("ramp")
    if step.spike:
        actions.append("spike")
    if step.dropout is not None:
        actions.append("dropout")
    if step.action is not None:
        actions.append("action")
    if step.fault is not None:
        actions.append("fault")
    return {"at": step.at, "name": step.name, "actions": actions}


def assertion_result(result: ScenarioAssertionResult) -> dict[str, Any]:
    return {
        "scenario": result.scenario,
        "index": result.index,
        "at": result.at,
        "passed": result.passed,
        "failures": result.failures,
        "tick": result.tick,
    }
