from copy import deepcopy
from typing import Any


PROFILE_DEFAULTS: dict[str, dict[str, Any]] = {
    "personal": {
        "transports": {
            "rest": {"enabled": True},
            "websocket": {"enabled": True},
            "mqtt": {"enabled": False, "format": "json"},
        },
        "docs": {"openapi": True, "asyncapi": False},
        "observability": {"metrics": False, "logs": "text"},
    },
    "demo": {
        "transports": {
            "rest": {"enabled": True},
            "websocket": {"enabled": True},
            "mqtt": {"enabled": False, "format": "json"},
        },
        "docs": {"openapi": True, "asyncapi": True},
        "observability": {"metrics": True, "logs": "pretty"},
    },
    "qa": {
        "runtime": {"clock": "manual", "seed": 1},
        "transports": {
            "rest": {"enabled": True},
            "websocket": {"enabled": True},
            "mqtt": {"enabled": False, "format": "json"},
        },
        "docs": {"openapi": True, "asyncapi": True},
        "observability": {"metrics": True, "logs": "json"},
    },
    "industrial": {
        "transports": {
            "rest": {"enabled": True},
            "websocket": {"enabled": True},
            "mqtt": {
                "enabled": True,
                "qos": 1,
                "format": "json",
                "telemetry_topic": "{prefix}/{site}/{line}/{device}/telemetry",
            },
            "opcua": {"enabled": True},
            "modbus": {"enabled": True},
        },
        "docs": {"openapi": True, "asyncapi": True},
        "observability": {"metrics": True, "logs": "json"},
    },
    "load-test": {
        "runtime": {"clock": "realtime"},  # a manual clock produces no load
        "transports": {
            "rest": {"enabled": True},
            "websocket": {"enabled": False},
            "mqtt": {"enabled": False, "format": "json"},
        },
        "docs": {"openapi": True, "asyncapi": True},
        "observability": {"metrics": True, "logs": "json"},
    },
    # a server in a CI job must fail when its broker is missing, not run silently
    "ci": {
        "runtime": {"clock": "realtime", "seed": 1, "fail_fast": True},
        "transports": {
            "rest": {"enabled": True},
            "websocket": {"enabled": True},
            "mqtt": {"enabled": False, "format": "json"},
        },
        "docs": {"openapi": True, "asyncapi": True},
        "observability": {"metrics": True, "logs": "json"},
    },
    "replay": {
        "runtime": {"clock": "manual"},
        "transports": {
            "rest": {"enabled": True},
            "websocket": {"enabled": True},
            "mqtt": {"enabled": False, "format": "json"},
            "file": {"enabled": True, "path": "dkoi-replay.jsonl", "include_metadata": True},
        },
        "docs": {"openapi": True, "asyncapi": True},
        "observability": {"metrics": True, "logs": "json"},
    },
    "edge": {
        "transports": {
            "rest": {"enabled": True},
            "websocket": {"enabled": True},
            "mqtt": {"enabled": True, "qos": 1, "format": "json"},
        },
        "docs": {"openapi": True, "asyncapi": True},
        "observability": {"metrics": True, "logs": "json"},
    },
}


def profile_names() -> list[str]:
    return sorted(PROFILE_DEFAULTS)


def apply_profile_defaults(raw: dict[str, Any]) -> dict[str, Any]:
    active = _active_profile(raw)
    defaults = PROFILE_DEFAULTS.get(active)
    if defaults is None:
        raise ValueError(f"unknown profile '{active}'")

    merged = _deep_merge(defaults, raw)
    profiles = merged.setdefault("profiles", {})
    if isinstance(profiles, dict):
        profiles["active"] = active
    return merged


def _active_profile(raw: dict[str, Any]) -> str:
    profiles = raw.get("profiles")
    if isinstance(profiles, dict):
        active = profiles.get("active")
        if isinstance(active, str):
            return active
    return "personal"


def _deep_merge(base: dict[str, Any], overlay: dict[str, Any]) -> dict[str, Any]:
    result = deepcopy(base)
    for key, value in overlay.items():
        existing = result.get(key)
        if isinstance(existing, dict) and isinstance(value, dict):
            result[key] = _deep_merge(existing, value)
        else:
            result[key] = deepcopy(value)
    return result
