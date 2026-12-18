"""Scrubbing from the phone's touch surface (E10-S11, FR-INPUT-02).

The phone sends ``playback scrub`` with ``begin`` / ``move`` / ``end`` / ``cancel``. While a scrub runs the video is paused, an
OSD line shows the target time, and (when previews are on) mpv seeks to the nearest keyframe so the picture follows the thumb.
Seeks are coalesced: at most one is in flight and only the latest target is sent next. A scrub ends by itself, as ``end`` at the
last target, when its client disconnects or sends nothing for ``SCRUB_IDLE_S`` (like held keys, FR-INPUT-08).
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

from ..api import models as m

if TYPE_CHECKING:
    from ..app import HubContext
    from .playback import PlaybackService

log = logging.getLogger("pitv.scrub")

SCRUB_IDLE_S = 3.0
OSD_MS = 1500
BAR_CELLS = 24


@dataclass
class _Scrub:
    session: str | None
    start: float
    was_paused: bool
    target: float
    duration: float
    preview: bool
    sent: float | None = None  # target of the last preview seek that went out
    task: asyncio.Task[None] | None = None  # the preview worker
    idle: asyncio.Task[None] | None = None  # the inactivity watchdog


def clock_text(seconds: float) -> str:
    s = max(0, round(seconds))
    h, rest = divmod(s, 3600)
    mi, sec = divmod(rest, 60)
    return f"{h}:{mi:02d}:{sec:02d}" if h else f"{mi}:{sec:02d}"


def delta_text(delta: float) -> str:
    sign = "+" if delta >= 0 else "-"
    return f"{sign}{clock_text(abs(delta))}"


def osd_text(target: float, start: float, duration: float) -> str:
    filled = 0 if duration <= 0 else max(0, min(BAR_CELLS, round(BAR_CELLS * target / duration)))
    bar = "▰" * filled + "▱" * (BAR_CELLS - filled)
    return f"{clock_text(target)} / {clock_text(duration)}  ({delta_text(target - start)})\n{bar}"


class Scrubber:
    def __init__(self, hub: HubContext, playback: PlaybackService) -> None:
        self.hub = hub
        self.pb = playback
        self._cur: _Scrub | None = None

    @property
    def active(self) -> bool:
        return self._cur is not None

    async def handle(self, session: str | None, v: m.ScrubValue) -> None:
        if v.phase == "begin":
            await self._begin(session, v.position)
        elif v.phase == "move":
            await self._move(v.position)
        elif v.phase == "end":
            await self.finish(cancel=False)
        else:
            await self.finish(cancel=True)

    def _preview_wanted(self) -> bool:
        mode = self.pb.cfg.scrub_preview
        if mode == "none":
            return False
        s = self.pb._s
        url = s.items[s.index].url if s.items and s.index < len(s.items) else ""
        return mode == "all" or not url.startswith(("http://", "https://"))

    async def _begin(self, session: str | None, position: float | None) -> None:
        s = self.pb._s
        if not self.hub.backends.player.running or not s.loaded or s.live or not s.duration:
            raise m.ApiError("invalid_args", "Nothing seekable is playing")
        previous = self._cur
        if previous is not None:  # another client takes over; what the first one paused is still ours to restore
            self._stop_tasks(previous)
            start, was_paused = previous.start, previous.was_paused
        else:
            start, was_paused = (s.position if s.position is not None else (position or 0.0)), s.paused
        target = self._clamp(position if position is not None else start, s.duration)
        cur = _Scrub(session, start, was_paused, target, s.duration, self._preview_wanted())
        self._cur = cur
        await self.hub.backends.player.command("set_property", "pause", True)
        self._touch(cur)
        await self._show(cur)

    async def _move(self, position: float | None) -> None:
        cur = self._cur
        if cur is None:
            raise m.ApiError("invalid_args", "No scrub in progress")
        if position is None:
            raise m.ApiError("invalid_args", "scrub move needs a position")
        cur.target = self._clamp(position, cur.duration)
        self._touch(cur)
        await self._show(cur)
        if cur.preview and (cur.task is None or cur.task.done()):
            cur.task = asyncio.create_task(self._preview_loop(cur), name="scrub-preview")

    @staticmethod
    def _clamp(position: float, duration: float) -> float:
        return max(0.0, min(position, max(0.0, duration - 1.0)))

    async def _show(self, cur: _Scrub) -> None:
        try:
            await self.hub.backends.player.command("show-text", osd_text(cur.target, cur.start, cur.duration), OSD_MS)
        except Exception as exc:
            log.debug("scrub OSD failed: %s", exc)

    async def _preview_loop(self, cur: _Scrub) -> None:
        """One seek in flight; when it returns, send the latest target if it moved."""
        while self._cur is cur and cur.sent != cur.target:
            target = cur.target
            cur.sent = target
            try:
                await self.hub.backends.player.command("seek", target, "absolute+keyframes")
            except Exception as exc:
                log.debug("scrub preview seek failed: %s", exc)
                return

    def _touch(self, cur: _Scrub) -> None:
        if cur.idle is not None:
            cur.idle.cancel()
        cur.idle = asyncio.create_task(self._watchdog(cur), name="scrub-idle")

    async def _watchdog(self, cur: _Scrub) -> None:
        await asyncio.sleep(SCRUB_IDLE_S)
        if self._cur is cur:
            log.info("scrub ended by itself: no input")
            await self.finish(cancel=False)

    @staticmethod
    def _stop_tasks(cur: _Scrub) -> None:
        for t in (cur.task, cur.idle):
            if t is not None and t is not asyncio.current_task():
                t.cancel()

    async def finish(self, *, cancel: bool) -> None:
        cur, self._cur = self._cur, None
        if cur is None:
            return
        worker = cur.task
        self._stop_tasks(cur)
        if worker is not None:
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await worker
        player = self.hub.backends.player
        if not player.running:
            return
        final = cur.start if cancel else cur.target
        try:
            if cancel or cur.sent is not None or abs(final - cur.start) > 1.0:
                await player.command("seek", final, "absolute+exact")
            await player.command("set_property", "pause", cur.was_paused)
            await player.command("expand-properties", "show-text", "${time-pos} / ${duration}", OSD_MS)
        except Exception as exc:
            log.debug("scrub finish failed: %s", exc)

    async def session_closed(self, session_id: str) -> None:
        cur = self._cur
        if cur is not None and cur.session == session_id:
            await self.finish(cancel=False)

    def player_gone(self) -> None:
        cur, self._cur = self._cur, None
        if cur is not None:
            self._stop_tasks(cur)
