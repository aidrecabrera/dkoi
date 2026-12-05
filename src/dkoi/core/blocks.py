import math
from collections import deque
from dataclasses import dataclass
from dataclasses import field as dataclass_field
from typing import Any, ClassVar

from dkoi.core.formula import FormulaContext, resolve_formula_input
from dkoi.core.writable import check_writable


def _number(value: Any) -> float | None:
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, int | float) and math.isfinite(value):
        return float(value)
    return None


class Block:
    derived: ClassVar[bool] = True
    sources: ClassVar[tuple[str, ...]] = ("input",)
    writable: ClassVar[frozenset[str]] = frozenset({"current"})
    current: Any

    def source_values(self) -> list[Any]:
        return [getattr(self, name) for name in self.sources]

    def read(self, name: str, state: dict[str, Any], context: FormulaContext) -> float | None:
        return _number(resolve_formula_input(getattr(self, name), state, context))

    def tick(self, _time_step: float) -> Any:
        return self.current

    def evaluate(self, state: dict[str, Any], prev: dict[str, Any], t: float, dt: float) -> Any:
        if dt <= 0:
            return self.current
        self.current = self.advance(state, FormulaContext(prev, t, dt), dt)
        return self.current

    def advance(self, state: dict[str, Any], context: FormulaContext, dt: float) -> Any:
        raise NotImplementedError

    def mutate(self, attribute: str, value: Any) -> None:
        check_writable(self, attribute)
        setattr(self, attribute, value)


class _Delay:
    def __init__(self) -> None:
        self.line: deque[float | None] = deque()

    def push(self, value: float | None, delay: float, dt: float, fill: float | None) -> float | None:
        length = max(0, round(delay / dt)) if dt > 0 else 0
        self.line.append(value)
        while len(self.line) > length + 1:
            self.line.popleft()
        return self.line[0] if len(self.line) == length + 1 else fill


@dataclass
class FirstOrder(Block):
    """y follows gain x input with time constant tau, after a dead time: a lag or a simple plant."""

    input: Any
    tau: float
    gain: float = 1.0
    deadtime: float = 0.0
    current: Any = None
    _line: _Delay = dataclass_field(default_factory=_Delay, init=False, repr=False)

    def __post_init__(self) -> None:
        if self.tau <= 0:
            raise ValueError("first_order tau must be greater than 0")
        if self.current is None:
            self.current = 0.0

    def advance(self, state: dict[str, Any], context: FormulaContext, dt: float) -> Any:
        delayed = self._line.push(self.read("input", state, context), self.deadtime, dt, None)
        if delayed is None:
            return self.current
        target = self.gain * delayed
        return target + (float(self.current) - target) * math.exp(-dt / self.tau)


@dataclass
class RateLimit(Block):
    """y moves toward the input by at most rate units per second."""

    input: Any
    rate: float
    current: Any = None

    def advance(self, state: dict[str, Any], context: FormulaContext, dt: float) -> Any:
        target = self.read("input", state, context)
        if target is None:
            return self.current
        if self.current is None:
            return target
        limit = abs(self.rate) * dt
        return float(self.current) + max(-limit, min(limit, target - float(self.current)))


@dataclass
class Integrator(Block):
    """y accumulates gain x input x dt, within min and max."""

    input: Any
    gain: float = 1.0
    min: float | None = None
    max: float | None = None
    current: Any = 0.0
    non_negative_input: ClassVar[bool] = False

    def advance(self, state: dict[str, Any], context: FormulaContext, dt: float) -> Any:
        rate = self.read("input", state, context)
        if rate is None:
            return self.current
        if self.non_negative_input:
            rate = max(0.0, rate)
        value = float(self.current) + self.gain * rate * dt
        if self.min is not None:
            value = max(self.min, value)
        if self.max is not None:
            value = min(self.max, value)
        return value


@dataclass
class Totalizer(Integrator):
    """An integrator that counts only positive input, such as the volume a flow has delivered."""

    non_negative_input: ClassVar[bool] = True


@dataclass
class Pid(Block):
    """A PID controller: output from setpoint and measurement, derivative on the measurement,
    conditional integration against windup, and bumpless manual and auto modes."""

    sources: ClassVar[tuple[str, ...]] = ("setpoint", "measurement")
    writable: ClassVar[frozenset[str]] = frozenset({"current", "output", "mode", "setpoint", "kp", "ki", "kd"})
    setpoint: Any
    measurement: Any
    kp: float = 1.0
    ki: float = 0.0
    kd: float = 0.0
    out_min: float = 0.0
    out_max: float = 100.0
    mode: str = "auto"
    output: float | None = None
    current: Any = None
    _integral: float = dataclass_field(default=0.0, init=False, repr=False)
    _last_pv: float | None = dataclass_field(default=None, init=False, repr=False)

    def __post_init__(self) -> None:
        if self.out_min > self.out_max:
            raise ValueError("pid out_min must not exceed out_max")
        if self.current is None:
            self.current = self.out_min if self.output is None else self.output

    def advance(self, state: dict[str, Any], context: FormulaContext, dt: float) -> Any:
        setpoint, pv = self.read("setpoint", state, context), self.read("measurement", state, context)
        if setpoint is None or pv is None:
            return self.current
        error = setpoint - pv
        derivative = 0.0 if self._last_pv is None else -self.kd * (pv - self._last_pv) / dt
        self._last_pv = pv
        if str(self.mode).lower() == "manual":
            out = float(self.output if self.output is not None else self.current)
            self._integral = out - self.kp * error - derivative
            return max(self.out_min, min(self.out_max, out))
        integral = self._integral + self.ki * error * dt
        unclamped = self.kp * error + integral + derivative
        out = max(self.out_min, min(self.out_max, unclamped))
        if out == unclamped or (unclamped > self.out_max and error < 0) or (unclamped < self.out_min and error > 0):
            self._integral = integral
        return out


@dataclass
class Hysteresis(Block):
    """True above high, false below low, and unchanged between them."""

    input: Any
    low: float
    high: float
    current: Any = False

    def __post_init__(self) -> None:
        if self.low > self.high:
            raise ValueError("hysteresis low must not exceed high")

    def advance(self, state: dict[str, Any], context: FormulaContext, _dt: float) -> Any:
        value = self.read("input", state, context)
        if value is None:
            return self.current
        if value > self.high:
            return True
        if value < self.low:
            return False
        return bool(self.current)


@dataclass
class Quantize(Block):
    """The input rounded to a multiple of step, as an analog-to-digital converter does."""

    input: Any
    step: float = 1.0
    current: Any = None

    def __post_init__(self) -> None:
        if self.step <= 0:
            raise ValueError("quantize step must be greater than 0")

    def advance(self, state: dict[str, Any], context: FormulaContext, _dt: float) -> Any:
        value = self.read("input", state, context)
        if value is None:
            return None
        return round(value / self.step) * self.step


@dataclass
class Delay(Block):
    """The input as it was delay seconds ago; the initial value until then."""

    input: Any
    delay: float
    current: Any = None
    _line: _Delay = dataclass_field(default_factory=_Delay, init=False, repr=False)

    def advance(self, state: dict[str, Any], context: FormulaContext, dt: float) -> Any:
        return self._line.push(self.read("input", state, context), self.delay, dt, self.current)


BLOCKS: dict[str, type[Any]] = {
    "first_order": FirstOrder,
    "rate_limit": RateLimit,
    "integrator": Integrator,
    "totalizer": Totalizer,
    "pid": Pid,
    "hysteresis": Hysteresis,
    "quantize": Quantize,
    "delay": Delay,
}
