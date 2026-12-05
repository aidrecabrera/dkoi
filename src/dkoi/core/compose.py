import copy
import re
from typing import Any

from dkoi.core.schema import parse_duration_seconds

_PLACEHOLDER = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


def _substitute(value: Any, params: dict[str, Any], scenario: str) -> Any:
    if isinstance(value, str):
        whole = _PLACEHOLDER.fullmatch(value)
        if whole:
            return _lookup(whole.group(1), params, scenario)
        return _PLACEHOLDER.sub(lambda match: str(_lookup(match.group(1), params, scenario)), value)
    if isinstance(value, list):
        return [_substitute(item, params, scenario) for item in value]
    if isinstance(value, dict):
        return {_substitute(key, params, scenario): _substitute(item, params, scenario) for key, item in value.items()}
    return value


def _lookup(name: str, params: dict[str, Any], scenario: str) -> Any:
    if name not in params:
        raise ValueError(f"scenario '{scenario}' uses ${{{name}}}, which is not in its params")
    return params[name]


def _shift(value: Any, offset: float) -> Any:
    return parse_duration_seconds(value) + offset if offset else value


def expand_scenario(raw: dict[str, Any], library: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """The scenario with its includes copied in and its parameters filled, as the scenario model reads it.

    library maps each scenario name of the folder to its YAML mapping."""
    if not raw.get("include") and not raw.get("params"):
        return raw
    return _expand(raw, library, {}, ())


def _expand(
    raw: dict[str, Any], library: dict[str, dict[str, Any]], overrides: dict[str, Any], stack: tuple[str, ...]
) -> dict[str, Any]:
    name = str(raw.get("name"))
    if name in stack:
        raise ValueError(f"scenario includes form a cycle: {' -> '.join((*stack, name))}")
    declared = raw.get("params") or {}
    if not isinstance(declared, dict):
        raise ValueError(f"params of scenario '{name}' is a map of names to default values")
    unknown = sorted(set(overrides) - set(declared))
    if unknown:
        raise ValueError(f"scenario '{name}' has no parameter '{unknown[0]}'")
    params = {**declared, **overrides}
    out = copy.deepcopy(raw)
    timeline: list[Any] = []
    assertions: list[Any] = []
    for entry in _substitute(raw.get("include") or [], params, name):
        if isinstance(entry, str):
            entry = {"scenario": entry}
        if not isinstance(entry, dict) or not isinstance(entry.get("scenario"), str):
            raise ValueError(f"an include of scenario '{name}' names a scenario: include: [{{scenario: NAME}}]")
        extra = sorted(set(entry) - {"scenario", "at", "params", "as"})
        if extra:
            raise ValueError(f"an include has no key '{extra[0]}'; it takes scenario, at, params and as")
        target = library.get(entry["scenario"])
        if target is None:
            raise ValueError(f"scenario '{name}' includes '{entry['scenario']}', which is not in the folder")
        included = _expand(target, library, dict(entry.get("params") or {}), (*stack, name))
        offset = parse_duration_seconds(entry.get("at", 0))
        prefix = f"{entry['as']}." if entry.get("as") else ""
        for step in included.get("timeline") or []:
            step = dict(step, at=_shift(step["at"], offset))
            if prefix and step.get("name"):
                step["name"] = prefix + step["name"]
            timeline.append(step)
        for assertion in included.get("assertions") or []:
            assertion = dict(assertion)
            if "at" in assertion:
                assertion["at"] = _shift(assertion["at"], offset)
            if "during" in assertion and isinstance(assertion["during"], list):
                assertion["during"] = [_shift(item, offset) for item in assertion["during"]]
            after = assertion.get("after")
            if prefix and isinstance(after, str) and not after.startswith("alarm:"):
                assertion["after"] = prefix + after
            assertions.append(assertion)
        for channel, config in (included.get("observe") or {}).items():
            out.setdefault("observe", {}).setdefault(channel, config)
    out["timeline"] = timeline + _substitute(raw.get("timeline") or [], params, name)
    out["assertions"] = assertions + _substitute(raw.get("assertions") or [], params, name)
    return out
