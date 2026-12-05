"""Write a control over OPC UA, read it back, then write a value above its max."""

import asyncio
import sys

from asyncua import Client, ua


async def connect(url: str) -> Client:
    for _ in range(50):  # the OPC UA server starts a moment after the REST API
        client = Client(url)
        client.session_timeout = 600_000  # the longest session the server grants, in ms
        try:
            await client.connect()
            return client
        except OSError:
            await asyncio.sleep(0.2)
    raise SystemExit(f"no OPC UA server at {url}")


async def main(url: str) -> None:
    client = await connect(url)
    async with client:
        index = await client.get_namespace_index("urn:dkoi")
        path = "dkoi/building-a/ground-floor/line-1/pump_station_01/Controls/set_flow"
        node = client.get_node(ua.NodeId(path, index))
        for value in (75.0, 150.0):
            try:
                await node.write_value(ua.DataValue(ua.Variant(value, ua.VariantType.Double)))
                result = "wrote"
            except ua.UaStatusCodeError as error:  # since 1.5 a refused write fails with its reason
                result = type(error).__name__
            print(value, result, "read", await node.read_value())


asyncio.run(main(sys.argv[1]))
