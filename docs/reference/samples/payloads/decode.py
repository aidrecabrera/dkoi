import os
import urllib.request

import cbor2
import msgpack
from google.protobuf.struct_pb2 import Struct

base = os.environ["DKOI_URL"]


def get(fmt: str) -> bytes:
    url = f"{base}/devices/pump_station_01/telemetry?format={fmt}"
    with urllib.request.urlopen(url) as response:
        return response.read()


print(sorted(cbor2.loads(get("cbor"))))
print(sorted(msgpack.unpackb(get("msgpack"))))
message = Struct()
message.ParseFromString(get("protobuf"))
print(sorted(message.keys()))
