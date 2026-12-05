import json
from typing import Any

from fastapi import APIRouter, Request, Response

from dkoi.core.engine import Engine
from dkoi.shell.problems import problem


def build_sink_router(engine: Engine) -> APIRouter:
    router = APIRouter()

    @router.post("/sink/{name}", status_code=204)
    async def sink(name: str, request: Request) -> Response:
        scenario = engine.active_scenario
        channel = scenario.observe.get(name) if scenario else None
        if channel is None or channel.http is None:
            return problem(404, f"the active scenario has no http observe channel named '{name}'")
        body = await request.body()
        payload: Any
        try:
            payload = json.loads(body) if body else None
        except ValueError:
            payload = body.decode("utf-8", errors="replace")
        engine.record_message(name, payload)
        return Response(status_code=204)

    return router
