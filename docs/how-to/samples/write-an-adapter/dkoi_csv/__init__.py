import asyncio
import csv
from pathlib import Path

from dkoi.plugins import Engine, PluginRegistry, TransportDocs


class CsvAdapter:
    name = "csv"

    def __init__(self, engine: Engine, path: Path | str) -> None:
        self.engine = engine
        # a project file gives the path as text, from transports.csv.path
        self.path = Path(path)

    async def start(self) -> None:
        while True:
            self.write_once()
            await asyncio.sleep(self.engine.step_interval())

    async def stop(self) -> None:
        return None

    def docs(self) -> TransportDocs:
        return TransportDocs(
            name=self.name,
            transport="csv",
            details={"path": str(self.path)},
        )

    def write_once(self) -> None:
        with self.path.open("a", newline="") as output:
            writer = csv.writer(output)
            for device in self.engine.devices.values():
                for field, value in device.state.items():
                    row = [device.last_tick_time, device.id, field, value]
                    writer.writerow(row)


class CsvPlugin:
    name = "csv"

    def register(self, registry: PluginRegistry) -> None:
        registry.register_transport(self.name, CsvAdapter)
