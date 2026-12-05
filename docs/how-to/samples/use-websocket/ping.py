"""Usage: python ping.py URL"""

import asyncio
import json
import sys

import websockets


async def ping(url: str) -> None:
    async with websockets.connect(url) as ws:
        await ws.send(json.dumps({"type": "ping"}))
        while True:
            message = json.loads(await ws.recv())
            if message["type"] == "connection.pong":
                print(message["type"], message["payload"])
                return


asyncio.run(ping(sys.argv[1]))
