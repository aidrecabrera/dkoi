from typing import Any

from fastapi import APIRouter, Body

from dkoi.core.engine import Engine
from dkoi.core.state import load_state, save_state
from dkoi.shell.problems import problem


def build_state_router(engine: Engine) -> APIRouter:
    router = APIRouter()

    @router.post("/state/save")
    async def save() -> dict[str, Any]:
        """The engine's state as JSON, to load later with /state/load or dkoi step --from-state."""
        return save_state(engine)

    @router.post("/state/load", response_model=None)
    async def load(state: dict[str, Any] = Body(...)) -> Any:
        try:
            load_state(engine, state)
        except (ValueError, KeyError, TypeError) as error:
            return problem(422, f"cannot load this state: {error}")
        return {"tick": engine.tick_count, "elapsed": engine.elapsed}

    return router
