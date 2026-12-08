"""MirrorBackend: UxPlay via a systemd user unit, Android via adb + scrcpy (E12). Verified on the device only."""

from __future__ import annotations

import re

from ..api.models import ApiError
from .base import AirplayStatus, ProcessBackend

TIMEOUT_S = 15.0
_MDNS = re.compile(r"(\S+)\s+_adb-tls-connect\._tcp\s+(\d+\.\d+\.\d+\.\d+):(\d+)")


class SystemdAdbMirror:
    def __init__(self, process: ProcessBackend, unit: str = "pitv-uxplay.service", adb: str = "adb", scrcpy: str = "scrcpy") -> None:
        self._p = process
        self._unit = unit
        self._adb = adb
        self._scrcpy = scrcpy

    async def _systemctl(self, *args: str) -> tuple[int, str]:
        r = await self._p.run(["systemctl", "--user", *args, self._unit], timeout=TIMEOUT_S)
        return r.exit_code, r.output

    async def airplay_set(self, enabled: bool) -> None:
        code, out = await self._systemctl("start" if enabled else "stop")
        if code != 0:
            raise ApiError("unavailable", f"Could not {'start' if enabled else 'stop'} the AirPlay receiver: {out.strip()[:120]}")

    async def airplay_status(self) -> AirplayStatus:
        code, _ = await self._systemctl("is-active")
        return AirplayStatus(enabled=code == 0)

    async def android_pair(self, host: str, port: int, code: str) -> bool:
        r = await self._p.run([self._adb, "pair", f"{host}:{port}", code], timeout=TIMEOUT_S)
        return r.exit_code == 0 and "Successfully paired" in r.output

    async def android_connect(self, host: str, port: int) -> str:
        if port == 0:  # discover the wireless debugging connect port
            r = await self._p.run([self._adb, "mdns", "services"], timeout=TIMEOUT_S)
            ports = [int(m.group(3)) for m in _MDNS.finditer(r.output) if m.group(2) == host]
            if not ports:
                raise ApiError("not_found", "Phone not found. Turn on Wireless debugging and try again.")
            port = ports[0]
        r = await self._p.run([self._adb, "connect", f"{host}:{port}"], timeout=TIMEOUT_S)
        if r.exit_code != 0 or "connected" not in r.output:
            raise ApiError("unavailable", "Could not connect to the phone over Wi-Fi debugging")
        return f"{host}:{port}"

    async def android_start(self, serial: str) -> None:
        await self._p.spawn([self._scrcpy, "-s", serial, "--fullscreen", "--window-title", "pitv-scrcpy"], None, "scrcpy")

    async def android_stop(self) -> None:
        await self._p.terminate("scrcpy")
