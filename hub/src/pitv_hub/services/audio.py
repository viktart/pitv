"""Volume, audio outputs, TV (CEC) commands and their state events (E07-S01, S03)."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from typing import TYPE_CHECKING, Any

from ..api import models as m
from ..api.commands import CommandContext
from ..backends.base import SinkInfo, VolumeInfo

if TYPE_CHECKING:
    from ..app import HubContext

log = logging.getLogger("pitv.audio")

POLL_S = 1.0  # while clients are busy
QUIET_POLL_S = 8.0  # while they only sit connected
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
        if not cec.available:
            return m.TvState(power="unknown", active_source=False, cec_available=False)
        return m.TvState(power=await cec.power_status(), active_source=await cec.active_source(), cec_available=True)

    async def tv(self, _ctx: CommandContext, a: m.TvArgs) -> dict[str, Any]:
        cec = self.hub.backends.cec
        if a.op != "status" and not cec.available:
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

    async def _loop(self) -> None:
        await self.poll_once()  # state.volume must hold the real level before the first client asks (it showed 0% after a restart)
        wake = self.hub.activity.waiter()
        while True:
            if self.hub.bus.subscriber_count > 0:
                await self.poll_once()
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
