"""Real TextBackend: ``wtype`` with a ``wl-copy`` + Ctrl+V fallback (E05-S04).

Found on the Pi: Chromium-based browsers (Brave) turn characters outside the Basic Multilingual Plane, such as emoji,
into U+FFFD when ``wtype`` types them; terminals accept them. So runs of such characters are pasted through the clipboard
unless the focused window is a terminal. Everything else, including Polish letters, is typed directly.
"""

from __future__ import annotations

import asyncio
import itertools
import logging

from ..api.models import ApiError
from .base import InputBackend, ProcessBackend, WindowBackend

log = logging.getLogger("pitv.wtype")

MAX_BYTES = 4096
TERMINAL_HINTS = ("terminal", "foot", "alacritty", "kitty", "xterm", "konsole")
PASTE_SETTLE_S = 0.15
# Brave (and other Chromium apps) swallow the first key wtype sends when its character is not an ASCII letter or digit: a
# lone space, ".", "п" or "яя" arrives as nothing, so Live typing (one character per call) lost most keys. A tap of Shift
# first takes that loss and does nothing in any app. Found on the Pi with Brave 1.x on labwc; wtype -s/-d did not help.
LEAD_KEY = ["-k", "Shift_L"]


def split_runs(text: str) -> list[tuple[bool, str]]:
    """Split into ``(astral, run)``; ``astral`` runs hold characters above U+FFFF."""
    return [(astral, "".join(chars)) for astral, chars in itertools.groupby(text, key=lambda c: ord(c) > 0xFFFF)]


class WtypeBackend:
    def __init__(
        self,
        process: ProcessBackend,
        keys: InputBackend,
        wtype_bin: str = "wtype",
        wlcopy_bin: str = "wl-copy",
        windows: WindowBackend | None = None,
    ) -> None:
        self._process = process
        self._keys = keys
        self._windows = windows
        self._wtype = wtype_bin
        self._wlcopy = wlcopy_bin

    async def type_text(self, text: str) -> None:
        if not text:
            return
        if len(text.encode("utf-8")) > MAX_BYTES:
            raise ApiError("invalid_args", "text is limited to 4096 bytes")
        if not any(ord(c) > 0xFFFF for c in text) or not await self._should_paste_astral():
            await self._type(text)
            return
        for astral, run in split_runs(text):
            if astral:
                await self._paste(run)
                await asyncio.sleep(PASTE_SETTLE_S)
            else:
                await self._type(run)

    async def _should_paste_astral(self) -> bool:
        """Paste unless the focused window is a terminal (or unknown: then keep typing, the old behaviour)."""
        if self._windows is None:
            return False
        try:
            focused = await self._windows.focused()
        except Exception:
            return False
        return focused is not None and not any(h in focused.app_id.lower() for h in TERMINAL_HINTS)

    async def _type(self, text: str) -> None:
        res = await self._process.run([self._wtype, *LEAD_KEY, "--", text], timeout=5)
        if res.exit_code == 0:
            return
        log.warning("wtype failed; falling back to clipboard paste", extra={"code": res.exit_code, "out": res.output[:200]})
        await self._paste(text)

    async def _paste(self, text: str) -> None:
        cp = await self._process.run([self._wlcopy, "--", text], timeout=5, daemonizes=True)  # wl-copy forks a clipboard server
        if cp.exit_code != 0:
            raise ApiError("internal", "Could not type text (wtype and wl-copy both failed)")
        await self._keys.combo(["KEY_LEFTCTRL", "KEY_V"])
