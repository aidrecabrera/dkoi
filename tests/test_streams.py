import shutil
from pathlib import Path

from dkoi.core.engine import Engine

ROOT = Path(__file__).resolve().parent.parent
PUMP = "industrial_pump_01"


def _values(folder: Path, ticks: int = 1000, rng: str = "streams") -> list[dict[str, object]]:
    engine = Engine()
    engine.rng_mode = rng
    engine.load_schemas(folder)
    engine.seed_random(42)
    return [engine.tick(1.0)[PUMP] for _ in range(ticks)]


def _copy_schemas(tmp_path: Path) -> Path:
    folder = tmp_path / "schemas"
    shutil.copytree(ROOT / "schemas", folder)
    (folder / "README.md").unlink()
    return folder


NOISE = "\n  extra_noise:\n    type: float\n    generator: noise\n    mean: 1\n    stddev: 0.5\n"


def test_an_unrelated_edit_keeps_the_values(tmp_path: Path) -> None:
    folder = _copy_schemas(tmp_path)
    before = _values(folder)

    hvac = folder / "example_hvac.yaml"
    hvac.write_text(hvac.read_text().replace("telemetry:\n", "telemetry:" + NOISE, 1))
    assert _values(folder) == before

    hvac.rename(folder / "zz_renamed_hvac.yaml")
    assert _values(folder) == before


def test_reordering_the_fields_of_a_device_keeps_each_fields_values(tmp_path: Path) -> None:
    folder = _copy_schemas(tmp_path)
    before = _values(folder, ticks=200)
    pump = folder / "example_pump.yaml"
    text = pump.read_text()
    block_start = text.index("  bearing_vibration_rms:")
    block_end = text.index("  status:")
    moved = text[block_start:block_end]
    text = text[:block_start] + text[block_end:]
    text = text.replace("telemetry:\n", "telemetry:\n" + moved, 1)
    pump.write_text(text)
    after = _values(folder, ticks=200)
    assert [{k: row[k] for k in sorted(row)} for row in after] == [{k: row[k] for k in sorted(row)} for row in before]


def test_the_legacy_project_key_brings_back_the_shared_stream(tmp_path: Path) -> None:
    def project_values(extra_field: bool) -> list[object]:
        folder = tmp_path / ("with" if extra_field else "without")
        (folder / "devices").mkdir(parents=True)
        (folder / "devices" / "a.yaml").write_text(
            "device: a\ninterval: 1\ntelemetry:\n  v: {type: float, generator: noise}\n"
        )
        b = "device: b\ninterval: 1\ntelemetry:\n  w: {type: float, generator: noise}\n"
        if extra_field:
            b += "  x: {type: float, generator: noise}\n"
        (folder / "devices" / "b.yaml").write_text(b)
        (folder / "dkoi.yaml").write_text(
            "schema: dkoi.project/v1\nname: p\nruntime:\n  seed: 3\n  rng: legacy\ndevices:\n  path: ./devices\n"
        )
        engine = Engine()
        engine.load_path(folder)
        return [engine.tick(1.0)["b"]["w"] for _ in range(20)]

    # in the shared stream, b.x draws between the draws of b.w, so b.w changes
    assert project_values(False) != project_values(True)


def test_replicas_get_different_streams(tmp_path: Path) -> None:
    (tmp_path / "d.yaml").write_text("device: d\ninterval: 1\ntelemetry:\n  v: {type: float, generator: noise}\n")
    engine = Engine()
    engine.load_schemas(tmp_path, scale=2)
    engine.seed_random(1)
    row = engine.tick(1.0)
    assert row["d_0001"]["v"] != row["d_0002"]["v"]
