"""Volume, audio outputs, TV (CEC) commands and their state events (E07-S01, S03)."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import re
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..api import models as m
from ..api.commands import CommandContext
from ..backends.base import SinkInfo, VolumeInfo
from ..edid import parse_edid

if TYPE_CHECKING:
    from ..app import HubContext

log = logging.getLogger("pitv.audio")

POLL_S = 1.0  # while clients are busy
QUIET_POLL_S = 8.0  # while they only sit connected
TV_POLL_S = 30.0  # how often state.tv is read again while clients are connected (the TV's power, CEC and EDID can change)
PRONTO_KEYS = {"power", "power_on", "power_off", "input"}
PRONTO_MAX_BYTES = 1024
PRONTO_RE = re.compile(r"[0-9a-fA-F]{4}(?:\s+[0-9a-fA-F]{4})+")
SET_ID_RE = re.compile(r"[A-Za-z0-9_.-]{1,64}")
DEFAULT_STEP = 5


def _state(v: VolumeInfo) -> m.VolumeState:
    return m.VolumeState(level=v.level, muted=v.muted, sink=m.SinkRef(id=v.sink.id, name=v.sink.name) if v.sink else None)


class AudioService:
    def __init__(self, hub: HubContext) -> None:
        self.hub = hub
        self._task: asyncio.Task[None] | None = None
        self._last_tv: m.TvState | None = None

    async def _publish(self, v: VolumeInfo, *, overlay: bool) -> dict[str, Any]:
        state = _state(v)
        if state != self.hub.state.snapshot().volume:
            self.hub.state.set_volume(state)
        if overlay:
            try:
                await self.hub.backends.overlay.volume(v.level, v.muted)
            except Exception:
                log.debug("overlay unavailable for volume bar")
        return {"level": v.level, "muted": v.muted}

    async def volume(self, _ctx: CommandContext, a: m.VolumeArgs) -> dict[str, Any]:
        b = self.hub.backends.audio
        if a.op == "set":
            if a.value is None or not 0 <= a.value <= 100:
                raise m.ApiError("invalid_args", "set needs value 0-100")
            v = await b.set_volume(a.value)
        elif a.op == "step":
            v = await b.step(a.value if a.value is not None else DEFAULT_STEP)
        elif a.op == "mute":
            v = await b.set_mute(True)
        elif a.op == "unmute":
            v = await b.set_mute(False)
        else:
            v = await b.set_mute(not (await b.volume()).muted)
        return await self._publish(v, overlay=True)

    async def audio_output(self, _ctx: CommandContext, a: m.AudioOutputArgs) -> dict[str, Any]:
        b = self.hub.backends.audio
        if a.op == "set":
            if not a.sink_id:
                raise m.ApiError("invalid_args", "set needs sink_id")
            try:
                await self._publish(await b.set_default_sink(a.sink_id), overlay=False)
            except KeyError:
                raise m.ApiError("not_found", f"No audio output '{a.sink_id}'") from None
        return {"sinks": [_sink(s) for s in await b.sinks()]}

    # ------------------------------------------------------------------- tv
    async def tv_state(self) -> m.TvState:
        cec = self.hub.backends.cec
        brand = model = None
        try:
            ident = parse_edid(await self.hub.backends.display.edid())
        except Exception as exc:
            log.debug("EDID unreadable: %s", exc)
            ident = None
        if ident is not None:
            brand, model = ident.manufacturer, ident.model
        ir = self._load_ir()
        if not cec.available:
            return m.TvState(power="unknown", active_source=False, cec_available=False, brand=brand, model=model, ir=ir)
        return m.TvState(
            power=await cec.power_status(), active_source=await cec.active_source(), cec_available=True, brand=brand, model=model, ir=ir
        )

    # The chosen infrared code set lives in the state directory, not in a user config file (E10-S12).
    @property
    def _ir_file(self) -> Path:
        return self.hub.config.state_dir / "tv-ir.json"

    def _load_ir(self) -> m.TvIrSet | None:
        try:
            return m.TvIrSet.model_validate_json(self._ir_file.read_text())
        except (OSError, ValueError):
            return None

    def _save_ir(self, ir: m.TvIrSet | None) -> None:
        if ir is None:
            self._ir_file.unlink(missing_ok=True)
            return
        self._ir_file.parent.mkdir(parents=True, exist_ok=True)
        self._ir_file.write_text(ir.model_dump_json(exclude_none=True))
        os.chmod(self._ir_file, 0o600)

    @staticmethod
    def _validated_ir(a: m.TvArgs) -> m.TvIrSet:
        if a.pronto is not None:
            has_power = "power" in a.pronto or ("power_on" in a.pronto and "power_off" in a.pronto)
            if a.set_id is not None or not set(a.pronto) <= PRONTO_KEYS or not has_power:
                raise m.ApiError("invalid_args", "pronto needs power (or power_on and power_off), and may add input")
            for key, code in a.pronto.items():
                if len(code.encode()) > PRONTO_MAX_BYTES or not PRONTO_RE.fullmatch(code.strip()):
                    raise m.ApiError("invalid_args", f"pronto {key} is not a Pronto hex code of at most 1 KB")
            return m.TvIrSet(pronto={k: " ".join(v.split()) for k, v in a.pronto.items()})
        if not a.set_id or not SET_ID_RE.fullmatch(a.set_id) or a.table_version is None or a.table_version < 1:
            raise m.ApiError("invalid_args", "ir_set needs set_id and table_version, or pronto")
        return m.TvIrSet(set_id=a.set_id, table_version=a.table_version)

    async def tv(self, _ctx: CommandContext, a: m.TvArgs) -> dict[str, Any]:
        cec = self.hub.backends.cec
        if a.op == "ir_set":
            self._save_ir(self._validated_ir(a))
        elif a.op == "ir_clear":
            self._save_ir(None)
        elif a.op != "status" and not cec.available:
            raise m.ApiError("unavailable", "No HDMI-CEC device available")
        if a.op == "wake":
            await cec.wake()
        elif a.op == "standby":
            await cec.standby()
        elif a.op == "activate_input":
            await cec.make_active_source()
        state = await self.tv_state()
        self.hub.state.set_tv(state)
        return state.model_dump(mode="json")

    # ----------------------------------------------------------------- poll
    async def poll_once(self) -> None:
        try:
            v = await self.hub.backends.audio.volume()
            await self._publish(v, overlay=False)
        except Exception as exc:
            log.debug("volume poll failed: %s", exc)

    async def refresh_tv(self) -> None:
        try:
            self.hub.state.set_tv(await self.tv_state())
        except Exception as exc:
            log.debug("tv refresh failed: %s", exc)

    async def _loop(self) -> None:
        await self.poll_once()  # state.volume must hold the real level before the first client asks (it showed 0% after a restart)
        await self.refresh_tv()  # state.tv too: until now it stayed at its defaults until someone sent a `tv` command
        last_tv = self.hub.clock.monotonic()
        wake = self.hub.activity.waiter()
        while True:
            if self.hub.bus.subscriber_count > 0:
                await self.poll_once()
                if self.hub.clock.monotonic() - last_tv >= TV_POLL_S:
                    last_tv = self.hub.clock.monotonic()
                    await self.refresh_tv()
            await self.hub.activity.nap(wake, POLL_S, QUIET_POLL_S)

    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self._loop(), name="volume-poll")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None


def _sink(s: SinkInfo) -> dict[str, Any]:
    return {"id": s.id, "name": s.name, "default": s.default}


def register(hub: HubContext) -> AudioService:
    svc = AudioService(hub)
    hub.commands.register("volume", m.VolumeArgs, svc.volume)
    hub.commands.register("audio_output", m.AudioOutputArgs, svc.audio_output)
    hub.commands.register("tv", m.TvArgs, svc.tv)
    hub.audio_service = svc
    return svc
