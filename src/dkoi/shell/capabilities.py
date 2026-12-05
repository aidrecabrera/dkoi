from importlib.metadata import PackageNotFoundError, version
from typing import Any

from fastapi import APIRouter

from dkoi.core.engine import Engine


def build_capabilities_router(engine: Engine) -> APIRouter:
    router = APIRouter()

    @router.get("/capabilities")
    async def get_capabilities() -> dict[str, Any]:
        return build_capabilities_document(engine)

    return router


def build_capabilities_document(engine: Engine) -> dict[str, Any]:
    devices = tuple(engine.devices.values())
    return {
        "version": _package_version(),
        "consoleApiVersion": "1.0.0",
        "schemaVersion": "dkoi.project/v1",
        "features": {
            "devices": bool(devices),
            "telemetry": any(device.telemetry for device in devices),
            "controls": any(device.controls for device in devices),
            "alarms": any(device.alarms for device in devices),
            "scenarios": bool(engine.scenarios),
            "schemas": True,
            "contracts": True,
            "metrics": engine.metrics_enabled,
            "fileOutput": bool(engine.transport_capabilities.get("file", {}).get("enabled")),
            "webhooks": bool(engine.transport_capabilities.get("webhook", {}).get("enabled")),
            "protocolInspector": True,
        },
        "runtime": engine.runtime_capabilities,
        "transports": engine.transport_capabilities,
        "docs": engine.docs_capabilities,
        "observability": engine.observability_capabilities | {"metrics": engine.metrics_enabled},
        "payloadFormats": ["json", "cbor", "msgpack", "protobuf"],
        "clockModes": ["realtime", "manual"],
    }


def _package_version() -> str:
    try:
        return version("dkoi")
    except PackageNotFoundError:
        return "0.0.0"
