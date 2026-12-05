import asyncio
import sys
from pathlib import Path

from dkoi.core.adapters import AdapterManager
from dkoi.core.engine import Engine
from dkoi_csv import CsvAdapter
from dkoi.shell.tick_task import run_tick_loop


async def main(target: Path, out: Path, seconds: float) -> None:
    engine = Engine()
    engine.load_path(target)
    engine.configure_runtime(seed=42)
    adapters = AdapterManager()
    adapters.add(CsvAdapter(engine, out))
    adapters.start()
    ticks = asyncio.create_task(run_tick_loop(engine))
    await asyncio.sleep(seconds)
    ticks.cancel()
    await adapters.stop()


target, out, seconds = sys.argv[1:4]
asyncio.run(main(Path(target), Path(out), float(seconds)))
