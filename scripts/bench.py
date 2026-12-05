import argparse
import asyncio
import json
import os
import platform
import shutil
import tempfile
import time
from importlib.metadata import version
from pathlib import Path

from dkoi.core.engine import Engine

ROOT = Path(__file__).resolve().parent.parent


def project(scale: int) -> Path:
    folder = Path(tempfile.mkdtemp(prefix="dkoi-bench-"))
    shutil.copytree(ROOT / "schemas", folder / "devices", ignore=shutil.ignore_patterns("*.md"))
    (folder / "dkoi.yaml").write_text(
        f"schema: dkoi.project/v1\nname: bench\nruntime:\n  scale: {scale}\n  seed: 1\ntransports:\n  modbus:\n    lock: false\n"
    )
    return folder


def load_seconds(folder: Path) -> tuple[float, Engine]:
    started = time.perf_counter()
    engine = Engine()
    engine.load_path(folder)
    return time.perf_counter() - started, engine


def ticks_per_second(engine: Engine, ticks: int = 20) -> float:
    started = time.perf_counter()
    for _ in range(ticks):
        engine.tick()
    return ticks / (time.perf_counter() - started)


async def modbus_reads_per_second(engine: Engine, reads: int = 2000) -> float:
    from pymodbus.client import AsyncModbusTcpClient

    from dkoi.shell.modbus_server import ModbusServer

    server = ModbusServer(engine, "127.0.0.1", 0)
    task = asyncio.create_task(server.start())
    while server._server is None or not server._server.sockets:
        await asyncio.sleep(0.01)
    client = AsyncModbusTcpClient("127.0.0.1", port=server._server.sockets[0].getsockname()[1])
    await client.connect()
    started = time.perf_counter()
    for i in range(reads):
        await client.read_input_registers(i % 100, count=2)
    elapsed = time.perf_counter() - started
    client.close()
    task.cancel()
    await server.stop()
    return reads / elapsed


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scale", type=int, default=1000)
    parser.add_argument("--out", type=Path, default=ROOT / "build" / "bench.json")
    options = parser.parse_args()
    folder = project(options.scale)
    seconds, engine = load_seconds(folder)
    results = {
        "dkoi": version("dkoi"),
        "machine": {
            "platform": platform.platform(),
            "processor": platform.processor() or platform.machine(),
            "cpus": os.cpu_count(),
            "python": platform.python_version(),
        },
        "devices": len(engine.devices),
        "load_seconds": round(seconds, 3),
        "ticks_per_second": round(ticks_per_second(engine), 2),
        "modbus_reads_per_second": round(asyncio.run(modbus_reads_per_second(engine)), 1),
    }
    shutil.rmtree(folder)
    options.out.parent.mkdir(parents=True, exist_ok=True)
    options.out.write_text(json.dumps(results, indent=2) + "\n")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
