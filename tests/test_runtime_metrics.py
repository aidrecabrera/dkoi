import asyncio
from pathlib import Path

from dkoi.core.engine import Engine
from dkoi.shell.file_output import FileOutputAdapter
from dkoi.shell.metrics import render_prometheus_metrics


def _engine(tmp_path: Path, observability: str = "") -> Engine:
    (tmp_path / "devices").mkdir()
    for name in ("a", "b"):
        (tmp_path / "devices" / f"{name}.yaml").write_text(
            f"device: {name}\ninterval: 0.1\ntelemetry:\n  v: {{type: float, generator: counter}}\n"
        )
    (tmp_path / "dkoi.yaml").write_text(
        "schema: dkoi.project/v1\nname: m\nruntime:\n  tick: 0.1s\ndevices:\n  path: ./devices\n"
        f"observability:\n  metrics: true\n{observability}"
    )
    engine = Engine()
    engine.load_path(tmp_path)
    return engine


def test_after_100_ticks_the_metrics_count_ticks_and_messages(tmp_path: Path) -> None:
    engine = _engine(tmp_path)

    async def run() -> None:
        writer = asyncio.create_task(FileOutputAdapter(engine, tmp_path / "out.jsonl").run_loop())
        await asyncio.sleep(0)
        for _ in range(100):
            engine.tick()
            await asyncio.sleep(0)
        await asyncio.sleep(0.01)
        writer.cancel()

    asyncio.run(run())
    text = render_prometheus_metrics(engine)
    assert "dkoi_tick_duration_seconds_count 100" in text
    assert 'dkoi_tick_duration_seconds_bucket{le="+Inf"} 100' in text
    assert 'dkoi_transport_messages_total{transport="file"} 200' in text
    assert 'dkoi_transport_dropped_total{transport="file"} 0' in text
    assert 'dkoi_scenario_assertions_total{result="passed"} 0' in text
    assert "dkoi_device_telemetry_value{" in text


def test_the_device_value_gauges_can_be_turned_off(tmp_path: Path) -> None:
    engine = _engine(tmp_path, "  device_values: false\n")
    engine.tick()
    text = render_prometheus_metrics(engine)
    assert "dkoi_device_telemetry_value{" not in text
    assert "dkoi_tick_duration_seconds_count 1" in text
