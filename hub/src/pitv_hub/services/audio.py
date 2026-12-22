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
from ..backends.base import CecKey, SinkInfo, VolumeInfo
from ..edid import parse_edid

if TYPE_CHECKING:
    from ..app import HubContext

log = logging.getLogger("pitv.audio")

POLL_S = 1.0  # while clients are busy
QUIET_POLL_S = 8.0  # while they only sit connected
TV_SILENT_POLL_S = 180.0  # a CEC device the TV never answers costs a 3 s process per look: look rarely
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
        self._settings = self._load_settings()
        self._last_sink: str | None = None
        self._booted = False
        self._cec_answered = False

    # ------------------------------------------------- settings (E16-S03)
    # Kept in the state directory, like the infrared choice: phones change them, and a hand-edited config.yaml must not be rewritten.
    @property
    def _settings_file(self) -> Path:
        return self.hub.config.state_dir / "audio.json"

    def _load_settings(self) -> m.AudioSettings:
        try:
            return m.AudioSettings.model_validate_json((self.hub.config.state_dir / "audio.json").read_text())
        except (OSError, ValueError):
            return m.AudioSettings()

    def _save_settings(self) -> None:
        self._settings_file.parent.mkdir(parents=True, exist_ok=True)
        self._settings_file.write_text(self._settings.model_dump_json())
        os.chmod(self._settings_file, 0o600)
        self.hub.bus.publish("audio_settings", self._settings)

    @property
    def settings(self) -> m.AudioSettings:
        return self._settings

    async def audio_settings(self, _ctx: CommandContext, a: m.AudioSettingsArgs) -> dict[str, Any]:
        s = self._settings
        if a.op == "test":
            await self._test_sound()
        if a.op == "set":
            if a.clear_start_volume:
                s.start_volume = None
            elif a.start_volume is not None:
                s.start_volume = a.start_volume
            if a.max_volume is not None:
                s.max_volume = a.max_volume
                level = (await self.hub.backends.audio.volume()).level
                if level > a.max_volume:  # lowering the ceiling lowers a volume that is above it
                    await self._publish(await self.hub.backends.audio.set_volume(a.max_volume), overlay=False)
            if a.delay_ms is not None:
                output = a.output or self._current_sink_name()
                if not output:
                    raise m.ApiError("invalid_args", "No audio output to set a delay for")
                if a.delay_ms == 0:
                    s.delay_ms.pop(output, None)
                else:
                    s.delay_ms[output] = a.delay_ms
            self._save_settings()
            await self.apply_delay()
        return s.model_dump(mode="json")

    async def _test_sound(self) -> None:
        """A short tone through the current output, so the delay can be judged by ear (one mpv, fixed argv, at most 5 s)."""
        argv = [
            "mpv", "--no-config", "--no-video", "--really-quiet", "--volume=60", "--audio-delay=0",
            "av://lavfi:sine=frequency=880:duration=0.5",
        ]  # fmt: skip
        try:
            await self.hub.backends.process.run(argv, timeout=5)
        except Exception as exc:
            log.debug("test sound failed: %s", exc)

    def _current_sink_name(self) -> str | None:
        sink = self.hub.state.snapshot().volume.sink
        return sink.name if sink else None

    async def apply_delay(self, sink_name: str | None = None) -> None:
        """The audio delay of the current output reaches mpv (a Bluetooth speaker is later than the picture)."""
        player = self.hub.backends.player
        if not player.running:
            return
        ms = self._settings.delay_ms.get(sink_name or self._current_sink_name() or "", 0)
        try:
            await player.command("set_property", "audio-delay", ms / 1000.0)
        except Exception as exc:
            log.debug("audio-delay not applied: %s", exc)

    async def _on_sink_change(self, v: VolumeInfo) -> None:
        """A different output became the default: use its own remembered volume, and its delay."""
        name = v.sink.name if v.sink else None
        if name is None or name == self._last_sink:
            return
        first = self._last_sink is None
        self._last_sink = name
        if not first:
            remembered = self._settings.volumes.get(name)
            if remembered is not None and remembered != v.level:
                await self.hub.backends.audio.set_volume(min(remembered, self._settings.max_volume))
        await self.apply_delay(name)

    def _remember(self, v: VolumeInfo) -> None:
        if v.sink is not None and self._settings.volumes.get(v.sink.name) != v.level:
            self._settings.volumes[v.sink.name] = v.level
            self._save_settings()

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
        ceiling = self._settings.max_volume
        if a.op != "set" and self.hub.config.bundle.config.tv.volume_target == "cec":
            return await self._tv_volume(a)
        if a.op == "set":
            if a.value is None or not 0 <= a.value <= 150:
                raise m.ApiError("invalid_args", "set needs value 0-100")
            v = await b.set_volume(min(a.value, ceiling))
        elif a.op == "step":
            v = await b.step(a.value if a.value is not None else DEFAULT_STEP)
            if v.level > ceiling:
                v = await b.set_volume(ceiling)
        elif a.op == "mute":
            v = await b.set_mute(True)
        elif a.op == "unmute":
            v = await b.set_mute(False)
        else:
            v = await b.set_mute(not (await b.volume()).muted)
        if a.op in ("set", "step"):
            self._remember(v)
        return await self._publish(v, overlay=True)

    async def _tv_volume(self, a: m.VolumeArgs) -> dict[str, Any]:
        """``tv.volume_target: cec`` (E07-S08): step and mute press the TV remote's buttons, and the Pi's own level stays as it is.

        CEC can only step, so ``set`` (an exact level) still sets the Pi's level. One ``step`` is one press, whatever its size.
        """
        key: CecKey
        v = await self.hub.backends.audio.volume()
        if a.op == "step":
            step = a.value if a.value is not None else DEFAULT_STEP
            if step == 0:
                return {"level": v.level, "muted": v.muted}
            key, label = ("volume_up", "TV volume up") if step > 0 else ("volume_down", "TV volume down")
        elif a.op == "mute":
            key, label = "mute_on", "TV muted"
        elif a.op == "unmute":
            key, label = "mute_off", "TV sound on"
        else:
            key, label = "mute", "TV mute"
        cec = self.hub.backends.cec
        if not (cec.available and await cec.send_button(key)):
            raise m.ApiError("unavailable", "The TV does not answer over HDMI-CEC. Set tv.volume_target to pi in config.yaml.")
        try:
            await self.hub.backends.overlay.toast(label, "info", 1500)
        except Exception:
            log.debug("overlay unavailable for toast")
        return {"level": v.level, "muted": v.muted}

    async def audio_output(self, _ctx: CommandContext, a: m.AudioOutputArgs) -> dict[str, Any]:
        b = self.hub.backends.audio
        if a.op == "set":
            if not a.sink_id:
                raise m.ApiError("invalid_args", "set needs sink_id")
            try:
                v = await b.set_default_sink(a.sink_id)
                await self._on_sink_change(v)
                await self._publish(await b.volume(), overlay=False)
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
        power = await cec.power_status() if cec.available else "unknown"
        # The /dev/cec device exists on every Pi 5, but many TVs never answer (CEC off, or not implemented). A TV counts as
        # "CEC available" once it has answered; a TV that has answered before keeps counting while it is off or slow.
        if power != "unknown":
            self._cec_answered = True
        if not (cec.available and self._cec_answered):
            return m.TvState(power="unknown", active_source=False, cec_available=False, brand=brand, model=model, ir=ir)
        return m.TvState(power=power, active_source=await cec.active_source(), cec_available=True, brand=brand, model=model, ir=ir)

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
            await self._on_sink_change(v)  # a Bluetooth speaker that connects becomes the default without anyone asking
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
        if not self._booted:
            self._booted = True
            if self._settings.start_volume is not None:  # the volume the TV starts at, not whatever the last session left
                with contextlib.suppress(Exception):
                    await self._publish(
                        await self.hub.backends.audio.set_volume(min(self._settings.start_volume, self._settings.max_volume)), overlay=False
                    )
        await self.refresh_tv()  # state.tv too: until now it stayed at its defaults until someone sent a `tv` command
        last_tv = self.hub.clock.monotonic()
        wake = self.hub.activity.waiter()
        while True:
            if self.hub.bus.subscriber_count > 0:
                await self.poll_once()
                if self.hub.clock.monotonic() - last_tv >= (
                    TV_POLL_S if self._cec_answered or not self.hub.backends.cec.available else TV_SILENT_POLL_S
                ):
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
    hub.commands.register("audio_settings", m.AudioSettingsArgs, svc.audio_settings)
    hub.audio_service = svc
    return svc
