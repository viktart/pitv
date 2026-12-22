"""Foreground tracking and Home / Desktop / TV navigation (E06-S05, S06).

TV mode: the launcher is the home screen. Desktop mode: the normal Pi OS desktop is visible. ``nav`` is the only
way to switch; apps that exit fall back to the current mode's "home" so there are no dead ends.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from typing import TYPE_CHECKING, Any, Literal

from ..api import models as m
from ..api.commands import CommandContext

if TYPE_CHECKING:
    from ..app import HubContext

log = logging.getLogger("pitv.windows")

LAUNCHER_APP_ID = "pitv-launcher"
MPV_APP_ID = "mpv"
POLL_S = 0.5  # while clients are busy
QUIET_POLL_S = 3.0  # while they only sit connected: foreground changes show up a little late, the CPU stays low
Mode = Literal["tv", "desktop"]


class WindowService:
    def __init__(self, hub: HubContext) -> None:
        self.hub = hub
        self.mode: Mode = "tv"
        self._task: asyncio.Task[None] | None = None
        self._last: tuple[str, str] | None = None

    # ------------------------------------------------------------ classification
    def classify(self, app_id: str | None) -> m.Foreground:
        if not app_id:
            return m.Foreground(app="desktop", app_id="")
        if app_id == LAUNCHER_APP_ID:
            return m.Foreground(app="launcher", app_id=app_id)
        if app_id == MPV_APP_ID:
            return m.Foreground(app="mpv", app_id=app_id)
        for a in self.hub.config.bundle.apps:
            if a.app_id and a.app_id == app_id:
                return m.Foreground(app=a.id, app_id=app_id)
        for name, b in self.hub.config.bundle.config.browser.browsers.items():
            if b.app_id == app_id:
                return m.Foreground(app=name, app_id=app_id)
        if app_id in ("uxplay", "scrcpy"):
            return m.Foreground(app="mirroring", app_id=app_id)
        if app_id.startswith(("pcmanfm", "lxpanel", "wf-panel", "org.kde.", "foot", "lxterminal")):
            return m.Foreground(app="desktop", app_id=app_id)
        return m.Foreground(app="unknown", app_id=app_id)

    async def poll_once(self) -> None:
        try:
            app_id = await self.hub.backends.windows.focused_app_id()
        except Exception as exc:
            log.debug("focused_app_id() failed: %s", exc)
            return
        fg = self.classify(app_id)
        key = (fg.app, fg.app_id)
        if key != self._last:
            self._last = key
            self.hub.state.set_foreground(fg)
            if self.hub.playback is not None:
                self.hub.playback.on_foreground_changed()  # a video in a web page is "now playing" only while the browser is in front
            self.hub.activity.touch()  # something is happening on the TV: keep looking closely for a while
        await self._no_dead_ends(app_id)

    async def _no_dead_ends(self, focused: str | None) -> None:
        """If nothing visible is focused (an app just exited), return to the current mode's home."""
        if focused is not None:
            return
        wins = await self.hub.backends.windows.list()
        if self.mode == "tv" and any(w.app_id == LAUNCHER_APP_ID for w in wins):
            await self.hub.backends.windows.focus(LAUNCHER_APP_ID)

    async def _loop(self) -> None:
        wake = self.hub.activity.waiter()
        while True:
            if self.hub.bus.subscriber_count > 0 or self._last is None:
                await self.poll_once()
            await self.hub.activity.nap(wake, POLL_S, QUIET_POLL_S)

    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self._loop(), name="foreground-poll")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None

    # ------------------------------------------------------------------- nav
    async def navigate(self, to: Literal["home", "desktop", "tv"]) -> None:
        w = self.hub.backends.windows
        if to == "desktop":
            self.mode = "desktop"
            for win in await w.list():
                if win.app_id == LAUNCHER_APP_ID or win.fullscreen:
                    await w.minimize(win.app_id)
        else:
            self.mode = "tv"
            if to == "home" and self.hub.playback is not None:
                await self.hub.playback.on_home()
            focused = await w.focused()
            if to == "home" and focused is not None and focused.app_id not in (LAUNCHER_APP_ID, MPV_APP_ID):
                await w.minimize(focused.app_id)
            elif to == "home" and focused is not None and focused.app_id == MPV_APP_ID and self.hub.backends.player.running:
                await w.minimize(MPV_APP_ID)  # home_behavior=background keeps it playing behind the launcher
            if not await w.focus(LAUNCHER_APP_ID):
                log.warning("launcher window not found")
            else:
                await w.set_fullscreen(LAUNCHER_APP_ID, True)
            if to == "home" and self.hub.apps_service is not None and self.hub.config.bundle.config.playback.home_behavior != "background":
                await self.hub.apps_service.pause_link_apps()  # the YouTube app keeps playing behind the launcher otherwise (ADR-022)
        await self.poll_once()

    async def nav(self, _ctx: CommandContext, a: m.NavArgs) -> dict[str, Any]:
        await self.navigate(a.to)
        return {}


def register(hub: HubContext) -> WindowService:
    svc = WindowService(hub)
    hub.commands.register("nav", m.NavArgs, svc.nav)
    hub.windows_service = svc
    return svc
