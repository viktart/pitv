"""MediaSessionBackend over ``busctl --user`` (E13-S10, ADR-022): MPRIS players on the desktop session bus.

The YouTube TV app (VacuumTube, Electron) registers ``org.mpris.MediaPlayer2.chromium.instance<pid>``. Its ``Pause`` method is
idempotent, which the media key is not (that one toggles). Checked on the Pi on 2026-12-20: ``PlaybackStatus`` follows the
page's video element, and ``Pause`` silences it at once.
"""

from __future__ import annotations

import logging
from typing import Literal, cast

from .base import MediaPlayer, ProcessBackend

log = logging.getLogger("pitv.mpris")

PREFIX = "org.mpris.MediaPlayer2."
_PATH = "/org/mpris/MediaPlayer2"
_IFACE = "org.mpris.MediaPlayer2.Player"
_TIMEOUT_S = 2.0
_STATUSES = ("Playing", "Paused", "Stopped")


def parse_players(listing: str) -> list[tuple[str, str]]:
    """(bus name, process name) of every MPRIS player in ``busctl --user --no-legend list`` output."""
    out: list[tuple[str, str]] = []
    for line in listing.splitlines():
        cols = line.split()
        if len(cols) >= 3 and cols[0].startswith(PREFIX):
            out.append((cols[0], cols[2]))
    return out


def parse_status(output: str) -> Literal["Playing", "Paused", "Stopped"]:
    """``s "Playing"`` -> ``Playing``; anything unreadable counts as stopped."""
    text = output.strip()
    if text.startswith("s "):
        value = text[2:].strip().strip('"')
        if value in _STATUSES:
            return cast("Literal['Playing', 'Paused', 'Stopped']", value)
    return "Stopped"


class BusctlMediaBackend:
    def __init__(self, process: ProcessBackend) -> None:
        self._process = process

    async def players(self) -> list[MediaPlayer]:
        res = await self._process.run(["busctl", "--user", "--no-pager", "--no-legend", "list"], timeout=_TIMEOUT_S, max_output=1 << 16)
        if res.exit_code != 0:
            log.debug("busctl list failed", extra={"code": res.exit_code})
            return []
        found: list[MediaPlayer] = []
        for bus_name, proc in parse_players(res.output):
            st = await self._process.run(
                ["busctl", "--user", "get-property", bus_name, _PATH, _IFACE, "PlaybackStatus"], timeout=_TIMEOUT_S
            )
            found.append(MediaPlayer(bus_name, proc, parse_status(st.output) if st.exit_code == 0 else "Stopped"))
        return found

    async def pause(self, bus_name: str) -> None:
        if not bus_name.startswith(PREFIX):
            raise ValueError("not an MPRIS bus name")
        res = await self._process.run(["busctl", "--user", "call", bus_name, _PATH, _IFACE, "Pause"], timeout=_TIMEOUT_S)
        if res.exit_code != 0:
            log.warning("pausing a media player failed", extra={"code": res.exit_code})
