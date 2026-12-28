"""Protocol models: the single Python source for docs/api-protocol.md.

Rules (api-protocol.md §1, §4): unknown fields are ignored; ``null`` and an absent key are equivalent.
Change these together with the docs, ``protocol/fixtures/``, the Swift models and the Kotlin models.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

# --------------------------------------------------------------------------- base


class Msg(BaseModel):
    model_config = ConfigDict(extra="ignore")


class ErrorBody(Msg):
    code: str
    message: str
    details: dict[str, Any] | None = None


class ErrorResponse(Msg):
    error: ErrorBody


class ApiError(Exception):
    """Raised by services/handlers; mapped to an HTTP error or a WebSocket error ack."""

    def __init__(self, code: str, message: str, status: int | None = None, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status if status is not None else HTTP_STATUS.get(code, 500)
        self.details = details

    def body(self) -> ErrorBody:
        return ErrorBody(code=self.code, message=self.message, details=self.details)


HTTP_STATUS: dict[str, int] = {
    "unauthorized": 401,
    "forbidden_source": 403,
    "invalid_args": 422,
    "unknown_command": 400,
    "not_found": 404,
    "unsupported_url": 422,
    "busy": 409,
    "timeout": 504,
    "invalid_code": 400,
    "expired": 410,
    "locked": 429,
    "incompatible_api": 426,
    "not_implemented": 501,
    "unavailable": 503,
    "bluetooth_failed": 502,
    "forbidden": 403,
    "internal": 500,
}

# ------------------------------------------------------------------------- HTTP


class HubRef(Msg):
    id: str
    name: str
    api: int


class PushInfo(Msg):
    """Whether the hub sends Apple push for the iPhone lock-screen card (E10-S14). Off unless the owner turned it on."""

    enabled: bool = False


class Info(Msg):
    id: str
    name: str
    version: str
    api: int
    min_client_api: int
    tls: bool = False
    tls_fingerprint: str | None = None
    push: PushInfo | None = None


class PairStartRequest(Msg):
    device_name: Annotated[str, Field(min_length=1, max_length=64)]
    platform: Literal["ios", "android", "web", "cli", "other"] = "other"
    client_api: int = 1


class PairStartResponse(Msg):
    pairing_id: str
    expires_in: int
    code_length: int = 6


class PairConfirmRequest(Msg):
    pairing_id: str
    code: Annotated[str, Field(min_length=1, max_length=16)]
    session: Literal["cookie"] | None = None  # E15: ask for an HttpOnly session cookie instead of a token in the body


class PairConfirmResponse(Msg):
    device_id: str
    token: str | None = None  # absent when the hub put the token in the session cookie
    hub: HubRef


class SessionLogoutBody(Msg):
    revoke: bool = False


PlayMode = Literal["auto", "now", "queue", "browser", "app"]


class PlayRequest(Msg):
    url: Annotated[str, Field(min_length=1, max_length=8192)]
    mode: PlayMode | None = None
    sponsorblock: bool | None = None
    start: float | None = Field(default=None, ge=0)
    source: str = ""
    app: Annotated[str | None, Field(max_length=64)] = None  # mode "app" only: an apps.yaml id (E13-S10, ADR-022)


class PlayResponse(Msg):
    result: Literal["starting", "queued", "opened_in_browser", "opened_in_app"]
    item_id: str | None = None
    normalized_url: str | None = None
    app: str | None = None  # the apps.yaml id that opened the link, with result "opened_in_app"


class PlayOption(Msg):
    mode: str  # a PlayMode; clients skip a mode they do not know
    app: str | None = None
    title: str | None = None


class PlayOptions(Msg):
    normalized_url: str
    kind: Literal["media", "ytdlp", "browser"]
    options: list[PlayOption]


class App(Msg):
    id: str
    title: str
    icon: str
    kind: Literal["command", "browser", "web", "builtin"]
    running: bool = False


class Action(Msg):
    id: str
    title: str
    icon: str
    confirm: bool = False
    output: Literal["none", "toast", "sheet"] = "none"
    group: str | None = None


class AppsResponse(Msg):
    apps: list[App]


class ActionsResponse(Msg):
    actions: list[Action]


class Device(Msg):
    id: str
    name: str
    platform: str
    paired_at: int
    last_seen: int | None = None
    is_self: bool = False


class DevicesResponse(Msg):
    devices: list[Device]


class SystemStatus(Msg):
    hub_version: str
    uptime_s: int
    ips: list[str] = Field(default_factory=list)
    wifi: dict[str, Any] | None = None
    cpu_temp_c: float | None = None
    load: list[float] = Field(default_factory=list)
    mem: dict[str, int] | None = None
    disk: dict[str, float] | None = None
    throttled: str | None = None
    versions: dict[str, str] = Field(default_factory=dict)
    display: dict[str, str] | None = None


# ------------------------------------------------------------------------- state


class Foreground(Msg):
    app: str = "launcher"
    app_id: str = "pitv-launcher"


class PlaybackItem(Msg):
    id: str
    url: str
    title: str | None = None
    thumbnail: str | None = None
    source: str | None = None


class PlaybackError(Msg):
    code: str
    message: str


PlaybackStatus = Literal["idle", "loading", "playing", "paused", "error"]
TrackKind = Literal["subtitles", "audio", "quality", "season", "episode"]
TRACKS_MAX = 50  # per kind
TRACK_LABEL_MAX = 80


class Track(Msg):
    """One entry of a Subtitles, Audio, Quality, Season or Episode menu (E13-S11, ADR-023). ``id`` is opaque to clients."""

    id: str
    label: str
    lang: str | None = None
    selected: bool = False


class Tracks(Msg):
    """``None`` for a kind: the player cannot tell or cannot switch it, and clients hide that menu."""

    subtitles: list[Track] | None = None
    audio: list[Track] | None = None
    quality: list[Track] | None = None
    season: list[Track] | None = None  # a series in a web page
    episode: list[Track] | None = None


class SubtitleStyle(Msg):
    """How subtitles look and when they show (E13-S11). The defaults leave the player's own styling alone."""

    size: int = 100  # percent of the player's own size
    lift: int = 0  # text lines above the bottom
    background: Literal["default", "on", "off"] = "default"  # the box behind the text
    yellow: bool = False
    delay: float = 0.0  # seconds, positive = later; for this video only


class SubtitleStyleValue(Msg):
    """``playback`` op ``subtitle_style``: only the fields given change. ``reset`` puts every one back first."""

    size: int | None = Field(None, ge=50, le=250)
    lift: int | None = Field(None, ge=0, le=10)
    background: Literal["default", "on", "off"] | None = None
    yellow: bool | None = None
    delay: float | None = Field(None, ge=-60, le=60)
    reset: bool = False

    @model_validator(mode="after")
    def _something(self) -> SubtitleStyleValue:
        if not self.reset and all(v is None for v in (self.size, self.lift, self.background, self.yellow, self.delay)):
            raise ValueError("nothing to change")
        return self


class PageInfo(Msg):
    """Where a page video lives (``player: "page"`` only)."""

    origin: str  # the host of the frame that holds the <video>
    top_host: str  # the host of the page
    fill: bool = False  # the video covers the browser window
    adapter: str | None = None


class AppPlayerInfo(Msg):
    """The video of an app such as the YouTube TV app (``player: "app"`` only; E13-S12, ADR-024)."""

    app: str  # an apps.yaml id
    artist: str | None = None  # the channel
    # The controls that work, so that a phone shows no other: "seek", "next", "previous", "subtitles", "speed_step". Clients
    # ignore names they do not know.
    controls: list[str] = Field(default_factory=list)


class PlaybackState(Msg):
    status: PlaybackStatus = "idle"
    item: PlaybackItem | None = None
    position: float | None = None
    duration: float | None = None
    paused: bool = False
    speed: float = 1.0
    live: bool = False
    queue: list[PlaybackItem] = Field(default_factory=list)
    error: PlaybackError | None = None
    resume_from: float | None = None
    player: Literal["mpv", "page", "app"] | None = None  # None = "mpv" (older hubs do not send it)
    tracks: Tracks | None = None
    page: PageInfo | None = None
    subtitle_style: SubtitleStyle | None = None  # None: this video has no subtitles to style
    app_player: AppPlayerInfo | None = None


class SinkRef(Msg):
    id: str
    name: str


class VolumeState(Msg):
    level: int = 0
    muted: bool = False
    sink: SinkRef | None = None


class TvIrSet(Msg):
    """The infrared code set chosen for this TV (E10-S12): a bundled set by id, or the owner's Pronto codes."""

    set_id: str | None = None
    table_version: int | None = None
    pronto: dict[str, str] | None = None


class TvState(Msg):
    power: Literal["on", "standby", "transition", "unknown"] = "unknown"
    active_source: bool = False
    cec_available: bool = False
    brand: str | None = None  # the EDID manufacturer ID (PHL, SAM, GSM, SNY, ...)
    model: str | None = None  # the EDID monitor name
    ir: TvIrSet | None = None


class BluetoothDevice(Msg):
    address: str
    name: str
    audio: bool = True
    paired: bool = False
    connected: bool = False
    trusted: bool = False


class BluetoothState(Msg):
    """The adapter and the audio devices around (E16-S02). Only audio devices are listed."""

    available: bool = False  # an adapter exists and is powered
    scanning: bool = False
    pairing: str | None = None  # the address being paired right now
    devices: list[BluetoothDevice] = Field(default_factory=list)


class AudioSettings(Msg):
    """What phones can tune about the sound (E16-S03). Per-output values are keyed by the output's name."""

    start_volume: int | None = Field(default=None, ge=0, le=100)  # set at boot; None = leave it
    max_volume: int = Field(default=100, ge=30, le=150)  # the ceiling for set and step
    delay_ms: dict[str, int] = Field(default_factory=dict)  # audio delay per output, -500..1000
    volumes: dict[str, int] = Field(default_factory=dict)  # last level per output, restored when it becomes the default


class AirplayState(Msg):
    enabled: bool = False
    active: bool = False
    client: str | None = None


class AndroidMirrorState(Msg):
    active: bool = False
    device: str | None = None


class MirroringState(Msg):
    airplay: AirplayState = Field(default_factory=AirplayState)
    android: AndroidMirrorState = Field(default_factory=AndroidMirrorState)


class State(Msg):
    foreground: Foreground = Field(default_factory=Foreground)
    playback: PlaybackState = Field(default_factory=PlaybackState)
    volume: VolumeState = Field(default_factory=VolumeState)
    tv: TvState = Field(default_factory=TvState)
    mirroring: MirroringState = Field(default_factory=MirroringState)
    apps_version: int = 1
    actions_version: int = 1


# ------------------------------------------------------------- WebSocket: hub → client


class HelloHub(Msg):
    id: str
    name: str
    version: str
    api: int


class Hello(Msg):
    t: Literal["hello"] = "hello"
    hub: HelloHub
    session: str
    device_id: str
    state: State
    push: PushInfo | None = None


class Evt(Msg):
    t: Literal["evt"] = "evt"
    evt: str
    data: dict[str, Any]


class Ack(Msg):
    t: Literal["ack"] = "ack"
    id: int
    ok: bool
    result: dict[str, Any] | None = None
    error: ErrorBody | None = None

    def wire(self) -> dict[str, Any]:
        """Wire form: ``result`` on success, ``error`` on failure (never both)."""
        out: dict[str, Any] = {"t": "ack", "id": self.id, "ok": self.ok}
        if self.ok:
            out["result"] = self.result if self.result is not None else {}
        elif self.error is not None:
            out["error"] = self.error.model_dump(mode="json", exclude_none=True)
        return out


class Pong(Msg):
    t: Literal["pong"] = "pong"
    ts: int
    hub_ts: int


# Event payloads (``Evt.data`` per event name)


class AppsChanged(Msg):
    apps_version: int


class ActionsChanged(Msg):
    actions_version: int


class ActionFinished(Msg):
    run_id: str
    id: str
    exit_code: int
    duration_ms: int
    output_tail: str | None = None


class Toast(Msg):
    level: Literal["info", "warn", "error"] = "info"
    message: str


class DeviceRevoked(Msg):
    device_id: str


EVENT_MODELS: dict[str, type[Msg]] = {
    "playback": PlaybackState,
    "volume": VolumeState,
    "foreground": Foreground,
    "tv": TvState,
    "mirroring": MirroringState,
    "bluetooth": BluetoothState,
    "audio_settings": AudioSettings,
    "apps_changed": AppsChanged,
    "actions_changed": ActionsChanged,
    "action_finished": ActionFinished,
    "toast": Toast,
    "device_revoked": DeviceRevoked,
}

# ------------------------------------------------------------- WebSocket: client → hub


class Ping(Msg):
    t: Literal["ping"] = "ping"
    ts: int = 0


class Cmd(Msg):
    t: Literal["cmd"] = "cmd"
    id: int
    cmd: str
    args: dict[str, Any] = Field(default_factory=dict)


class PointerMove(Msg):
    t: Literal["m"] = "m"
    dx: float
    dy: float


class PointerScroll(Msg):
    t: Literal["s"] = "s"
    dx: float
    dy: float


class PointerButton(Msg):
    t: Literal["b"] = "b"
    b: Literal["left", "right", "middle"]
    a: Literal["down", "up", "click", "double"]


ClientMessage = Annotated[Ping | Cmd | PointerMove | PointerScroll | PointerButton, Field(discriminator="t")]

# ----------------------------------------------------------- command argument models

NAMED_KEYS = [
    "up",
    "down",
    "left",
    "right",
    "ok",
    "back",
    "menu",
    "playpause",
    "enter",
    "esc",
    "backspace",
    "tab",
    "space",
    "delete",
    "home_key",
    "end",
    "page_up",
    "page_down",
    "f1",
    "f2",
    "f3",
    "f4",
    "f5",
    "f6",
    "f7",
    "f8",
    "f9",
    "f10",
    "f11",
    "f12",
]


class KeyArgs(Msg):
    key: str | None = None
    combo: str | None = None
    action: Literal["tap", "down", "up"] = "tap"

    @model_validator(mode="after")
    def _one_of(self) -> KeyArgs:
        if bool(self.key) == bool(self.combo):
            raise ValueError("exactly one of 'key' or 'combo' is required")
        return self


class TextArgs(Msg):
    text: str

    @field_validator("text")
    @classmethod
    def _limit(cls, v: str) -> str:
        if len(v.encode("utf-8")) > 4096:
            raise ValueError("text is limited to 4096 bytes")
        return v


class NavArgs(Msg):
    to: Literal["home", "desktop", "tv"]


PlaybackOp = Literal[
    "toggle",
    "play",
    "pause",
    "stop",
    "seek",
    "seek_to",
    "scrub",
    "speed",
    "next",
    "subtitles",
    "audio_track",
    "select_track",
    "fill",
    "subtitle_style",
    "previous",
    "speed_step",
]
ScrubPhase = Literal["begin", "move", "end", "cancel"]


class ScrubValue(Msg):
    """``playback`` op ``scrub``: ``position`` is the absolute target in seconds (ignored by ``cancel``)."""

    phase: ScrubPhase
    position: float | None = None


class SelectTrackValue(Msg):
    """``playback`` op ``select_track``. ``id: null`` turns subtitles off and is allowed only for them."""

    kind: TrackKind
    id: str | None


class PlaybackArgs(Msg):
    op: PlaybackOp
    value: bool | float | str | dict[str, Any] | None = None

    def number(self) -> float | None:
        """The value as a number, or None when it is absent or something else (a bool is not a number here)."""
        v = self.value
        return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None

    def track(self) -> SelectTrackValue:
        try:
            return SelectTrackValue.model_validate(self.value)
        except ValueError as exc:
            raise ApiError("invalid_args", "select_track needs {kind: subtitles|audio|quality|season|episode, id: string | null}") from exc

    def style(self) -> SubtitleStyleValue:
        try:
            return SubtitleStyleValue.model_validate(self.value)
        except ValueError as exc:
            raise ApiError("invalid_args", "subtitle_style needs size 50-250, lift 0-10, background, yellow, delay or reset") from exc

    def scrub(self) -> ScrubValue:
        """The ``scrub`` value, validated; ``invalid_args`` when it is not an object with a known phase."""
        try:
            return ScrubValue.model_validate(self.value)
        except ValueError as exc:
            raise ApiError("invalid_args", "scrub needs {phase: begin|move|end|cancel, position: seconds}") from exc


class QueueArgs(Msg):
    op: Literal["list", "remove", "clear", "move"]
    item_id: str | None = None
    index: int | None = None


class VolumeArgs(Msg):
    op: Literal["set", "step", "mute", "unmute", "toggle_mute"]
    value: int | None = None


class AudioOutputArgs(Msg):
    op: Literal["list", "set"]
    sink_id: str | None = None


class LaunchArgs(Msg):
    app: str


class CloseArgs(Msg):
    app: str | None = None  # None: whatever is in front on the TV


class ActionArgs(Msg):
    id: str
    confirm: bool = False


class ActionCancelArgs(Msg):
    run_id: str


class TvArgs(Msg):
    op: Literal["wake", "standby", "activate_input", "status", "ir_set", "ir_clear"]
    set_id: str | None = None
    table_version: int | None = None
    pronto: dict[str, str] | None = None


class PushArgs(Msg):
    """``register`` / ``unregister`` come from iPhones; ``status``, ``reload``, ``test`` and ``disable`` only from ``pitvctl``."""

    op: Literal["register", "unregister", "status", "reload", "test", "disable"]
    kind: Literal["start", "update"] | None = None
    token: str | None = Field(default=None, max_length=200)
    env: Literal["sandbox", "production"] = "production"
    activity_id: str | None = Field(default=None, max_length=100)


class BluetoothArgs(Msg):
    op: Literal["list", "scan", "stop_scan", "pair", "connect", "disconnect", "forget"]
    address: str | None = None


class AudioSettingsArgs(Msg):
    op: Literal["get", "set", "test"] = "get"
    start_volume: int | None = Field(default=None, ge=0, le=100)
    clear_start_volume: bool = False
    max_volume: int | None = Field(default=None, ge=30, le=150)
    output: str | None = None  # the output a delay applies to (its name); default: the current one
    delay_ms: int | None = Field(default=None, ge=-500, le=1000)


class MirrorArgs(Msg):
    op: Literal["airplay_enable", "airplay_disable", "status", "android_pair", "android_start", "android_stop"]
    host: str | None = None
    port: int | None = Field(default=None, ge=1, le=65535)
    code: str | None = None


class SystemArgs(Msg):
    op: Literal["status", "reboot", "shutdown", "restart_hub"]
    confirm: bool = False


class SystemOpBody(Msg):
    confirm: bool = False


class ActionRunBody(Msg):
    confirm: bool = False


COMMAND_ARGS: dict[str, type[Msg]] = {
    "key": KeyArgs,
    "text": TextArgs,
    "nav": NavArgs,
    "play": PlayRequest,
    "playback": PlaybackArgs,
    "queue": QueueArgs,
    "volume": VolumeArgs,
    "audio_output": AudioOutputArgs,
    "launch": LaunchArgs,
    "close_app": CloseArgs,
    "action": ActionArgs,
    "action_cancel": ActionCancelArgs,
    "tv": TvArgs,
    "bluetooth": BluetoothArgs,
    "push": PushArgs,
    "audio_settings": AudioSettingsArgs,
    "mirror": MirrorArgs,
    "system": SystemArgs,
}
