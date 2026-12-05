from collections.abc import Iterable
from dataclasses import dataclass
from importlib.metadata import entry_points as metadata_entry_points
import logging
import re
from typing import Any, Literal, Protocol, runtime_checkable

PluginKind = Literal[
    "generator",
    "transport",
    "codec",
    "scenario_action",
    "exporter",
    "validator",
    "profile",
    "example_pack",
    "storage_backend",
]

ENTRY_POINT_GROUP = "dkoi.plugins"
# the plugin API version. A plugin may set api_version; one newer than this is skipped.
DKOI_PLUGIN_API = 1
WIRED_KINDS: tuple[str, ...] = ("generator", "transport", "codec", "scenario_action", "exporter")
_UNWIRED_KINDS = ("validator", "profile", "example_pack", "storage_backend")
logger = logging.getLogger("dkoi.plugins")
_PLUGIN_NAME_RE = re.compile(r"^[a-zA-Z][\w.-]*$")


class PluginEntryPoint(Protocol):
    name: str

    def load(self) -> object: ...


@runtime_checkable
class DkoiPlugin(Protocol):
    name: str

    def register(self, registry: "PluginRegistry") -> None: ...


@dataclass(frozen=True)
class PluginRegistration:
    kind: PluginKind
    name: str
    target: object


class PluginRegistry:
    def __init__(self) -> None:
        self._catalog: dict[PluginKind, dict[str, object]] = {
            "generator": {},
            "transport": {},
            "codec": {},
            "scenario_action": {},
            "exporter": {},
            "validator": {},
            "profile": {},
            "example_pack": {},
            "storage_backend": {},
        }
        self.warnings: list[str] = []

    @property
    def generator_types(self) -> dict[str, type[Any]]:
        return {name: target for name, target in self._catalog["generator"].items() if isinstance(target, type)}

    def register_generator(self, name: str, generator_type: type[Any], *, replace: bool = True) -> None:
        self.register("generator", name, generator_type, replace=replace)

    def register_transport(self, name: str, target: object, *, replace: bool = True) -> None:
        self.register("transport", name, target, replace=replace)

    def register_codec(self, name: str, target: object, *, replace: bool = True) -> None:
        self.register("codec", name, target, replace=replace)

    def register_scenario_action(self, name: str, target: object, *, replace: bool = True) -> None:
        self.register("scenario_action", name, target, replace=replace)

    def register_exporter(self, name: str, target: object, *, replace: bool = True) -> None:
        self.register("exporter", name, target, replace=replace)

    def register_validator(self, name: str, target: object, *, replace: bool = True) -> None:
        self.register("validator", name, target, replace=replace)

    def register_profile(self, name: str, target: object, *, replace: bool = True) -> None:
        self.register("profile", name, target, replace=replace)

    def register_example_pack(self, name: str, target: object, *, replace: bool = True) -> None:
        self.register("example_pack", name, target, replace=replace)

    def register_storage_backend(self, name: str, target: object, *, replace: bool = True) -> None:
        self.register("storage_backend", name, target, replace=replace)

    def register(self, kind: PluginKind, name: str, target: object, *, replace: bool = True) -> None:
        _validate_plugin_name(name)
        if kind in _UNWIRED_KINDS:
            message = f"the {kind} plugin '{name}' has no effect: dkoi does not use {kind} plugins"
            self.warnings.append(message)
            logger.warning(message)
        registrations = self._catalog[kind]
        if not replace and name in registrations:
            raise ValueError(f"{kind} plugin '{name}' is already registered")
        registrations[name] = target

    def names(self, kind: PluginKind) -> list[str]:
        return sorted(self._catalog[kind])

    def registrations(self, kind: PluginKind | None = None) -> list[PluginRegistration]:
        kinds = [kind] if kind else plugin_kinds()
        return [
            PluginRegistration(kind=item_kind, name=name, target=target)
            for item_kind in kinds
            for name, target in sorted(self._catalog[item_kind].items())
        ]


_DEFAULT_REGISTRY = PluginRegistry()


def default_registry() -> PluginRegistry:
    return _DEFAULT_REGISTRY


def plugin_kinds() -> list[PluginKind]:
    return [
        "generator",
        "transport",
        "codec",
        "scenario_action",
        "exporter",
        "validator",
        "profile",
        "example_pack",
        "storage_backend",
    ]


def load_entrypoint_plugins(
    registry: PluginRegistry | None = None,
    *,
    group: str = ENTRY_POINT_GROUP,
    entry_points: Iterable[PluginEntryPoint] | None = None,
) -> list[str]:
    """Load and register each installed plugin. A plugin that fails is skipped with a warning,
    so one broken package cannot stop every dkoi command."""
    target_registry = registry or default_registry()
    selected = entry_points if entry_points is not None else metadata_entry_points(group=group)
    loaded = []

    for entry_point in selected:
        try:
            plugin = _instantiate_plugin(entry_point.load())
            if not isinstance(plugin, DkoiPlugin):
                raise TypeError(f"Entry point '{entry_point.name}' does not provide a dkoi plugin")
            wanted = getattr(plugin, "api_version", DKOI_PLUGIN_API)
            if isinstance(wanted, int) and wanted > DKOI_PLUGIN_API:
                raise TypeError(f"it needs plugin API {wanted}, and this dkoi has {DKOI_PLUGIN_API}")
            plugin.register(target_registry)
        except Exception as error:  # noqa: BLE001 - any failure of third-party code becomes a warning
            message = f"skipped plugin '{entry_point.name}': {type(error).__name__}: {error}"
            target_registry.warnings.append(message)
            logger.warning(message)
            continue
        loaded.append(plugin.name)

    return loaded


def _instantiate_plugin(candidate: object) -> object:
    if isinstance(candidate, type):
        return candidate()
    return candidate


def _validate_plugin_name(name: str) -> None:
    if not _PLUGIN_NAME_RE.match(name):
        raise ValueError(f"invalid plugin name '{name}'")
