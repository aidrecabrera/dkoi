import json
from pathlib import Path

from dkoi.core.engine import Engine
from dkoi.shell.file_output import FileOutputAdapter


def test_file_output_adapter_writes_jsonl(tmp_path: Path) -> None:
    schema = tmp_path / "device.yaml"
    schema.write_text(
        """
id: sensor
interval: 1.0
telemetry:
  temp:
    type: float
    generator: constant
    value: 10.0
controls: {}
metadata:
  site: lab
"""
    )
    engine = Engine()
    engine.load_schemas(tmp_path)
    output = tmp_path / "out" / "telemetry.jsonl"

    FileOutputAdapter(engine, output, include_metadata=True).write_once()

    lines = output.read_text().splitlines()
    assert len(lines) == 1
    payload = json.loads(lines[0])
    assert payload["device"] == "sensor"
    assert payload["telemetry"] == {"temp": 10.0}
    assert payload["metadata"] == {"site": "lab"}
