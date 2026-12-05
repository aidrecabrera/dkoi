import asyncio

import pytest

from dkoi.core.adapters import AdapterManager, TransportDocs


class ProbeAdapter:
    name = "probe"

    def __init__(self) -> None:
        self.started = asyncio.Event()
        self.stopped = False

    async def start(self) -> None:
        self.started.set()
        await asyncio.Event().wait()

    async def stop(self) -> None:
        self.stopped = True

    def docs(self) -> TransportDocs:
        return TransportDocs(name=self.name, transport="probe", details={"ok": True})


@pytest.mark.asyncio
async def test_adapter_manager_starts_stops_and_collects_docs() -> None:
    adapter = ProbeAdapter()
    manager = AdapterManager()
    manager.add(adapter)

    manager.start()
    await adapter.started.wait()
    await manager.stop()

    assert adapter.stopped is True
    assert manager.docs() == [TransportDocs(name="probe", transport="probe", details={"ok": True})]
