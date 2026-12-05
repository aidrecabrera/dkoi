import asyncio
import time
from pathlib import Path

from fastapi.testclient import TestClient

from dkoi.core.engine import Engine
from dkoi.shell.app import create_app
from dkoi.shell.tick_task import run_tick_loop

DEVICE = "device: d\ninterval: 0.1\ntelemetry:\n  v: {type: float, generator: noise}\n"


def _engine(tmp_path: Path, runtime: str, profile: str = "personal") -> Engine:
    (tmp_path / "devices").mkdir()
    (tmp_path / "devices" / "d.yaml").write_text(DEVICE)
    (tmp_path / "dkoi.yaml").write_text(
        f"schema: dkoi.project/v1\nname: c\nprofiles:\n  active: {profile}\nruntime:\n{runtime}devices:\n  path: ./devices\n"
    )
    engine = Engine()
    engine.load_path(tmp_path)
    return engine


def test_the_manual_clock_holds_still_until_advanced(tmp_path: Path) -> None:
    engine = _engine(tmp_path, "  tick: 0.1s\n", profile="qa")
    assert engine.clock_mode == "manual"
    with TestClient(create_app(engine)) as client:
        before = client.get("/devices/d/telemetry").json()
        time.sleep(0.5)
        assert client.get("/devices/d/telemetry").json() == before
        result = client.post("/clock/advance", json={"ticks": 10}).json()
        assert result["tick"] == 10 and "d" in result["telemetry"]
        assert client.get("/clock").json()["tick"] == 10
        assert client.post("/clock/advance", json={"duration": "1s"}).json()["tick"] == 20


def test_advance_is_refused_under_the_realtime_clock(tmp_path: Path) -> None:
    engine = _engine(tmp_path, "  tick: 0.1s\n")
    assert TestClient(create_app(engine)).post("/clock/advance", json={"ticks": 1}).status_code == 409


def test_advance_is_refused_while_the_clock_is_paused(tmp_path: Path) -> None:
    engine = _engine(tmp_path, "  tick: 0.1s\n", profile="qa")
    engine.paused = True

    with TestClient(create_app(engine)) as client:
        response = client.post("/clock/advance", json={"ticks": 1})
        tick = client.get("/clock").json()["tick"]

    assert response.status_code == 409
    assert tick == 0


def test_advance_returns_new_assertion_results(tmp_path: Path) -> None:
    engine = _engine(tmp_path, "  tick: 1s\n  clock: manual\n")
    (tmp_path / "scenarios").mkdir()
    (tmp_path / "scenarios" / "s.yaml").write_text(
        "schema: dkoi.scenario/v1\nname: s\ntimeline:\n  - at: 1\n    set:\n      d.v: 5\n"
        "assertions:\n  - at: 2\n    expect:\n      d.v: 5\n"
    )
    engine.load_scenarios(tmp_path / "scenarios")
    engine.activate_scenario("s")
    client = TestClient(create_app(engine))
    assert client.post("/clock/advance", json={"ticks": 1}).json()["assertions"] == []
    assert client.post("/clock/advance", json={"ticks": 1}).json()["assertions"][0]["passed"] is False


def test_the_realtime_clock_keeps_to_the_wall_clock(tmp_path: Path) -> None:
    engine = _engine(tmp_path, "  tick: 10ms\n")

    async def run() -> float:
        loop = asyncio.get_running_loop()
        task = asyncio.create_task(run_tick_loop(engine))
        start = loop.time()
        await asyncio.sleep(2.0)
        wall = loop.time() - start
        task.cancel()
        return wall

    wall = asyncio.run(run())
    assert abs(engine.elapsed - wall) < 0.05


def test_speed_compresses_time(tmp_path: Path) -> None:
    engine = _engine(tmp_path, "  tick: 0.1s\n  speed: 10\n")

    async def run() -> None:
        task = asyncio.create_task(run_tick_loop(engine))
        await asyncio.sleep(0.5)
        task.cancel()

    asyncio.run(run())
    assert 4.0 <= engine.elapsed <= 5.5


def test_no_tick_runs_after_pause_answers(tmp_path: Path) -> None:
    engine = _engine(tmp_path, "  tick: 0.5s\n")

    async def run() -> tuple[int, int]:
        task = asyncio.create_task(run_tick_loop(engine))
        await asyncio.sleep(0.1)
        engine.paused = True
        paused_at = engine.clock_status()["tick"]
        await asyncio.sleep(1.0)
        task.cancel()
        return paused_at, engine.clock_status()["tick"]

    paused_at, later = asyncio.run(run())

    assert later == paused_at


def test_pause_stops_the_ticks_and_resume_restarts_them(tmp_path: Path) -> None:
    engine = _engine(tmp_path, "  tick: 10ms\n")
    with TestClient(create_app(engine)) as client:
        client.post("/clock/pause")
        time.sleep(0.1)
        paused_at = client.get("/clock").json()["tick"]
        time.sleep(0.3)
        assert client.get("/clock").json()["tick"] == paused_at
        client.post("/clock/resume")
        time.sleep(0.3)
        assert client.get("/clock").json()["tick"] > paused_at


def test_a_tick_that_fails_shows_in_health_and_stops_the_clock(tmp_path: Path) -> None:
    engine = _engine(tmp_path, "  tick: 10ms\n")

    def broken_tick(_step: float | None = None) -> None:
        raise KeyError("tank.tmep")

    engine.tick = broken_tick  # type: ignore[method-assign]

    with TestClient(create_app(engine)) as client:
        time.sleep(0.1)
        health = client.get("/health").json()

    assert health["status"] == "degraded"
    assert "tank.tmep" in health["tick_error"]


def test_advance_refuses_a_duration_longer_than_the_tick_limit(tmp_path: Path) -> None:
    engine = _engine(tmp_path, "  tick: 0.1s\n", profile="qa")

    with TestClient(create_app(engine)) as client:
        response = client.post("/clock/advance", json={"duration": "1000000h"})
        tick = client.get("/clock").json()["tick"]

    assert response.status_code == 422
    assert tick == 0


def test_pause_is_refused_under_the_manual_clock(tmp_path: Path) -> None:
    engine = _engine(tmp_path, "  tick: 0.1s\n", profile="qa")

    with TestClient(create_app(engine)) as client:
        response = client.post("/clock/pause")

    assert response.status_code == 409


def test_a_refused_pause_leaves_the_manual_clock_able_to_advance(tmp_path: Path) -> None:
    engine = _engine(tmp_path, "  tick: 0.1s\n", profile="qa")

    with TestClient(create_app(engine)) as client:
        client.post("/clock/pause")
        response = client.post("/clock/advance", json={"ticks": 1})

    assert response.status_code == 200
