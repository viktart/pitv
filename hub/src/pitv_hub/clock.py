"""Injectable clocks so time-based rules (pairing expiry, lockouts) are testable."""

from __future__ import annotations

import time
from typing import Protocol


class Clock(Protocol):
    def monotonic(self) -> float: ...
    def wall_ms(self) -> int: ...


class SystemClock:
    def monotonic(self) -> float:
        return time.monotonic()

    def wall_ms(self) -> int:
        return int(time.time() * 1000)


class ManualClock:
    """Test clock: advance explicitly."""

    def __init__(self, start: float = 1000.0, wall_ms: int = 1_700_000_000_000) -> None:
        self._t = start
        self._wall = wall_ms

    def monotonic(self) -> float:
        return self._t

    def wall_ms(self) -> int:
        return self._wall + int((self._t - 1000.0) * 1000)

    def advance(self, seconds: float) -> None:
        self._t += seconds
