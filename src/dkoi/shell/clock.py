from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from dkoi.core.engine import Engine
from dkoi.core.schema import parse_duration_seconds
from dkoi.shell.scenarios import assertion_result
from dkoi.shell.problems import problem


MAX_ADVANCE_TICKS = 1_000_000


class AdvanceRequest(BaseModel):
    """Advance by a number of ticks, or by a duration that is rounded to whole ticks."""

    ticks: int | None = Field(default=None, ge=1, le=MAX_ADVANCE_TICKS)
    duration: str | float | None = None


def build_clock_router(engine: Engine) -> APIRouter:
    router = APIRouter()

    @router.get("/clock")
    async def get_clock() -> dict[str, Any]:
        return engine.clock_status()

    @router.post("/clock/advance", response_model=None)
    async def advance(request: AdvanceRequest) -> Any:
        if engine.clock_mode != "manual":
            return problem(409, "the clock is realtime; set runtime.clock to manual to advance it")
        if engine.paused:
            return problem(409, "the clock is paused; resume it to advance it")
        if (request.ticks is None) == (request.duration is None):
            return problem(422, "send exactly one of ticks and duration")
        if request.ticks is not None:
            ticks = request.ticks
        else:
            try:
                ticks = engine.scenario_ticks(parse_duration_seconds(request.duration))
            except (TypeError, ValueError) as exc:
                return problem(422, str(exc))
            if ticks < 1:
                return problem(422, "the duration is shorter than half a tick")
            if ticks > MAX_ADVANCE_TICKS:
                return problem(422, f"the duration is more than {MAX_ADVANCE_TICKS} ticks")
        result = engine.advance(ticks)
        return engine.clock_status() | {
            "telemetry": result["telemetry"],
            "assertions": [assertion_result(item) for item in result["assertions"]],
        }

    @router.post("/clock/pause", response_model=None)
    async def pause() -> Any:
        if engine.clock_mode == "manual":
            return problem(409, "the manual clock moves only on advance; there is nothing to pause")
        engine.paused = True
        return engine.clock_status()

    @router.post("/clock/resume")
    async def resume() -> dict[str, Any]:
        engine.paused = False
        return engine.clock_status()

    return router
