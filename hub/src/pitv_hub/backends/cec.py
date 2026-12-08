"""CecBackend over ``cec-ctl`` (E07-S03). Spike E07-S02 confirms the exact behaviour on the owner's TV.

Every call has a 3 s timeout and failures degrade to ``unknown`` / no-op so the hub never blocks on a TV.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from pathlib import Path

from .base import CecPower, ProcessBackend

log = logging.getLogger("pitv.cec")

TIMEOUT_S = 3.0
_PWR = re.compile(r"pwr-state:\s*(\S+)")
_PHYS = re.compile(r"Physical Address\s*:\s*([0-9.]+)")


def parse_power(output: str) -> CecPower:
    m = _PWR.search(output)
    if not m:
        return "unknown"
    s = m.group(1).lower()
    if s == "on":
        return "on"
    if s == "standby":
        return "standby"
    if "transition" in s or s.startswith("to-"):
        return "transition"
    return "unknown"


class CecCtlBackend:
    def __init__(self, process: ProcessBackend, device: str = "auto") -> None:
        self._p = process
        self._device = device

    def _dev(self) -> str | None:
        if self._device != "auto":
            return self._device if Path(self._device).exists() else None
        for n in range(4):
            p = Path(f"/dev/cec{n}")
            if p.exists():
                return str(p)
        return None

    @property
    def available(self) -> bool:
        return self._dev() is not None

    async def _ctl(self, *args: str) -> tuple[bool, str]:
        dev = self._dev()
        if dev is None:
            return False, ""
        res = await self._p.run(["cec-ctl", "-d", dev, *args], timeout=TIMEOUT_S)
        return res.exit_code == 0 and not res.timed_out, res.output

    async def power_status(self) -> CecPower:
        ok, out = await self._ctl("--to", "0", "--give-device-power-status")
        return parse_power(out) if ok else "unknown"

    async def wake(self) -> None:
        await self._ctl("--to", "0", "--image-view-on")

    async def standby(self) -> None:
        await self._ctl("--to", "0", "--standby")

    async def _phys(self) -> str | None:
        ok, out = await self._ctl()
        m = _PHYS.search(out) if ok else None
        return m.group(1) if m else None

    async def make_active_source(self) -> None:
        phys = await self._phys()
        if phys:
            await self._ctl("--to", "0", "--active-source", f"phys-addr={phys}")

    async def active_source(self) -> bool:
        ok, out = await self._ctl("--to", "0", "--give-device-power-status")
        return ok and parse_power(out) == "on"  # refined in the spike: CEC cannot cheaply ask "who is active"

    def subscribe(self, listener: Callable[[str], None]) -> None:
        return None
