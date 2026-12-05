import asyncio
import logging

from dkoi.core.engine import Engine

logger = logging.getLogger(__name__)

_IDLE = 0.05


async def run_tick_loop(engine: Engine) -> None:
    """Tick the engine in real time, or speed times faster, until cancelled.

    Each tick waits for an absolute deadline, start + n * tick / speed, so a slow tick does not
    push the later ones back. The manual clock never ticks here: POST /clock/advance does.
    """
    loop = asyncio.get_running_loop()
    start, count = loop.time(), 0
    anchored: tuple[float, float] | None = None
    while True:
        idle = not engine.devices or engine.clock_mode == "manual" or engine.paused
        if idle or engine.tick_error is not None:
            await asyncio.sleep(_IDLE)
            anchored = None
            continue
        step, speed = engine.step_interval(), engine.speed
        if anchored != (step, speed):
            start, count, anchored = loop.time(), 0, (step, speed)
        count += 1
        delay = start + count * step / speed - loop.time()
        if delay > 0:
            await asyncio.sleep(delay)
        if engine.paused:
            continue
        engine.last_tick_lag = max(0.0, -delay)
        try:
            engine.tick(step)
        except Exception as error:
            # keep serving, so /health can say why the clock stopped; a reload clears it
            logger.exception("the clock stopped: a tick failed")
            engine.tick_error = f"{type(error).__name__}: {error}"
