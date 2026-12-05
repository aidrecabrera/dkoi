import math
import operator
from collections.abc import Callable
from typing import Any

OPERATORS = frozenset({"equals", "approx", "gt", "ge", "lt", "le", "between", "in"})
_ORDER: dict[str, tuple[str, Callable[[float, float], bool]]] = {
    "gt": (">", operator.gt),
    "ge": (">=", operator.ge),
    "lt": ("<", operator.lt),
    "le": ("<=", operator.le),
}


def is_operator_map(expected: Any) -> bool:
    return isinstance(expected, dict) and bool(expected) and set(expected) <= OPERATORS


def operator_problems(expected: dict[str, Any]) -> list[str]:
    problems = []
    for name, operand in expected.items():
        if name in _ORDER and not _is_number(operand):
            problems.append(f"{name} needs a number")
        if name == "between" and not (
            isinstance(operand, list) and len(operand) == 2 and all(_is_number(x) for x in operand)
        ):
            problems.append("between needs two numbers, such as [5.5, 6.5]")
        if name == "in" and not isinstance(operand, list):
            problems.append("in needs a list of values")
        if name == "approx" and not (
            isinstance(operand, dict) and set(operand) == {"value", "tol"} and all(map(_is_number, operand.values()))
        ):
            problems.append("approx needs {value: NUMBER, tol: NUMBER}")
    return problems


def _is_number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)


def show(value: Any) -> str:
    if isinstance(value, float):
        return f"{value:.6g}"
    return repr(value)


def failure(expected: Any, actual: Any) -> str | None:
    """None when actual meets expected, otherwise what failed, such as 'not in [6.4, 6.5]'."""
    if not is_operator_map(expected):
        return None if actual == expected else f"expected {expected!r}, got {actual!r}"
    for name, operand in expected.items():
        if name == "equals":
            if actual != operand:
                return f"!= {show(operand)}"
            continue
        if name == "in":
            if actual not in operand:
                return f"not one of {operand!r}"
            continue
        if not _is_number(actual):
            return "is not a number"
        if name in _ORDER:
            symbol, holds = _ORDER[name]
            if not holds(actual, operand):
                return f"not {symbol} {show(operand)}"
        elif name == "between":
            low, high = operand
            if not low <= actual <= high:
                return f"not in [{show(low)}, {show(high)}]"
        elif name == "approx":
            if abs(actual - operand["value"]) > operand["tol"]:
                return f"not within {show(operand['tol'])} of {show(operand['value'])}"
    return None
