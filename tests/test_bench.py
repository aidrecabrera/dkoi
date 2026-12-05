import os
import threading
import time
from pathlib import Path

import pytest
from faker import Faker

from dkoi.core.engine import Engine
from dkoi.shell.webhook import WebhookOutputAdapter

ROOT = Path(__file__).resolve().parent.parent


def test_the_shared_faker_gives_each_device_the_values_of_its_own_instance(tmp_path: Path) -> None:
    (tmp_path / "devices").mkdir()
    (tmp_path / "devices" / "truck.yaml").write_text(
        "schema: dkoi.device/v1\nid: truck\ninterval: 1s\nmetadata:\n  driver: faker:name\n  plate: faker:license_plate\n"
        "telemetry:\n  speed:\n    type: float\n    generator: constant\n    value: 1\n"
    )
    (tmp_path / "dkoi.yaml").write_text("schema: dkoi.project/v1\nname: p\nruntime:\n  scale: 5\n  seed: 9\n")
    engine = Engine()
    engine.load_path(tmp_path)
    for device in engine.devices.values():
        fresh = Faker()
        fresh.seed_instance(f"9:{device.id}")
        assert device.metadata == {"driver": fresh.name(), "plate": fresh.license_plate()}


def test_webhook_posts_of_one_tick_go_out_together(tmp_path: Path) -> None:
    for index in range(8):
        (tmp_path / f"d{index}.yaml").write_text(
            f"schema: dkoi.device/v1\nid: d{index}\ninterval: 1s\ntelemetry:\n  v:\n    type: float\n    generator: constant\n    value: 1\n"
        )
    engine = Engine()
    engine.load_path(tmp_path)
    busy, peak, lock = [0], [0], threading.Lock()

    def slow_poster(*_: object) -> None:
        with lock:
            busy[0] += 1
            peak[0] = max(peak[0], busy[0])
        time.sleep(0.2)
        with lock:
            busy[0] -= 1

    adapter = WebhookOutputAdapter(engine, "http://example.invalid/hook", poster=slow_poster)
    subscription = engine.bus.subscribe("t")
    engine.tick()
    event = subscription.get_nowait()
    assert event is not None
    started = time.perf_counter()
    adapter.send_event(event)
    assert time.perf_counter() - started < 0.8  # 8 x 0.2 s one after another took 1.6 s
    assert peak[0] == 8


@pytest.mark.skipif(not os.environ.get("DKOI_BENCH"), reason="a timing test: run it with make bench or DKOI_BENCH=1")
def test_six_thousand_devices_load_in_under_two_seconds(tmp_path: Path) -> None:
    import shutil

    shutil.copytree(ROOT / "schemas", tmp_path / "devices", ignore=shutil.ignore_patterns("*.md"))
    (tmp_path / "dkoi.yaml").write_text("schema: dkoi.project/v1\nname: p\nruntime:\n  scale: 1000\n  seed: 1\n")
    started = time.perf_counter()
    engine = Engine()
    engine.load_path(tmp_path)
    assert len(engine.devices) == 6000
    assert time.perf_counter() - started < 2.0
