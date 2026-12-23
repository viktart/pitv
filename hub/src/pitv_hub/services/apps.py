"""Apps registry views plus launch/focus/close and running-state tracking (E06-S02)."""

from __future__ import annotations

import logging
import os
import secrets
from typing import TYPE_CHECKING, Any

from ..api import models as m
from ..api.commands import CommandContext
from ..config import AppEntry
from .windows import LAUNCHER_APP_ID, MPV_APP_ID

if TYPE_CHECKING:
    from ..app import HubContext

log = logging.getLogger("pitv.apps")

WEB_FULLSCREEN_FLAGS = ["--start-fullscreen"]  # refined by E13-S01
EXTENSION_MARKER = "browser-extension"  # in the config directory: the extension folder, written by the installer (E13-S11)
EXTENSION_FLAG = "--load-extension="


def browser_argv(hub: HubContext, name: str) -> list[str]:
    """The command of a browser from config.yaml. Brave also loads the page-video extension once the installer has set it up."""
    command = list(hub.config.bundle.config.browser.browsers[name].command)
    if not os.path.basename(command[0]).startswith("brave"):
        return command  # the DRM browsers never get it
    try:
        folder = (hub.config.config_dir / EXTENSION_MARKER).read_text(encoding="utf-8").strip()
    except OSError:
        return command
    if not folder or not os.path.isdir(folder):
        return command
    for i, arg in enumerate(command):
        if arg.startswith(EXTENSION_FLAG):  # the owner loads extensions of their own this way: add ours to the list
            command[i] = f"{arg},{folder}"
            return command
    return [*command, EXTENSION_FLAG + folder]


class AppService:
    def __init__(self, hub: HubContext) -> None:
        self.hub = hub
        self._window_ids: set[str] = set()  # app_ids of open windows, refreshed by ``refresh``

    # ---------------------------------------------------------------- lookup
    def entry(self, app_id: str) -> AppEntry:
        for a in self.hub.config.bundle.apps:
            if a.id == app_id:
                return a
        raise m.ApiError("not_found", f"Unknown app '{app_id}'")

    def _browser_cfg(self, entry: AppEntry) -> tuple[str, list[str], str]:
        cfg = self.hub.config.bundle.config.browser
        name = entry.browser or cfg.default
        if name not in cfg.browsers:
            raise m.ApiError("invalid_args", f"Unknown browser '{name}' for app '{entry.id}'")
        return name, browser_argv(self.hub, name), cfg.browsers[name].app_id

    def _window_app_id(self, entry: AppEntry) -> str:
        if entry.app_id:
            return entry.app_id
        if entry.kind in ("web", "browser"):
            return self._browser_cfg(entry)[2]
        return ""

    def is_running(self, entry: AppEntry) -> bool:
        if self.hub.backends.process.is_running(f"app:{entry.id}"):
            return True
        wid = self._window_app_id(entry)
        return bool(wid) and wid in self._window_ids

    async def refresh(self) -> None:
        try:
            self._window_ids = {w.app_id for w in await self.hub.backends.windows.list()}
        except Exception as exc:
            log.debug("window list failed: %s", exc)

    async def list_apps(self) -> list[m.App]:
        await self.refresh()
        return [
            m.App(id=a.id, title=a.title, icon=a.icon, kind=a.kind, running=self.is_running(a))
            for a in self.hub.config.bundle.apps
            if not getattr(a, "hidden", False)
        ]

    # --------------------------------------------------------------- launch
    def _argv(self, entry: AppEntry) -> list[str]:
        if entry.kind == "command":
            assert entry.command is not None
            return [os.path.expanduser(a) if a.startswith("~") else a for a in entry.command]
        _, cmd, _ = self._browser_cfg(entry)
        if entry.kind == "web":
            assert entry.url is not None
            return [*cmd, *WEB_FULLSCREEN_FLAGS, entry.url]
        return list(cmd)

    # ------------------------------------------------ links and sound (E13-S10)
    def link_apps(self) -> list[AppEntry]:
        """Apps that open links (``url_args``): the YouTube TV app. They can play on their own, so the hub silences them."""
        return [a for a in self.hub.config.bundle.apps if a.kind == "command" and a.url_args and a.command]

    def open_link_argv(self, entry: AppEntry, url: str) -> tuple[list[str], str]:
        """argv and process name to hand a link to an app. A running app is not spawned again under its own name (the process backend
        would ignore it): a short-lived second process hands the link to the first and exits."""
        base = f"app:{entry.id}"
        name = base if not self.hub.backends.process.is_running(base) else f"{base}:link:{secrets.token_hex(2)}"
        return [os.path.expanduser(a) if a.startswith("~") else a for a in entry.url_argv(url)], name

    async def pause_link_apps(self) -> int:
        """Pause every playing media session of the link-opening apps (MPRIS ``Pause``: idempotent). Returns how many were paused."""
        wanted = {os.path.basename(a.command[0])[:15] for a in self.link_apps() if a.command}
        if not wanted:
            return 0
        paused = 0
        try:
            for player in await self.hub.backends.media.players():
                if player.process in wanted and player.status == "Playing":
                    await self.hub.backends.media.pause(player.bus_name)
                    paused += 1
        except Exception as exc:
            log.warning("could not pause the YouTube app: %s", exc)
        return paused

    async def link_app_in_front(self) -> bool:
        fid = await self.hub.backends.windows.focused_app_id()
        return fid is not None and any(a.app_id == fid for a in self.link_apps())

    async def launch(self, ctx: CommandContext, a: m.LaunchArgs) -> dict[str, Any]:
        entry = self.entry(a.app)
        if entry.kind == "builtin":
            assert self.hub.windows_service is not None
            await self.hub.windows_service.navigate("home" if entry.builtin == "home" else "desktop")
            return {"result": "launched"}
        await self.refresh()
        wid = self._window_app_id(entry)
        if self.is_running(entry) and entry.single_instance and wid and await self.hub.backends.windows.focus(wid):
            log.info("focused running app", extra={"app": entry.id})
            return {"result": "focused"}
        # Fresh start. The process name is per app, so a second launch of a multi-instance app reuses the entry only if it exited.
        name = f"app:{entry.id}"
        if self.hub.backends.process.is_running(name) and not entry.single_instance:
            name = f"app:{entry.id}:{ctx.session or 'x'}"
        await self.hub.backends.process.spawn(self._argv(entry), None, name)
        log.info("launched app", extra={"app": entry.id, "by": ctx.principal.name})
        return {"result": "launched"}

    async def close_front(self) -> None:
        """Close whatever is in front: an app, the browser, a terminal, or the player. Never the launcher."""
        windows = self.hub.backends.windows
        front = await windows.focused_app_id()
        if not front or front == LAUNCHER_APP_ID:
            raise m.ApiError("invalid_args", "Nothing to close", details={"reason": "nothing"})
        if front == MPV_APP_ID and self.hub.backends.player.running:
            await self.hub.backends.player.stop()
            return
        closed = await windows.close(front)
        for a in self.hub.config.bundle.apps:
            if not closed and a.app_id == front and self.hub.backends.process.is_running(f"app:{a.id}"):
                await self.hub.backends.process.terminate(f"app:{a.id}")
                closed = True
        if not closed:
            raise m.ApiError("unavailable", "The app did not close")

    async def close(self, _ctx: CommandContext, a: m.CloseArgs) -> dict[str, Any]:
        if a.app is None:
            await self.close_front()
            return {}
        entry = self.entry(a.app)
        if entry.kind == "builtin":
            raise m.ApiError("invalid_args", "Built-in tiles cannot be closed")
        wid = self._window_app_id(entry)
        closed = bool(wid) and await self.hub.backends.windows.close(wid)
        if not closed and self.hub.backends.process.is_running(f"app:{entry.id}"):
            await self.hub.backends.process.terminate(f"app:{entry.id}")
        return {}


def register(hub: HubContext) -> AppService:
    svc = AppService(hub)
    hub.commands.register("launch", m.LaunchArgs, svc.launch)
    hub.commands.register("close_app", m.CloseArgs, svc.close)
    hub.apps_service = svc
    return svc
