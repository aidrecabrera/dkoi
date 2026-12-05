import math
import re
import statistics
from dataclasses import dataclass, field
from typing import Any

_META = {"ts", "seq", "deviceId", "device_id"}
_CORRELATED = 0.5  # lag-1 autocorrelation above which a numeric field is a walk, not noise


@dataclass
class FieldFit:
    name: str
    config: dict[str, Any]
    samples: int
    note: str


@dataclass
class DeviceFit:
    device_id: str
    interval: float
    fields: list[FieldFit] = field(default_factory=list)

    def schema(self) -> dict[str, Any]:
        return {
            "schema": "dkoi.device/v1",
            "id": self.device_id,
            "interval": f"{self.interval:g}s",
            "telemetry": {fit.name: fit.config for fit in self.fields},
        }

    def report(self) -> list[str]:
        lines = [f"device {self.device_id}: interval {self.interval:g}s"]
        lines += [f"  {fit.name}: {fit.note} ({fit.samples} samples)" for fit in self.fields]
        return lines


def device_id_of(topic: str) -> str:
    """The device of a topic: the segment before /telemetry, as dkoi publishes, else the whole topic."""
    parts = topic.split("/")
    if len(parts) >= 2 and parts[-1] == "telemetry":
        return parts[-2]
    return re.sub(r"[^A-Za-z0-9_-]+", "_", topic).strip("_") or "device"


def group_records(records: list[dict[str, Any]]) -> dict[str, list[tuple[float, dict[str, Any]]]]:
    """device -> (time, payload) in time order. The time is the payload's numeric ts, else the receive time."""
    devices: dict[str, list[tuple[float, dict[str, Any]]]] = {}
    for record in records:
        payload = record.get("payload")
        if not isinstance(payload, dict):
            continue
        ts = payload.get("ts")
        when = float(ts) if isinstance(ts, int | float) and not isinstance(ts, bool) else float(record.get("t", 0))
        devices.setdefault(device_id_of(str(record.get("topic", ""))), []).append((when, payload))
    for rows in devices.values():
        rows.sort(key=lambda row: row[0])
    return devices


def _round(value: float) -> float:
    return float(f"{value:.4g}")


def fit_device(device_id: str, rows: list[tuple[float, dict[str, Any]]]) -> DeviceFit:
    gaps = [b[0] - a[0] for a, b in zip(rows, rows[1:], strict=False) if b[0] > a[0]]
    interval = statistics.median(gaps) if gaps else 1.0
    fit = DeviceFit(device_id, _round(interval))
    names = sorted({key for _, payload in rows for key in payload} - _META)
    for name in names:
        series = [(when, payload[name]) for when, payload in rows if payload.get(name) is not None]
        fit.fields.append(_fit_field(name, series))
    return fit


def _fit_field(name: str, series: list[tuple[float, Any]]) -> FieldFit:
    values = [value for _, value in series]
    if len(set(map(repr, values))) <= 1:
        value = values[0] if values else None
        kind = _type_of(value)
        return FieldFit(name, {"type": kind, "generator": "constant", "value": value}, len(values), "constant")
    if all(isinstance(value, bool) for value in values):
        return _fit_flap(name, series)
    if all(isinstance(value, int | float) and not isinstance(value, bool) for value in values):
        return _fit_numeric(name, series)
    return _fit_states(name, [(when, str(value)) for when, value in series])


def _type_of(value: Any) -> str:
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "int"
    if isinstance(value, float):
        return "float"
    return "string"


def _steps(series: list[tuple[float, Any]]) -> list[tuple[float, Any, Any]]:
    """(dt, previous value, value) of each pair of consecutive samples that are apart in time."""
    return [(b[0] - a[0], a[1], b[1]) for a, b in zip(series, series[1:], strict=False) if b[0] > a[0]]


def _fit_numeric(name: str, series: list[tuple[float, Any]]) -> FieldFit:
    values = [float(value) for _, value in series]
    low, high = min(values), max(values)
    mean = statistics.fmean(values)
    deviations = [value - mean for value in values]
    variance = sum(d * d for d in deviations)
    lag1 = sum(a * b for a, b in zip(deviations, deviations[1:], strict=False)) / variance if variance else 0.0
    kind = "int" if all(isinstance(value, int) for _, value in series) else "float"
    if lag1 < _CORRELATED:
        stddev = statistics.pstdev(values)
        config = {"type": kind, "generator": "noise", "mean": _round(mean), "stddev": _round(stddev)}
        note = f"noise, mean {mean:.4g}, stddev {stddev:.4g}, lag-1 autocorrelation {lag1:.2f}"
        return FieldFit(name, config, len(values), note)
    # a step that ends on a bound was clamped: leave it out of the variance
    steps = [(dt, float(a), float(b)) for dt, a, b in _steps(series) if low < float(b) < high]
    sigma = math.sqrt(statistics.fmean([(b - a) ** 2 / dt for dt, a, b in steps])) if steps else 0.0
    config = {
        "type": kind,
        "generator": "random_walk",
        "min": _round(low),
        "max": _round(high),
        "sigma": _round(sigma),
        "current": _round(values[0]),
    }
    note = f"random_walk, sigma {sigma:.4g} per sqrt(s), range {low:.4g} to {high:.4g}"
    return FieldFit(name, config, len(steps), note)


def _fit_flap(name: str, series: list[tuple[float, Any]]) -> FieldFit:
    steps = _steps(series)
    flips = sum(1 for _, a, b in steps if a != b)
    seconds = sum(dt for dt, _, _ in steps)
    probability = flips / seconds if seconds else 0.0
    config = {"type": "bool", "generator": "boolean_flap", "probability": _round(probability), "current": series[0][1]}
    return FieldFit(name, config, len(steps), f"boolean_flap, {probability:.4g} flips per second")


def _fit_states(name: str, series: list[tuple[float, str]]) -> FieldFit:
    states = list(dict.fromkeys(value for _, value in series))
    held: dict[str, list[float]] = {state: [] for state in states}
    moves: dict[str, dict[str, int]] = {state: {} for state in states}
    for dt, a, b in _steps(series):
        held[a].append(dt)
        if a != b:
            moves[a][b] = moves[a].get(b, 0) + 1
    rates: dict[str, dict[str, float]] = {}
    for state in states:
        steps, left = len(held[state]), sum(moves[state].values())
        if not steps or not left:
            continue
        dt = statistics.fmean(held[state])
        # P(leave in dt) = 1 - exp(-total * dt), so total = -ln(1 - left / steps) / dt
        total = -math.log(1 - left / steps) / dt if left < steps else left / (steps * dt)
        rates[state] = {target: _round(total * count / left) for target, count in sorted(moves[state].items())}
    config = {"type": "string", "generator": "state_machine", "states": states, "rates": rates, "initial": series[0][1]}
    changes = sum(sum(targets.values()) for targets in moves.values())
    return FieldFit(name, config, len(series), f"state_machine, {len(states)} states, {changes} transitions")
