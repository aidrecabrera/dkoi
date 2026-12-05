import asyncio
import threading
from collections.abc import Callable, Coroutine, Iterator
from concurrent.futures import Future
from pathlib import Path
from typing import Any, TypeVar

import pytest

from dkoi.core.engine import Engine
from dkoi.core.schema import parse_duration_seconds

T = TypeVar("T")


class Sim:
    """A loaded project. Every call runs on the thread that serves Modbus, so reads see whole ticks."""

    def __init__(self, path: Path, seed: int | None = None, modbus: bool = True) -> None:
        self.engine = Engine()
        self.engine.load_path(path)
        if seed is not None:
            self.engine.configure_runtime(seed=seed)
        self.engine.clock_mode = "manual"
        self.engine.use_fixed_epoch()
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._loop.run_forever, name="dkoi-sim", daemon=True)
        self._thread.start()
        self._server: Any = None
        self._serving: Future[None] | None = None
        self.modbus_port: int | None = None
        if modbus:
            self._start_modbus()

    def _start_modbus(self) -> None:
        from dkoi.shell.modbus_server import ModbusServer

        self._server = ModbusServer(self.engine, "127.0.0.1", 0)
        self._serving = asyncio.run_coroutine_threadsafe(self._server.start(), self._loop)

        async def port() -> int:
            while self._server._server is None or not self._server._server.sockets:
                await asyncio.sleep(0.005)
            number: int = self._server._server.sockets[0].getsockname()[1]
            return number

        self.modbus_port = self._run(port())

    def _run(self, coroutine: Coroutine[Any, Any, T]) -> T:
        return asyncio.run_coroutine_threadsafe(coroutine, self._loop).result(timeout=60)

    def _call(self, function: Callable[[], T]) -> T:
        async def call() -> T:
            return function()

        return self._run(call())

    def advance(self, duration: str | float) -> None:
        """Run the ticks of a duration such as "10s" or 2.5."""
        ticks = self.engine.scenario_ticks(parse_duration_seconds(duration))
        self._call(lambda: self.engine.advance(ticks))

    def set(self, target: str, value: Any) -> None:
        """Write DEVICE.FIELD[.ATTRIBUTE] as a scenario set step does."""
        device_id, _, field = target.partition(".")
        self._call(lambda: self.engine.devices[device_id].apply_target(field, value))

    def control(self, device: str, control: str, value: Any) -> None:
        """Apply a control, with its limits, as a REST or Modbus write does."""
        self._call(lambda: self.engine.devices[device].apply_control(control, value))

    def value(self, target: str) -> Any:
        """DEVICE.FIELD, DEVICE.FIELD.ATTRIBUTE or DEVICE.alarms.NAME[.active]."""
        return self._call(lambda: self.engine._get_scenario_target(target))

    def start_scenario(self, name: str) -> None:
        self._call(lambda: self.engine.activate_scenario(name))

    def record_message(self, channel: str, payload: Any) -> None:
        """Hand a message to an observe channel of the active scenario, for message assertions."""
        self._call(lambda: self.engine.record_message(channel, payload))

    @property
    def elapsed(self) -> float:
        return self.engine.elapsed

    def close(self) -> None:
        if self._serving is not None:
            self._serving.cancel()
            self._run(self._server.stop())
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(timeout=5)
        self._loop.close()


@pytest.fixture
def dkoi_sim() -> Iterator[Callable[..., Sim]]:
    """A factory: dkoi_sim(PATH, seed=None, modbus=True) loads a project; the fixture closes it."""
    sims: list[Sim] = []

    def load(path: str | Path, seed: int | None = None, modbus: bool = True) -> Sim:
        sim = Sim(Path(path), seed=seed, modbus=modbus)
        sims.append(sim)
        return sim

    yield load
    for sim in sims:
        sim.close()
