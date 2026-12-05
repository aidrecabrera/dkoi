from dkoi.plugins import PluginRegistry, load_entrypoint_plugins, plugin_kinds


class Half:
    def __init__(self, value: float = 0.0) -> None:
        self.current = value

    def tick(self, time_step: float) -> float:  # noqa: ARG002
        self.current = self.current / 2
        return self.current

    def mutate(self, attribute: str, value: object) -> None:
        if attribute == "current":
            self.current = float(value)  # type: ignore[arg-type]


class DemoPlugin:
    name = "demo"

    def register(self, registry: PluginRegistry) -> None:
        registry.register_generator("half", Half)


class EntryPoint:
    name = "demo"

    def load(self) -> object:
        return DemoPlugin


registry = PluginRegistry()
print(load_entrypoint_plugins(registry, entry_points=[EntryPoint()]))
print(registry.names("generator"))
print(len(plugin_kinds()), plugin_kinds()[0])
