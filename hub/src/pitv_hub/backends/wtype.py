"""Real TextBackend: ``wtype`` with a ``wl-copy`` + Ctrl+V fallback (E05-S04)."""

from __future__ import annotations

import logging

from ..api.models import ApiError
from .base import InputBackend, ProcessBackend

log = logging.getLogger("pitv.wtype")

MAX_BYTES = 4096


class WtypeBackend:
    def __init__(self, process: ProcessBackend, keys: InputBackend, wtype_bin: str = "wtype", wlcopy_bin: str = "wl-copy") -> None:
        self._process = process
        self._keys = keys
        self._wtype = wtype_bin
        self._wlcopy = wlcopy_bin

    async def type_text(self, text: str) -> None:
        if not text:
            return
        if len(text.encode("utf-8")) > MAX_BYTES:
            raise ApiError("invalid_args", "text is limited to 4096 bytes")
        res = await self._process.run([self._wtype, "--", text], timeout=5)
        if res.exit_code == 0:
            return
        log.warning("wtype failed; falling back to clipboard paste", extra={"code": res.exit_code, "out": res.output[:200]})
        cp = await self._process.run([self._wlcopy, "--", text], timeout=5)
        if cp.exit_code != 0:
            raise ApiError("internal", "Could not type text (wtype and wl-copy both failed)")
        await self._keys.combo(["KEY_LEFTCTRL", "KEY_V"])
