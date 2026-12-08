"""WindowBackend over ``wlrctl`` (wlr-foreign-toplevel-management) for labwc (E06-S05).

Output formats and the exact set of working operations are confirmed in spike E06-S01 on the device;
until then this follows wlrctl's documented CLI: ``toplevel list|find|focus|minimize|close|fullscreen``
with ``app_id:`` / ``state:`` matchers. Every call has a 1 s timeout and never raises.
"""

from __future__ import annotations

import logging

from .base import ProcessBackend, WindowInfo

log = logging.getLogger("pitv.wlrctl")

TIMEOUT_S = 1.0


def parse_list(output: str) -> list[tuple[str, str]]:
    """``app_id: title`` per line -> [(app_id, title)]. Lines without a colon are skipped."""
    out: list[tuple[str, str]] = []
    for line in output.splitlines():
        app_id, sep, title = line.partition(":")
        if sep and app_id.strip():
            out.append((app_id.strip(), title.strip()))
    return out


class WlrctlBackend:
    def __init__(self, process: ProcessBackend, binary: str = "wlrctl") -> None:
        self._p = process
        self._bin = binary

    async def _run(self, *args: str) -> tuple[bool, str]:
        res = await self._p.run([self._bin, "toplevel", *args], timeout=TIMEOUT_S)
        return res.exit_code == 0 and not res.timed_out, res.output

    async def _state(self, app_id: str, state: str) -> bool:
        ok, _ = await self._run("find", f"app_id:{app_id}", f"state:{state}")
        return ok

    async def list(self) -> list[WindowInfo]:
        ok, out = await self._run("list")
        if not ok:
            return []
        seen: dict[str, WindowInfo] = {}
        for app_id, title in parse_list(out):
            if app_id in seen:
                continue
            seen[app_id] = WindowInfo(
                app_id,
                title,
                focused=await self._state(app_id, "focused"),
                minimized=await self._state(app_id, "minimized"),
                fullscreen=await self._state(app_id, "fullscreen"),
            )
        return list(seen.values())

    async def focused(self) -> WindowInfo | None:
        return next((w for w in await self.list() if w.focused), None)

    async def focus(self, app_id: str) -> bool:
        ok, _ = await self._run("focus", f"app_id:{app_id}")
        return ok

    async def minimize(self, app_id: str) -> bool:
        ok, _ = await self._run("minimize", f"app_id:{app_id}")
        return ok

    async def close(self, app_id: str) -> bool:
        ok, _ = await self._run("close", f"app_id:{app_id}")
        return ok

    async def set_fullscreen(self, app_id: str, enabled: bool) -> bool:
        if await self._state(app_id, "fullscreen") == enabled:
            return True
        ok, _ = await self._run("fullscreen", f"app_id:{app_id}")
        return ok
