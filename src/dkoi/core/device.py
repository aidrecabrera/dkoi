import math
import re
import time
from typing import Any
from faker import Faker
from dkoi.core.schema import AlarmConfig, DeviceConfig
import random

from dkoi.core.formula import formula_order, formula_state_references
from dkoi.core.generators import (
    Constant,
    Formula,
    Generator,
    build_generator,
    is_derived,
    signal_seed,
)

_NUMERIC_TYPES = {"float", "double", "number", "int", "integer"}
_ALARM_CONDITION_RE = re.compile(r"^\s*(?P<field>[A-Za-z_][\w]*)\s*(?P<op>>=|<=|==|!=|>|<)\s*(?P<value>.+?)\s*$")


_FAKER: list[Faker] = []


def _shared_faker() -> Faker:
    if not _FAKER:
        _FAKER.append(Faker())
    return _FAKER[0]


class _AlarmTimer:
    def __init__(self) -> None:
        self.seconds: float | None = None
        self.normal = False  # an active alarm whose condition has cleared, waiting for an ack if latched

    def holds(self, dt: float, delay: float | None) -> bool:
        """Count one more evaluation in which the condition held; True once it has held for delay."""
        self.seconds = 0.0 if self.seconds is None else self.seconds + dt
        return self.seconds + 1e-9 >= (delay or 0.0)

    def reset(self) -> None:
        self.seconds = None


class Device:
    def __init__(self, config: DeviceConfig, seed: int | None = None, rng: str = "streams") -> None:
        self.config = config
        self.id = config.device
        self.interval = config.interval
        self.kind = config.kind
        self.site = config.site
        self.area = config.area
        self.line = config.line
        self.tags = config.tags
        self.telemetry = config.telemetry
        self.alarms = config.alarms
        self.alarm_state: dict[str, dict[str, Any]] = {}
        self.alarm_events: list[dict[str, Any]] = []
        self._alarm_timers: dict[str, _AlarmTimer] = {}
        self.controls = config.controls
        self.metadata: dict[str, Any] = {}
        self.seed_metadata(seed)
        self.telemetry_generators: dict[str, Generator] = {}
        self.state: dict[str, Any] = {}
        self.control_values: dict[str, Any] = {}
        self.last_tick_time: float = time.time()

        for name, gen_cfg in config.telemetry.items():
            gen = build_generator(gen_cfg.model_dump())
            self.telemetry_generators[name] = gen
            self.state[name] = self._declared(name, gen.current)
        self.formula_order, self.formula_cycles = formula_order(self._formula_dependencies())
        # the state of the tick before, for $prev.FIELD; before the first tick, each field's initial value
        self.prev: dict[str, Any] = {name: field.initial for name, field in config.telemetry.items()}
        self.elapsed = 0.0
        self.last_dt = 0.0
        self.seed_streams(seed, rng)
        self._evaluate_formulas()
        self.evaluate_alarms()

    def seed_streams(self, seed: int | None, rng: str = "streams") -> None:
        """Give each generator its own random stream, keyed by the seed, the device id and the field.

        With rng "legacy", every generator draws from the shared stream.
        """
        for name, gen in self.telemetry_generators.items():
            stream = None
            if rng != "legacy":
                stream = random.Random(signal_seed(seed, self.id, name)) if seed is not None else random.Random()
            setattr(gen, "rng", stream)

    def seed_metadata(self, seed: int | None) -> None:
        """Resolve `faker:` metadata values. With a seed, each device gets the same values on every run.

        One Faker instance serves every device, reseeded for each one, which gives the values
        of a new instance with the same seed; building an instance per device took most of the load."""
        uses_faker = any(isinstance(v, str) and v.startswith("faker:") for v in self.config.metadata.values())
        if not uses_faker:
            self.metadata = dict(self.config.metadata)
            return
        fake = _shared_faker()
        fake.seed_instance(f"{seed}:{self.id}" if seed is not None else random.getrandbits(64))
        self.metadata = {
            k: getattr(fake, v.split(":", 1)[1])() if isinstance(v, str) and v.startswith("faker:") else v
            for k, v in self.config.metadata.items()
        }

    def _formula_dependencies(self) -> dict[str, set[str]]:
        derived = [name for name, gen in self.telemetry_generators.items() if is_derived(gen)]
        dependencies = {}
        for name in derived:
            sources = self.telemetry_generators[name].source_values()  # type: ignore[attr-defined]
            fields = {ref.partition(".")[0] for source in sources for ref in formula_state_references(source)}
            dependencies[name] = fields & set(derived)
        return dependencies

    def tick(self, time_step: float, elapsed: float | None = None) -> dict[str, Any]:
        """Advance one tick; elapsed is the simulated time at its end, which formulas read as t."""
        self.last_tick_time = time.time()
        self.prev = dict(self.state)
        self.last_dt = time_step
        self.elapsed = elapsed if elapsed is not None else self.elapsed + time_step
        for name, gen in self.telemetry_generators.items():
            if is_derived(gen):
                continue
            self.state[name] = self._declared(name, gen.tick(time_step))
        self._evaluate_formulas(stepping=True)
        self.evaluate_alarms(time_step)
        return self.state

    def _declared(self, name: str, value: Any) -> Any:
        """The value as its declared type, and a gap as its on_missing policy says."""
        if value is None:
            if self.telemetry[name].on_missing == "hold":
                return self.state.get(name)
            return None
        return coerce_declared(self.telemetry[name].type, value)

    def published_state(self) -> dict[str, Any]:
        """The state as the transports publish it: an on_missing omit field leaves out its gaps."""
        return {
            name: value
            for name, value in self.state.items()
            if value is not None or self.telemetry[name].on_missing != "omit"
        }

    def apply_control(self, name: str, value: Any) -> None:
        ctrl = self.controls.get(name)
        if not ctrl:
            raise ValueError(f"Unknown control '{name}'")

        if ctrl.allowed is not None and str(value) not in ctrl.allowed:
            raise ValueError(f"Invalid value '{value}' for control '{name}'")
        if ctrl.type.lower() in _NUMERIC_TYPES or ctrl.min is not None or ctrl.max is not None:
            number = _finite_number(name, value)  # errors quote the value as the client sent it
            if ctrl.min is not None and number < ctrl.min:
                raise ValueError(f"Value '{value}' is below minimum for control '{name}'")
            if ctrl.max is not None and number > ctrl.max:
                raise ValueError(f"Value '{value}' is above maximum for control '{name}'")
            if not isinstance(value, int | float):
                value = number  # text such as "42"; an int stays exact, as a 64-bit register value needs

        if ctrl.effects:
            for target, effect_value in ctrl.effects.items():
                self.apply_target(target, self._resolve_effect_value(effect_value, value))
            self.control_values[name] = value
            return

        if not ctrl.targets:
            raise ValueError(f"Control '{name}' has no target or effects")

        self.apply_target(ctrl.targets, value)
        self.control_values[name] = value

    def control_value(self, name: str) -> Any:
        """The current setpoint of a control: the value of the attribute it writes, as a client reads it back.

        A control with effects reads the target of its `$value` effect, or else the last value written.
        """
        ctrl = self.controls[name]
        if ctrl.targets:
            return self.read_target(ctrl.targets)
        for target, effect_value in (ctrl.effects or {}).items():
            if effect_value == "$value":
                return self.read_target(target)
        return self.control_values.get(name)

    def read_target(self, target: str) -> Any:
        field, _, attr = target.partition(".")
        gen = self.telemetry_generators.get(field)
        if gen is None:
            return None
        if attr in ("", "current") or isinstance(gen, Constant | Formula):
            return self.state.get(field)
        return getattr(gen, attr, None)

    def apply_target(self, target: str, value: Any) -> None:
        field, _, attr = target.partition(".")
        gen = self.telemetry_generators.get(field)
        if not gen:
            raise ValueError(f"Unknown telemetry field '{field}'")
        gen.mutate(attr or "current", value)
        self.state[field] = self._declared(field, gen.current)
        if not isinstance(gen, Formula):
            self._evaluate_formulas()
        self.evaluate_alarms()

    def _evaluate_formulas(self, stepping: bool = False) -> None:
        """Evaluate formulas and blocks in dependency order, so each one sees this tick's inputs.

        A block advances only when stepping, once per tick; a formula is re-evaluated after every write."""
        for name in self.formula_order:
            gen: Any = self.telemetry_generators[name]
            dt = self.last_dt if stepping or isinstance(gen, Formula) else 0.0
            self.state[name] = self._declared(name, gen.evaluate(self.state, self.prev, self.elapsed, dt))

    @staticmethod
    def _resolve_effect_value(effect_value: Any, control_value: Any) -> Any:
        return control_value if effect_value == "$value" else effect_value

    def evaluate_alarms(self, dt: float = 0.0) -> dict[str, dict[str, Any]]:
        """Update each alarm. dt is the simulated time since the last evaluation: the on and off delays
        count it, so a write between ticks changes an alarm only when it has no delay."""
        state = {}
        for name, alarm in self.alarms.items():
            timer = self._alarm_timers.setdefault(name, _AlarmTimer())
            previous = self.alarm_state.get(name, {})
            active = bool(previous.get("active", False))
            acked = bool(previous.get("acked", False))
            if not active:
                if self._evaluate_alarm_condition(alarm.condition) and timer.holds(dt, alarm.on_delay):
                    active, acked, timer.normal = True, False, False
                    timer.reset()
                    self._alarm_event(name, "raised")
                elif not self._evaluate_alarm_condition(alarm.condition):
                    timer.reset()
            else:
                if timer.normal and not self._alarm_clears(alarm):
                    timer.normal = False
                if not timer.normal:
                    if self._alarm_clears(alarm) and timer.holds(dt, alarm.off_delay):
                        timer.normal = True
                    elif not self._alarm_clears(alarm):
                        timer.reset()
                if timer.normal and (not alarm.latch or acked):
                    active = False
                    timer.reset()
                    self._alarm_event(name, "cleared")
            entry: dict[str, Any] = {"active": active, "severity": alarm.severity, "condition": alarm.condition}
            entry["acked"] = acked
            if alarm.priority is not None:
                entry["priority"] = alarm.priority
            state[name] = entry
        self.alarm_state = state
        return self.alarm_state

    def ack_alarm(self, name: str) -> dict[str, Any]:
        """Acknowledge an alarm. A latched alarm whose condition has cleared clears now."""
        if name not in self.alarms:
            raise KeyError(name)
        entry = self.alarm_state[name]
        if not entry["acked"]:
            entry["acked"] = True
            self._alarm_event(name, "acked")
        self.evaluate_alarms()
        return self.alarm_state[name]

    def pop_alarm_events(self) -> list[dict[str, Any]]:
        events, self.alarm_events = self.alarm_events, []
        return events

    def _alarm_event(self, name: str, kind: str) -> None:
        alarm = self.alarms[name]
        event: dict[str, Any] = {"device": self.id, "alarm": name, "event": kind, "severity": alarm.severity}
        if alarm.priority is not None:
            event["priority"] = alarm.priority
        self.alarm_events.append(event)

    def _alarm_clears(self, alarm: AlarmConfig) -> bool:
        match = _ALARM_CONDITION_RE.match(alarm.condition)
        if not match or not alarm.deadband or match.group("op") in ("==", "!="):
            return not self._evaluate_alarm_condition(alarm.condition)
        try:
            limit = float(_parse_alarm_literal(match.group("value")))
            actual = float(self.state.get(match.group("field")))  # type: ignore[arg-type]
        except (TypeError, ValueError):
            return True
        if math.isnan(actual):
            return True
        if match.group("op") in (">", ">="):
            return actual < limit - alarm.deadband
        return actual > limit + alarm.deadband

    def _evaluate_alarm_condition(self, condition: str) -> bool:
        match = _ALARM_CONDITION_RE.match(condition)
        if not match:
            raise ValueError(f"Unsupported alarm condition '{condition}'")
        field = match.group("field")
        if field not in self.state:
            raise ValueError(f"Unknown telemetry field '{field}' in alarm condition")
        expected = _parse_alarm_literal(match.group("value"))
        actual = self.state[field]
        operator = match.group("op")

        if operator == "==":
            return bool(actual == expected)
        if operator == "!=":
            return bool(actual != expected)

        try:
            expected_number = float(expected)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Alarm condition '{condition}' requires numeric operands") from exc
        try:
            actual_number = float(actual)
        except (TypeError, ValueError):
            return False
        if math.isnan(actual_number):
            return False

        if operator == ">":
            return actual_number > expected_number
        if operator == ">=":
            return actual_number >= expected_number
        if operator == "<":
            return actual_number < expected_number
        if operator == "<=":
            return actual_number <= expected_number
        raise ValueError(f"Unsupported alarm operator '{operator}'")


def coerce_declared(declared: str, value: Any) -> Any:
    """Convert a generator value to the declared field type where the conversion is lossless or a rounding.

    An int field rounds half away from zero; a bool field takes 0 and 1 and the text true/false/on/off;
    a string field takes the text of any value. A value that does not convert is left as it is, and
    `dkoi test-adapters --runtime` reports it.
    """
    kind = declared.lower()
    if kind in {"int", "integer"} and isinstance(value, float) and not isinstance(value, bool):
        if math.isfinite(value):
            return int(math.copysign(math.floor(abs(value) + 0.5), value))
        return value
    if kind in {"bool", "boolean"} and not isinstance(value, bool):
        if isinstance(value, int | float) and value in (0, 1):
            return bool(value)
        if isinstance(value, str) and value.lower() in {"true", "false", "on", "off"}:
            return value.lower() in {"true", "on"}
        return value
    if kind in {"str", "string", "enum"} and not isinstance(value, str):
        return str(value)
    return value


def _finite_number(control: str, value: Any) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"Value '{value}' for control '{control}' must be a number") from None
    if isinstance(value, bool) or not math.isfinite(number):
        raise ValueError(f"Value '{value}' for control '{control}' must be a finite number")
    return number


def _parse_alarm_literal(raw: str) -> Any:
    value = raw.strip()
    if (value.startswith('"') and value.endswith('"')) or (value.startswith("'") and value.endswith("'")):
        return value[1:-1]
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
