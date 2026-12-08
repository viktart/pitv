"""Screen mirroring commands and state (E12-S02, S04, S05).

The AirPlay receiver on/off choice persists in ``state_dir/mirroring.json`` (config.yaml holds the default; the
hub never rewrites the user's YAML). The paired Android serial persists there too.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
from typing import TYPE_CHECKING, Any

from ..api import models as m
from ..api.commands import CommandContext

if TYPE_CHECKING:
    from ..app import HubContext

log = logging.getLogger("pitv.mirror")


class MirrorService:
    def __init__(self, hub: HubContext) -> None:
        self.hub = hub
        self._file = hub.config.state_dir / "mirroring.json"
        self._data: dict[str, Any] = self._load()
        hub.backends.process.subscribe(self._on_process_exit)

    def _load(self) -> dict[str, Any]:
        try:
            data = json.loads(self._file.read_text())
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save(self) -> None:
        self._file.parent.mkdir(parents=True, exist_ok=True)
        self._file.write_text(json.dumps(self._data))
        os.chmod(self._file, 0o600)

    @property
    def airplay_wanted(self) -> bool:
        v = self._data.get("airplay_enabled")
        return bool(v) if v is not None else bool(self.hub.config.bundle.config.mirroring.airplay_enabled)

    async def state(self) -> m.MirroringState:
        st = await self.hub.backends.mirror.airplay_status()
        android_active = self.hub.backends.process.is_running("scrcpy")
        return m.MirroringState(
            airplay=m.AirplayState(enabled=st.enabled, active=st.active, client=st.client),
            android=m.AndroidMirrorState(active=android_active, device=self._data.get("android_device") if android_active else None),
        )

    async def publish(self) -> m.MirroringState:
        s = await self.state()
        self.hub.state.set_mirroring(s)
        return s

    async def handle(self, ctx: CommandContext, a: m.MirrorArgs) -> dict[str, Any]:
        b = self.hub.backends.mirror
        if a.op in ("airplay_enable", "airplay_disable"):
            enabled = a.op == "airplay_enable"
            await b.airplay_set(enabled)
            self._data["airplay_enabled"] = enabled
            self._save()
        elif a.op == "android_pair":
            host = a.host or ctx.remote_ip
            if not host or a.port is None or not a.code:
                raise m.ApiError("invalid_args", "android_pair needs port and code (host defaults to this phone's address)")
            if not await b.android_pair(host, a.port, a.code):
                raise m.ApiError("invalid_code", "Pairing with the phone failed. Check the code and port.")
            self._data["android_host"] = host
            self._save()
        elif a.op == "android_start":
            host = a.host or self._data.get("android_host") or ctx.remote_ip
            if not host:
                raise m.ApiError("invalid_args", "Pair the phone first")
            serial = await b.android_connect(host, a.port or 0)
            self._data["android_device"] = serial
            self._save()
            await b.android_start(serial)
        elif a.op == "android_stop":
            await b.android_stop()
        return (await self.publish()).model_dump(mode="json")

    def _on_process_exit(self, ev: Any) -> None:
        if ev.name == "scrcpy":
            import asyncio

            asyncio.get_running_loop().create_task(self.publish())


def register(hub: HubContext) -> MirrorService:
    svc = MirrorService(hub)
    hub.commands.register("mirror", m.MirrorArgs, svc.handle)
    hub.mirror_service = svc
    return svc


# ---------------------------------------------------- UxPlay session awareness (E12-S03)

import re  # noqa: E402

# UxPlay's wording varies by version; keep the patterns loose and verify on the device (spike E12-S01).
_CONNECT = re.compile(r"(?:accepted\s+\S+\s+client\s+on\s+socket|connection\s+opened|client\s+connected)", re.I)
_NAME = re.compile(r"(?:client\s+name|device\s+name|connecting\s+to\s+client)[:=\s]+(.+?)\s*$", re.I)
_CLOSE = re.compile(r"(?:connection\s+closed|client\s+disconnected|teardown|stopping\s+(?:video|audio))", re.I)


_PLIST_KEY = re.compile(r"<key>([^<]*)</key>")
_PLIST_STRING = re.compile(r"<string>([^<]*)</string>")


class ClientNameTracker:
    """Finds the phone's name in UxPlay's plist dump (verified on the device, spike E12-S01).

    UxPlay logs the client's SETUP request as plist lines. The client's own name is the ``<string>`` after
    ``<key>name</key>`` that is directly followed by ``<key>sessionCorrelationUUID</key>``; other ``name`` keys in
    the log are our own reply ("Pi TV") or stream details.
    """

    def __init__(self) -> None:
        self._expect_string = False
        self._candidate: str | None = None

    def feed(self, line: str) -> str | None:
        if key := _PLIST_KEY.search(line):
            name, self._candidate = self._candidate, None
            self._expect_string = key.group(1) == "name"
            if key.group(1) == "sessionCorrelationUUID" and name:
                return name
            return None
        if self._expect_string and (val := _PLIST_STRING.search(line)):
            self._candidate = val.group(1).strip() or None
            self._expect_string = False
        return None


def parse_uxplay_line(line: str) -> tuple[str, str | None] | None:
    """Returns ("name", client) for a client name line, ("connect", None), ("disconnect", None) or None."""
    if (nm := _NAME.search(line)) and nm.group(1):
        return ("name", nm.group(1).strip("'\" "))
    if _CLOSE.search(line):
        return ("disconnect", None)
    if _CONNECT.search(line):
        return ("connect", None)
    return None


class MirrorSessionWatcher:
    """Turns UxPlay journal lines into state: pause mpv and toast on connect, restore on disconnect (FR-MIRROR-05)."""

    def __init__(self, hub: HubContext) -> None:
        self.hub = hub
        self.active = False
        self.client: str | None = None
        self._paused_by_us = False
        self._prev_app_id: str | None = None
        self._names = ClientNameTracker()

    async def on_line(self, line: str) -> None:
        ev = parse_uxplay_line(line)
        if ev is None and (plist_name := self._names.feed(line)):
            ev = ("name", plist_name)
        elif ev is not None:
            self._names.feed(line)
        if ev is None:
            return
        kind, value = ev
        if kind == "name":
            self.client = value
            if self.active:
                await self._publish()
            return
        if kind == "connect" and not self.active:
            self.active = True
            await self._on_connect()
        elif kind == "disconnect" and self.active:
            self.active = False
            self.client = None
            await self._restore_focus()
            if self._paused_by_us:
                self._paused_by_us = False
                if self.hub.state.snapshot().playback.paused:
                    with contextlib.suppress(RuntimeError):
                        await self.hub.backends.player.command("set_property", "pause", False)
        await self._publish()

    async def _on_connect(self) -> None:
        fg = self.hub.state.snapshot().foreground
        self._prev_app_id = fg.app_id if fg.app not in ("mirroring", "unknown") and fg.app_id else None
        pb = self.hub.state.snapshot().playback
        if pb.status == "playing" and not pb.paused:
            with contextlib.suppress(RuntimeError):
                await self.hub.backends.player.command("set_property", "pause", True)
                self._paused_by_us = True
        who = self.client or "a device"
        await self.hub.backends.overlay.toast(f"Mirroring from {who}")

    async def _restore_focus(self) -> None:
        prev, self._prev_app_id = self._prev_app_id, None
        if prev is None:
            return
        with contextlib.suppress(Exception):
            if any(w.app_id == prev for w in await self.hub.backends.windows.list()):
                await self.hub.backends.windows.focus(prev)

    async def _publish(self) -> None:
        cur = self.hub.state.snapshot().mirroring
        self.hub.state.set_mirroring(
            cur.model_copy(update={"airplay": cur.airplay.model_copy(update={"active": self.active, "client": self.client})})
        )

    # Polling the journal with a cursor file is cheap (one short process every POLL_S, only while AirPlay is on)
    # and needs no streaming API from the process backend.
    POLL_S = 2.0

    def journal_argv(self, cursor_file: str) -> list[str]:
        return ["journalctl", "--user", "-u", "pitv-uxplay.service", "-o", "cat", "--no-pager", f"--cursor-file={cursor_file}"]

    async def poll_once(self, cursor_file: str) -> None:
        r = await self.hub.backends.process.run(self.journal_argv(cursor_file), timeout=5, max_output=65536)
        for line in r.output.splitlines():
            await self.on_line(line)

    async def run(self) -> None:
        cursor = str(self.hub.config.state_dir / "uxplay.cursor")
        while True:
            try:
                await self.poll_once(cursor)
            except Exception as exc:  # never let journal trouble stop the hub
                log.debug("uxplay journal poll failed: %s", exc)
            await asyncio.sleep(self.POLL_S)
