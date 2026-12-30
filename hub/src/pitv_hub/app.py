"""Hub context: builds services and backends, wires events, owns the lifecycle (architecture.md §3)."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import signal
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from . import __version__, paths
from .activity import Activity
from .api import models as m
from .api.auth import Principal
from .api.commands import CommandRegistry, register_stubs
from .backends import build_backends
from .backends.base import Backends
from .clock import Clock, SystemClock
from .config import ConfigError, ConfigManager, ReloadResult
from .metrics import Metrics
from .services import system as system_service
from .services.actions import ActionService
from .services.apps import AppService
from .services.audio import AudioService
from .services.bluetooth import BluetoothService
from .services.events import EventBus, SessionQueue, StateStore
from .services.input import InputService
from .services.launcher import LauncherSupervisor
from .services.mirror import MirrorService, MirrorSessionWatcher
from .services.page_bridge import PageBridge
from .services.pairing import AdminToken, DeviceStore, PairingService
from .services.playback import PlaybackService
from .services.push import PushService
from .services.windows import WindowService

if TYPE_CHECKING:
    from fastapi import WebSocket

log = logging.getLogger("pitv.app")


@dataclass
class WsSession:
    """One authenticated WebSocket connection."""

    id: str
    principal: Principal
    websocket: WebSocket
    queue: SessionQueue
    remote_ip: str | None
    close_code: int | None = None

    def request_close(self, code: int) -> None:
        """Flush what is queued, then close the socket with ``code``."""
        if self.close_code is None:
            self.close_code = code
        self.queue.close()


class SessionRegistry:
    def __init__(self) -> None:
        self._sessions: dict[str, WsSession] = {}

    def add(self, s: WsSession) -> None:
        self._sessions[s.id] = s

    def remove(self, s: WsSession) -> None:
        self._sessions.pop(s.id, None)

    def __len__(self) -> int:
        return len(self._sessions)

    def tell(self, session_id: str, evt: str, data: dict[str, Any]) -> None:
        """An event for one connection only (the phone whose command it is about)."""
        s = self._sessions.get(session_id)
        if s is not None:
            s.queue.put({"t": "evt", "evt": evt, "data": data})

    def close_device(self, device_id: str, code: int = 4401) -> int:
        n = 0
        for s in list(self._sessions.values()):
            if s.principal.device_id == device_id:
                s.request_close(code)
                n += 1
        return n


PointerHook = Callable[[WsSession, m.PointerMove | m.PointerScroll | m.PointerButton], Awaitable[None]]
SessionClosedHook = Callable[[WsSession], Awaitable[None]]


@dataclass
class Hooks:
    """Extension points for later epics (E05 pointer/keys)."""

    pointer: PointerHook | None = None
    session_closed: list[SessionClosedHook] = field(default_factory=list)


@dataclass
class HubContext:
    config: ConfigManager
    bus: EventBus
    state: StateStore
    devices: DeviceStore
    admin: AdminToken
    pairing: PairingService
    backends: Backends
    commands: CommandRegistry
    metrics: Metrics
    clock: Clock
    activity: Activity
    sessions: SessionRegistry
    hooks: Hooks
    fake: bool
    playback: PlaybackService | None = None
    page_bridge: PageBridge | None = None
    input: InputService | None = None
    apps_service: AppService | None = None
    audio_service: AudioService | None = None
    bluetooth_service: BluetoothService | None = None
    push_service: PushService | None = None
    actions_service: ActionService | None = None
    mirror_service: MirrorService | None = None
    launcher_supervisor: LauncherSupervisor | None = None
    mirror_watcher: MirrorSessionWatcher | None = None
    windows_service: WindowService | None = None
    started_monotonic: float = field(default_factory=time.monotonic)
    listen_port: int | None = None  # set by the server when it binds (a --port override is not in the config)
    background: list[asyncio.Task[None]] = field(default_factory=list)

    # -- identity
    def info(self) -> m.Info:
        cfg = self.config.bundle.config
        from . import API_VERSION, MIN_CLIENT_API

        fp: str | None = None
        if cfg.hub.tls:
            from .tlscert import CERT, fingerprint

            cert = self.config.state_dir / CERT
            fp = fingerprint(cert.read_text()) if cert.exists() else None
        return m.Info(
            id=self.config.hub_id,
            name=cfg.hub.name,
            version=__version__,
            api=API_VERSION,
            min_client_api=MIN_CLIENT_API,
            tls=bool(cfg.hub.tls and fp),
            tls_fingerprint=fp,
            push=self.push_info(),
        )

    def push_info(self) -> m.PushInfo:
        return m.PushInfo(enabled=self.push_service.enabled if self.push_service is not None else False)

    def hub_ref(self) -> m.HubRef:
        i = self.info()
        return m.HubRef(id=i.id, name=i.name, api=i.api)

    # -- reload / revocation hooks
    def _on_reload(self, result: ReloadResult) -> None:
        if result.apps_changed:
            self.state.set_apps_version(self.config.apps_version)
            if self.launcher_supervisor is not None:
                try:
                    if self._render_launcher():
                        asyncio.get_running_loop().create_task(self.launcher_supervisor.restart())
                except Exception as exc:
                    log.warning("launcher re-render failed: %s", exc)
        if result.actions_changed:
            self.state.set_actions_version(self.config.actions_version)

    def _on_device_revoked(self, device_id: str) -> None:
        if self.push_service is not None:
            self.push_service.forget_device(device_id)  # a revoked phone's push tokens go with it
        self.bus.publish("device_revoked", m.DeviceRevoked(device_id=device_id))
        self.sessions.close_device(device_id, 4401)

    # -- lifecycle
    def start_background(self) -> None:
        self.background.append(asyncio.create_task(self.config.watch(), name="config-watch"))
        self.background.append(asyncio.create_task(self.metrics.summary_loop(), name="metrics-summary"))
        if self.input is not None:
            self.input.start()
        if not self.fake and self.mirror_service is not None:
            self.mirror_watcher = MirrorSessionWatcher(self)
            self.background.append(asyncio.create_task(self.mirror_watcher.run(), name="uxplay-watch"))
        if not self.fake and self.config.bundle.config.launcher.backend == "flex-launcher":
            self._start_launcher()
        if self.windows_service is not None:
            self.windows_service.start()
        if self.audio_service is not None:
            self.audio_service.start()
        if self.playback is not None:
            self.playback.app_player.start()

    def _launcher_paths(self) -> tuple[Path, Path]:
        base = Path.home() / ".config" / "flex-launcher"
        return base / "config.ini", base / "icons"

    async def refresh_live_state(self) -> None:
        """Poll the values that are only polled while a client is connected, so a first snapshot is not stale."""
        for svc in (self.audio_service, self.windows_service):
            if svc is not None:
                await svc.poll_once()
        if self.playback is not None:
            await self.playback.app_player.refresh()  # after the foreground: the YouTube app's video is read only while in front

    def _render_launcher(self) -> bool:
        from .services import launcher as launcher_service

        cfg_path, icons = self._launcher_paths()
        text = launcher_service.render(self.config.bundle.apps, icon_dir=icons, backgrounds_dir=self.config.config_dir / "backgrounds")
        icons_changed = launcher_service.write_icons(self.config.bundle.apps, icons, self.config.config_dir / "icons")
        return launcher_service.write(text, cfg_path) or icons_changed

    def _start_launcher(self) -> None:
        cfg_path, _ = self._launcher_paths()
        try:
            self._render_launcher()
        except Exception as exc:  # a missing template must not stop the hub
            log.warning("launcher render failed: %s", exc)
        self.launcher_supervisor = LauncherSupervisor(self, ["flex-launcher", "-c", str(cfg_path)])
        self.background.append(asyncio.create_task(self.launcher_supervisor.start(), name="launcher-start"))

    async def stop_background(self) -> None:
        if self.launcher_supervisor is not None:
            await self.launcher_supervisor.stop()
        for t in self.background:
            t.cancel()
        for t in self.background:
            with contextlib.suppress(asyncio.CancelledError):
                await t
        self.background.clear()
        if self.input is not None:
            await self.input.stop()
        if self.playback is not None:
            await self.playback.app_player.stop()
        if self.windows_service is not None:
            await self.windows_service.stop()
        if self.audio_service is not None:
            await self.audio_service.stop()
        if self.bluetooth_service is not None:
            await self.bluetooth_service.stop()
        if self.push_service is not None:
            await self.push_service.stop()
        if self.actions_service is not None:
            await self.actions_service.stop()
        if self.page_bridge is not None:
            self.page_bridge.close()

    def install_sighup(self, loop: asyncio.AbstractEventLoop) -> None:
        def _reload() -> None:
            try:
                self.config.reload()
                log.info("config reloaded (SIGHUP)")
            except ConfigError as exc:
                log.error("config reload rejected, keeping previous configuration: %s", exc)

        with contextlib.suppress(NotImplementedError, AttributeError):
            loop.add_signal_handler(signal.SIGHUP, _reload)


def build_context(
    *,
    config_dir: Path | None = None,
    state_dir: Path | None = None,
    fake: bool = False,
    clock: Clock | None = None,
    backends: Backends | None = None,
) -> HubContext:
    """Load config (raises :class:`ConfigError`) and assemble all services."""
    clock = clock or SystemClock()
    cm = ConfigManager(config_dir=config_dir or paths.config_dir(), state_dir=state_dir or paths.state_dir(), fake=fake)
    cm.load()
    sdir = cm.state_dir
    bus = EventBus()
    backends = backends or build_backends(fake)
    devices = DeviceStore(sdir / "devices.json", clock)
    devices.load()
    admin = AdminToken(sdir / "admin.token")
    admin.ensure()
    state = StateStore(bus)
    state.state.apps_version = cm.apps_version
    state.state.actions_version = cm.actions_version
    ctx = HubContext(
        config=cm,
        bus=bus,
        state=state,
        devices=devices,
        admin=admin,
        pairing=PairingService(devices, backends.overlay, clock),
        backends=backends,
        commands=CommandRegistry(),
        metrics=Metrics(),
        clock=clock,
        activity=Activity(clock),
        sessions=SessionRegistry(),
        hooks=Hooks(),
        fake=fake,
    )
    ctx.page_bridge = PageBridge(ctx)  # before the playback service, which listens to it
    cm.on_reload = ctx._on_reload
    devices.on_revoked = ctx._on_device_revoked
    register_core_commands(ctx)
    if fake:
        from .backends.fake import FakeMedia

        if isinstance(backends.media, FakeMedia):
            backends.media.clock = clock.monotonic  # its videos run on the hub's clock
    if fake and os.environ.get("PITV_FAKE_APP_WINDOWS"):
        _wire_fake_app_windows(ctx)
    return ctx


def _wire_fake_app_windows(ctx: HubContext) -> None:
    """The fake hub (opt-in, ``PITV_FAKE_APP_WINDOWS=1``): starting an app opens its window, so the foreground follows it, and an app
    that opens links gets a playing media session with a video, like VacuumTube on the Pi. Client tests use it (E13-S10, S12)."""
    from .backends.fake import FakeMedia, FakeProcess, FakeVideo, FakeWindows
    from .icons import render_icon

    process, windows, media = ctx.backends.process, ctx.backends.windows, ctx.backends.media
    if not (isinstance(process, FakeProcess) and isinstance(windows, FakeWindows) and isinstance(media, FakeMedia)):
        return

    def opened(argv: Sequence[str], name: str) -> None:
        browser = next((b for b in ctx.config.bundle.config.browser.browsers.values() if b.command[0] == argv[0]), None)
        if browser is not None and browser.app_id:  # the browser comes to the front, like a launched app
            windows.close_window(browser.app_id)
            windows.open(browser.app_id, "Browser")
            return
        entry = next((a for a in ctx.config.bundle.apps if a.kind == "command" and a.command and a.command[0] == argv[0]), None)
        if entry is None or not entry.app_id:
            return
        windows.close_window(entry.app_id)  # a second launch of a single-instance app raises its one window again
        windows.open(entry.app_id, entry.title)
        if entry.url_args and any(a.startswith("https://") for a in argv):  # opened with a link: it plays that video
            program = os.path.basename(argv[0])
            media.found = {k: v for k, v in media.found.items() if v.process != program}
            bus = media.add(program, "Playing")
            art = "file:///tmp/fake-artwork"
            media.pictures[art] = render_icon("video_library", 256)
            media.set_video(bus, FakeVideo(title="Big Buck Bunny", artist="Blender", art_url=art))

    process.on_spawn = opened

    close = windows.close

    async def close_and_exit(app_id: str) -> bool:
        """A real app ends with its window, and its media session with it."""
        found = await close(app_id)
        for a in ctx.config.bundle.apps:
            if found and a.app_id == app_id:
                process.exit(f"app:{a.id}")
                if a.url_args and a.command:
                    media.found = {k: v for k, v in media.found.items() if v.process != os.path.basename(a.command[0])}
        return found

    windows.close = close_and_exit  # type: ignore[method-assign]


def register_core_commands(ctx: HubContext) -> None:
    ctx.commands.register("system", m.SystemArgs, system_service.handle_system)
    from .services import actions as actions_module
    from .services import apps as apps_module
    from .services import audio as audio_module
    from .services import bluetooth as bluetooth_module
    from .services import input as input_service
    from .services import mirror as mirror_module
    from .services import push as push_module
    from .services import windows as windows_module

    apps_module.register(ctx)
    actions_module.register(ctx)
    mirror_module.register(ctx)
    audio_module.register(ctx)
    bluetooth_module.register(ctx)
    push_module.register(ctx)
    windows_module.register(ctx)
    from .services import playback

    input_service.register(ctx)

    playback.register(
        ctx,
        ytdlp_update_argv=None if ctx.fake else [str(paths.pitv_root() / "pi/lib/ytdlp-update.sh")],
    )
    register_stubs(ctx.commands)  # everything else answers not_implemented until its epic lands
