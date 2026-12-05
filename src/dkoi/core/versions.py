from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from dkoi.core.schema import DeviceConfig, ProjectConfig, ScenarioConfig

# generator parameters are extra keys of a telemetry field, so they carry no field metadata
GENERATOR_PARAMETERS_SINCE = {
    ("state_machine", "rates"): "1.3",
    ("random_walk", "sigma"): "1.3",
    ("target_walk", "jitter"): "1.3",
}
PROFILES_SINCE = {"ci": "1.2"}


@dataclass(frozen=True)
class KeyUse:
    path: Path | None
    key: str
    since: str


def _version(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in text.split("."))


def _walk(model: BaseModel, prefix: str) -> list[tuple[str, str]]:
    found = []
    fields = type(model).model_fields
    for name in sorted(model.model_fields_set):
        info = fields.get(name)
        if info is None:
            continue
        key = f"{prefix}{info.alias or name}"
        extra = info.json_schema_extra
        if isinstance(extra, dict) and isinstance(extra.get("since"), str):
            found.append((key, str(extra["since"])))
        found.extend(_walk_value(getattr(model, name), key))
    return found


def _walk_value(value: Any, key: str) -> list[tuple[str, str]]:
    if isinstance(value, BaseModel):
        return _walk(value, f"{key}.")
    if isinstance(value, dict):
        return [use for name, item in value.items() for use in _walk_value(item, f"{key}.{name}")]
    if isinstance(value, list):
        return [use for index, item in enumerate(value) for use in _walk_value(item, f"{key}.{index}")]
    return []


def key_uses(
    project: ProjectConfig | None,
    devices: list[DeviceConfig],
    scenarios: list[ScenarioConfig],
    paths: dict[int, Path] | None = None,
) -> list[KeyUse]:
    """Every key set in the files that a release after 1.0 added. paths maps id(config) to its file."""
    paths = paths or {}
    uses: list[KeyUse] = []
    configs: list[BaseModel] = [*([project] if project else []), *devices, *scenarios]
    for config in configs:
        path = paths.get(id(config))
        uses += [KeyUse(path, key, since) for key, since in _walk(config, "")]
    for device in devices:
        for name, signal in device.telemetry.items():
            for parameter in signal.model_extra or {}:
                since = GENERATOR_PARAMETERS_SINCE.get((signal.generator, parameter))
                if since:
                    uses.append(KeyUse(paths.get(id(device)), f"telemetry.{name}.{parameter}", since))
    if project and project.profiles.active in PROFILES_SINCE:
        uses.append(KeyUse(paths.get(id(project)), "profiles.active: ci", PROFILES_SINCE[project.profiles.active]))
    return uses


def minimum_version(uses: list[KeyUse]) -> tuple[str, list[KeyUse]]:
    """The newest release among the uses, and the uses that need it; 1.0 when there are none."""
    if not uses:
        return "1.0", []
    newest = max(uses, key=lambda use: _version(use.since)).since
    return newest, [use for use in uses if use.since == newest]


@dataclass(frozen=True)
class Deprecation:
    key: str
    since: str
    replacement: str

    def message(self) -> str:
        return f"deprecated since {self.since}; {self.replacement}. It is removed in 2.0"


_DEVICE_DEPRECATIONS = {
    "relationships": Deprecation("relationships", "1.3", "it has no effect, so remove it"),
    "device": Deprecation("device", "1.6", "use id, which names the device"),
}
_CONTROL_DEPRECATIONS = {
    "event": Deprecation("event", "1.3", "it has no effect; use effects to write a fixed value"),
}


def device_deprecations(device: DeviceConfig) -> list[tuple[str, Deprecation]]:
    found = [
        (key, item)
        for key, item in _DEVICE_DEPRECATIONS.items()
        if (device.sets_device_alias if key == "device" else key in device.model_fields_set)
    ]
    for name, control in sorted(device.controls.items()):
        found += [
            (f"controls.{name}.{key}", item)
            for key, item in _CONTROL_DEPRECATIONS.items()
            if key in control.model_fields_set
        ]
    return found
