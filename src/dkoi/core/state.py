import copy
import dataclasses
import random
from collections import deque
from typing import Any

from dkoi.core.engine import (
    ActiveFault,
    Engine,
    ScenarioAssertionResult,
    ScenarioRampEffect,
    ScenarioSpikeEffect,
    _DeviceSnapshot,
    _EngineSnapshot,
)

STATE_SCHEMA = "dkoi.state/v1"


def _encode(value: Any) -> Any:
    if value is None or isinstance(value, bool | int | float | str):
        return value
    if isinstance(value, random.Random):
        version, internal, gauss = value.getstate()
        return {"__random__": [version, list(internal), gauss]}
    if isinstance(value, deque):
        return {"__deque__": [_encode(item) for item in value], "maxlen": value.maxlen}
    if isinstance(value, tuple):
        return {"__tuple__": [_encode(item) for item in value]}
    if isinstance(value, list):
        return [_encode(item) for item in value]
    if isinstance(value, set | frozenset):
        return {"__set__": sorted((_encode(item) for item in value), key=repr)}
    if isinstance(value, dict):
        return {"__dict__": [[_encode(key), _encode(item)] for key, item in value.items()]}
    if hasattr(value, "__dict__"):
        return {"__object__": {name: _encode(item) for name, item in vars(value).items() if not callable(item)}}
    raise TypeError(f"cannot save a {type(value).__name__}")


def _decode(value: Any, current: Any = None) -> Any:
    if not isinstance(value, dict):
        return [_decode(item) for item in value] if isinstance(value, list) else value
    if "__random__" in value:
        version, internal, gauss = value["__random__"]
        stream = current if isinstance(current, random.Random) else random.Random()
        stream.setstate((version, tuple(internal), gauss))
        return stream
    if "__deque__" in value:
        return deque((_decode(item) for item in value["__deque__"]), maxlen=value["maxlen"])
    if "__tuple__" in value:
        return tuple(_decode(item) for item in value["__tuple__"])
    if "__set__" in value:
        return {_decode(item) for item in value["__set__"]}
    if "__dict__" in value:
        existing = current if isinstance(current, dict) else {}
        return {_decode(key): _decode(item, existing.get(_decode(key))) for key, item in value["__dict__"]}
    if "__object__" in value:
        if current is None or not hasattr(current, "__dict__"):
            raise ValueError("the saved state does not fit the loaded files")
        fields = vars(current)
        for name, item in value["__object__"].items():
            if name not in fields:
                raise ValueError(f"the saved state has an unknown field '{name}'")
            setattr(current, name, _decode(item, fields[name]))
        return current
    raise ValueError("unknown value in the saved state")


_DEVICE_FIELDS = (
    "state",
    "prev",
    "elapsed",
    "last_dt",
    "control_values",
    "alarm_state",
    "alarm_events",
    "_alarm_timers",
)
_ENGINE_FIELDS = (
    "tick_count",
    "_clock",
    "_random_state",
    "_last_published",
    "_dropout_until",
    "_dropout_modbus",
    "_scenario_start_tick",
    "_applied_scenario_steps",
    "_evaluated_scenario_assertions",
    "_alarm_fired",
    "paused",
)


def save_state(engine: Engine) -> dict[str, Any]:
    devices = {}
    for device_id, device in engine.devices.items():
        saved = {name: _encode(getattr(device, name)) for name in _DEVICE_FIELDS}
        saved["generators"] = {name: _encode(gen) for name, gen in device.telemetry_generators.items()}
        devices[device_id] = saved
    scenario = engine.active_scenario.name if engine.active_scenario else None
    return {
        "schema": STATE_SCHEMA,
        "devices": devices,
        "engine": {name: _encode(getattr(engine, name)) for name in _ENGINE_FIELDS},
        "scenario": scenario,
        "results": [dataclasses.asdict(result) for result in engine.scenario_assertion_results],
        "ramps": [dataclasses.asdict(ramp) for ramp in engine._active_ramps],
        "spikes": [dataclasses.asdict(spike) for spike in engine._active_spikes],
        "faults": [
            {
                "config": fault.config.model_dump(),
                "start": fault.start,
                "end": fault.end,
                "held": fault.held,
                "rng": _encode(fault.rng),
            }
            for fault in engine.faults
        ],
        "snapshot": _save_snapshot(engine._scenario_snapshot),
    }


def _save_snapshot(snapshot: _EngineSnapshot | None) -> dict[str, Any] | None:
    """The device values a scenario reset puts back, or None when no scenario has started."""
    if snapshot is None:
        return None
    devices = {}
    for device_id, saved in snapshot.devices.items():
        devices[device_id] = {
            "generators": {name: _encode(gen) for name, gen in saved.generators.items()},
            "state": _encode(saved.state),
            "alarm_state": _encode(saved.alarm_state),
            "control_values": _encode(saved.control_values),
            "alarm_timers": _encode(saved.alarm_timers),
        }
    return {"devices": devices, "random_state": _encode(snapshot.random_state)}


def _load_snapshot(engine: Engine, saved: dict[str, Any] | None) -> _EngineSnapshot | None:
    if saved is None:
        return None
    devices = {}
    for device_id, item in saved["devices"].items():
        device = engine.devices[device_id]
        generators = copy.deepcopy(device.telemetry_generators)
        for name, gen_state in item["generators"].items():
            _decode(gen_state, generators[name])
        devices[device_id] = _DeviceSnapshot(
            generators=generators,
            state=_decode(item["state"], copy.deepcopy(device.state)),
            alarm_state=_decode(item["alarm_state"], copy.deepcopy(device.alarm_state)),
            control_values=_decode(item["control_values"], copy.deepcopy(device.control_values)),
            alarm_timers=_decode(item["alarm_timers"], copy.deepcopy(device._alarm_timers)),
        )
    return _EngineSnapshot(devices=devices, random_state=_decode(saved["random_state"]))


def load_state(engine: Engine, state: dict[str, Any]) -> None:
    """Restore a saved state into an engine loaded from the same files.

    All or nothing: when the state does not fit, the engine keeps what it had before.
    """
    backup = save_state(engine)
    traces = (engine.scenario_traces, list(engine._trace_history), engine._trace_open)
    try:
        _apply_state(engine, state)
    except Exception:
        _apply_state(engine, backup)
        engine.scenario_traces, engine._trace_open = traces[0], traces[2]
        engine._trace_history.extend(traces[1])
        raise


def _apply_state(engine: Engine, state: dict[str, Any]) -> None:
    from dkoi.core.schema import ScenarioFaultConfig

    if state.get("schema") != STATE_SCHEMA:
        raise ValueError(f"not a {STATE_SCHEMA} document")
    if set(state["devices"]) != set(engine.devices):
        raise ValueError("the saved devices differ from the loaded files")
    if state["scenario"] is not None:
        if state["scenario"] not in engine.scenarios:
            raise ValueError(f"the saved scenario '{state['scenario']}' is not in the loaded files")
        engine.active_scenario = engine.scenarios[state["scenario"]]
    else:
        engine.active_scenario = None
    for device_id, saved in state["devices"].items():
        device = engine.devices[device_id]
        for name in _DEVICE_FIELDS:
            setattr(device, name, _decode(saved[name], getattr(device, name)))
        for name, gen_state in saved["generators"].items():
            _decode(gen_state, device.telemetry_generators[name])
    for name in _ENGINE_FIELDS:
        if name in state["engine"]:
            setattr(engine, name, _decode(state["engine"][name], getattr(engine, name)))
    engine.scenario_assertion_results = [ScenarioAssertionResult(**item) for item in state["results"]]
    engine._active_ramps = [ScenarioRampEffect(**item) for item in state["ramps"]]
    engine._active_spikes = [ScenarioSpikeEffect(**item) for item in state["spikes"]]
    engine.faults = [
        ActiveFault(
            ScenarioFaultConfig(**item["config"]), item["start"], item["end"], item["held"], _decode(item["rng"])
        )
        for item in state["faults"]
    ]
    # An older state file has no snapshot. A reset then keeps the current values.
    engine._scenario_snapshot = _load_snapshot(engine, state.get("snapshot"))
    # Traces belong to the run that the load replaces.
    engine.scenario_traces = {}
    engine._trace_history.clear()
    engine._trace_open = {}
