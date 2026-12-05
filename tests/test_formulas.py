from pathlib import Path

import pytest

from dkoi.core.engine import Engine
from dkoi.core.formula import compile_formula, evaluate
from dkoi.core.validation import validate_path


def _device(fields: str) -> str:
    return f"schema: dkoi.device/v1\nid: d\ninterval: 1s\ntelemetry:\n{fields}"


def _engine(tmp_path: Path, fields: str, tick: str = "1s") -> Engine:
    (tmp_path / "devices").mkdir(parents=True, exist_ok=True)
    (tmp_path / "devices" / "d.yaml").write_text(_device(fields))
    (tmp_path / "dkoi.yaml").write_text(f"schema: dkoi.project/v1\nname: p\nruntime:\n  tick: {tick}\n")
    engine = Engine()
    engine.load_path(tmp_path)
    return engine


def _formula(name: str, expression: str) -> str:
    return f'  {name}:\n    type: float\n    generator: formula\n    expression: "{expression}"\n'


A = "  a:\n    type: float\n    generator: counter\n    start: 0\n    step: 3\n"


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("clamp($.a * 2, 0, 10)", 10.0),
        ("min($.a, 4) + max($.a, 7)", 11.0),
        ("abs(-$.a)", 6.0),
        ("round($.a / 4)", 2),  # Python rounds half to even: 1.5 -> 2
        ("sqrt($.a + 3)", 3.0),
        ("log(exp($.a))", 6.0),
        ("sin(0) + cos(0)", 1.0),
    ],
)
def test_each_function_evaluates(tmp_path: Path, expression: str, expected: float) -> None:
    engine = _engine(tmp_path, A + _formula("f", expression))
    engine.tick()
    engine.tick()
    assert engine.devices["d"].state["f"] == pytest.approx(expected)


def test_other_calls_are_refused(tmp_path: Path) -> None:
    (tmp_path / "d.yaml").write_text(_device(A + _formula("f", "pow($.a, 2)")))
    [issue] = validate_path(tmp_path).issues
    assert issue.message.startswith("a formula may call only min, max, abs, clamp")


def test_t_and_dt_are_the_simulated_time_and_the_tick(tmp_path: Path) -> None:
    engine = _engine(tmp_path, A + _formula("f", "t * 100 + dt"), tick="0.5s")
    for _ in range(3):
        engine.tick()
    assert engine.devices["d"].state["f"] == 150.5


def test_prev_reads_the_value_of_the_tick_before(tmp_path: Path) -> None:
    engine = _engine(tmp_path, A + _formula("rate", "($.a - $prev.a) / dt"))
    values = []
    for _ in range(3):
        engine.tick()
        values.append(engine.devices["d"].state["rate"])
    assert values == [3.0, 3.0, 3.0]


def test_a_formula_sees_this_ticks_value_of_a_formula_declared_after_it(tmp_path: Path) -> None:
    engine = _engine(tmp_path, A + _formula("total", "$.double + 1") + _formula("double", "$.a * 2"))
    totals = []
    for _ in range(3):
        engine.tick()
        totals.append(engine.devices["d"].state["total"])
    assert totals == [7.0, 13.0, 19.0]


def test_validate_warns_about_a_cycle_and_names_it(tmp_path: Path) -> None:
    (tmp_path / "d.yaml").write_text(_device(A + _formula("x", "$.y + 1") + _formula("y", "$.x * 2")))
    result = validate_path(tmp_path)
    assert result.ok and not result.passes(strict=True)
    [warning] = result.warnings
    assert warning.message.startswith("formula cycle: x -> y -> x")


def test_prev_breaks_a_cycle(tmp_path: Path) -> None:
    fields = A + _formula("x", "$prev.y + 1") + _formula("y", "$.x * 2") + "    initial: 0\n"
    (tmp_path / "d.yaml").write_text(_device(fields))
    assert validate_path(tmp_path).warnings == []
    engine = _engine(tmp_path / "p", fields)
    state = engine.devices["d"].state
    assert (state["x"], state["y"]) == (1.0, 2.0)
    engine.tick()
    assert (state["x"], state["y"]) == (3.0, 6.0)


def test_a_math_domain_error_is_a_gap(tmp_path: Path) -> None:
    engine = _engine(tmp_path, A + _formula("f", "sqrt($.a - 100)"))
    engine.tick()
    assert engine.devices["d"].state["f"] is None


def test_validate_rejects_arithmetic_on_text(tmp_path: Path) -> None:
    (tmp_path / "d.yaml").write_text(_device(A + _formula("f", "'ab' * 3")))
    [issue] = validate_path(tmp_path).issues
    assert issue.message == "arithmetic in a formula needs numbers, not text"


def test_arithmetic_on_a_text_field_is_a_gap_not_repeated_text(tmp_path: Path) -> None:
    fields = "  mode:\n    type: string\n    generator: constant\n    value: run\n" + _formula("f", "$.mode * 2")
    engine = _engine(tmp_path, fields)
    engine.tick()
    assert engine.devices["d"].state["f"] is None


def test_comparisons_and_conditionals_still_read_text(tmp_path: Path) -> None:
    fields = "  mode:\n    type: string\n    generator: constant\n    value: run\n" + _formula(
        "f", "1 if $.mode == 'run' and not False else 0"
    )
    engine = _engine(tmp_path, fields)
    engine.tick()
    assert engine.devices["d"].state["f"] == 1.0


def test_a_nested_reference_and_a_flat_one_with_a_similar_name_stay_apart() -> None:
    state = {"a": {"b": 1}, "a_b": 100}

    total = evaluate(compile_formula("$.a.b + $.a_b"), {}, state)

    assert total == 101


def test_validate_refuses_a_formula_nested_too_deeply_to_run(tmp_path: Path) -> None:
    expression = " + ".join(["$.a"] * 3000)
    (tmp_path / "d.yaml").write_text(_device(A + _formula("f", expression)))

    [issue] = validate_path(tmp_path).issues

    assert "nested too deeply" in issue.message
