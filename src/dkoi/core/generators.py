import bisect
import csv
import hashlib
from dataclasses import is_dataclass
import json
import math
import os
import random
from dataclasses import MISSING, dataclass, field as dataclass_field, fields
from inspect import Parameter, signature
from typing import Any, ClassVar, Protocol, runtime_checkable

from dkoi.core.blocks import BLOCKS
from dkoi.core.clock import TickClock
from dkoi.core.formula import (
    FormulaContext,
    FormulaError,
    compile_formula,
    evaluate,
    resolve_formula_input,
)
from dkoi.core.plugins import default_registry
from dkoi.core.writable import check_writable

# Marks a parameter the schema left out, so that an explicit 0 stays 0.
_UNSET = math.nan


def _is_unset(value: Any) -> bool:
    return isinstance(value, float) and math.isnan(value)


def _rng(generator: Any) -> Any:
    """The generator's own random stream, or the shared module stream when it has none.

    The device gives every generator an `rng` attribute, a random.Random of its own.
    Under `runtime.rng: legacy`, and for a generator built outside a device, `rng` is None and
    the generator draws from the shared stream.
    """
    return getattr(generator, "rng", None) or random


def signal_seed(seed: int, device_id: str, field: str) -> int:
    """The seed of one signal's stream, which depends only on the run seed, the device id and the field name."""
    digest = hashlib.blake2b(f"{seed}/{device_id}/{field}".encode(), digest_size=8).digest()
    return int.from_bytes(digest, "big")


@runtime_checkable
class Generator(Protocol):
    current: Any

    def tick(self, time_step: float) -> Any: ...
    def mutate(self, attribute: str, value: Any) -> None: ...


@dataclass
class RandomWalk:
    writable: ClassVar[frozenset[str]] = frozenset({"current"})
    required_one_of: ClassVar[tuple[tuple[str, ...], ...]] = (("step", "sigma"),)
    min: float
    max: float
    step: float = _UNSET
    current: float = _UNSET
    sigma: float | None = None

    def __post_init__(self) -> None:
        if _is_unset(self.step) and self.sigma is None:
            raise ValueError("random_walk needs step or sigma")
        if _is_unset(self.current):
            self.current = (self.min + self.max) / 2

    def tick(self, time_step: float) -> float:
        if self.sigma is not None:
            self.current += _rng(self).gauss(0.0, self.sigma * math.sqrt(time_step))
        else:
            self.current += _rng(self).uniform(-self.step, self.step) * time_step
        self.current = max(self.min, min(self.max, self.current))
        return self.current

    def mutate(self, attribute: str, value: Any) -> None:
        check_writable(self, attribute)
        self.current = float(value)


@dataclass
class TargetWalk:
    writable: ClassVar[frozenset[str]] = frozenset({"current", "target"})
    min: float
    max: float
    speed: float
    target: float = _UNSET
    current: float = _UNSET
    jitter: float = 0.02

    def __post_init__(self) -> None:
        if _is_unset(self.current):
            self.current = (self.min + self.max) / 2
        if _is_unset(self.target):
            self.target = self.current

    def tick(self, time_step: float) -> float:
        diff = self.target - self.current
        move = math.copysign(min(abs(diff), self.speed * time_step), diff)
        self.current += move + _rng(self).uniform(-self.jitter, self.jitter)
        self.current = max(self.min, min(self.max, self.current))
        return self.current

    def mutate(self, attribute: str, value: Any) -> None:
        check_writable(self, attribute)
        if attribute == "target":
            self.target = float(value)
        else:
            self.current = float(value)


@dataclass
class Counter:
    writable: ClassVar[frozenset[str]] = frozenset({"current", "step"})
    start: float = 0.0
    step: float = 1.0
    current: float = _UNSET

    def __post_init__(self) -> None:
        if _is_unset(self.current):
            self.current = self.start

    def tick(self, time_step: float) -> float:
        self.current += self.step * time_step
        return self.current

    def mutate(self, attribute: str, value: Any) -> None:
        check_writable(self, attribute)
        if attribute == "current":
            self.current = float(value)
        elif attribute == "step":
            self.step = float(value)


@dataclass
class SineWave:
    writable: ClassVar[frozenset[str]] = frozenset({"active"})
    amplitude: float
    frequency: float
    noise: float = 0.0
    active_only: bool = False
    active: bool = True
    current: float = 0.0
    elapsed: float = 0.0
    _clock: TickClock = dataclass_field(default_factory=TickClock, init=False, repr=False)

    def __post_init__(self) -> None:
        self._clock = TickClock(start=self.elapsed)

    def tick(self, time_step: float) -> float:
        self.elapsed = self._clock.advance(time_step)
        if self.active_only and not self.active:
            self.current = 0.0
            return self.current
        base = self.amplitude * math.sin(2 * math.pi * self.frequency * self.elapsed)
        jitter = _rng(self).gauss(0, self.noise) if self.noise else 0.0
        self.current = base + jitter
        return self.current

    def mutate(self, attribute: str, value: Any) -> None:
        check_writable(self, attribute)
        if attribute == "active":
            self.active = value.upper() == "ON" if isinstance(value, str) else bool(value)


@dataclass
class Sawtooth:
    writable: ClassVar[frozenset[str]] = frozenset({"current", "period"})
    min: float = 0.0
    max: float = 1.0
    period: float = 1.0
    current: float = _UNSET
    elapsed: float = 0.0
    _clock: TickClock = dataclass_field(default_factory=TickClock, init=False, repr=False)

    def __post_init__(self) -> None:
        self._clock = TickClock(start=self.elapsed)
        self.period = _positive_duration(self.period)
        if _is_unset(self.current):
            self.current = self.min

    def tick(self, time_step: float) -> float:
        self.elapsed = self._clock.advance(time_step)
        phase = (self.elapsed % self.period) / self.period
        self.current = self.min + (self.max - self.min) * phase
        return self.current

    def mutate(self, attribute: str, value: Any) -> None:
        check_writable(self, attribute)
        if attribute == "current":
            self.current = float(value)
        elif attribute == "period":
            self.period = _positive_duration(value)


@dataclass
class SquareWave:
    writable: ClassVar[frozenset[str]] = frozenset({"current"})
    low: Any = False
    high: Any = True
    period: float = 1.0
    duty_cycle: float = 0.5
    current: Any = dataclass_field(default=None)
    elapsed: float = 0.0
    _clock: TickClock = dataclass_field(default_factory=TickClock, init=False, repr=False)

    def __post_init__(self) -> None:
        self._clock = TickClock(start=self.elapsed)
        self.period = _positive_duration(self.period)
        self.duty_cycle = max(0.0, min(1.0, self.duty_cycle))
        if self.current is None:
            self.current = self.high

    def tick(self, time_step: float) -> Any:
        self.elapsed = self._clock.advance(time_step)
        phase = (self.elapsed % self.period) / self.period
        self.current = self.high if phase < self.duty_cycle else self.low
        return self.current

    def mutate(self, attribute: str, value: Any) -> None:
        check_writable(self, attribute)
        if attribute == "current":
            self.current = value


@dataclass
class Noise:
    writable: ClassVar[frozenset[str]] = frozenset({"current"})
    mean: float = 0.0
    stddev: float = 1.0
    current: float = _UNSET

    def __post_init__(self) -> None:
        if _is_unset(self.current):
            self.current = self.mean

    def tick(self, _time_step: float) -> float:
        self.current = _rng(self).gauss(self.mean, self.stddev)
        return self.current

    def mutate(self, attribute: str, value: Any) -> None:
        check_writable(self, attribute)
        if attribute == "current":
            self.current = float(value)


@dataclass
class BooleanFlap:
    writable: ClassVar[frozenset[str]] = frozenset({"current"})
    probability: float = 0.1
    current: bool = False

    def tick(self, time_step: float) -> bool:
        if _rng(self).random() < max(0.0, min(1.0, self.probability * time_step)):
            self.current = not self.current
        return self.current

    def mutate(self, attribute: str, value: Any) -> None:
        check_writable(self, attribute)
        if attribute == "current":
            self.current = _bool_value(value)


@dataclass
class Spike:
    writable: ClassVar[frozenset[str]] = frozenset({"current", "trigger"})
    base: Any = 0.0
    spike: Any = 1.0
    probability: float = 0.01
    duration: float = 1.0
    current: Any = dataclass_field(default=None)
    _remaining: float = dataclass_field(default=0.0, init=False)

    def __post_init__(self) -> None:
        self.duration = _positive_duration(self.duration)
        if self.current is None:
            self.current = self.base

    def tick(self, time_step: float) -> Any:
        if self._remaining > 0:
            self._remaining = max(0.0, self._remaining - time_step)
            self.current = self.spike
            return self.current
        if _rng(self).random() < max(0.0, min(1.0, self.probability * time_step)):
            self._remaining = self.duration
            self.current = self.spike
            return self.current
        self.current = self.base
        return self.current

    def mutate(self, attribute: str, value: Any) -> None:
        check_writable(self, attribute)
        if attribute == "current":
            self.current = value
        elif attribute == "trigger":
            self._remaining = self.duration
            self.current = self.spike


@dataclass
class Dropout:
    writable: ClassVar[frozenset[str]] = frozenset({"current", "drop"})
    normal: Any = 1.0
    value: Any = None
    probability: float = 0.01
    duration: float = 1.0
    current: Any = dataclass_field(default=None)
    _remaining: float = dataclass_field(default=0.0, init=False)

    def __post_init__(self) -> None:
        self.duration = _positive_duration(self.duration)
        if self.current is None:
            self.current = self.normal

    def tick(self, time_step: float) -> Any:
        if self._remaining > 0:
            self._remaining = max(0.0, self._remaining - time_step)
            self.current = self.value
            return self.current
        if _rng(self).random() < max(0.0, min(1.0, self.probability * time_step)):
            self._remaining = self.duration
            self.current = self.value
            return self.current
        self.current = self.normal
        return self.current

    def mutate(self, attribute: str, value: Any) -> None:
        check_writable(self, attribute)
        if attribute == "current":
            self.current = value
        elif attribute == "drop":
            self._remaining = self.duration
            self.current = self.value


@dataclass
class Schedule:
    writable: ClassVar[frozenset[str]] = frozenset({"current"})
    events: list[dict[str, Any]]
    current: Any = dataclass_field(default=None)
    elapsed: float = 0.0
    loop: bool = False
    _events: list[tuple[float, Any]] = dataclass_field(default_factory=list, init=False)
    _clock: TickClock = dataclass_field(default_factory=TickClock, init=False, repr=False)

    def __post_init__(self) -> None:
        self._clock = TickClock(start=self.elapsed)
        self._events = sorted(
            (_duration_seconds(event["at"]), event.get("value")) for event in self.events if "at" in event
        )
        if self.current is None and self._events:
            self.current = self._events[0][1]

    def tick(self, time_step: float) -> Any:
        self.elapsed = self._clock.advance(time_step)
        effective_elapsed = self.elapsed
        if self.loop and self._events:
            end = self._events[-1][0]
            if end > 0:
                effective_elapsed = self.elapsed % end
        for at, value in self._events:
            if at <= effective_elapsed:
                self.current = value
            else:
                break
        return self.current

    def mutate(self, attribute: str, value: Any) -> None:
        check_writable(self, attribute)
        if attribute == "current":
            self.current = value


@dataclass
class StateMachine:
    writable: ClassVar[frozenset[str]] = frozenset({"current"})
    # rates are per second, so dwell times do not depend on the tick
    required_one_of: ClassVar[tuple[tuple[str, ...], ...]] = (("transitions", "rates"),)
    states: list[str]
    transitions: dict[str, dict[str, float]] | None = None
    current: str = ""
    rates: dict[str, dict[str, float]] | None = None

    def __post_init__(self) -> None:
        if self.transitions is None and self.rates is None:
            raise ValueError("state_machine needs transitions or rates")
        self.transitions = self.transitions or {}
        if not self.current:
            self.current = self.states[0]

    def tick(self, time_step: float) -> str:
        if self.rates is not None:
            return self._tick_rates(time_step)
        probs = (self.transitions or {}).get(self.current, {})
        roll = _rng(self).random()
        cumulative = 0.0
        for target_state, probability in probs.items():
            cumulative += probability
            if roll < cumulative:
                self.current = target_state
                return self.current
        return self.current

    def _tick_rates(self, time_step: float) -> str:
        """Leave the state with probability 1 - exp(-total rate x dt), to a target in proportion to its rate."""
        assert self.rates is not None
        rates = {state: float(rate) for state, rate in self.rates.get(self.current, {}).items() if rate > 0}
        total = sum(rates.values())
        if not total or _rng(self).random() >= 1 - math.exp(-total * time_step):
            return self.current
        roll, cumulative = _rng(self).random() * total, 0.0
        for target_state, rate in rates.items():
            cumulative += rate
            if roll < cumulative:
                self.current = target_state
                break
        return self.current

    def mutate(self, _attribute: str, value: Any) -> None:
        if str(value) not in self.states:
            raise ValueError(f"unknown state '{value}'; states: {', '.join(self.states)}")
        self.current = str(value)


@dataclass
class Constant:
    writable: ClassVar[frozenset[str]] = frozenset({"current", "value"})
    value: Any
    current: Any = dataclass_field(default=None)

    def __post_init__(self) -> None:
        self.current = self.value

    def tick(self, _time_step: float) -> Any:
        return self.current

    def mutate(self, _attribute: str, value: Any) -> None:
        self.current = value


@dataclass
class Formula:
    derived: ClassVar[bool] = True
    writable: ClassVar[frozenset[str]] = frozenset({"current"})
    expression: str
    inputs: dict[str, Any] = dataclass_field(default_factory=dict)
    current: Any = dataclass_field(default=None)

    def tick(self, _time_step: float) -> Any:
        return self.current

    def mutate(self, attribute: str, value: Any) -> None:
        check_writable(self, attribute)
        if attribute == "current":
            self.current = value

    def source_values(self) -> list[Any]:
        return [self.expression, *self.inputs.values()]

    def evaluate(
        self,
        state: dict[str, Any],
        prev: dict[str, Any] | None = None,
        t: float = 0.0,
        dt: float = 0.0,
    ) -> Any:
        """Evaluate against this tick's state; prev is the state of the tick before, for $prev.FIELD."""
        context = FormulaContext(prev or {}, t, dt)
        try:
            variables = {name: resolve_formula_input(value, state, context) for name, value in self.inputs.items()}
            self.current = evaluate(compile_formula(self.expression), variables, state, context)
        except (ArithmeticError, TypeError):
            self.current = None
        except FormulaError:
            raise
        except ValueError:
            self.current = None
        return self.current


_REPLAY_CACHE: dict[tuple[str, str, int, int], list[dict[str, Any]]] = {}
_SERIES_CACHE: dict[tuple[Any, ...], tuple[list[float] | None, list[Any]]] = {}
REPLAY_LOADS = {"count": 0}


def _replay_rows(path: str, kind: str) -> list[dict[str, Any]]:
    """The rows of a recording, parsed once per file and shared by every replica that reads it."""
    stat = os.stat(path)
    key = (os.path.abspath(path), kind, stat.st_mtime_ns, stat.st_size)
    if key not in _REPLAY_CACHE:
        REPLAY_LOADS["count"] += 1
        with open(path, newline="" if kind == "csv" else None, encoding="utf-8") as handle:
            if kind == "csv":
                rows = [
                    {k: _coerce_scalar(v) for k, v in row.items() if v is not None} for row in csv.DictReader(handle)
                ]
            else:
                rows = [payload for line in handle if line.strip() and isinstance(payload := json.loads(line), dict)]
        _REPLAY_CACHE[key] = rows
    return _REPLAY_CACHE[key]


def _timestamp_seconds(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            pass
        try:
            from datetime import datetime

            return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
        except ValueError:
            return None
    return None


class _Replay:
    """Row by row; or, with timestamp, at the simulated time of the recording."""

    writable: ClassVar[frozenset[str]] = frozenset({"current"})
    kind: ClassVar[str] = "jsonl"
    path: str
    field: str
    loop: bool
    timestamp: str | None
    interpolation: str
    speed: float
    offset: float
    current: Any
    _values: list[Any]
    _times: list[float] | None
    _index: int
    _clock: float

    def _load(self) -> None:
        if self.interpolation not in ("step", "linear"):
            raise ValueError("interpolation must be step or linear")
        if self.speed <= 0:
            raise ValueError("speed must be greater than 0")
        key = (os.path.abspath(self.path), self.kind, self.field, self.timestamp, os.stat(self.path).st_mtime_ns)
        if key not in _SERIES_CACHE:
            times: list[float] | None = [] if self.timestamp else None
            values = []
            for row in _replay_rows(self.path, self.kind):
                value = self._extract(row)
                if value is None:
                    continue
                if times is not None:
                    stamp = _timestamp_seconds(self._lookup(row, self.timestamp or ""))
                    if stamp is None:
                        continue
                    times.append(stamp)
                values.append(value)
            if times is not None:
                order = sorted(range(len(times)), key=times.__getitem__)
                times, values = [times[i] for i in order], [values[i] for i in order]
            _SERIES_CACHE[key] = (times, values)
        self._times, self._values = _SERIES_CACHE[key]
        if not self._values:
            raise ValueError(f"Replay source '{self.path}' did not contain values for '{self.field}'")
        self._index, self._clock = 0, 0.0
        self.current = self._at(self._clock) if self._times is not None else self._values[0]

    def tick(self, time_step: float) -> Any:
        if self._times is not None:
            self._clock += time_step
            self.current = self._at(self._clock)
            return self.current
        if self._index < len(self._values) - 1:
            self._index += 1
        elif self.loop:
            self._index = 0
        self.current = self._values[self._index]
        return self.current

    def _at(self, elapsed: float) -> Any:
        """The value at elapsed simulated seconds: recording time = first + offset + elapsed x speed."""
        times, values = self._times or [], self._values
        span = times[-1] - times[0]
        position = self.offset + elapsed * self.speed
        if self.loop and span > 0:
            position %= span
        moment = times[0] + position
        index = bisect.bisect_right(times, moment) - 1
        if index < 0:
            return values[0]
        if index >= len(times) - 1 or self.interpolation == "step":
            return values[index]
        low, high = values[index], values[index + 1]
        if isinstance(low, bool) or isinstance(high, bool) or not all(isinstance(v, int | float) for v in (low, high)):
            return low
        fraction = (moment - times[index]) / (times[index + 1] - times[index])
        return low + (high - low) * fraction

    def mutate(self, attribute: str, value: Any) -> None:
        check_writable(self, attribute)
        if attribute == "current":
            self.current = value

    @staticmethod
    def _lookup(row: dict[str, Any], path: str) -> Any:
        if path in row:
            return row[path]
        cursor: Any = row
        for part in path.removeprefix("$.").split("."):
            if not isinstance(cursor, dict) or part not in cursor:
                return None
            cursor = cursor[part]
        return cursor

    def _extract(self, payload: dict[str, Any]) -> Any:
        if self.field in payload:
            return payload[self.field]
        telemetry = payload.get("telemetry")
        if isinstance(telemetry, dict) and self.field in telemetry:
            return telemetry[self.field]
        return self._lookup(payload, self.field)


@dataclass
class ReplayJsonl(_Replay):
    kind: ClassVar[str] = "jsonl"
    path: str
    field: str
    loop: bool = False
    timestamp: str | None = None
    interpolation: str = "step"
    speed: float = 1.0
    offset: float = 0.0
    current: Any = dataclass_field(default=None)
    _values: list[Any] = dataclass_field(default_factory=list, init=False)
    _times: list[float] | None = dataclass_field(default=None, init=False)
    _index: int = dataclass_field(default=0, init=False)
    _clock: float = dataclass_field(default=0.0, init=False)

    def __post_init__(self) -> None:
        self.offset = _duration_seconds(self.offset)
        self._load()


@dataclass
class ReplayCsv(_Replay):
    kind: ClassVar[str] = "csv"
    path: str
    field: str
    loop: bool = False
    timestamp: str | None = None
    interpolation: str = "step"
    speed: float = 1.0
    offset: float = 0.0
    current: Any = dataclass_field(default=None)
    _values: list[Any] = dataclass_field(default_factory=list, init=False)
    _times: list[float] | None = dataclass_field(default=None, init=False)
    _index: int = dataclass_field(default=0, init=False)
    _clock: float = dataclass_field(default=0.0, init=False)

    def __post_init__(self) -> None:
        self.offset = _duration_seconds(self.offset)
        self._load()

    def _extract(self, payload: dict[str, Any]) -> Any:
        return payload.get(self.field)


def _duration_seconds(value: Any) -> float:
    if isinstance(value, bool):
        raise TypeError("duration cannot be a boolean")
    if isinstance(value, int | float):
        return float(value)
    if not isinstance(value, str):
        raise TypeError("duration must be numeric or a string such as '500ms', '1s', '2m', or '1h'")

    text = value.strip().lower()
    for suffix, multiplier in (("ms", 0.001), ("s", 1.0), ("m", 60.0), ("h", 3600.0)):
        if text.endswith(suffix):
            return float(text[: -len(suffix)].strip()) * multiplier
    return float(text)


def _positive_duration(value: Any) -> float:
    seconds = _duration_seconds(value)
    if seconds <= 0:
        raise ValueError("duration must be greater than 0")
    return seconds


def _bool_value(value: Any) -> bool:
    if isinstance(value, str):
        return value.lower() in {"1", "true", "yes", "on"}
    return bool(value)


def _coerce_scalar(value: str) -> Any:
    if value.lower() == "true":
        return True
    if value.lower() == "false":
        return False
    try:
        return int(value)
    except ValueError:
        pass
    try:
        return float(value)
    except ValueError:
        return value


def is_derived(generator: Any) -> bool:
    """A formula or a block: it reads other fields, so it runs after the plain generators of the tick."""
    return bool(getattr(generator, "derived", False))


_BUILTIN_GENERATORS: dict[str, type[Any]] = {
    "random_walk": RandomWalk,
    "target_walk": TargetWalk,
    "counter": Counter,
    "sine_wave": SineWave,
    "sawtooth": Sawtooth,
    "square_wave": SquareWave,
    "noise": Noise,
    "boolean_flap": BooleanFlap,
    "spike": Spike,
    "dropout": Dropout,
    "schedule": Schedule,
    "state_machine": StateMachine,
    "constant": Constant,
    "formula": Formula,
    "replay_csv": ReplayCsv,
    "replay_jsonl": ReplayJsonl,
}


def register_generator(name: str, generator_type: type[Any], *, replace: bool = True) -> None:
    default_registry().register_generator(name, generator_type, replace=replace)


def generator_names() -> set[str]:
    return set(default_registry().generator_types)


def build_generator(raw: dict[str, Any]) -> Generator:
    cfg = dict(raw)
    gen_key = cfg.pop("generator")
    cfg.pop("type", None)
    initial = cfg.pop("initial", None)
    explicit_target = "target" in cfg

    cls = default_registry().generator_types[gen_key]
    valid_fields = _constructor_field_names(cls)
    kwargs = {k: v for k, v in cfg.items() if k in valid_fields}

    instance = cls(**kwargs)
    if not isinstance(instance, Generator):
        raise TypeError(f"Generator '{gen_key}' does not implement protocol")
    typed_instance = instance

    if initial is not None:
        # seed any separate target too so initial telemetry does not snap back
        # to a default target on the first tick.
        typed_instance.current = initial
        if hasattr(typed_instance, "target") and not explicit_target:
            setattr(typed_instance, "target", initial)

    return typed_instance


def generator_parameters(cls: type[Any]) -> tuple[set[str], set[str]]:
    """The (required, optional) constructor parameters of a generator type."""
    required: set[str] = set()
    optional: set[str] = set()
    if is_dataclass(cls):
        for item in fields(cls):
            if not item.init or item.name.startswith("_"):
                continue
            has_default = item.default is not MISSING or item.default_factory is not MISSING
            (optional if has_default else required).add(item.name)
        return required, optional
    for name, parameter in signature(cls).parameters.items():
        if name == "self" or parameter.kind not in {Parameter.POSITIONAL_OR_KEYWORD, Parameter.KEYWORD_ONLY}:
            continue
        (required if parameter.default is Parameter.empty else optional).add(name)
    return required, optional


def _constructor_field_names(cls: type[Any]) -> set[str]:
    if is_dataclass(cls):
        return {item.name for item in fields(cls) if item.init}

    return {
        name
        for name, parameter in signature(cls).parameters.items()
        if name != "self"
        and parameter.kind
        in {
            Parameter.POSITIONAL_OR_KEYWORD,
            Parameter.KEYWORD_ONLY,
        }
    }


_BUILTIN_GENERATORS.update(BLOCKS)

for _generator_name, _generator_type in _BUILTIN_GENERATORS.items():
    register_generator(_generator_name, _generator_type)
