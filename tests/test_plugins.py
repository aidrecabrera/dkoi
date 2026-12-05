from dataclasses import dataclass
from typing import Any

import pytest

from dkoi.core.plugins import PluginRegistry, load_entrypoint_plugins, plugin_kinds


class FakeEntryPoint:
    def __init__(self, name: str, plugin: object) -> None:
        self.name = name
        self.plugin = plugin

    def load(self) -> object:
        return self.plugin


@dataclass
class PluginGenerator:
    value: float
    current: float = 0.0

    def __post_init__(self) -> None:
        self.current = self.value

    def tick(self, _time_step: float) -> float:
        return self.current

    def mutate(self, attribute: str, value: Any) -> None:
        if attribute == "current":
            self.current = float(value)


class ExamplePlugin:
    name = "example"

    def register(self, registry: PluginRegistry) -> None:
        registry.register_generator("example_generator", PluginGenerator)
        registry.register_transport("example_transport", object())
        registry.register_exporter("example_exporter", object())


def test_plugin_registry_tracks_extension_kinds() -> None:
    registry = PluginRegistry()

    registry.register_generator("example_generator", PluginGenerator)
    registry.register_profile("industrial", {"metrics": True})

    assert registry.generator_types["example_generator"] is PluginGenerator
    assert registry.names("profile") == ["industrial"]
    assert [registration.name for registration in registry.registrations("generator")] == ["example_generator"]
    assert "storage_backend" in plugin_kinds()


def test_plugin_registry_rejects_duplicate_without_replace() -> None:
    registry = PluginRegistry()
    registry.register_transport("mqtt", object())

    with pytest.raises(ValueError, match="already registered"):
        registry.register_transport("mqtt", object(), replace=False)


def test_load_entrypoint_plugins_registers_extensions() -> None:
    registry = PluginRegistry()

    loaded = load_entrypoint_plugins(registry, entry_points=[FakeEntryPoint("example", ExamplePlugin())])

    assert loaded == ["example"]
    assert registry.names("generator") == ["example_generator"]
    assert registry.names("transport") == ["example_transport"]
    assert registry.names("exporter") == ["example_exporter"]


class CliPlugin:
    name = "cli"

    def register(self, registry: PluginRegistry) -> None:
        registry.register_generator("cli_plugin_generator", PluginGenerator)


def test_cli_commands_load_entry_point_plugins(tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from typer.testing import CliRunner

    import dkoi.core.plugins
    from dkoi.shell.cli import app

    monkeypatch.setattr(dkoi.core.plugins, "metadata_entry_points", lambda **_: [FakeEntryPoint("cli", CliPlugin())])
    (tmp_path / "dev.yaml").write_text(
        "schema: dkoi.device/v1\nid: d1\ninterval: 1s\n"
        "telemetry:\n  level:\n    type: float\n    generator: cli_plugin_generator\n    value: 3\n"
    )

    result = CliRunner().invoke(app, ["validate", str(tmp_path)])

    assert result.exit_code == 0, result.output
