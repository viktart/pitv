"""Apps registry views plus launch/focus/close and running-state tracking (E06-S02)."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from ..api import models as m
from ..api.commands import CommandContext
from ..config import AppEntry

if TYPE_CHECKING:
    from ..app import HubContext

log = logging.getLogger("pitv.apps")

WEB_FULLSCREEN_FLAGS = ["--start-fullscreen"]  # refined by E13-S01


def list_actions(hub: HubContext) -> list[m.Action]:
    hidden = set(hub.config.bundle.config.actions.hide_builtins)
    return [
        m.Action(id=a.id, title=a.title, icon=a.icon, confirm=a.confirm, output=a.output, group=a.group)
        for a in hub.config.bundle.actions
        if a.id not in hidden
    ]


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
        b = cfg.browsers[name]
        return name, b.command, b.app_id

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
            return list(entry.command)
        _, cmd, _ = self._browser_cfg(entry)
        if entry.kind == "web":
            assert entry.url is not None
            return [*cmd, *WEB_FULLSCREEN_FLAGS, entry.url]
        return list(cmd)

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

    async def close(self, _ctx: CommandContext, a: m.LaunchArgs) -> dict[str, Any]:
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
    hub.commands.register("close_app", m.LaunchArgs, svc.close)
    hub.apps_service = svc
    return svc
