"""Real SystemBackend (E07/E08): status values from /proc, /sys and a few read-only tools; power via systemctl.

Parsing helpers are pure functions so they are tested on captured Pi output. Every value is optional: a missing
tool or file leaves that field out instead of failing the whole status call.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import re
import shutil
from pathlib import Path
from typing import Any

from .. import paths
from .base import ProcessBackend

TIMEOUT_S = 3.0
_VERSION_RE = re.compile(r"(\d+(?:\.\d+)+)")
_MODE_RE = re.compile(r"^\s*(\d+x\d+) px, ([0-9.]+) Hz.*\bcurrent\b", re.M)


def parse_meminfo(text: str) -> dict[str, int] | None:
    values: dict[str, int] = {}
    for line in text.splitlines():
        key, _, rest = line.partition(":")
        parts = rest.split()
        if parts and parts[0].isdigit():
            values[key] = int(parts[0])
    if "MemTotal" not in values or "MemAvailable" not in values:
        return None
    total = values["MemTotal"] // 1024
    return {"total_mb": total, "used_mb": total - values["MemAvailable"] // 1024}


def parse_wireless_dbm(text: str) -> int | None:
    """Signal level of the first interface in /proc/net/wireless (``level`` column, dBm)."""
    for line in text.splitlines()[2:]:
        fields = line.replace(":", " ").split()
        if len(fields) >= 4:  # iface, status, link quality, level, noise, ...
            with contextlib.suppress(ValueError):
                return int(float(fields[3]))
    return None


def parse_active_ssid(nmcli_output: str) -> str | None:
    """``nmcli -t -f ACTIVE,SSID,SIGNAL dev wifi`` -> the SSID of the line marked ``yes``."""
    for line in nmcli_output.splitlines():
        active, _, rest = line.partition(":")
        if active == "yes":
            ssid, _, _signal = rest.rpartition(":")
            return ssid.replace("\\:", ":") or None
    return None


def parse_display_mode(wlr_randr: str) -> str | None:
    m = _MODE_RE.search(wlr_randr)
    return f"{m.group(1)}@{round(float(m.group(2)))}" if m else None


def parse_throttled(output: str) -> str | None:
    _, _, value = output.strip().partition("=")
    return value or None


def parse_version(output: str) -> str | None:
    m = _VERSION_RE.search(output)
    return m.group(1) if m else None


def _read(path: str) -> str | None:
    try:
        return Path(path).read_text()
    except OSError:
        return None


class SystemctlSystem:
    def __init__(self, process: ProcessBackend) -> None:
        self._p = process

    async def _out(self, *argv: str) -> str | None:
        try:
            res = await self._p.run(list(argv), timeout=TIMEOUT_S, max_output=8192)
        except (OSError, RuntimeError):
            return None
        return res.output if res.exit_code == 0 else None

    async def status(self) -> dict[str, Any]:
        ips_raw, nmcli, throttled, randr, mpv, ytdlp, deno = await asyncio.gather(
            self._out("hostname", "-I"),
            self._out("nmcli", "-t", "-f", "ACTIVE,SSID,SIGNAL", "dev", "wifi"),
            self._out("vcgencmd", "get_throttled"),
            self._out("wlr-randr"),
            self._out(paths.mpv_binary(), "--version"),  # the hub's own mpv when installed, not the system's
            self._out("yt-dlp", "--version"),
            self._out("deno", "--version"),
        )
        out: dict[str, Any] = {"ips": (ips_raw or "").split(), "load": [round(x, 2) for x in os.getloadavg()]}
        if (temp := _read("/sys/class/thermal/thermal_zone0/temp")) and temp.strip().isdigit():
            out["cpu_temp_c"] = round(int(temp) / 1000, 1)
        if (mem := parse_meminfo(_read("/proc/meminfo") or "")) is not None:
            out["mem"] = mem
        with contextlib.suppress(OSError):
            out["disk"] = {"free_gb": round(shutil.disk_usage("/").free / 1e9, 1)}
        dbm = parse_wireless_dbm(_read("/proc/net/wireless") or "")
        ssid = parse_active_ssid(nmcli or "")
        if dbm is not None or ssid:
            out["wifi"] = {"ssid": ssid or "", "signal_dbm": dbm}
        if throttled and (value := parse_throttled(throttled)):
            out["throttled"] = value
        if randr and (mode := parse_display_mode(randr)):
            out["display"] = {"mode": mode}
        versions = {name: v for name, raw in (("mpv", mpv), ("yt_dlp", ytdlp), ("deno", deno)) if raw and (v := parse_version(raw))}
        if versions:
            out["versions"] = versions
        return out

    async def reboot(self) -> None:
        await self._p.run(["systemctl", "reboot"], timeout=10.0)

    async def shutdown(self) -> None:
        await self._p.run(["systemctl", "poweroff"], timeout=10.0)

    async def restart_hub(self) -> None:
        # Detached and delayed so the command's reply reaches the phone before this process is replaced.
        await self._p.run(
            ["systemd-run", "--user", "--on-active=1", "--collect", "systemctl", "--user", "restart", "pitv-hub.service"], timeout=5.0
        )
