"""SysfsDisplay: the connected HDMI display's EDID from ``/sys/class/drm`` (E10-S12). Read-only, no tools needed."""

from __future__ import annotations

import asyncio
from pathlib import Path


class SysfsDisplay:
    def __init__(self, root: Path = Path("/sys/class/drm")) -> None:
        self._root = root

    def _read(self) -> bytes | None:
        try:
            ports = sorted(self._root.glob("card*-HDMI-A-*"))
        except OSError:
            return None
        for port in ports:
            try:
                if (port / "status").read_text().strip() != "connected":
                    continue
                data = (port / "edid").read_bytes()
            except OSError:
                continue
            if data:
                return data
        return None

    async def edid(self) -> bytes | None:
        return await asyncio.to_thread(self._read)
