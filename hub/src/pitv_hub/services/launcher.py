"""Render the Flex Launcher config from apps.yaml (E06-S03).

Entry syntax (docs/configuration.md of Flex Launcher): ``EntryN=title;icon_path;command``. ``;`` cannot appear in
a title or command, so titles are sanitized. Every tile runs ``pitvctl launch <id>``. ``~`` is not expanded by
Flex Launcher, so absolute paths are written.
"""

from __future__ import annotations

import os
from pathlib import Path

from ..config import AppEntry

TEMPLATE = Path(__file__).resolve().parents[4] / "pi" / "flex-launcher" / "config.ini.tmpl"


def _clean(text: str) -> str:
    return text.replace(";", ",").replace("\n", " ").strip()


def render(
    apps: list[AppEntry], *, icon_dir: Path, pitvctl: str = "pitvctl", backgrounds_dir: Path | None = None, template: Path = TEMPLATE
) -> str:
    entries = [
        f"Entry{i}={_clean(a.title)};{icon_dir / (a.id + '.png')};{pitvctl} launch {a.id}"
        for i, a in enumerate((a for a in apps if not a.hidden), start=1)
    ]
    if backgrounds_dir is not None and backgrounds_dir.is_dir() and any(backgrounds_dir.iterdir()):
        mode, extra = "Slideshow", f"SlideshowDirectory={backgrounds_dir}"
    else:
        mode, extra = "Color", ""
    return (
        template.read_text()
        .replace("@@BACKGROUND_MODE@@", mode)
        .replace("@@BACKGROUND_EXTRA@@", extra)
        .replace("@@ENTRIES@@", "\n".join(entries))
    )


def write_icons(apps: list[AppEntry], icon_dir: Path, custom_dir: Path | None = None) -> bool:
    """Write ``<id>.png`` for every visible app. A file ``<custom_dir>/<id>.png`` replaces the generated glyph.

    Returns True when any file changed (the launcher then needs a restart to reload its images).
    """
    from ..icons import render_icon

    changed = False
    icon_dir.mkdir(parents=True, exist_ok=True)
    for app in apps:
        if app.hidden:
            continue
        custom = custom_dir / f"{app.id}.png" if custom_dir is not None else None
        data = custom.read_bytes() if custom is not None and custom.is_file() else render_icon(app.icon)
        dest = icon_dir / f"{app.id}.png"
        if dest.exists() and dest.read_bytes() == data:
            continue
        tmp = dest.with_suffix(".tmp")
        tmp.write_bytes(data)
        os.replace(tmp, dest)
        changed = True
    return changed


def write(text: str, dest: Path) -> bool:
    """Atomic write; returns True when the content changed (the launcher then needs a restart)."""
    if dest.exists() and dest.read_text() == text:
        return False
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".tmp")
    tmp.write_text(text)
    os.replace(tmp, dest)
    return True


# ------------------------------------------------------------------ supervision (E06-S04)

import asyncio  # noqa: E402
import contextlib  # noqa: E402
import logging  # noqa: E402
from typing import TYPE_CHECKING, Any  # noqa: E402

if TYPE_CHECKING:
    from ..app import HubContext

log = logging.getLogger("pitv.launcher")

BACKOFF_START_S = 1.0
BACKOFF_MAX_S = 10.0
STABLE_AFTER_S = 30.0  # a launcher that ran this long resets the backoff


class LauncherSupervisor:
    """Starts the launcher and restarts it if it exits (backoff 1 s -> 10 s)."""

    NAME = "launcher"

    def __init__(self, hub: HubContext, argv: list[str], env: dict[str, str] | None = None) -> None:
        self.hub = hub
        self.argv = argv
        self.env = env or {
            "SDL_VIDEODRIVER": "wayland",
            "SDL_VIDEO_WAYLAND_WMCLASS": "pitv-launcher",
        }  # DISPLAY is set (XWayland), so SDL would pick x11
        self._delay = BACKOFF_START_S
        self._started_at = 0.0
        self._pending: asyncio.Task[None] | None = None
        self._stopping = False
        self.restarts = 0
        hub.backends.process.subscribe(self._on_exit)

    async def start(self) -> None:
        self._stopping = False
        self._started_at = self.hub.clock.monotonic()
        await self.hub.backends.process.spawn(self.argv, self.env, self.NAME)

    async def restart(self) -> None:
        """Used after a config re-render so the launcher picks it up."""
        await self.hub.backends.process.terminate(self.NAME)  # the exit callback respawns it

    async def stop(self) -> None:
        self._stopping = True
        if self._pending:
            self._pending.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._pending
        await self.hub.backends.process.terminate(self.NAME)

    def _on_exit(self, ev: Any) -> None:
        if ev.name != self.NAME or self._stopping:
            return
        if self.hub.clock.monotonic() - self._started_at >= STABLE_AFTER_S:
            self._delay = BACKOFF_START_S
        delay = self._delay
        self._delay = min(self._delay * 2, BACKOFF_MAX_S)
        log.warning("launcher exited; restarting", extra={"code": ev.code, "in_s": delay})
        self._pending = asyncio.get_running_loop().create_task(self._respawn(delay))

    async def _respawn(self, delay: float) -> None:
        await asyncio.sleep(delay)
        if not self._stopping:
            self.restarts += 1
            await self.start()
