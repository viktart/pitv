"""In-memory fake backends (ADR-011). They record calls and simulate behaviour.

``pitv-hub --fake`` uses these on macOS/Linux with no Pi hardware. Tests inspect ``calls`` on each fake.
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

from ..base import (
    AirplayStatus,
    BluetoothError,
    BtDevice,
    ButtonName,
    CecKey,
    CecPower,
    KeyAction,
    MediaInfo,
    MediaPlayer,
    PlayerEnded,
    PlayerEvent,
    PlayerLog,
    PlayerOptions,
    ProcessExited,
    PropertyChanged,
    RunResult,
    SinkInfo,
    ToastLevel,
    VolumeInfo,
    WindowInfo,
)


class Recorder:
    """Mixin: ``self._rec('name', args...)`` appends to ``calls``."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple[Any, ...]]] = []

    def _rec(self, name: str, *args: Any) -> None:
        self.calls.append((name, args))

    def called(self, name: str) -> list[tuple[Any, ...]]:
        return [a for n, a in self.calls if n == name]


# ------------------------------------------------------------------ player


class FakePlayer(Recorder):
    """Playback starts ``start_delay_s`` after ``start``; position advances 1 s per ``tick_s``
    (scaled by speed); the item ends at ``duration_s`` and the next queue item starts, or the
    player exits with ``eof``. ``fail_urls`` simulates yt-dlp extraction failures.
    """

    def __init__(
        self,
        *,
        duration_s: float = 120.0,
        start_delay_s: float = 1.0,
        tick_s: float = 1.0,
        fail_urls: set[str] | None = None,
    ) -> None:
        super().__init__()
        self.duration_s = duration_s
        self.start_delay_s = start_delay_s
        self.tick_s = tick_s
        self.fail_urls: set[str] = fail_urls if fail_urls is not None else set()
        self._listeners: list[Callable[[PlayerEvent], None]] = []
        self._task: asyncio.Task[None] | None = None
        self._playlist: list[str] = []
        self._index = 0
        self._pause = False
        self._speed = 1.0
        self._pos = 0.0
        self._loaded = False
        self.audio_only = False  # what `track-list` reports: music has no video track
        self.tracks: list[dict[str, Any]] | None = None  # a fuller `track-list`, for the subtitle and audio menus
        self.last_options: PlayerOptions | None = None

    # -- protocol
    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    def subscribe(self, listener: Callable[[PlayerEvent], None]) -> None:
        self._listeners.append(listener)

    def _emit(self, ev: PlayerEvent) -> None:
        for fn in list(self._listeners):
            fn(ev)

    def _prop(self, name: str, value: Any) -> None:
        self._emit(PropertyChanged(name, value))

    def _playlist_value(self) -> list[dict[str, Any]]:
        return [{"filename": u, "current": i == self._index} for i, u in enumerate(self._playlist)]

    async def start(self, url: str, opts: PlayerOptions) -> None:
        self._rec("start", url, opts)
        self.last_options = opts
        await self._cancel()
        self._playlist = [url]
        self._index = 0
        self._pause = False
        self._speed = 1.0
        self._pos = opts.start or 0.0
        self._loaded = False
        self._task = asyncio.create_task(self._run(), name="fake-player")

    async def enqueue(self, url: str) -> None:
        self._rec("enqueue", url)
        if not self.running:
            raise RuntimeError("player not running")
        self._playlist.append(url)
        self._prop("playlist", self._playlist_value())

    async def command(self, name: str, *args: Any) -> Any:
        self._rec("command", name, *args)
        if not self.running:
            raise RuntimeError("player not running")
        if name == "expand-properties":  # mpv's prefix: run the rest of the command with ${properties} expanded
            return await self.command(*args)
        if name == "cycle" and args == ("pause",):
            self._pause = not self._pause
            self._prop("pause", self._pause)
        elif name == "set_property" and args[0] == "pause":
            self._pause = bool(args[1])
            self._prop("pause", self._pause)
        elif name == "set_property" and args[0] == "speed":
            self._speed = float(args[1])
            self._prop("speed", self._speed)
        elif name == "set_property" and args[0] in ("sid", "aid"):
            kind = "sub" if args[0] == "sid" else "audio"
            for t in self.tracks or []:
                if t["type"] == kind:
                    t["selected"] = t["id"] == args[1]
            self._prop(str(args[0]), args[1])
        elif name == "seek":
            target = float(args[0]) if len(args) > 1 and str(args[1]).startswith("absolute") else self._pos + float(args[0])
            self._pos = min(max(0.0, target), self._item_duration() or target)
            self._prop("time-pos", self._pos)
        elif name == "loadfile":
            url, mode = str(args[0]), (args[1] if len(args) > 1 else "replace")
            if mode == "append":
                self._playlist.append(url)
                self._prop("playlist", self._playlist_value())
            else:
                self._playlist = [url]
                self._index = 0
                self._pos = 0.0
                self._pause = False
                self._loaded = False
                await self._cancel()
                self._task = asyncio.create_task(self._run(), name="fake-player")
        elif name == "playlist-next":
            self._advance()
        elif name == "playlist-remove" and isinstance(args[0], int) and 0 <= args[0] < len(self._playlist):
            if args[0] != self._index:
                del self._playlist[args[0]]
                if args[0] < self._index:
                    self._index -= 1
                self._prop("playlist", self._playlist_value())
        elif name == "playlist-clear":
            keep = self._playlist[self._index]
            self._playlist = [keep]
            self._index = 0
            self._prop("playlist", self._playlist_value())
        elif name == "playlist-move" and len(args) == 2:
            src, dst = int(args[0]), int(args[1])
            item = self._playlist.pop(src)
            self._playlist.insert(dst if dst < src else dst - 1, item)
            self._prop("playlist", self._playlist_value())
        elif name in ("quit", "stop"):
            await self.stop()
        return None

    async def get(self, prop: str) -> Any:
        self._rec("get", prop)
        return {
            "time-pos": self._pos,
            "duration": self._item_duration(),
            "pause": self._pause,
            "speed": self._speed,
            "playlist": self._playlist_value(),
            "playlist-pos": self._index,
            "idle-active": not self.running,
            "track-list": self._track_list(),
        }.get(prop)

    def _track_list(self) -> list[dict[str, Any]]:
        if self.tracks is not None:
            return [dict(t) for t in self.tracks]
        audio = {"type": "audio", "id": 1, "selected": True}
        return [audio] if self.audio_only else [{"type": "video", "id": 1, "selected": True, "albumart": False}, audio]

    async def stop(self) -> None:
        self._rec("stop")
        was_running = self.running
        await self._cancel()
        if was_running:
            self._emit(PlayerEnded("stopped"))

    # -- helpers for tests / simulation
    def crash(self) -> None:
        """Simulate an mpv crash."""
        if self._task:
            self._task.cancel()
        self._emit(PlayerEnded("crashed", "segfault"))

    def _item_duration(self) -> float | None:
        if not self._playlist:
            return None
        return None if "live" in self._playlist[self._index] else self.duration_s

    def _advance(self) -> None:
        if self._index + 1 < len(self._playlist):
            self._index += 1
            self._pos = 0.0
            self._loaded = False
        else:
            self._pos = self._item_duration() or self._pos
            self._index = len(self._playlist)  # signals end

    async def _cancel(self) -> None:
        task, self._task = self._task, None
        if task and not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    async def _run(self) -> None:
        try:
            while self._index < len(self._playlist):
                url = self._playlist[self._index]
                await asyncio.sleep(self.start_delay_s)
                if url in self.fail_urls:
                    self._emit(PlayerLog("error", "ytdl_hook", f"ERROR: [fake] unable to extract {url}"))
                    self._emit(PlayerEnded("error", "extraction failed"))
                    self._task = None
                    return
                self._loaded = True
                self._prop("media-title", f"Fake video {url.rsplit('/', 1)[-1][:40]}")
                self._prop("duration", self._item_duration())
                self._prop("pause", self._pause)
                self._prop("speed", self._speed)
                self._prop("playlist", self._playlist_value())
                self._prop("playlist-pos", self._index)
                self._prop("track-list", self._track_list())
                self._prop("time-pos", self._pos)
                idx = self._index
                while self._index == idx:
                    await asyncio.sleep(self.tick_s)
                    if self._pause:
                        continue
                    self._pos += self.tick_s * self._speed
                    dur = self._item_duration()
                    if dur is not None and self._pos >= dur:
                        self._advance()
                        break
                    self._prop("time-pos", self._pos)
            self._emit(PlayerEnded("eof"))
            self._task = None
        except asyncio.CancelledError:
            raise


# ------------------------------------------------------------------- input


class FakeInput(Recorder):
    def __init__(self) -> None:
        super().__init__()
        self.events: list[tuple[str, tuple[Any, ...]]] = []
        self.held_keys: set[str] = set()
        self.held_buttons: set[str] = set()

    async def key(self, name: str, action: KeyAction = "tap") -> None:
        self._rec("key", name, action)
        self.events.append(("key", (name, action)))
        if action == "down":
            self.held_keys.add(name)
        elif action == "up":
            self.held_keys.discard(name)

    async def combo(self, names: Sequence[str]) -> None:
        self._rec("combo", tuple(names))
        self.events.append(("combo", (tuple(names),)))

    async def pointer(self, dx: int, dy: int) -> None:
        self._rec("pointer", dx, dy)
        self.events.append(("pointer", (dx, dy)))

    async def button(self, button: ButtonName, action: Literal["down", "up"]) -> None:
        self._rec("button", button, action)
        self.events.append(("button", (button, action)))
        if action == "down":
            self.held_buttons.add(button)
        else:
            self.held_buttons.discard(button)

    async def scroll(self, hdx: int, hdy: int) -> None:
        self._rec("scroll", hdx, hdy)
        self.events.append(("scroll", (hdx, hdy)))

    async def release_all(self) -> None:
        self._rec("release_all")
        self.held_keys.clear()
        self.held_buttons.clear()


class FakeText(Recorder):
    def __init__(self) -> None:
        super().__init__()
        self.typed: list[str] = []

    async def type_text(self, text: str) -> None:
        self._rec("type_text", text)
        self.typed.append(text)


# ----------------------------------------------------------------- windows


class FakeWindows(Recorder):
    def __init__(self, windows: list[WindowInfo] | None = None) -> None:
        super().__init__()
        self.windows: list[WindowInfo] = (
            windows if windows is not None else [WindowInfo("pitv-launcher", "Pi TV", focused=True, fullscreen=True)]
        )

    async def focused_app_id(self) -> str | None:
        self._rec("focused_app_id")
        return next((w.app_id for w in self.windows if w.focused), None)

    def open(self, app_id: str, title: str = "") -> None:
        """Simulate a new window taking focus."""
        self.windows = [self._with(w, focused=False) for w in self.windows]
        self.windows.append(WindowInfo(app_id, title or app_id, focused=True))

    def close_window(self, app_id: str) -> None:
        self.windows = [w for w in self.windows if w.app_id != app_id]
        if self.windows and not any(w.focused for w in self.windows):
            last = self.windows[-1]
            self.windows[-1] = self._with(last, focused=True, minimized=False)

    @staticmethod
    def _with(w: WindowInfo, **kw: Any) -> WindowInfo:
        return dataclasses.replace(w, **kw)

    async def list(self) -> list[WindowInfo]:
        self._rec("list")
        return list(self.windows)

    async def focused(self) -> WindowInfo | None:
        return next((w for w in self.windows if w.focused), None)

    async def focus(self, app_id: str) -> bool:
        self._rec("focus", app_id)
        if not any(w.app_id == app_id for w in self.windows):
            return False
        self.windows = [
            self._with(w, focused=w.app_id == app_id, minimized=False if w.app_id == app_id else w.minimized) for w in self.windows
        ]
        return True

    async def minimize(self, app_id: str) -> bool:
        self._rec("minimize", app_id)
        if not any(w.app_id == app_id for w in self.windows):
            return False
        self.windows = [self._with(w, minimized=True, focused=False) if w.app_id == app_id else w for w in self.windows]
        return True

    async def close(self, app_id: str) -> bool:
        self._rec("close", app_id)
        found = any(w.app_id == app_id for w in self.windows)
        self.close_window(app_id)
        return found

    async def set_fullscreen(self, app_id: str, enabled: bool) -> bool:
        self._rec("set_fullscreen", app_id, enabled)
        if not any(w.app_id == app_id for w in self.windows):
            return False
        self.windows = [self._with(w, fullscreen=enabled) if w.app_id == app_id else w for w in self.windows]
        return True


# ------------------------------------------------------------------- audio


class FakeAudio(Recorder):
    def __init__(self) -> None:
        super().__init__()
        self.level = 45
        self.muted = False
        self.sink_list = [SinkInfo("52", "HDMI", True), SinkInfo("60", "Analog"), SinkInfo("71", "Fake Bluetooth Headphones")]

    def _info(self) -> VolumeInfo:
        return VolumeInfo(self.level, self.muted, next((s for s in self.sink_list if s.default), None))

    async def volume(self) -> VolumeInfo:
        return self._info()

    async def set_volume(self, pct: int) -> VolumeInfo:
        self._rec("set_volume", pct)
        self.level = max(0, min(150, pct))
        return self._info()

    async def step(self, delta: int) -> VolumeInfo:
        self._rec("step", delta)
        self.level = max(0, min(150, self.level + delta))
        return self._info()

    async def set_mute(self, muted: bool) -> VolumeInfo:
        self._rec("set_mute", muted)
        self.muted = muted
        return self._info()

    async def sinks(self) -> list[SinkInfo]:
        return list(self.sink_list)

    async def set_default_sink(self, sink_id: str) -> VolumeInfo:
        self._rec("set_default_sink", sink_id)
        if not any(s.id == sink_id for s in self.sink_list):
            raise KeyError(sink_id)
        self.sink_list = [SinkInfo(s.id, s.name, s.id == sink_id) for s in self.sink_list]
        return self._info()


# --------------------------------------------------------------------- CEC


class FakeCec(Recorder):
    def __init__(self, *, available: bool = True, power: CecPower = "on") -> None:
        super().__init__()
        self._available = available
        self.power: CecPower = power
        self.active = True
        self.answers = True  # False: nobody on the bus acknowledges a button press
        self._listeners: list[Callable[[str], None]] = []

    @property
    def available(self) -> bool:
        return self._available

    async def power_status(self) -> CecPower:
        return self.power if self._available else "unknown"

    async def wake(self) -> None:
        self._rec("wake")
        self.power = "on"

    async def standby(self) -> None:
        self._rec("standby")
        self.power = "standby"
        self.active = False

    async def make_active_source(self) -> None:
        self._rec("make_active_source")
        self.active = True

    async def active_source(self) -> bool:
        return self.active

    async def send_button(self, key: CecKey) -> bool:
        self._rec("send_button", key)
        return self.answers

    def subscribe(self, listener: Callable[[str], None]) -> None:
        self._listeners.append(listener)

    def press(self, key: str) -> None:
        for fn in self._listeners:
            fn(key)


# ----------------------------------------------------------------- process


class FakeProcess(Recorder):
    def __init__(self) -> None:
        super().__init__()
        self._running: dict[str, tuple[Sequence[str], Mapping[str, str] | None]] = {}
        self._listeners: list[Callable[[ProcessExited], None]] = []
        self.results: dict[tuple[str, ...], RunResult] = {}
        self.default_result = RunResult(0, "ok")
        self.run_delay_s = 0.0
        self.last_run_env: Mapping[str, str] | None = None
        self.last_run_cwd: str | None = None
        self.missing: set[str] = set()  # program names that "are not installed" (``available`` says no)
        self.on_spawn: Callable[[Sequence[str], str], None] | None = None  # the fake hub opens a window for an app here

    def subscribe(self, listener: Callable[[ProcessExited], None]) -> None:
        self._listeners.append(listener)

    def available(self, executable: str) -> bool:
        return executable not in self.missing

    async def spawn(self, argv: Sequence[str], env: Mapping[str, str] | None, name: str) -> int | None:
        self._rec("spawn", tuple(argv), name)
        self._running[name] = (argv, env)
        if self.on_spawn is not None:
            self.on_spawn(argv, name)
        return 10_000 + len(self._running)

    def is_running(self, name: str) -> bool:
        return name in self._running

    async def terminate(self, name: str, timeout: float = 3.0) -> None:
        self._rec("terminate", name)
        if self._running.pop(name, None) is not None:
            self._notify(ProcessExited(name, 0))

    def exit(self, name: str, code: int = 0) -> None:
        """Simulate a child exiting on its own."""
        if self._running.pop(name, None) is not None:
            self._notify(ProcessExited(name, code))

    def _notify(self, ev: ProcessExited) -> None:
        for fn in list(self._listeners):
            fn(ev)

    async def run(
        self,
        argv: Sequence[str],
        *,
        timeout: float,
        env: Mapping[str, str] | None = None,
        cwd: str | None = None,
        max_output: int = 4096,
        daemonizes: bool = False,
    ) -> RunResult:
        self._rec("run", tuple(argv), timeout)
        self.last_run_env, self.last_run_cwd = env, cwd
        if self.run_delay_s:
            t0 = time.monotonic()
            try:
                await asyncio.wait_for(asyncio.sleep(self.run_delay_s), timeout)
            except TimeoutError:
                return RunResult(-1, "", True, int((time.monotonic() - t0) * 1000))
        return self.results.get(tuple(argv), self.default_result)

    async def run_shell(self, command: str, *, timeout: float, max_output: int = 4096) -> RunResult:
        self._rec("run_shell", command, timeout)
        return self.results.get(("sh", command), self.default_result)


# ------------------------------------------------------------ media session


@dataclass
class FakeVideo:
    """What a fake session plays. The position runs with the clock while the status is Playing."""

    title: str = "A Video"
    artist: str | None = "A Channel"
    length: float | None = 600.0
    position: float = 0.0
    art_url: str | None = "file:///tmp/fake-art"  # a video has a picture; one that ``pictures`` does not hold cannot be read
    can_seek: bool = True
    can_go_next: bool = True
    can_go_previous: bool = True
    track: int = 1
    since: float = 0.0  # clock time at which ``position`` was true


class FakeMedia(Recorder):
    """MPRIS players the tests (or the fake hub's spawn hook) put on the bus; ``pause`` makes a player Paused."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        super().__init__()
        self.clock = clock
        self.found: dict[str, MediaPlayer] = {}
        self.videos: dict[str, FakeVideo] = {}
        self.pictures: dict[str, bytes] = {}  # art url -> bytes

    def add(self, process: str, status: Literal["Playing", "Paused", "Stopped"] = "Playing") -> str:
        bus_name = f"org.mpris.MediaPlayer2.chromium.instance{len(self.found) + 1}"
        self.found[bus_name] = MediaPlayer(bus_name, process, status)
        self.videos.pop(bus_name, None)
        return bus_name

    def set_video(self, bus_name: str, video: FakeVideo) -> None:
        video.since = self.clock()
        self.videos[bus_name] = video

    def position(self, bus_name: str) -> float:
        v = self.videos[bus_name]
        at = v.position + (self.clock() - v.since if self.found[bus_name].status == "Playing" else 0.0)
        return max(0.0, min(at, v.length)) if v.length is not None else max(0.0, at)

    def _settle(self, bus_name: str) -> None:
        if bus_name in self.videos:
            self.videos[bus_name].position = self.position(bus_name)
            self.videos[bus_name].since = self.clock()

    async def players(self) -> list[MediaPlayer]:
        self._rec("players")
        return list(self.found.values())

    async def read(self, bus_name: str) -> MediaInfo | None:
        self._rec("read", bus_name)
        player = self.found.get(bus_name)
        if player is None:
            return None
        v = self.videos.get(bus_name)
        if v is None:
            return MediaInfo(status=player.status)
        return MediaInfo(
            status=player.status,
            position=self.position(bus_name),
            length=v.length,
            title=v.title,
            artist=v.artist,
            art_url=v.art_url,
            track_id=f"/org/chromium/MediaPlayer2/TrackList/Track{v.track}",
            can_seek=v.can_seek,
            can_go_next=v.can_go_next,
            can_go_previous=v.can_go_previous,
        )

    async def artwork(self, art_url: str) -> bytes | None:
        self._rec("artwork", art_url)
        return self.pictures.get(art_url)

    def _status(self, bus_name: str, status: Literal["Playing", "Paused"]) -> bool:
        if bus_name not in self.found:
            return False
        self._settle(bus_name)
        self.found[bus_name] = dataclasses.replace(self.found[bus_name], status=status)
        return True

    async def pause(self, bus_name: str) -> bool:
        self._rec("pause", bus_name)
        return self._status(bus_name, "Paused")

    async def play(self, bus_name: str) -> bool:
        self._rec("play", bus_name)
        return self._status(bus_name, "Playing")

    def _move(self, bus_name: str, position: float) -> bool:
        if bus_name not in self.videos:
            return False
        v = self.videos[bus_name]
        v.position = max(0.0, min(position, v.length)) if v.length is not None else max(0.0, position)
        v.since = self.clock()
        return True

    async def seek(self, bus_name: str, offset: float) -> bool:
        self._rec("seek", bus_name, offset)
        return bus_name in self.videos and self._move(bus_name, self.position(bus_name) + offset)

    async def set_position(self, bus_name: str, track_id: str, position: float) -> bool:
        self._rec("set_position", bus_name, track_id, position)
        return self._move(bus_name, position)

    def _other_video(self, bus_name: str, step: int) -> bool:
        if bus_name not in self.videos:
            return False
        v = self.videos[bus_name]
        v.track += step
        v.title = f"Video {v.track}"
        v.position, v.since = 0.0, self.clock()
        return True

    async def next(self, bus_name: str) -> bool:
        self._rec("next", bus_name)
        return self._other_video(bus_name, 1)

    async def previous(self, bus_name: str) -> bool:
        self._rec("previous", bus_name)
        return self._other_video(bus_name, -1)


# ----------------------------------------------------------------- overlay


class FakeOverlay(Recorder):
    def __init__(self) -> None:
        super().__init__()
        self.pairing: tuple[str, int] | None = None
        self.toasts: list[tuple[str, ToastLevel]] = []
        self.qrs: list[tuple[tuple[str, ...], str, int]] = []

    async def qr(self, rows: Sequence[str], caption: str, seconds: int) -> None:
        self._rec("qr", tuple(rows), caption, seconds)
        self.qrs.append((tuple(rows), caption, seconds))

    async def toast(self, text: str, level: ToastLevel = "info", ms: int = 3000) -> None:
        self._rec("toast", text, level, ms)
        self.toasts.append((text, level))

    async def volume(self, pct: int, muted: bool) -> None:
        self._rec("volume", pct, muted)

    async def loading(self, text: str) -> None:
        self._rec("loading", text)

    async def pairing_code(self, code: str, seconds: int) -> None:
        self._rec("pairing_code", code, seconds)
        self.pairing = (code, seconds)

    async def pairing_locked(self, seconds: int) -> None:
        self._rec("pairing_locked", seconds)
        self.pairing = None

    async def clear(self) -> None:
        self._rec("clear")
        self.pairing = None


# --------------------------------------------------------------- mirroring


class FakeMirror(Recorder):
    def __init__(self) -> None:
        super().__init__()
        self.airplay_enabled = True
        self.airplay_active = False
        self.android_device: str | None = None

    async def airplay_set(self, enabled: bool) -> None:
        self._rec("airplay_set", enabled)
        self.airplay_enabled = enabled

    async def airplay_status(self) -> AirplayStatus:
        return AirplayStatus(self.airplay_enabled, self.airplay_active, None)

    async def android_pair(self, host: str, port: int, code: str) -> bool:
        self._rec("android_pair", host, port, code)
        return True

    async def android_connect(self, host: str, port: int) -> str:
        self._rec("android_connect", host, port)
        return f"{host}:{port}"

    async def android_start(self, serial: str) -> None:
        self._rec("android_start", serial)
        self.android_device = serial

    async def android_stop(self) -> None:
        self._rec("android_stop")
        self.android_device = None


# ------------------------------------------------------------------ system


class FakeBluetooth(Recorder):
    """Devices the test sets up; ``nearby`` ones appear in the list once a scan runs. ``fail`` makes the next step raise."""

    def __init__(self, *, ready: bool = True) -> None:
        super().__init__()
        self.ready = ready
        self.known: dict[str, BtDevice] = {}
        self.nearby: dict[str, BtDevice] = {}
        self.fail: BluetoothError | None = None
        self._scanning = False
        self.scan_seconds: int | None = None

    async def adapter_ready(self) -> bool:
        return self.ready

    @property
    def scanning(self) -> bool:
        return self._scanning

    async def start_scan(self, seconds: int) -> None:
        self._rec("start_scan", seconds)
        self._scanning = True
        self.scan_seconds = seconds
        for a, d in self.nearby.items():
            self.known.setdefault(a, d)

    async def stop_scan(self) -> None:
        self._rec("stop_scan")
        self._scanning = False

    async def devices(self) -> list[BtDevice]:
        return list(self.known.values())

    def _check(self, address: str) -> BtDevice:
        if self.fail is not None:
            err, self.fail = self.fail, None
            raise err
        if address not in self.known:
            raise BluetoothError("out_of_range", "not found")
        return self.known[address]

    def _set(self, address: str, **changes: bool) -> None:
        d = self.known[address]
        self.known[address] = BtDevice(
            d.address,
            d.name,
            d.audio,
            changes.get("paired", d.paired),
            changes.get("connected", d.connected),
            changes.get("trusted", d.trusted),
        )

    async def pair(self, address: str) -> None:
        self._rec("pair", address)
        self._check(address)
        self._set(address, paired=True, trusted=True)

    async def connect(self, address: str) -> None:
        self._rec("connect", address)
        self._check(address)
        self._set(address, connected=True)

    async def disconnect(self, address: str) -> None:
        self._rec("disconnect", address)
        self._check(address)
        self._set(address, connected=False)

    async def forget(self, address: str) -> None:
        self._rec("forget", address)
        self._check(address)
        del self.known[address]


class FakeApns(Recorder):
    """Records every push; ``result`` is what Apple "answers" (change it to test errors)."""

    def __init__(self) -> None:
        super().__init__()
        self.pushed: list[dict[str, Any]] = []
        self.result: Any = None  # an ApnsResult; None means 200

    async def send(self, *, token: str, env: str, priority: int, payload: dict[str, Any]) -> Any:
        from ..apns import ApnsResult

        self._rec("send", token, env, priority)
        self.pushed.append({"token": token, "env": env, "priority": priority, "payload": payload})
        return self.result or ApnsResult(200)

    async def aclose(self) -> None:
        return None


class FakeDisplay(Recorder):
    """A TV whose EDID the test sets; ``None`` (the default) is a display that reports nothing."""

    def __init__(self, edid: bytes | None = None) -> None:
        super().__init__()
        self.data = edid

    async def edid(self) -> bytes | None:
        self._rec("edid")
        return self.data


class FakeSystem(Recorder):
    def __init__(self) -> None:
        super().__init__()
        self._t0 = time.monotonic()

    async def reboot(self) -> None:
        self._rec("reboot")

    async def shutdown(self) -> None:
        self._rec("shutdown")

    async def restart_hub(self) -> None:
        self._rec("restart_hub")

    async def status(self) -> dict[str, Any]:
        return {
            "uptime_s": int(time.monotonic() - self._t0),
            "ips": ["192.168.1.40"],
            "wifi": {"ssid": "fake-wifi", "signal_dbm": -55},
            "cpu_temp_c": 48.5,
            "load": [0.21, 0.30, 0.28],
            "mem": {"total_mb": 8048, "used_mb": 1210},
            "disk": {"free_gb": 41.2},
            "throttled": "0x0",
            "versions": {"mpv": "fake", "yt_dlp": "fake", "deno": "fake"},
            "display": {"mode": "1920x1080@60"},
        }
