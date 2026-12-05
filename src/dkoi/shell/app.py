from contextlib import asynccontextmanager
from typing import Any, AsyncGenerator
import asyncio
from importlib.metadata import version as dkoi_package_version
from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from dkoi.core.engine import Engine
from dkoi.shell.contracts import build_contract_router
from dkoi.shell.capabilities import build_capabilities_router
from dkoi.shell.clock import build_clock_router
from dkoi.shell.health import build_health_router
from dkoi.shell.auth import TokenAuth
from dkoi.shell.sink import build_sink_router
from dkoi.shell.state_routes import build_state_router
from dkoi.shell.ui import build_ui_router
from dkoi.shell.metrics import build_metrics_router
from dkoi.shell.openapi_typed import add_device_paths
from dkoi.shell.problems import problem
from dkoi.shell.protocols import build_protocols_router
from dkoi.shell.rest import build_rest_router
from dkoi.shell.scenarios import build_scenarios_router
from dkoi.shell.ws import build_ws_router
from dkoi.shell.tick_task import run_tick_loop


def create_app(
    engine: Engine,
    *,
    rest: bool = True,
    websocket: bool = True,
    openapi: bool = True,
    asyncapi: bool = True,
    token: str | None = None,
    cors_origins: list[str] | None = None,
) -> FastAPI:
    """Build the HTTP app. Each flag leaves out the routes of a transport or contract document."""

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None, None]:
        task = asyncio.create_task(run_tick_loop(engine))
        yield
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    docs: dict[str, Any] = {} if openapi else {"openapi_url": None, "docs_url": None, "redoc_url": None}
    app = FastAPI(title="dkoi", version=dkoi_package_version("dkoi"), lifespan=lifespan, **docs)
    if token:  # DKOI_API_TOKEN; added first, so CORS headers still reach a refused request
        app.add_middleware(TokenAuth, token=token)
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=r"http://(localhost|127\.0\.0\.1):\d+",
        allow_origins=cors_origins or [],
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["content-type", "authorization"],
    )
    if rest:
        app.include_router(build_rest_router(engine))
        app.include_router(build_capabilities_router(engine))
        app.include_router(build_protocols_router(engine))
        app.include_router(build_scenarios_router(engine))
        app.include_router(build_clock_router(engine))
        app.include_router(build_state_router(engine))
        app.include_router(build_health_router(engine))
        app.include_router(build_sink_router(engine))
        app.include_router(build_ui_router())
    if websocket:
        app.include_router(build_ws_router(engine))
    if asyncapi:
        app.include_router(build_contract_router(engine))
    if engine.metrics_enabled:
        app.include_router(build_metrics_router(engine))

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_request: Request, exc: RequestValidationError) -> JSONResponse:
        return problem(422, "the request does not match the API", errors=jsonable_encoder(exc.errors()))

    if openapi:

        def typed_openapi() -> dict[str, Any]:
            if app.openapi_schema is None:
                schema = get_openapi(title=app.title, version=app.version, routes=app.routes)
                app.openapi_schema = add_device_paths(schema, engine)
            return app.openapi_schema

        app.openapi = typed_openapi  # type: ignore[method-assign]
    return app
