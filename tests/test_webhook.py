import json
from pathlib import Path

from dkoi.core.engine import Engine
from dkoi.shell.webhook import WebhookOutputAdapter


def test_webhook_output_adapter_posts_device_events(tmp_path: Path) -> None:
    schema = tmp_path / "device.yaml"
    schema.write_text(
        """
id: sensor
site: lab
interval: 1.0
telemetry:
  temp:
    type: float
    generator: constant
    value: 10.0
alarms:
  high_temp:
    condition: temp > 20
    severity: warning
metadata:
  rack: a1
"""
    )
    engine = Engine()
    engine.load_schemas(tmp_path)
    posts: list[tuple[str, bytes, dict[str, str], float]] = []

    def record_post(url: str, payload: bytes, headers: dict[str, str], timeout: float) -> None:
        posts.append((url, payload, headers, timeout))

    adapter = WebhookOutputAdapter(
        engine,
        "https://example.test/hooks/dkoi",
        include_metadata=True,
        headers={"X-Test": "dkoi"},
        timeout=3.0,
        poster=record_post,
    )

    adapter.send_once()

    assert len(posts) == 1
    url, payload, headers, timeout = posts[0]
    assert url == "https://example.test/hooks/dkoi"
    assert headers["Content-Type"] == "application/json"
    assert headers["X-Test"] == "dkoi"
    assert headers["X-Dkoi-Device"] == "sensor"
    assert timeout == 3.0

    body = json.loads(payload)
    assert body["device"] == "sensor"
    assert body["site"] == "lab"
    assert body["telemetry"] == {"temp": 10.0}
    assert body["metadata"] == {"rack": "a1"}
    assert body["alarms"]["high_temp"]["active"] is False
