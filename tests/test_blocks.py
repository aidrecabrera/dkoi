"""Dynamic blocks, checked against their closed-form answers at a 0.1 s tick."""

import math
from pathlib import Path

import pytest

from dkoi.core.engine import Engine
from dkoi.core.validation import validate_path


def _engine(tmp_path: Path, fields: str) -> Engine:
    (tmp_path / "devices").mkdir(parents=True, exist_ok=True)
    (tmp_path / "devices" / "d.yaml").write_text(f"schema: dkoi.device/v1\nid: d\ninterval: 0.1s\ntelemetry:\n{fields}")
    (tmp_path / "dkoi.yaml").write_text("schema: dkoi.project/v1\nname: p\nruntime:\n  tick: 0.1s\n")
    engine = Engine()
    engine.load_path(tmp_path)
    return engine


STEP = "  u:\n    type: float\n    generator: constant\n    value: 10\n"


def _run(engine: Engine, seconds: float) -> None:
    for _ in range(round(seconds / 0.1)):
        engine.tick()


def test_first_order_reaches_63_2_percent_at_one_time_constant(tmp_path: Path) -> None:
    engine = _engine(
        tmp_path, STEP + "  y:\n    type: float\n    generator: first_order\n    input: $.u\n    tau: 10\n"
    )
    _run(engine, 10)
    assert engine.devices["d"].state["y"] / 10 == pytest.approx(1 - math.exp(-1), abs=0.005)


def test_dead_time_holds_the_output_for_its_length(tmp_path: Path) -> None:
    fields = STEP + "  y:\n    type: float\n    generator: first_order\n    input: $.u\n    tau: 1\n    deadtime: 2\n"
    engine = _engine(tmp_path, fields)
    _run(engine, 2)
    assert engine.devices["d"].state["y"] == 0.0
    engine.tick()
    assert engine.devices["d"].state["y"] > 0.0


def test_a_pid_on_a_first_order_plant_settles_within_2_percent_by_60_s(tmp_path: Path) -> None:
    fields = (
        "  setpoint:\n    type: float\n    generator: constant\n    value: 50\n"
        "  valve:\n    type: float\n    generator: pid\n    setpoint: $.setpoint\n    measurement: $prev.level\n"
        "    kp: 2\n    ki: 0.5\n    out_min: 0\n    out_max: 100\n"
        "  level:\n    type: float\n    generator: first_order\n    input: $.valve\n    gain: 1\n    tau: 5\n"
    )
    engine = _engine(tmp_path, fields)
    result = validate_path(tmp_path)
    assert (result.issues, result.warnings) == ([], [])
    _run(engine, 60)
    level = engine.devices["d"].state["level"]
    assert abs(level - 50) <= 0.02 * 50, level


def test_a_loop_through_a_block_without_prev_is_an_error(tmp_path: Path) -> None:
    fields = (
        "  valve:\n    type: float\n    generator: pid\n    setpoint: 50\n    measurement: $.level\n"
        "  level:\n    type: float\n    generator: first_order\n    input: $.valve\n    tau: 5\n"
    )
    (tmp_path / "d.yaml").write_text(f"schema: dkoi.device/v1\nid: d\ninterval: 1s\ntelemetry:\n{fields}")
    [issue] = validate_path(tmp_path).issues
    assert issue.message.startswith("algebraic loop: ")


def test_rate_limit_moves_at_most_its_rate(tmp_path: Path) -> None:
    engine = _engine(
        tmp_path,
        STEP + "  y:\n    type: float\n    generator: rate_limit\n    input: $.u\n    rate: 2\n    initial: 0\n",
    )
    _run(engine, 3)
    assert engine.devices["d"].state["y"] == pytest.approx(6.0)
    _run(engine, 3)
    assert engine.devices["d"].state["y"] == 10.0


def test_integrator_and_totalizer(tmp_path: Path) -> None:
    fields = (
        "  flow:\n    type: float\n    generator: square_wave\n    low: -1\n    high: 2\n    period: 2\n"
        "  net:\n    type: float\n    generator: integrator\n    input: $.flow\n"
        "  delivered:\n    type: float\n    generator: totalizer\n    input: $.flow\n"
    )
    engine = _engine(tmp_path, fields)
    _run(engine, 4)
    state = engine.devices["d"].state
    assert state["net"] == pytest.approx(2.0, abs=0.21)
    assert state["delivered"] == pytest.approx(4.0, abs=0.21)


def test_hysteresis_switches_only_outside_its_band(tmp_path: Path) -> None:
    engine = _engine(
        tmp_path,
        STEP + "  pump_on:\n    type: bool\n    generator: hysteresis\n    input: $.u\n    low: 5\n    high: 8\n",
    )
    device = engine.devices["d"]
    seen = []
    for value in (10, 6, 4, 6, 9):
        device.apply_target("u", value)
        engine.tick()
        seen.append(device.state["pump_on"])
    assert seen == [True, True, False, False, True]


def test_quantize_and_delay(tmp_path: Path) -> None:
    fields = (
        "  t_raw:\n    type: float\n    generator: counter\n    start: 0\n    step: 1.3\n"
        "  q:\n    type: float\n    generator: quantize\n    input: $.t_raw\n    step: 0.5\n"
        "  late:\n    type: float\n    generator: delay\n    input: $.t_raw\n    delay: 0.3\n    initial: -1\n"
    )
    engine = _engine(tmp_path, fields)
    history = []
    for _ in range(5):
        engine.tick()
        history.append(engine.devices["d"].state["t_raw"])
    state = engine.devices["d"].state
    assert state["q"] == round(history[-1] / 0.5) * 0.5
    assert state["late"] == history[-4]
