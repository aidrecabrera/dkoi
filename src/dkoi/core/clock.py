import math
from dataclasses import dataclass


@dataclass
class TickClock:
    """Simulated seconds derived from a whole number of ticks.

    Adding the step to a float on every tick drifts: after 69 ticks of 0.1 s the
    sum is 6.8999999999999915. This clock multiplies the tick count by the step
    instead, and starts a new segment whenever the step changes.
    """

    start: float = 0.0
    _base: float = 0.0
    _step: float = 0.0
    _count: int = 0

    def __post_init__(self) -> None:
        self._base = self.start

    @property
    def elapsed(self) -> float:
        return self._base + self._count * self._step

    def advance(self, step: float) -> float:
        if step != self._step:
            self._base = self.elapsed
            self._step = step
            self._count = 0
        self._count += 1
        return self.elapsed


def seconds_to_ticks(seconds: float, tick: float) -> int:
    """Round a duration to the nearest whole tick, with halves rounding up."""
    return math.floor(seconds / tick + 0.5)


def is_whole_ticks(seconds: float, tick: float) -> bool:
    return math.isclose(seconds / tick, seconds_to_ticks(seconds, tick), abs_tol=1e-9)
