"""Command latency and pointer-rate metrics with a per-minute info summary (architecture.md §10)."""

from __future__ import annotations

import asyncio
import logging
import math
from collections import deque

log = logging.getLogger("pitv.metrics")


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    k = max(0, min(len(ordered) - 1, math.ceil(pct / 100 * len(ordered)) - 1))
    return ordered[k]


class Metrics:
    def __init__(self, window: int = 5000) -> None:
        self._cmd_ms: deque[float] = deque(maxlen=window)
        self._pointer_msgs = 0
        self._all_cmd_ms: deque[float] = deque(maxlen=window)

    def record_command(self, ms: float) -> None:
        self._cmd_ms.append(ms)
        self._all_cmd_ms.append(ms)

    def record_pointer(self, n: int = 1) -> None:
        self._pointer_msgs += n

    def recent_percentile(self, pct: float) -> float:
        return percentile(list(self._all_cmd_ms), pct)

    def summarize_and_reset(self, interval_s: float) -> dict[str, float]:
        vals = list(self._cmd_ms)
        out = {
            "cmd_count": float(len(vals)),
            "cmd_p50_ms": round(percentile(vals, 50), 3),
            "cmd_p95_ms": round(percentile(vals, 95), 3),
            "pointer_msgs_per_s": round(self._pointer_msgs / interval_s, 1) if interval_s else 0.0,
        }
        self._cmd_ms.clear()
        self._pointer_msgs = 0
        return out

    async def summary_loop(self, interval_s: float = 60.0) -> None:
        while True:
            await asyncio.sleep(interval_s)
            s = self.summarize_and_reset(interval_s)
            log.info("summary", extra={k: v for k, v in s.items()})
