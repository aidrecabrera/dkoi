import asyncio
from datetime import datetime, timezone
from typing import Any
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from dkoi.core.engine import Engine
from dkoi.serializers import serialize


def _event_message(
    event_type: str,
    payload: dict[str, Any],
    *,
    device_id: str | None = None,
    ts: float | None = None,
    seq: int | None = None,
) -> dict[str, Any]:
    """An /events message. ts is the simulated time of the tick, as ISO 8601; seq is the tick number."""
    when = datetime.fromtimestamp(ts, timezone.utc) if ts is not None else datetime.now(timezone.utc)
    message: dict[str, Any] = {
        "type": event_type,
        "version": 1,
        "ts": when.isoformat(),
        "payload": payload,
    }
    if seq is not None:
        message["seq"] = seq
    if device_id is not None:
        message["deviceId"] = device_id
    return message


def build_ws_router(engine: Engine) -> APIRouter:
    router = APIRouter()

    @router.websocket("/events")
    async def events(ws: WebSocket) -> None:
        await ws.accept()
        send_lock = asyncio.Lock()

        async def send_event(message: dict[str, Any]) -> bool:
            try:
                async with send_lock:
                    await ws.send_json(message)
                return True
            except (RuntimeError, WebSocketDisconnect):
                return False

        async def receive_client_messages() -> None:
            while True:
                try:
                    message = await ws.receive_json()
                except (ValueError, KeyError):
                    continue
                if isinstance(message, dict) and message.get("type") == "ping":
                    if not await send_event(_event_message("connection.pong", {})):
                        return

        receiver = asyncio.create_task(receive_client_messages())
        subscription = engine.bus.subscribe("websocket")

        async def send_tick(
            telemetry: dict[str, dict[str, Any]], ts: float, seq: int, alarms: tuple[dict[str, Any], ...] = ()
        ) -> bool:
            if engine.active_scenario is not None:
                status = {
                    "active": engine.active_scenario.name,
                    "elapsed": engine.elapsed,
                    "appliedSteps": engine.applied_scenario_steps,
                    "totalSteps": len(engine.active_scenario.timeline),
                    "assertionsComplete": engine.scenario_assertions_complete(),
                    "assertionsPassed": engine.scenario_assertions_passed(),
                }
                if not await send_event(_event_message("scenario.status", status, ts=ts, seq=seq)):
                    return False
            for device_id, values in telemetry.items():
                message = _event_message(
                    "device.telemetry.updated", {"telemetry": values}, device_id=device_id, ts=ts, seq=seq
                )
                if not await send_event(message):
                    return False
                subscription.stats.messages += 1
            for alarm in alarms:
                payload = {key: value for key, value in alarm.items() if key not in ("device", "ts", "seq", "event")}
                message = _event_message(f"alarm.{alarm['event']}", payload, device_id=alarm["device"], ts=ts, seq=seq)
                if not await send_event(message):
                    return False
            return True

        try:
            current = {dev.id: dev.state for dev in engine.devices.values() if not engine.is_offline(dev.id)}
            if not await send_tick(current, engine.ts, engine.tick_count):
                return
            while True:
                event = await subscription.get()
                telemetry = {device_id: sample.values for device_id, sample in event.samples.items()}
                if not await send_tick(telemetry, event.ts, event.seq, event.alarm_events):
                    return
        except WebSocketDisconnect:
            pass
        finally:
            subscription.close()
            receiver.cancel()
            try:
                await receiver
            except (asyncio.CancelledError, RuntimeError, WebSocketDisconnect):
                pass

    @router.websocket("/devices/{device_id}/stream")
    async def stream(ws: WebSocket, device_id: str) -> None:
        await ws.accept()

        dev = engine.get_device(device_id)
        if not dev:
            # 1008 signals an invalid resource request here, not a normal close.
            await ws.close(code=1008)
            return

        fmt = ws.query_params.get("format", "json")

        async def send(payload: dict[str, Any]) -> None:
            data = serialize(payload, fmt)
            if fmt == "json":
                await ws.send_text(data.decode())
            else:
                await ws.send_bytes(data)

        subscription = engine.bus.subscribe("websocket")
        try:
            if not engine.is_offline(device_id):
                await send({"ts": engine.ts, "seq": engine.tick_count, **dev.state})
            while True:
                event = await subscription.get()
                if device_id in event.samples:
                    await send(event.payload(device_id))
                    subscription.stats.messages += 1
        except WebSocketDisconnect:
            pass
        finally:
            subscription.close()

    return router
