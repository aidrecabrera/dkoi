import asyncio
import getpass
import json
import random
import shutil
import socket
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import aiomqtt
import pytest
import yaml
from typer.testing import CliRunner

from dkoi.core.engine import Engine
from dkoi.core.fit import fit_device, group_records
from dkoi.core.validation import validate_path
from dkoi.shell.cli import app
from dkoi.shell.mqtt_client import mqtt_settings_from_url
from dkoi.shell.recorder import record_mqtt

runner = CliRunner()

KNOWN = """\
schema: dkoi.device/v1
id: plant_01
interval: 100ms
telemetry:
  level:
    type: float
    generator: random_walk
    min: -1000
    max: 1000
    sigma: 0.5
  vibration:
    type: float
    generator: noise
    mean: 20
    stddev: 2
  mode:
    type: string
    generator: state_machine
    states: [idle, run, fault]
    initial: idle
    rates:
      idle: {run: 2.0}
      run: {idle: 1.0, fault: 1.0}
      fault: {idle: 3.0}
  door_open:
    type: bool
    generator: boolean_flap
    probability: 1.0
  model:
    type: string
    generator: constant
    value: P-200
"""


def _recording(tmp_path: Path, seed: int, seconds: int = 3600) -> list[dict[str, Any]]:
    """The known device's payloads, one per 0.1 s tick, as dkoi record writes them."""
    known = tmp_path / "known"
    (known / "devices").mkdir(parents=True, exist_ok=True)
    (known / "devices" / "plant_01.yaml").write_text(KNOWN)
    (known / "dkoi.yaml").write_text("schema: dkoi.project/v1\nname: known\nruntime: {tick: 100ms}\n")
    engine = Engine()
    engine.load_path(known)
    engine.configure_runtime(seed=seed)
    engine.use_fixed_epoch()
    records = []
    for _ in range(seconds * 10):
        engine.tick()
        payload = {"ts": engine.ts, "seq": engine.tick_count, **engine.devices["plant_01"].state}
        records.append({"t": engine.ts, "topic": "dkoi/plant_01/telemetry", "payload": payload})
    return records


def _within(fitted: float, true: float, tolerance: float = 0.10) -> bool:
    return abs(fitted - true) <= tolerance * true


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_fitting_an_hour_of_a_known_device_recovers_sigma_and_rates_within_10_percent(
    tmp_path: Path, seed: int
) -> None:
    fit = fit_device("plant_01", group_records(_recording(tmp_path, seed))["plant_01"])
    fields = {item.name: item.config for item in fit.fields}
    assert fit.interval == 0.1
    assert fields["level"]["generator"] == "random_walk"
    assert _within(fields["level"]["sigma"], 0.5), fields["level"]
    assert fields["vibration"]["generator"] == "noise"
    assert _within(fields["vibration"]["mean"], 20) and _within(fields["vibration"]["stddev"], 2), fields["vibration"]
    assert fields["mode"]["generator"] == "state_machine"
    true_rates = {"idle": {"run": 2.0}, "run": {"idle": 1.0, "fault": 1.0}, "fault": {"idle": 3.0}}
    fitted = fields["mode"]["rates"]
    assert {state: set(targets) for state, targets in fitted.items()} == {
        state: set(targets) for state, targets in true_rates.items()
    }
    for state, targets in true_rates.items():
        for target, rate in targets.items():
            assert _within(fitted[state][target], rate), (state, target, fitted[state][target])
    assert fields["door_open"]["generator"] == "boolean_flap"
    assert _within(fields["door_open"]["probability"], 1.0), fields["door_open"]
    assert fields["model"] == {"type": "string", "generator": "constant", "value": "P-200"}


def test_the_fitted_device_validates_strictly_and_runs(tmp_path: Path) -> None:
    recording = tmp_path / "recording.jsonl"
    recording.write_text("".join(json.dumps(record) + "\n" for record in _recording(tmp_path, 1, 600)))
    result = runner.invoke(app, ["fit", str(recording), "--out", str(tmp_path / "fitted")])
    assert result.exit_code == 0, result.output
    assert "device plant_01: interval 0.1s" in result.output
    validation = validate_path(tmp_path / "fitted")
    assert validation.passes(strict=True), validation.issues + validation.warnings
    engine = Engine()
    engine.load_path(tmp_path / "fitted")
    engine.tick()
    assert set(engine.devices["plant_01"].state) == {"level", "vibration", "mode", "door_open", "model"}


def test_a_clamped_walk_is_fitted_from_its_unclamped_steps() -> None:
    rows = []
    value, stream = 0.0, random.Random(7)
    for second in range(2000):
        value = min(5.0, max(0.0, value + stream.choice((-1.0, 1.0))))
        rows.append((float(second), {"x": value}))
    fit = fit_device("d", rows)
    config = fit.fields[0].config
    assert (config["generator"], config["min"], config["max"]) == ("random_walk", 0.0, 5.0)
    assert config["sigma"] == 1.0


@pytest.fixture
def broker(tmp_path: Path) -> Iterator[int]:
    if not shutil.which("mosquitto"):
        pytest.skip("needs mosquitto")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    (tmp_path / "mosquitto.conf").write_text(
        f"listener {port} 127.0.0.1\nallow_anonymous true\nuser {getpass.getuser()}\n"
    )
    process = subprocess.Popen(
        ["mosquitto", "-c", str(tmp_path / "mosquitto.conf")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    try:
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            try:
                socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
                break
            except OSError:
                time.sleep(0.05)
        yield port
    finally:
        process.terminate()
        process.wait(timeout=10)


async def test_record_writes_each_matching_message_as_a_json_line(broker: int, tmp_path: Path) -> None:
    settings = mqtt_settings_from_url(f"mqtt://127.0.0.1:{broker}")
    out = tmp_path / "rec.jsonl"
    recording = asyncio.create_task(record_mqtt(settings, ["plant/+/telemetry"], 2.0, out))
    await asyncio.sleep(0.5)
    async with aiomqtt.Client("127.0.0.1", broker) as client:
        await client.publish("plant/a/telemetry", json.dumps({"ts": 1.0, "x": 1}), qos=1)
        await client.publish("plant/other", "ignored", qos=1)
        await client.publish("plant/b/telemetry", b"not json", qos=1)
    assert await recording == 2
    lines = [json.loads(line) for line in out.read_text().splitlines()]
    assert [(line["topic"], line["payload"]) for line in lines] == [
        ("plant/a/telemetry", {"ts": 1.0, "x": 1}),
        ("plant/b/telemetry", "not json"),
    ]
    fitted = runner.invoke(app, ["fit", str(out)])
    assert [doc["id"] for doc in yaml.safe_load_all(fitted.stdout) if doc] == ["a"]
