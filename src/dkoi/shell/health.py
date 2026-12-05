from typing import Any

from fastapi import APIRouter

from dkoi.core.engine import Engine


def build_health_router(engine: Engine) -> APIRouter:
    router = APIRouter()

    @router.get("/health")
    async def health() -> dict[str, Any]:
        """ok when the clock runs and every transport that connects is up, degraded otherwise."""
        transports = {name: stats.as_dict() for name, stats in sorted(engine.bus.all_stats.items())}
        down = [name for name, item in transports.items() if item["connected"] is False]
        degraded = bool(down) or engine.tick_error is not None
        return {
            "status": "degraded" if degraded else "ok",
            "down": down,
            "tick_error": engine.tick_error,
            "tick": engine.tick_count,
            "elapsed": engine.elapsed,
            "transports": transports,
        }

    return router
