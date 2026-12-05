import ast
import math
import operator
import re
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

STATE_REF_RE = re.compile(r"\$\.([A-Za-z_][\w]*(?:\.[A-Za-z_][\w]*)*)")
PREV_REF_RE = re.compile(r"\$prev\.([A-Za-z_][\w]*)")

# The interpreter recurses once per level of the expression tree, so a deeper
# formula would hit Python's recursion limit while it runs. Refuse it at validation.
MAX_FORMULA_DEPTH = 200

_COMPILED_CACHE_SIZE = 4096


class FormulaError(ValueError):
    """A formula that cannot run: bad syntax, an unknown name or reference, or a call that is not allowed."""


@dataclass(frozen=True)
class FormulaContext:
    prev: dict[str, Any]
    t: float
    dt: float


def _clamp(value: float, low: float, high: float) -> float:
    return min(max(value, low), high)


FORMULA_FUNCTIONS: dict[str, Any] = {
    "min": min,
    "max": max,
    "abs": abs,
    "clamp": _clamp,
    "round": round,
    "sqrt": math.sqrt,
    "exp": math.exp,
    "log": math.log,
    "sin": math.sin,
    "cos": math.cos,
}
FORMULA_NAMES = frozenset({"t", "dt"})

_ALLOWED_NODES: tuple[type[ast.AST], ...] = (
    ast.Expression,
    ast.Constant,
    ast.Name,
    ast.Load,
    ast.BinOp,
    ast.UnaryOp,
    ast.BoolOp,
    ast.Compare,
    ast.IfExp,
    ast.Call,
    ast.Add,
    ast.Sub,
    ast.Mult,
    ast.Div,
    ast.FloorDiv,
    ast.Mod,
    ast.USub,
    ast.UAdd,
    ast.Not,
    ast.And,
    ast.Or,
    ast.Eq,
    ast.NotEq,
    ast.Lt,
    ast.LtE,
    ast.Gt,
    ast.GtE,
)
_ARITHMETIC: dict[type[ast.AST], Callable[[Any, Any], Any]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
}
_COMPARISONS: dict[type[ast.AST], Callable[[Any, Any], Any]] = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
}


@dataclass(frozen=True)
class CompiledFormula:
    tree: ast.expr
    state_refs: tuple[tuple[str, str], ...]
    prev_refs: tuple[tuple[str, str], ...]
    names: frozenset[str]


@lru_cache(maxsize=_COMPILED_CACHE_SIZE)
def compile_formula(expression: str) -> CompiledFormula:
    state_refs: dict[str, str] = {}
    prev_refs: dict[str, str] = {}

    def previous(match: re.Match[str]) -> str:
        return prev_refs.setdefault(match.group(1), f"__prev_{len(prev_refs)}")

    def current(match: re.Match[str]) -> str:
        return state_refs.setdefault(match.group(1), f"__state_{len(state_refs)}")

    rewritten = STATE_REF_RE.sub(current, PREV_REF_RE.sub(previous, expression))
    try:
        tree = ast.parse(rewritten, mode="eval")
    except SyntaxError as exc:
        raise FormulaError(f"invalid formula expression: {exc.msg}") from exc
    except RecursionError as exc:
        raise FormulaError(f"the formula is nested too deeply; the limit is {MAX_FORMULA_DEPTH} levels") from exc
    _check_depth(tree.body, 1)

    names: set[str] = set()
    for node in ast.walk(tree):
        _check_node(node)
        if isinstance(node, ast.Name):
            names.add(node.id)
    reference_variables = set(state_refs.values()) | set(prev_refs.values())
    return CompiledFormula(
        tree=tree.body,
        state_refs=tuple((variable, path) for path, variable in state_refs.items()),
        prev_refs=tuple((variable, field) for field, variable in prev_refs.items()),
        names=frozenset(names - reference_variables),
    )


def _check_depth(node: ast.AST, depth: int) -> None:
    if depth > MAX_FORMULA_DEPTH:
        raise FormulaError(f"the formula is nested too deeply; the limit is {MAX_FORMULA_DEPTH} levels")
    for child in ast.iter_child_nodes(node):
        _check_depth(child, depth + 1)


def _check_node(node: ast.AST) -> None:
    if not isinstance(node, _ALLOWED_NODES):
        raise FormulaError(f"unsupported formula expression node '{type(node).__name__}'")
    if isinstance(node, ast.Call):
        name = None
        if isinstance(node.func, ast.Name):
            name = node.func.id
        if name not in FORMULA_FUNCTIONS or node.keywords:
            allowed = ", ".join(FORMULA_FUNCTIONS)
            raise FormulaError(f"a formula may call only {allowed}, with plain arguments")
    if isinstance(node, ast.BinOp):
        for side in (node.left, node.right):
            if isinstance(side, ast.Constant) and isinstance(side.value, str):
                raise FormulaError("arithmetic in a formula needs numbers, not text")


def evaluate(
    formula: CompiledFormula, variables: dict[str, Any], state: dict[str, Any], context: FormulaContext | None = None
) -> Any:
    context = context or FormulaContext({}, 0.0, 0.0)
    namespace = {**FORMULA_FUNCTIONS, "t": context.t, "dt": context.dt, **variables}
    for variable, path in formula.state_refs:
        namespace[variable] = _read_state_path(state, path)
    for variable, field in formula.prev_refs:
        namespace[variable] = context.prev.get(field)
    for name in formula.names:
        if name not in namespace:
            raise FormulaError(f"unknown formula variable '{name}'")
    return _interpret(formula.tree, namespace)


def resolve_formula_input(value: Any, state: dict[str, Any], context: FormulaContext | None = None) -> Any:
    if isinstance(value, str) and ("$." in value or "$prev." in value):
        return evaluate(compile_formula(value), {}, state, context)
    return value


def formula_state_references(raw: Any) -> set[str]:
    """The $.PATH references of an expression or input; $prev references are not dependencies."""
    if not isinstance(raw, str):
        return set()
    return set(STATE_REF_RE.findall(PREV_REF_RE.sub("0", raw)))


def formula_prev_references(raw: Any) -> set[str]:
    if not isinstance(raw, str):
        return set()
    return set(PREV_REF_RE.findall(raw))


def formula_order(dependencies: dict[str, set[str]]) -> tuple[list[str], list[list[str]]]:
    """Formula names in dependency order, keeping the declaration order between independent ones,
    and each cycle as a closed path such as [a, b, a]. Cycle members come last, in declaration order."""
    order: list[str] = []
    done: set[str] = set()
    remaining = list(dependencies)
    progress = True
    while progress:
        progress = False
        for name in list(remaining):
            if not dependencies[name] - done:
                order.append(name)
                done.add(name)
                remaining.remove(name)
                progress = True
                break
    cycles: list[list[str]] = []
    seen: set[str] = set()
    for start in remaining:
        if start in seen:
            continue
        path, node = [start], start
        while True:
            node = next(dep for dep in sorted(dependencies[node]) if dep in remaining)
            if node in path:
                cycle = path[path.index(node) :] + [node]
                if not set(cycle) & seen:
                    cycles.append(cycle)
                seen.update(cycle)
                break
            path.append(node)
    return order + remaining, cycles


def _read_state_path(state: dict[str, Any], path: str) -> Any:
    cursor: Any = state
    for part in path.split("."):
        if isinstance(cursor, dict) and part in cursor:
            cursor = cursor[part]
            continue
        raise FormulaError(f"unknown formula state reference '$.{path}'")
    return cursor


def _number(value: Any) -> int | float:
    """An operand of arithmetic or ordering: a number or a boolean. Text raises TypeError, a gap."""
    if isinstance(value, bool | int | float):
        return value
    raise TypeError(f"a formula needs a number here, not {value!r}")


def _interpret(node: ast.AST, variables: dict[str, Any]) -> Any:
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        return variables[node.id]
    if isinstance(node, ast.BinOp):
        left = _number(_interpret(node.left, variables))
        right = _number(_interpret(node.right, variables))
        return _ARITHMETIC[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp):
        operand = _interpret(node.operand, variables)
        if isinstance(node.op, ast.Not):
            return not operand
        number = _number(operand)
        if isinstance(node.op, ast.USub):
            return -number
        return +number
    if isinstance(node, ast.BoolOp):
        result: Any = None
        for item in node.values:
            result = _interpret(item, variables)
            if isinstance(node.op, ast.And) and not result:
                return result
            if isinstance(node.op, ast.Or) and result:
                return result
        return result
    if isinstance(node, ast.Compare):
        left = _interpret(node.left, variables)
        for op, comparator in zip(node.ops, node.comparators, strict=True):
            right = _interpret(comparator, variables)
            if not isinstance(op, ast.Eq | ast.NotEq):
                left, right = _number(left), _number(right)
            if not _COMPARISONS[type(op)](left, right):
                return False
            left = right
        return True
    if isinstance(node, ast.IfExp):
        if _interpret(node.test, variables):
            return _interpret(node.body, variables)
        return _interpret(node.orelse, variables)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        return variables[node.func.id](*(_interpret(arg, variables) for arg in node.args))
    raise FormulaError(f"unsupported formula expression node '{type(node).__name__}'")
