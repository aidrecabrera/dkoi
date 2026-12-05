"""Print the type, device and field names of the first messages.

Usage: python watch.py URL [COUNT]
"""

import asyncio
import json
import sys
import textwrap

import websockets


async def watch(url: str, count: int) -> None:
    async with websockets.connect(url) as ws:
        for _ in range(count):
            message = json.loads(await ws.recv())
            if "type" in message:
                fields = message["payload"].get("telemetry", message["payload"])
                print(message["type"], message.get("deviceId", ""))
            else:
                fields = message
                print("telemetry")
            names = ", ".join(sorted(fields))
            print(textwrap.indent(textwrap.fill(names, 48), "    "))


if __name__ == "__main__":
    count = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    asyncio.run(watch(sys.argv[1], count))
