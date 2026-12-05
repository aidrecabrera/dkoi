import json
import os

from websockets.sync.client import connect

base = os.environ["DKOI_URL"].replace("http", "ws", 1)
with connect(base + "/events") as ws:
    event = json.loads(ws.recv())
print(event["type"], event["version"], event["deviceId"])
