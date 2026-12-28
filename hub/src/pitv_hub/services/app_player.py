"""The video of an app such as the YouTube TV app, as a third player behind ``state.playback`` (E13-S12, ADR-024).

While an app that opens links is in front on the TV, its media session (MPRIS) is read once a second: title, channel, artwork,
position and length. Nothing is read while the app is not in front or no client is connected. Titles and addresses are never logged.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import logging
import os
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from ..api import models as m
from ..backends.base import MediaInfo
from ..config import AppEntry

if TYPE_CHECKING:
    from ..app import HubContext

log = logging.getLogger("pitv.app_player")

POLL_S = 1.0
LIST_GAP_S = 3.0  # listing the sessions starts processes: not on every read while the app has none
ARTWORK_PATH = "/api/v1/artwork/"
ARTWORK_KEPT = 4
BETWEEN_VIDEOS_S = 4.0  # how long the last video is still shown while the session has none


@dataclass(frozen=True)
class AppVideo:
    app: str  # apps.yaml id
    app_id: str  # its window
    bus_name: str
    info: MediaInfo
    thumbnail: str | None = None
    controls: tuple[str, ...] = ()


def has_video(info: MediaInfo | None) -> bool:
    """A session that says what it plays: a title and a picture, and not ``Stopped``.

    The picture matters. Between two videos VacuumTube's session shows the page's own title, "YouTube on TV" (in the owner's
    language), with no artwork (seen on the Pi, 2026-12-28)."""
    return info is not None and info.status != "Stopped" and bool(info.title) and info.art_url is not None


def controls_of(entry: AppEntry, info: MediaInfo) -> tuple[str, ...]:
    """What works for this video: the session's own abilities, plus the shortcuts apps.yaml names."""
    keys = entry.player_keys
    offered = {
        "seek": info.can_seek and info.length is not None and info.track_id is not None,
        "next": info.can_go_next,
        "previous": info.can_go_previous,
        "subtitles": keys is not None and keys.subtitles is not None,
        "speed_step": keys is not None and keys.speed_down is not None and keys.speed_up is not None,
    }
    return tuple(name for name, works in offered.items() if works)


def app_state(v: AppVideo) -> m.PlaybackState:
    info = v.info
    paused = info.status != "Playing"
    position = info.position
    if position is not None and info.length is not None:
        position = min(position, info.length)
    return m.PlaybackState(
        status="paused" if paused else "playing",
        item=m.PlaybackItem(id="app", url="", title=info.title[:300] or None, thumbnail=v.thumbnail, source="app"),
        position=position,
        duration=info.length,
        paused=paused,
        speed=1.0,  # unknown: the session always says 1, whatever the app's own speed is
        live=False,
        queue=[],
        player="app",
        app_player=m.AppPlayerInfo(app=v.app, artist=info.artist[:120] if info.artist else None, controls=list(v.controls)),
    )


def picture_type(data: bytes) -> str:
    return "image/png" if data.startswith(b"\x89PNG") else "image/jpeg"


class AppPlayer:
    def __init__(self, hub: HubContext, on_change: Callable[[], None]) -> None:
        self.hub = hub
        self.on_change = on_change
        self.video: AppVideo | None = None
        self.artworks: dict[str, bytes] = {}  # id -> picture, for GET /api/v1/artwork/{id}
        self._sessions: dict[str, str] = {}  # apps.yaml id -> bus name
        self._listed_at = -1e9
        self._seen_at = -1e9  # when the session last had a video
        self._art: tuple[str, str] | None = None  # the session's art url and the path it is served at
        self._lock = asyncio.Lock()
        self._wake = asyncio.Event()
        self._task: asyncio.Task[None] | None = None

    def front(self) -> AppEntry | None:
        """The link-opening app that is in front on the TV, as last seen."""
        apps = self.hub.apps_service
        front = self.hub.state.state.foreground.app_id
        if apps is None or not front:
            return None
        return next((a for a in apps.link_apps() if a.app_id == front), None)

    async def refresh(self, *, force: bool = False) -> None:
        """Read the session of the app in front. ``force`` looks for it again at once (a command is about to use it)."""
        async with self._lock:
            entry = self.front()
            video = await self._read(entry, force) if entry is not None else None
            if video == self.video:
                return
            if (video is None) != (self.video is None):
                log.info("app_video", extra={"app": video.app if video else "-", "shown": video is not None})
            self.video = video
        self.on_change()

    async def _read(self, entry: AppEntry, force: bool) -> AppVideo | None:
        media = self.hub.backends.media
        try:
            bus = self._sessions.get(entry.id)
            info = await media.read(bus) if bus else None
            # No session known, or it is gone (the app was restarted): look for it, but not every second.
            if info is None and (force or self.hub.clock.monotonic() - self._listed_at >= LIST_GAP_S):
                bus, info = await self._find(entry)
            if bus is None or info is None or info.status == "Stopped":
                return None
            now = self.hub.clock.monotonic()
            if not has_video(info):
                # Going to the next video: the last one stays for a moment, so the phones' player does not blink away and back.
                last = self.video
                return last if last is not None and last.bus_name == bus and now - self._seen_at < BETWEEN_VIDEOS_S else None
            self._seen_at = now
            thumbnail = await self._thumbnail(info.art_url)
        except Exception as exc:
            log.debug("media session not read: %s", type(exc).__name__)
            return None
        return AppVideo(entry.id, entry.app_id, bus, info, thumbnail, controls_of(entry, info))

    async def _find(self, entry: AppEntry) -> tuple[str | None, MediaInfo | None]:
        media = self.hub.backends.media
        self._listed_at = self.hub.clock.monotonic()
        self._sessions.pop(entry.id, None)
        program = os.path.basename(entry.command[0])[:15] if entry.command else ""
        found: tuple[str | None, MediaInfo | None] = (None, None)
        for player in await media.players():
            if player.process != program:
                continue
            info = await media.read(player.bus_name)
            if info is None:
                continue
            found = (player.bus_name, info)
            if has_video(info):
                break
        if found[0] is not None:
            self._sessions[entry.id] = found[0]
        return found

    async def _thumbnail(self, art_url: str | None) -> str | None:
        """A web address is passed on. A file on the Pi is read and served by the hub, because a phone cannot open it."""
        if not art_url:
            return None
        if art_url.startswith("https://"):
            return art_url
        if self._art is not None and self._art[0] == art_url:
            return self._art[1]
        data = await self.hub.backends.media.artwork(art_url)
        if data is None:
            return None  # not written yet, or not ours to read: tried again on the next read
        key = hashlib.sha256(data).hexdigest()[:32]
        self.artworks.pop(key, None)
        self.artworks[key] = data
        while len(self.artworks) > ARTWORK_KEPT:
            del self.artworks[next(iter(self.artworks))]
        self._art = (art_url, ARTWORK_PATH + key)
        return self._art[1]

    # ------------------------------------------------------------------ following
    def wake(self) -> None:
        """The foreground changed: do not wait for the next tick."""
        self._wake.set()

    async def _loop(self) -> None:
        while True:
            self._wake.clear()
            if self.hub.bus.subscriber_count > 0 and (self.video is not None or self.front() is not None):
                try:
                    await self.refresh()
                except Exception:
                    log.exception("following the media session failed")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._wake.wait(), POLL_S)

    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self._loop(), name="app-player")

    async def stop(self) -> None:
        task, self._task = self._task, None
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
