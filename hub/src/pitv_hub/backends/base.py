"""Backend interfaces (architecture.md §3.1, ADR-011).

Every OS/hardware interaction goes through one of these ``typing.Protocol`` types so that the hub runs
unchanged on a Mac against the in-memory fakes in :mod:`pitv_hub.backends.fake`.

Events are delivered through ``subscribe(listener)``. Listeners are plain synchronous callables invoked on
the event loop thread; they must not block (schedule work with ``asyncio.create_task`` if needed).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

# ------------------------------------------------------------------- player


@dataclass(frozen=True)
class PropertyChanged:
    """mpv ``property-change`` (name as in mpv: ``time-pos``, ``duration``, ``pause`` ...)."""

    name: str
    value: Any


@dataclass(frozen=True)
class PlayerEnded:
    """The mpv process is gone. ``reason``: eof (queue finished), stopped (by us/user), error, crashed."""

    reason: Literal["eof", "stopped", "error", "crashed"]
    error: str | None = None


@dataclass(frozen=True)
class PlayerLog:
    """mpv ``log-message`` at warn level or above (used to detect yt-dlp extraction failures)."""

    level: str
    prefix: str
    text: str


PlayerEvent = PropertyChanged | PlayerEnded | PlayerLog


@dataclass(frozen=True)
class PlayerOptions:
    ytdl_format: str | None = None
    ytdl_path: str | None = None
    start: float | None = None
    script_opts: Mapping[str, str] = field(default_factory=dict)
    extra_args: Sequence[str] = ()


class PlayerBackend(Protocol):
    @property
    def running(self) -> bool: ...
    def subscribe(self, listener: Callable[[PlayerEvent], None]) -> None: ...
    async def start(self, url: str, opts: PlayerOptions) -> None: ...
    async def enqueue(self, url: str) -> None: ...
    async def command(self, name: str, *args: Any) -> Any: ...
    async def get(self, prop: str) -> Any: ...
    async def stop(self) -> None: ...


# -------------------------------------------------------------------- input

KeyAction = Literal["tap", "down", "up"]
ButtonName = Literal["left", "right", "middle"]


class InputBackend(Protocol):
    """Virtual keyboard + pointer (uinput). Key names are evdev names such as ``KEY_UP``."""

    async def key(self, name: str, action: KeyAction = "tap") -> None: ...
    async def combo(self, names: Sequence[str]) -> None: ...
    async def pointer(self, dx: int, dy: int) -> None: ...
    async def button(self, button: ButtonName, action: Literal["down", "up"]) -> None: ...
    async def scroll(self, hdx: int, hdy: int) -> None:
        """Hi-res wheel units (120 per notch)."""
        ...

    async def release_all(self) -> None: ...


class TextBackend(Protocol):
    async def type_text(self, text: str) -> None: ...


# ------------------------------------------------------------------ windows


@dataclass(frozen=True)
class WindowInfo:
    app_id: str
    title: str = ""
    focused: bool = False
    minimized: bool = False
    fullscreen: bool = False


class WindowBackend(Protocol):
    async def list(self) -> list[WindowInfo]: ...
    async def focused(self) -> WindowInfo | None: ...
    async def focused_app_id(self) -> str | None: ...  # the cheap form of focused(), for polling
    async def focus(self, app_id: str) -> bool: ...
    async def minimize(self, app_id: str) -> bool: ...
    async def close(self, app_id: str) -> bool: ...
    async def set_fullscreen(self, app_id: str, enabled: bool) -> bool: ...


# -------------------------------------------------------------------- audio


@dataclass(frozen=True)
class SinkInfo:
    id: str
    name: str
    default: bool = False


@dataclass(frozen=True)
class VolumeInfo:
    level: int
    muted: bool
    sink: SinkInfo | None = None


class AudioBackend(Protocol):
    async def volume(self) -> VolumeInfo: ...
    async def set_volume(self, pct: int) -> VolumeInfo: ...
    async def step(self, delta: int) -> VolumeInfo: ...
    async def set_mute(self, muted: bool) -> VolumeInfo: ...
    async def sinks(self) -> list[SinkInfo]: ...
    async def set_default_sink(self, sink_id: str) -> VolumeInfo: ...


# ---------------------------------------------------------------------- CEC

CecPower = Literal["on", "standby", "transition", "unknown"]


CecKey = Literal["volume_up", "volume_down", "mute", "mute_on", "mute_off"]


class CecBackend(Protocol):
    @property
    def available(self) -> bool: ...
    async def power_status(self) -> CecPower: ...
    async def wake(self) -> None: ...
    async def standby(self) -> None: ...
    async def make_active_source(self) -> None: ...
    async def active_source(self) -> bool: ...
    async def send_button(self, key: CecKey) -> bool:
        """One button of the TV remote, to the amplifier when there is one, else to the TV. False when neither acknowledged it."""
        ...

    def subscribe(self, listener: Callable[[str], None]) -> None:
        """Listener receives remote key names (``up``, ``select``, ...)."""
        ...


# ------------------------------------------------------------------ process


@dataclass(frozen=True)
class RunResult:
    exit_code: int
    output: str = ""
    timed_out: bool = False
    duration_ms: int = 0


@dataclass(frozen=True)
class ProcessExited:
    name: str
    code: int | None


class ProcessBackend(Protocol):
    """Supervised child processes (argv lists only; no shell)."""

    def subscribe(self, listener: Callable[[ProcessExited], None]) -> None: ...
    async def spawn(self, argv: Sequence[str], env: Mapping[str, str] | None, name: str) -> int | None: ...
    def is_running(self, name: str) -> bool: ...
    def available(self, executable: str) -> bool:
        """The program exists on this machine (``shutil.which``); the fake says yes unless told otherwise."""
        ...

    async def terminate(self, name: str, timeout: float = 3.0) -> None: ...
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
        """Run to completion and capture output (tail). Never uses a shell. On timeout or task cancellation the
        whole process group gets SIGTERM, then SIGKILL after 3 s."""
        ...

    async def run_shell(self, command: str, *, timeout: float, max_output: int = 4096) -> RunResult:
        """Only for a user's own ``shell:`` action in actions.yaml (NFR-SEC-01)."""
        ...


# ------------------------------------------------------------ media session


@dataclass(frozen=True)
class MediaPlayer:
    """An application that publishes a media session on the desktop bus (MPRIS), e.g. the YouTube TV app."""

    bus_name: str
    process: str  # the program's name (comm), e.g. "vacuumtube"
    status: Literal["Playing", "Paused", "Stopped"]


@dataclass(frozen=True)
class MediaInfo:
    """What a media session says about itself (E13-S12, ADR-024). Times are in seconds."""

    status: Literal["Playing", "Paused", "Stopped"]
    position: float | None = None
    length: float | None = None
    title: str = ""
    artist: str | None = None
    art_url: str | None = None
    track_id: str | None = None
    can_seek: bool = False
    can_go_next: bool = False
    can_go_previous: bool = False


class MediaSessionBackend(Protocol):
    """MPRIS over the session bus (E13-S10 and S12, ADR-022/024): silences an app that plays on its own, and reads and controls it.

    The commands answer False when the session did not take them (it has gone away)."""

    async def players(self) -> list[MediaPlayer]: ...
    async def read(self, bus_name: str) -> MediaInfo | None:
        """None when the session is gone or cannot be read."""
        ...

    async def artwork(self, art_url: str) -> bytes | None:
        """The bytes of a ``file://`` picture the session published (PNG or JPEG), or None if it may not or cannot be read."""
        ...

    async def pause(self, bus_name: str) -> bool:
        """Idempotent: pausing a paused player changes nothing (unlike the media key, which toggles)."""
        ...

    async def play(self, bus_name: str) -> bool: ...
    async def seek(self, bus_name: str, offset: float) -> bool: ...
    async def set_position(self, bus_name: str, track_id: str, position: float) -> bool: ...
    async def next(self, bus_name: str) -> bool: ...
    async def previous(self, bus_name: str) -> bool: ...


# ------------------------------------------------------------------ overlay

ToastLevel = Literal["info", "warn", "error"]


class OverlayBackend(Protocol):
    async def toast(self, text: str, level: ToastLevel = "info", ms: int = 3000) -> None: ...
    async def volume(self, pct: int, muted: bool) -> None: ...
    async def loading(self, text: str) -> None: ...
    async def pairing_code(self, code: str, seconds: int) -> None: ...
    async def pairing_locked(self, seconds: int) -> None: ...
    async def qr(self, rows: Sequence[str], caption: str, seconds: int) -> None: ...
    async def clear(self) -> None: ...


# ---------------------------------------------------------------- mirroring


@dataclass(frozen=True)
class AirplayStatus:
    enabled: bool
    active: bool = False
    client: str | None = None


class MirrorBackend(Protocol):
    async def airplay_set(self, enabled: bool) -> None: ...
    async def airplay_status(self) -> AirplayStatus: ...
    async def android_pair(self, host: str, port: int, code: str) -> bool: ...
    async def android_connect(self, host: str, port: int) -> str: ...
    async def android_start(self, serial: str) -> None: ...
    async def android_stop(self) -> None: ...


# ------------------------------------------------------------------- system


class SystemBackend(Protocol):
    async def reboot(self) -> None: ...
    async def shutdown(self) -> None: ...
    async def restart_hub(self) -> None: ...
    async def status(self) -> dict[str, Any]:
        """Raw status values; the service shapes them into ``SystemStatus``."""
        ...


# --------------------------------------------------------------- bluetooth


@dataclass(frozen=True)
class BtDevice:
    address: str
    name: str
    audio: bool = False
    paired: bool = False
    connected: bool = False
    trusted: bool = False


class BluetoothError(Exception):
    """A Bluetooth step failed. ``reason``: not_in_pairing_mode, pin_needed, out_of_range, no_adapter, timeout or failed."""

    def __init__(self, reason: str, message: str) -> None:
        super().__init__(message)
        self.reason = reason


class BluetoothBackend(Protocol):
    async def adapter_ready(self) -> bool:
        """An adapter exists and is powered."""
        ...

    async def start_scan(self, seconds: int) -> None:
        """Begin discovery; it ends by itself after ``seconds``."""
        ...

    async def stop_scan(self) -> None: ...
    @property
    def scanning(self) -> bool: ...
    async def devices(self) -> list[BtDevice]: ...
    async def pair(self, address: str) -> None:
        """Pair and trust. Raises :class:`BluetoothError`."""
        ...

    async def connect(self, address: str) -> None: ...
    async def disconnect(self, address: str) -> None: ...
    async def forget(self, address: str) -> None: ...


# ------------------------------------------------------------------ display


class DisplayBackend(Protocol):
    async def edid(self) -> bytes | None:
        """The raw EDID of the connected HDMI display, or ``None`` when nothing readable is connected."""
        ...


class BackendUnavailableError(RuntimeError):
    """A backend that is not implemented yet / not usable on this machine was called."""


@dataclass
class Backends:
    player: PlayerBackend
    input: InputBackend
    text: TextBackend
    windows: WindowBackend
    audio: AudioBackend
    cec: CecBackend
    process: ProcessBackend
    overlay: OverlayBackend
    mirror: MirrorBackend
    system: SystemBackend
    display: DisplayBackend
    bluetooth: BluetoothBackend
    media: MediaSessionBackend
    fake: bool = False
    extras: dict[str, Any] = field(default_factory=dict)
