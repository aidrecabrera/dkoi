from pathlib import Path

from dkoi.core.engine import Engine
from dkoi.core.influx import render_influx_line_protocol


def test_render_influx_line_protocol_escapes_tags_and_formats_fields(tmp_path: Path) -> None:
    (tmp_path / "device.yaml").write_text(
        """
schema: dkoi.device/v1
id: sensor 01
kind: room sensor
site: lab,a
interval: 1s
telemetry:
  temp:
    type: float
    generator: constant
    value: 21.5
  count:
    type: int
    generator: constant
    value: 7
  running:
    type: bool
    generator: constant
    value: true
  status:
    type: string
    generator: constant
    value: READY
"""
    )
    engine = Engine()
    engine.load_path(tmp_path)

    rendered = render_influx_line_protocol(engine, measurement="plant telemetry")

    assert rendered.startswith("plant\\ telemetry,device=sensor\\ 01,kind=room\\ sensor,site=lab\\,a ")
    assert "count=7i" in rendered
    assert "running=true" in rendered
    assert 'status="READY"' in rendered
    assert "temp=21.5" in rendered
