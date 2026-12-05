import asyncio
import json
import os

from websockets.asyncio.client import connect

base = os.environ["DKOI_URL"].replace("http://", "ws://")


async def main() -> None:
    async with connect(f"{base}/events") as ws:
        await ws.send(json.dumps({"type": "ping"}))
        pong = None
        seen = None
        while pong is None or seen is None:
            message = json.loads(await ws.recv())
            if message["type"] == "connection.pong":
                pong = message
            elif message["type"] == "device.telemetry.updated" and seen is None:
                seen = message
        print(pong["type"], pong["version"], sorted(pong))
        fields = sorted(seen["payload"]["telemetry"])
        print(seen["type"], seen["deviceId"], fields)
    # docs:omit the device stream and the unknown device, same pattern
    async with connect(f"{base}/devices/pump_station_01/stream") as stream:
        first = json.loads(await stream.recv())
        print(sorted(first))
    try:
        async with connect(f"{base}/devices/missing/stream") as bad:
            await bad.recv()
    except Exception as exc:
        print(type(exc).__name__, getattr(exc, "rcvd", None) and exc.rcvd.code)
    # docs:end-omit


asyncio.run(main())
