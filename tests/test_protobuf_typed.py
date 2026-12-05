import importlib
import shutil
import sys
from pathlib import Path

import pytest

protoc = pytest.importorskip("grpc_tools.protoc")

from dkoi.core.engine import Engine  # noqa: E402
from dkoi.core.protobuf_typed import encode_typed, field_numbers, render_proto  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def _project(tmp_path: Path) -> Engine:
    shutil.copytree(ROOT / "schemas", tmp_path / "devices", ignore=shutil.ignore_patterns("*.md"))
    (tmp_path / "dkoi.yaml").write_text("schema: dkoi.project/v1\nname: p\nruntime:\n  seed: 2\n")
    engine = Engine()
    engine.load_path(tmp_path)
    return engine


def test_protoc_compiles_the_export_and_its_classes_decode_the_json_values(tmp_path: Path) -> None:
    engine = _project(tmp_path / "p")
    out = tmp_path / "gen"
    out.mkdir()
    (out / "dkoi_telemetry.proto").write_text(render_proto(engine))
    assert protoc.main(["protoc", f"-I{out}", f"--python_out={out}", str(out / "dkoi_telemetry.proto")]) == 0
    sys.path.insert(0, str(out))
    try:
        generated = importlib.import_module("dkoi_telemetry_pb2")
    finally:
        sys.path.remove(str(out))
    numbers = field_numbers(engine)
    subscription = engine.bus.subscribe("t")
    engine.tick()
    event = subscription.get_nowait()
    assert event is not None
    for device_id in event.samples:
        payload = event.payload(device_id)
        message_class = getattr(generated, "".join(p.capitalize() for p in device_id.split("_")) + "Telemetry")
        decoded = message_class.FromString(encode_typed(engine, device_id, payload, numbers))
        assert decoded.seq == payload["seq"] and decoded.ts == payload["ts"]
        for name, value in payload.items():
            if name in ("ts", "seq") or value is None:
                continue
            assert getattr(decoded, name) == value, (device_id, name)


def test_a_new_field_keeps_every_other_number(tmp_path: Path) -> None:
    engine = _project(tmp_path)
    before = field_numbers(engine)
    pump = tmp_path / "devices" / "example_pump.yaml"
    pump.write_text(
        pump.read_text().replace(
            "telemetry:\n", "telemetry:\n  aaa_new:\n    type: float\n    generator: constant\n    value: 1\n", 1
        )
    )
    grown = Engine()
    grown.load_path(tmp_path)
    after = field_numbers(grown)
    pump_id = next(d for d in before if "pump" in d)
    assert {k: after[pump_id][k] for k in before[pump_id]} == before[pump_id]
    assert after[pump_id]["aaa_new"] == max(before[pump_id].values()) + 1
