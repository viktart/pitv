"""Screen mirroring commands and state (E12-S02, S04, S05).

The AirPlay receiver on/off choice persists in ``state_dir/mirroring.json`` (config.yaml holds the default; the
hub never rewrites the user's YAML). The paired Android serial persists there too.
"""

from __future__ import annotations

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
