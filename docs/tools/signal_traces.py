import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from dkoi.core.engine import Engine  # noqa: E402

GALLERY = ROOT / "docs/tools/signal-gallery"
TRACES = GALLERY / "traces.json"
SEED, TICKS, CONTROL_AT, SETPOINT = 42, 60, 10, 22.0


def run() -> dict:
    engine = Engine()
    # The README plots were drawn from the 1.0 shared stream. Keep it until the figures are
    # redrawn with the tech-docs skill; then drop this line and rerun this script.
    engine.rng_mode = "legacy"
    engine.load_schemas(GALLERY / "devices")
    engine.seed_random(SEED)
    device = engine.get_device("signal_gallery")
    assert device is not None
    rows = [dict(device.state)]
    for tick in range(1, TICKS + 1):
        rows.append(engine.tick(1.0)["signal_gallery"])
        if tick == CONTROL_AT:
            device.apply_control("setpoint", SETPOINT)

    def clean(value):
        return round(value, 4) if isinstance(value, float) else value

    fields = list(rows[0])
    return {
        "seed": SEED,
        "tick_s": 1.0,
        "control": {"at_s": CONTROL_AT, "name": "setpoint", "value": SETPOINT},
        "values": {name: [clean(row[name]) for row in rows] for name in fields},
    }


def main() -> int:
    text = json.dumps(run(), indent=1) + "\n"
    if "--check" in sys.argv:
        if TRACES.read_text(encoding="utf-8") != text:
            print("traces.json is out of date: run docs/tools/signal_traces.py")
            return 1
        print("traces.json matches the engine")
        return 0
    TRACES.write_text(text, encoding="utf-8")
    print("wrote", TRACES.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
