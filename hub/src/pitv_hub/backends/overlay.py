"""OverlayBackend: JSON lines to ``pitv-overlay`` over a Unix socket (E06-S07).

The overlay is optional decoration: when it is not running, every call is a quiet no-op so the hub never
blocks or fails because of it. One reconnect attempt per call.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from pathlib import Path
from typing import Any

from .base import ToastLevel

log = logging.getLogger("pitv.overlay")


class OverlaySocketBackend:
    def __init__(self, socket_path: Path, timeout: float = 0.5) -> None:
        self._path = socket_path
        self._timeout = timeout
        self._writer: asyncio.StreamWriter | None = None
        self._lock = asyncio.Lock()

    async def _send(self, msg: dict[str, Any]) -> None:
        line = json.dumps(msg, separators=(",", ":"), ensure_ascii=False).encode() + b"\n"
        async with self._lock:
            for _ in range(2):
                try:
                    if self._writer is None or self._writer.is_closing():
                        _, new = await asyncio.wait_for(asyncio.open_unix_connection(str(self._path)), self._timeout)
                        self._writer = new
                    current: asyncio.StreamWriter = self._writer
                    current.write(line)
                    await asyncio.wait_for(current.drain(), self._timeout)
                    return
                except (OSError, TimeoutError):
                    if self._writer is not None:
                        with contextlib.suppress(Exception):
                            self._writer.close()
                    self._writer = None
            log.debug("overlay not available; dropped %s", msg.get("t"))

    async def toast(self, text: str, level: ToastLevel = "info", ms: int = 3000) -> None:
        await self._send({"t": "toast", "text": text, "level": level, "ms": ms})

    async def volume(self, pct: int, muted: bool) -> None:
        await self._send({"t": "volume", "pct": pct, "muted": muted})

    async def loading(self, text: str) -> None:
        await self._send({"t": "loading", "text": text})

    async def pairing_code(self, code: str, seconds: int) -> None:
        await self._send({"t": "pairing_code", "code": code, "seconds": seconds})

    async def pairing_locked(self, seconds: int) -> None:
        await self._send({"t": "toast", "text": f"Pairing locked for {seconds} s", "level": "warn", "ms": 5000})

    async def clear(self) -> None:
        await self._send({"t": "clear"})
