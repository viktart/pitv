"""Scrubbing from the phone's touch surface (E10-S11, FR-INPUT-02).

The phone sends ``playback scrub`` with ``begin`` / ``move`` / ``end`` / ``cancel``. While a scrub runs the video is paused, an
OSD line shows the target time, and (when previews are on) mpv seeks to the nearest keyframe so the picture follows the thumb.
A video in a web page is scrubbed the same way (E13-S11): the overlay shows the line, and it gets at most 4 seeks a second. So
is the video of an app such as the YouTube TV app (E13-S12), through its media session.
Seeks are coalesced: at most one is in flight and only the latest target is sent next. A scrub ends by itself, as ``end`` at the
last target, when its client disconnects or sends nothing for ``SCRUB_IDLE_S`` (like held keys, FR-INPUT-08).
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from ..api import models as m

if TYPE_CHECKING:
    from ..app import HubContext
    from .app_player import AppPlayer, AppVideo
    from .playback import PlaybackService

log = logging.getLogger("pitv.scrub")

SCRUB_IDLE_S = 3.0
OSD_MS = 1500
BAR_CELLS = 24
PAGE_SEEK_GAP_S = 0.25  # a page player gets at most 4 seeks a second


class ScrubTarget(Protocol):
    """The video a scrub moves through: mpv's, or the one in a web page."""

    seek_gap_s: float

    @property
    def alive(self) -> bool: ...
    def seekable(self) -> tuple[float | None, bool, float] | None:
        """Position, paused and duration; None when there is nothing to scrub through."""
        ...

    def preview_wanted(self) -> bool: ...
    async def pause(self, paused: bool) -> None: ...
    async def preview(self, position: float) -> None: ...
    async def seek(self, position: float) -> None: ...
    async def show(self, text: str) -> None: ...
    async def show_result(self, position: float, duration: float) -> None: ...


class MpvTarget:
    seek_gap_s = 0.0

    def __init__(self, hub: HubContext, playback: PlaybackService) -> None:
        self.hub = hub
        self.pb = playback

    @property
    def alive(self) -> bool:
        return self.hub.backends.player.running

    def seekable(self) -> tuple[float | None, bool, float] | None:
        s = self.pb._s
        if not self.alive or not s.loaded or s.live or not s.duration:
            return None
        return s.position, s.paused, s.duration

    def preview_wanted(self) -> bool:
        mode = self.pb.cfg.scrub_preview
        if mode == "none":
            return False
        s = self.pb._s
        url = s.items[s.index].url if s.items and s.index < len(s.items) else ""
        return mode == "all" or not url.startswith(("http://", "https://"))

    async def pause(self, paused: bool) -> None:
        await self.hub.backends.player.command("set_property", "pause", paused)

    async def preview(self, position: float) -> None:
        await self.hub.backends.player.command("seek", position, "absolute+keyframes")

    async def seek(self, position: float) -> None:
        await self.hub.backends.player.command("seek", position, "absolute+exact")

    async def show(self, text: str) -> None:
        await self.hub.backends.player.command("show-text", text, OSD_MS)

    async def show_result(self, position: float, duration: float) -> None:
        await self.hub.backends.player.command("expand-properties", "show-text", "${time-pos} / ${duration}", OSD_MS)


class PageTarget:
    seek_gap_s = PAGE_SEEK_GAP_S

    def __init__(self, hub: HubContext) -> None:
        self.hub = hub

    @property
    def alive(self) -> bool:
        return self.hub.page_bridge is not None and self.hub.page_bridge.video is not None

    def seekable(self) -> tuple[float | None, bool, float] | None:
        v = self.hub.page_bridge.video if self.hub.page_bridge else None
        if v is None or v.live or not v.duration:
            return None
        return v.position, v.status in ("paused", "ended"), v.duration

    def preview_wanted(self) -> bool:
        return True

    async def _command(self, op: str, value: object = None) -> None:
        assert self.hub.page_bridge is not None
        await self.hub.page_bridge.command(op, value)

    async def pause(self, paused: bool) -> None:
        await self._command("pause" if paused else "play")

    async def preview(self, position: float) -> None:
        await self._command("seek_to", position)

    async def seek(self, position: float) -> None:
        await self._command("seek_to", position)

    async def show(self, text: str) -> None:
        await self.hub.backends.overlay.toast(text, "info", OSD_MS)

    async def show_result(self, position: float, duration: float) -> None:
        await self.show(f"{clock_text(position)} / {clock_text(duration)}")


class AppTarget:
    """The video of an app in front (E13-S12). It is bound to the video it was made for: a next video is not seeked."""

    seek_gap_s = PAGE_SEEK_GAP_S

    def __init__(self, hub: HubContext, player: AppPlayer) -> None:
        self.hub = hub
        self.player = player
        self._track = player.video.info.track_id if player.video else None

    def _video(self) -> AppVideo | None:
        v = self.player.video
        return v if v is not None and v.info.track_id == self._track else None

    @property
    def alive(self) -> bool:
        return self._video() is not None

    def seekable(self) -> tuple[float | None, bool, float] | None:
        v = self._video()
        if v is None or "seek" not in v.controls or not v.info.length:
            return None
        return v.info.position, v.info.status != "Playing", v.info.length

    def preview_wanted(self) -> bool:
        return True

    async def pause(self, paused: bool) -> None:
        v = self._video()
        if v is not None:
            media = self.hub.backends.media
            await (media.pause(v.bus_name) if paused else media.play(v.bus_name))

    async def preview(self, position: float) -> None:
        await self.seek(position)

    async def seek(self, position: float) -> None:
        v = self._video()
        if v is not None and v.info.track_id is not None:
            await self.hub.backends.media.set_position(v.bus_name, v.info.track_id, position)

    async def show(self, text: str) -> None:
        await self.hub.backends.overlay.toast(text, "info", OSD_MS)

    async def show_result(self, position: float, duration: float) -> None:
        await self.show(f"{clock_text(position)} / {clock_text(duration)}")


@dataclass
class _Scrub:
    on: ScrubTarget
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

    async def handle(self, session: str | None, v: m.ScrubValue, on: ScrubTarget | None = None) -> None:
        """``on`` matters for ``begin`` only: the other phases act on the video the scrub began with."""
        if v.phase == "begin":
            await self._begin(session, v.position, on or MpvTarget(self.hub, self.pb))
        elif v.phase == "move":
            await self._move(v.position)
        elif v.phase == "end":
            await self.finish(cancel=False)
        else:
            await self.finish(cancel=True)

    async def _begin(self, session: str | None, position: float | None, on: ScrubTarget) -> None:
        video = on.seekable()
        if video is None:
            raise m.ApiError("invalid_args", "Nothing seekable is playing")
        at, paused, duration = video
        previous = self._cur
        if previous is not None and type(previous.on) is not type(on):  # the other video: settle the old scrub first
            await self.finish(cancel=False)
            previous = None
        if previous is not None:  # another client takes over; what the first one paused is still ours to restore
            self._stop_tasks(previous)
            start, was_paused = previous.start, previous.was_paused
        else:
            start, was_paused = (at if at is not None else (position or 0.0)), paused
        target = self._clamp(position if position is not None else start, duration)
        cur = _Scrub(on, session, start, was_paused, target, duration, on.preview_wanted())
        self._cur = cur
        await on.pause(True)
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
            await cur.on.show(osd_text(cur.target, cur.start, cur.duration))
        except Exception as exc:
            log.debug("scrub OSD failed: %s", exc)

    async def _preview_loop(self, cur: _Scrub) -> None:
        """One seek in flight; when it returns, send the latest target if it moved."""
        while self._cur is cur and cur.sent != cur.target:
            target = cur.target
            cur.sent = target
            try:
                await cur.on.preview(target)
            except Exception as exc:
                log.debug("scrub preview seek failed: %s", exc)
                return
            if cur.on.seek_gap_s:
                await asyncio.sleep(cur.on.seek_gap_s)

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
        if not cur.on.alive:
            return
        final = cur.start if cancel else cur.target
        try:
            if cancel or cur.sent is not None or abs(final - cur.start) > 1.0:
                await cur.on.seek(final)
            await cur.on.pause(cur.was_paused)
            await cur.on.show_result(final, cur.duration)
        except Exception as exc:
            log.debug("scrub finish failed: %s", exc)

    async def session_closed(self, session_id: str) -> None:
        cur = self._cur
        if cur is not None and cur.session == session_id:
            await self.finish(cancel=False)

    def player_gone(self) -> None:
        self._drop(MpvTarget)

    def page_gone(self) -> None:
        self._drop(PageTarget)

    def app_gone(self) -> None:
        self._drop(AppTarget)

    def _drop(self, kind: type) -> None:
        cur = self._cur
        if cur is not None and isinstance(cur.on, kind):
            self._cur = None
            self._stop_tasks(cur)
