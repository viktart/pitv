"""How busy the clients are, so the hub can poll the TV's state gently while nobody is doing anything (NFR-PERF-05).

Foreground window and volume are read by starting `wlrctl` and `wpctl`, which costs a little CPU each time. While a phone is
in someone's hand that is worth doing twice a second; while it just sits connected on the remote screen it is not. Anything a
client does (a command, pointer motion, connecting) marks the hub "hot" for a while, and wakes the pollers at once when it
turns hot, so the first thing after a quiet spell still sees fresh state.
"""

from __future__ import annotations

import asyncio
import contextlib

from .clock import Clock

HOT_S = 20.0  # how long after the last client action the pollers stay fast


class Activity:
    def __init__(self, clock: Clock, hot_s: float = HOT_S) -> None:
        self._clock = clock
        self._hot_s = hot_s
        self._last: float | None = None
        self._waiters: list[asyncio.Event] = []

    def hot(self) -> bool:
        return self._last is not None and self._clock.monotonic() - self._last < self._hot_s

    def touch(self) -> None:
        """A client did something. Cheap enough to call for every pointer message."""
        was_hot = self.hot()
        self._last = self._clock.monotonic()
        if not was_hot:
            for event in self._waiters:
                event.set()

    def waiter(self) -> asyncio.Event:
        event = asyncio.Event()
        self._waiters.append(event)
        return event

    async def nap(self, wake: asyncio.Event, fast_s: float, slow_s: float) -> None:
        """Sleep `fast_s` while hot, `slow_s` while quiet, and end early when activity starts."""
        wake.clear()
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(wake.wait(), fast_s if self.hot() else slow_s)
