from typing import Any
from fastapi import APIRouter, HTTPException, Request, Response
from dkoi.core.engine import Engine
from dkoi.serializers import FORMATS, serialize
from dkoi.shell.problems import problem


def build_rest_router(engine: Engine) -> APIRouter:
    router = APIRouter()

    def _fmt(request: Request) -> str:
        fmt = request.query_params.get("format", "json")
        if fmt not in FORMATS:
            raise HTTPException(status_code=400, detail=f"Unknown format '{fmt}'; use one of {', '.join(FORMATS)}")
        return fmt

    def _media(fmt: str) -> str:
        return "application/json" if fmt == "json" else "application/octet-stream"

    def _not_found() -> Response:
        return problem(404, "no device has that id")

    def _offline(device_id: str) -> Response:
        return problem(503, f"device '{device_id}' is not responding (scenario dropout)")

    @router.get("/devices", response_model=list[str])
    async def list_devices() -> list[str]:
        return list(engine.devices.keys())

    @router.get("/devices/{device_id}")
    async def get_device(device_id: str) -> Any:
        dev = engine.get_device(device_id)
        if not dev:
            return _not_found()
        if engine.is_offline(dev.id):
            return _offline(dev.id)
        return {"id": dev.id, "metadata": dev.metadata, "telemetry": dev.state, "alarms": dev.alarm_state}

    @router.get("/devices/{device_id}/telemetry")
    async def get_telemetry(device_id: str, request: Request) -> Response:
        dev = engine.get_device(device_id)
        if not dev:
            return _not_found()
        if engine.is_offline(dev.id):
            return _offline(dev.id)
        fmt = _fmt(request)
        payload: dict[str, Any] = {"ts": dev.last_tick_time, "seq": engine.tick_count, **dev.published_state()}
        return Response(content=serialize(payload, fmt), media_type=_media(fmt))

    @router.get("/devices/{device_id}/telemetry/{field}")
    async def get_telemetry_field(device_id: str, field: str, request: Request) -> Response:
        dev = engine.get_device(device_id)
        if not dev:
            return _not_found()
        if field not in dev.state:
            return problem(404, f"device '{dev.id}' has no telemetry field '{field}'")
        if engine.is_offline(dev.id):
            return _offline(dev.id)
        fmt = _fmt(request)
        payload: dict[str, Any] = {"ts": dev.last_tick_time, field: dev.state[field]}
        return Response(content=serialize(payload, fmt), media_type=_media(fmt))

    @router.get("/devices/{device_id}/controls")
    async def get_controls(device_id: str) -> Any:
        dev = engine.get_device(device_id)
        if not dev:
            return _not_found()
        if engine.is_offline(dev.id):
            return _offline(dev.id)
        return {
            name: {
                "type": ctrl.type,
                "targets": ctrl.targets,
                "allowed": ctrl.allowed,
                "min": ctrl.min,
                "max": ctrl.max,
            }
            for name, ctrl in dev.controls.items()
        }

    @router.get("/devices/{device_id}/alarms")
    async def get_alarms(device_id: str) -> Any:
        dev = engine.get_device(device_id)
        if not dev:
            return _not_found()
        if engine.is_offline(dev.id):
            return _offline(dev.id)
        return dev.alarm_state

    @router.post("/devices/{device_id}/alarms/{name}/ack")
    async def ack_alarm(device_id: str, name: str) -> Any:
        """Acknowledge an alarm. A latched alarm whose condition has cleared clears."""
        dev = engine.get_device(device_id)
        if not dev:
            return _not_found()
        if name not in dev.alarms:
            return problem(404, f"Unknown alarm '{name}' on device '{device_id}'")
        if engine.is_offline(dev.id):
            return _offline(dev.id)
        if not dev.alarm_state[name]["active"]:
            return problem(409, f"alarm '{name}' is not active, so there is nothing to acknowledge")
        return engine.ack_alarm(dev.id, name)

    @router.post("/devices/{device_id}/controls/{name}")
    async def post_control(device_id: str, name: str, body: dict[str, Any]) -> Any:
        dev = engine.get_device(device_id)
        if not dev:
            return _not_found()
        if engine.is_offline(dev.id):
            return _offline(dev.id)
        try:
            dev.apply_control(name, body.get("value"))
            return {
                "ok": True,
                "status": "accepted",
                "deviceId": device_id,
                "control": name,
                "value": body.get("value"),
            }
        except (ValueError, TypeError) as exc:
            return problem(400, str(exc))

    return router
