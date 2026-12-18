"""AudioBackend over PipeWire's ``wpctl`` (E07-S01). Output formats follow wpctl 0.5; confirm on the device."""

from __future__ import annotations

import re
import time

from ..api.models import ApiError
from .base import ProcessBackend, SinkInfo, VolumeInfo

DEFAULT_SINK_TTL_S = 10.0  # how long the default output is remembered between volume reads

SINK = "@DEFAULT_AUDIO_SINK@"
MAX_VOLUME = 150  # the ceiling a user may configure (E16-S03); the hub applies its own, lower, ceiling
TIMEOUT_S = 2.0
_VOL = re.compile(r"Volume:\s*([0-9.]+)(\s*\[MUTED\])?")
_SINK_LINE = re.compile(r"^[\s│├└─]*(\*)?\s*(\d+)\.\s+(.*?)\s*(?:\[vol:.*)?$")


def parse_volume(output: str) -> tuple[int, bool]:
    m = _VOL.search(output)
    if not m:
        raise ApiError("internal", "Could not read volume from wpctl")
    return round(float(m.group(1)) * 100), bool(m.group(2))


def parse_sinks(status: str) -> list[SinkInfo]:
    """Sinks listed under the ``Audio`` > ``Sinks:`` heading of ``wpctl status``."""
    sinks: list[SinkInfo] = []
    in_sinks = False
    for line in status.splitlines():
        stripped = line.strip(" │├└─\t")
        if stripped.endswith("Sinks:"):
            in_sinks = True
            continue
        if in_sinks:
            if stripped.endswith(":") or not stripped:
                if sinks or stripped.endswith(":"):
                    break
                continue
            m = _SINK_LINE.match(line)
            if m:
                sinks.append(SinkInfo(m.group(2), m.group(3).strip(), default=bool(m.group(1))))
    return sinks


class WpctlBackend:
    def __init__(self, process: ProcessBackend, binary: str = "wpctl") -> None:
        self._p = process
        self._bin = binary
        self._default_sink: SinkInfo | None = None
        self._default_sink_at: float | None = None

    async def _run(self, *args: str) -> str:
        res = await self._p.run([self._bin, *args], timeout=TIMEOUT_S)
        if res.exit_code != 0:
            raise ApiError("internal", f"wpctl {args[0]} failed")
        return res.output

    async def volume(self) -> VolumeInfo:
        level, muted = parse_volume(await self._run("get-volume", SINK))
        now = time.monotonic()
        if self._default_sink_at is None or now - self._default_sink_at > DEFAULT_SINK_TTL_S:
            sinks = await self.sinks()  # a second process; the default output rarely changes, so not on every poll
            self._default_sink = next((s for s in sinks if s.default), None)
            self._default_sink_at = now
        return VolumeInfo(level, muted, self._default_sink)

    async def set_volume(self, pct: int) -> VolumeInfo:
        await self._run("set-volume", "-l", "1.5", SINK, f"{max(0, min(MAX_VOLUME, pct))}%")
        return await self.volume()

    async def step(self, delta: int) -> VolumeInfo:
        cur = (await self.volume()).level
        return await self.set_volume(cur + delta)

    async def set_mute(self, muted: bool) -> VolumeInfo:
        await self._run("set-mute", SINK, "1" if muted else "0")
        return await self.volume()

    async def sinks(self) -> list[SinkInfo]:
        return parse_sinks(await self._run("status"))

    async def set_default_sink(self, sink_id: str) -> VolumeInfo:
        if not any(s.id == sink_id for s in await self.sinks()):
            raise ApiError("not_found", f"No audio output '{sink_id}'")
        await self._run("set-default", sink_id)
        self._default_sink_at = None
        return await self.volume()
