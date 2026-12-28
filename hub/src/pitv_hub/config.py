"""Configuration models and loader for config.yaml, apps.yaml and actions.yaml (E02-S02).

* Missing files fall back to defaults; ``config.yaml`` is written on first run with a generated hub id.
* Validation errors name the file and the field path (``apps.yaml: apps.2.command: ...``).
* ``reload()`` keeps the old configuration when a file is invalid.
* ``watch()`` polls file mtimes and reloads after 500 ms of quiet; SIGHUP and ``pitvctl reload`` call ``reload()``.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, TypeVar

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from . import paths

log = logging.getLogger("pitv.config")

CONFIG_FILE = "config.yaml"
APPS_FILE = "apps.yaml"
ACTIONS_FILE = "actions.yaml"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ------------------------------------------------------------------ config.yaml


class HubCfg(_Strict):
    id: str = ""
    name: str = "Pi TV"
    port: int = Field(8765, ge=1, le=65535)
    extra_allowed_networks: list[str] = Field(default_factory=list)
    tls: bool = False  # serve HTTPS/WSS with a self-signed certificate (clients must pin its fingerprint)

    @field_validator("extra_allowed_networks")
    @classmethod
    def _check_networks(cls, v: list[str]) -> list[str]:
        import ipaddress

        for item in v:
            try:
                ipaddress.ip_network(item, strict=False)
            except ValueError as exc:
                raise ValueError(f"invalid network {item!r}: {exc}") from exc
        return v


class SponsorBlockCfg(_Strict):
    enabled: bool = True
    categories: list[str] = Field(default_factory=lambda: ["sponsor", "selfpromo", "interaction"])


Codec = Literal["avc1", "vp9", "av01"]


def _default_codecs() -> list[Codec]:
    return ["avc1", "vp9", "av01"]


class PlaybackCfg(_Strict):
    max_height: int = Field(1080, ge=144, le=4320)
    codec_preference: list[Codec] = Field(default_factory=_default_codecs)
    prefer_hls: bool = True  # try each codec as HLS before the direct stream (ADR-020: direct YouTube streams are throttled)
    seek_step_s: int = Field(10, ge=1, le=600)
    default_share_mode: Literal["auto", "now", "queue", "browser"] = "auto"
    playlist_behavior: Literal["video_only", "whole_playlist"] = "video_only"
    home_behavior: Literal["stop", "background", "pause"] = "pause"  # what Home does to playing video (music always keeps playing)
    home_pause_timeout_min: int = Field(30, ge=0, le=1440)  # "pause": stop for good after this long paused (0 = never)
    scrub_preview: Literal["all", "local", "none"] = "all"  # show the frame under the thumb while scrubbing (E10-S11 spike decides)
    sponsorblock: SponsorBlockCfg = Field(default_factory=SponsorBlockCfg)
    test_url: str = ""


class InputCfg(_Strict):
    pointer_scale: float = Field(1.0, gt=0, le=10)
    scroll_scale: float = Field(1.0, gt=0, le=10)
    menu_key: str = "shift+f10"  # what the remote's `menu` key sends (context menu)


class TvCfg(_Strict):
    cec_device: str = "auto"
    osd_name: str = "Pi TV"
    wake_on_play: bool = True
    volume_target: Literal["pi", "cec"] = "pi"
    remote_passthrough: bool = False


class MirroringCfg(_Strict):
    airplay_enabled: bool = True
    airplay_name: str = "Pi TV"
    airplay_youtube_hls: bool = False


class BrowserEntry(_Strict):
    command: list[str] = Field(min_length=1)
    app_id: str = ""


class BrowserCfg(_Strict):
    default: str = "brave"
    browsers: dict[str, BrowserEntry] = Field(
        default_factory=lambda: {
            # --password-store=basic: without it Brave asks to unlock the GNOME keyring on the TV (found on the Pi, E13-S01).
            "brave": BrowserEntry(command=["brave-browser", "--ozone-platform=wayland", "--password-store=basic"], app_id="brave-browser"),
            "chromium": BrowserEntry(command=["chromium", "--ozone-platform=wayland", "--password-store=basic"], app_id="chromium"),
        }
    )

    @model_validator(mode="after")
    def _default_exists(self) -> BrowserCfg:
        if self.default not in self.browsers:
            raise ValueError(f"default browser {self.default!r} is not defined in browsers")
        return self


class LauncherCfg(_Strict):
    backend: Literal["flex-launcher", "pitv-launcher"] = "flex-launcher"
    idle_dim_minutes: int = Field(10, ge=0)


class ActionsCfg(_Strict):
    hide_builtins: list[str] = Field(default_factory=list)


class DebugCfg(_Strict):
    screenshots: bool = False


class WebCfg(_Strict):
    """Browser client served by the hub (E15, ADR-015)."""

    enabled: bool = True
    root: str = ""  # directory holding index.html; "" = web/app of the checkout, relative paths are relative to the checkout


class Config(_Strict):
    hub: HubCfg = Field(default_factory=HubCfg)
    playback: PlaybackCfg = Field(default_factory=PlaybackCfg)
    input: InputCfg = Field(default_factory=InputCfg)
    tv: TvCfg = Field(default_factory=TvCfg)
    mirroring: MirroringCfg = Field(default_factory=MirroringCfg)
    browser: BrowserCfg = Field(default_factory=BrowserCfg)
    launcher: LauncherCfg = Field(default_factory=LauncherCfg)
    actions: ActionsCfg = Field(default_factory=ActionsCfg)
    debug: DebugCfg = Field(default_factory=DebugCfg)
    web: WebCfg = Field(default_factory=WebCfg)


# -------------------------------------------------------------------- apps.yaml

_ID_PATTERN = r"^[a-z0-9][a-z0-9._-]*$"
URL_PLACEHOLDER = "{url}"


class PlayerKeys(_Strict):
    """The shortcuts of an app's own player, for what its media session cannot do (E13-S12, ADR-024): one key each."""

    subtitles: str | None = None
    speed_down: str | None = None
    speed_up: str | None = None
    speed_toggle: str | None = None

    @model_validator(mode="after")
    def _single_keys(self) -> PlayerKeys:
        from .api.models import ApiError  # here: the input service and the models must not be imported while config loads
        from .services.input import resolve_key

        for name, key in self:
            if key is None:
                continue
            try:
                resolve_key(key)
            except ApiError as exc:
                raise ValueError(f"'{name}' must be a single key, such as \"c\": {exc.message}") from exc
        return self


class AppEntry(_Strict):
    id: str = Field(pattern=_ID_PATTERN)
    title: str
    icon: str = "apps"
    icon_ios: str | None = None
    kind: Literal["command", "browser", "web", "builtin"] = "command"
    command: list[str] | None = None
    url: str | None = None
    browser: str | None = None
    builtin: Literal["desktop", "home"] | None = None
    app_id: str = ""
    single_instance: bool = False
    hidden: bool = False
    # Links this app opens (E13-S10, ADR-022): URL prefixes matched against the router's normalized URL, and the argv items added
    # after ``command`` when one is opened. Exactly one item of ``url_args`` is the whole string "{url}".
    open_urls: list[str] | None = None
    url_args: list[str] | None = None
    player_keys: PlayerKeys | None = None  # only with url_args (E13-S12): leaving a name out removes its control on the phone

    @model_validator(mode="after")
    def _open_urls(self) -> AppEntry:
        if self.player_keys is not None and self.url_args is None:
            raise ValueError("'player_keys' is only for an app that opens links ('open_urls' and 'url_args')")
        if self.open_urls is None and self.url_args is None:
            return self
        if self.open_urls is None or self.url_args is None:
            raise ValueError("'open_urls' and 'url_args' go together")
        if self.kind != "command":
            raise ValueError("'open_urls' and 'url_args' are only for kind 'command'")
        if not self.open_urls or any(not p.startswith("https://") for p in self.open_urls):
            raise ValueError("every 'open_urls' prefix must start with https://")
        if self.url_args.count(URL_PLACEHOLDER) != 1 or any(URL_PLACEHOLDER in a and a != URL_PLACEHOLDER for a in self.url_args):
            raise ValueError("'url_args' needs the whole item \"{url}\" exactly once, and no other item may contain it")
        if any(URL_PLACEHOLDER in a for a in self.command or []):
            raise ValueError("'command' must not contain \"{url}\"; put it in 'url_args'")
        return self

    def url_argv(self, url: str) -> list[str]:
        """``command`` plus ``url_args`` with the link in place of the placeholder (one argv item, never split or shell-parsed)."""
        assert self.command is not None and self.url_args is not None
        return [*self.command, *(url if a == URL_PLACEHOLDER else a for a in self.url_args)]

    def opens(self, url: str) -> bool:
        return bool(self.open_urls) and any(url.startswith(p) for p in self.open_urls or [])

    @model_validator(mode="after")
    def _kind_fields(self) -> AppEntry:
        if self.kind == "command" and not self.command:
            raise ValueError("kind 'command' needs a non-empty 'command' list")
        if self.kind == "web" and not self.url:
            raise ValueError("kind 'web' needs 'url'")
        if self.kind == "builtin" and not self.builtin:
            raise ValueError("kind 'builtin' needs 'builtin' (desktop | home)")
        return self


def default_apps() -> list[AppEntry]:
    return [
        AppEntry(
            id="youtube",
            title="YouTube",
            icon="smart_display",
            kind="command",
            # --ozone-platform=wayland: the hub's environment has DISPLAY=:0 (ADR-021), and Electron then may not run as a Wayland client
            # (the browsers in config.yaml get the same flag). --fullscreen: the "forced" mode, which VacuumTube does not remember. Its
            # own remembered full-screen setting raced with a labwc ToggleFullscreen rule, so it came up windowed every other time
            # (found on the Pi, 2026-12-20); that rule is gone from pi/labwc/rc-pitv.xml.block.
            command=["vacuumtube", "--ozone-platform=wayland", "--fullscreen"],
            app_id="rocks.shy.VacuumTube",
            single_instance=True,
            # --deeplink opens that video (E13-S10 spike, 2026-12-20); a running window takes the new link and ignores other flags.
            # /watch covers youtu.be, Shorts and live links after the router's normalization; /playlist and watch?...&list= work too.
            open_urls=["https://www.youtube.com/watch?", "https://www.youtube.com/playlist?"],
            url_args=["--deeplink", URL_PLACEHOLDER],
            # VacuumTube's own shortcuts, for what its media session cannot do (E13-S12): C subtitles, A/D speed, P normal speed.
            player_keys=PlayerKeys(subtitles="c", speed_down="a", speed_up="d", speed_toggle="p"),
        ),
        AppEntry(id="browser", title="Browser", icon="public", kind="browser", single_instance=True),
        AppEntry(id="steamlink", title="Steam Link", icon="sports_esports", kind="command", command=["steamlink"]),
        AppEntry(id="desktop", title="Desktop", icon="desktop_windows", kind="builtin", builtin="desktop"),
        AppEntry(id="netflix", title="Netflix", icon="movie", kind="web", url="https://www.netflix.com", browser="chromium"),
        AppEntry(id="media", title="Local media", icon="video_library", kind="command", command=["mpv", "--fs", "~/Videos"]),
        AppEntry(id="moonlight", title="Moonlight", icon="cast", kind="command", command=["moonlight-qt"]),
    ]


def fake_apps() -> list[AppEntry]:
    """Three sample apps for the fake hub (E03-S05). YouTube is the real default entry, so the fake hub offers "Open in YouTube" (E13-S10)."""
    return [
        next(a for a in default_apps() if a.id == "youtube"),
        AppEntry(id="browser", title="Browser", icon="public", kind="browser", single_instance=True),
        AppEntry(id="desktop", title="Desktop", icon="desktop_windows", kind="builtin", builtin="desktop"),
    ]


class AppsConfig(_Strict):
    apps: list[AppEntry] = Field(default_factory=default_apps)

    @model_validator(mode="after")
    def _unique_ids(self) -> AppsConfig:
        seen: set[str] = set()
        for a in self.apps:
            if a.id in seen:
                raise ValueError(f"duplicate app id {a.id!r}")
            seen.add(a.id)
        return self


# ---------------------------------------------------------------- actions.yaml


class ActionEntry(_Strict):
    id: str = Field(pattern=_ID_PATTERN)
    title: str
    icon: str = "bolt"
    command: list[str] | None = None
    shell: str | None = None  # only ever from the user's own config (FR-SEC-06 / NFR-SEC-01)
    confirm: bool = False
    timeout_s: int = Field(30, ge=1, le=3600)
    output: Literal["none", "toast", "sheet"] = "none"
    group: str | None = None
    cwd: str | None = None
    env: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _one_runner(self) -> ActionEntry:
        if bool(self.command) == bool(self.shell):
            raise ValueError("exactly one of 'command' (argv list) or 'shell' is required")
        return self


def default_actions() -> list[ActionEntry]:
    return [
        ActionEntry(
            id="update-ytdlp", title="Update yt-dlp", icon="sync", command=["pitvctl", "ytdlp-update"], output="toast", timeout_s=120
        ),
        ActionEntry(id="terminal", title="Terminal on TV", icon="terminal", command=["lxterminal"]),
    ]


def fake_actions() -> list[ActionEntry]:
    return [
        ActionEntry(id="hello", title="Say hello", icon="waving_hand", command=["echo", "hello from the fake hub"], output="toast"),
        ActionEntry(id="danger", title="Fake dangerous thing", icon="warning", command=["true"], confirm=True),
    ]


class ActionsFile(_Strict):
    actions: list[ActionEntry] = Field(default_factory=default_actions)

    @model_validator(mode="after")
    def _unique_ids(self) -> ActionsFile:
        seen: set[str] = set()
        for a in self.actions:
            if a.id in seen:
                raise ValueError(f"duplicate action id {a.id!r}")
            seen.add(a.id)
        return self


# ------------------------------------------------------------------- loading


class ConfigError(Exception):
    """A config file is unreadable or invalid. ``str(exc)`` names the file and field path."""

    def __init__(self, file: str, problems: list[str]) -> None:
        self.file = file
        self.problems = problems
        super().__init__("\n".join(f"{file}: {p}" for p in problems))


def _format_validation(exc: ValidationError) -> list[str]:
    out: list[str] = []
    for err in exc.errors():
        loc = ".".join(str(p) for p in err["loc"]) or "(root)"
        out.append(f"{loc}: {err['msg']}")
    return out


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ConfigError(path.name, [f"invalid YAML: {exc}"]) from exc
    except OSError as exc:
        raise ConfigError(path.name, [f"cannot read: {exc}"]) from exc
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ConfigError(path.name, ["top level must be a mapping"])
    return data


_M = TypeVar("_M", bound=BaseModel)


def _validate(model: type[_M], path: Path, data: dict[str, Any]) -> _M:
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        raise ConfigError(path.name, _format_validation(exc)) from exc


@dataclass(frozen=True)
class ConfigBundle:
    config: Config
    apps: list[AppEntry]
    actions: list[ActionEntry]


@dataclass
class ReloadResult:
    config_changed: bool = False
    apps_changed: bool = False
    actions_changed: bool = False

    @property
    def any(self) -> bool:
        return self.config_changed or self.apps_changed or self.actions_changed


@dataclass
class ConfigManager:
    """Owns the loaded configuration, hub id, version counters and hot reload."""

    config_dir: Path = field(default_factory=paths.config_dir)
    state_dir: Path = field(default_factory=paths.state_dir)
    fake: bool = False
    on_reload: Callable[[ReloadResult], None] | None = None

    bundle: ConfigBundle = field(init=False)
    apps_version: int = field(init=False, default=1)
    actions_version: int = field(init=False, default=1)
    _stamps: dict[str, tuple[int, int] | None] = field(init=False, default_factory=dict)

    # -- initial load ---------------------------------------------------

    def load(self) -> ConfigBundle:
        """Initial load. Raises :class:`ConfigError`; the caller exits non-zero."""
        self.config_dir.mkdir(parents=True, exist_ok=True)
        cfg_path = self.config_dir / CONFIG_FILE
        if not cfg_path.exists():
            self._write_first_run_config(cfg_path)
        self.bundle = self._read_all()
        self._snapshot_stamps()
        return self.bundle

    def _write_first_run_config(self, path: Path) -> None:
        hub_id = str(uuid.uuid4())
        header = "# Pi TV hub configuration. Missing keys use defaults; see docs/architecture.md §3.4.\n"
        body = yaml.safe_dump({"hub": {"id": hub_id, "name": "Pi TV", "port": 8765}}, sort_keys=False)
        _atomic_write(path, header + body, mode=0o644)
        log.info("wrote first-run config path=%s", path)

    def _read_all(self) -> ConfigBundle:
        cfg = _validate(Config, self.config_dir / CONFIG_FILE, _read_yaml(self.config_dir / CONFIG_FILE))
        apps_path = self.config_dir / APPS_FILE
        if apps_path.exists():
            apps = _validate(AppsConfig, apps_path, _read_yaml(apps_path)).apps
        else:
            apps = fake_apps() if self.fake else default_apps()
        actions_path = self.config_dir / ACTIONS_FILE
        if actions_path.exists():
            actions = _validate(ActionsFile, actions_path, _read_yaml(actions_path)).actions
        else:
            actions = fake_actions() if self.fake else default_actions()
        self._check_references(cfg, apps)
        return ConfigBundle(config=cfg, apps=apps, actions=actions)

    @staticmethod
    def _check_references(cfg: Config, apps: list[AppEntry]) -> None:
        for i, app in enumerate(apps):
            if app.browser and app.browser not in cfg.browser.browsers:
                raise ConfigError(APPS_FILE, [f"apps.{i}.browser: unknown browser {app.browser!r} (see config.yaml browser.browsers)"])

    # -- hub identity -----------------------------------------------------

    @property
    def hub_id(self) -> str:
        """``hub.id`` from config.yaml, else a persistent id kept in the state dir."""
        if self.bundle.config.hub.id:
            return self.bundle.config.hub.id
        path = self.state_dir / "hub.id"
        try:
            return path.read_text(encoding="utf-8").strip()
        except OSError:
            new = str(uuid.uuid4())
            self.state_dir.mkdir(parents=True, exist_ok=True)
            _atomic_write(path, new + "\n", mode=0o644)
            return new

    # -- reload ----------------------------------------------------------------

    def reload(self) -> ReloadResult:
        """Re-read all files. On error the old config stays and :class:`ConfigError` is raised."""
        old = self.bundle
        new = self._read_all()  # may raise; nothing is mutated before success
        result = ReloadResult(
            config_changed=new.config != old.config,
            apps_changed=new.apps != old.apps,
            actions_changed=new.actions != old.actions,
        )
        self.bundle = new
        if result.apps_changed:
            self.apps_version += 1
        if result.actions_changed:
            self.actions_version += 1
        self._snapshot_stamps()
        if result.any and self.on_reload:
            self.on_reload(result)
        return result

    # -- file watching -----------------------------------------------------------

    def _stamp(self, name: str) -> tuple[int, int] | None:
        try:
            st = (self.config_dir / name).stat()
        except OSError:
            return None
        return (st.st_mtime_ns, st.st_size)

    def _snapshot_stamps(self) -> None:
        self._stamps = {n: self._stamp(n) for n in (CONFIG_FILE, APPS_FILE, ACTIONS_FILE)}

    def _stamps_changed(self) -> bool:
        return any(self._stamp(n) != old for n, old in self._stamps.items())

    async def watch(self, interval: float = 0.1, debounce: float = 0.5) -> None:
        """Poll for file changes; reload once the files have been quiet for ``debounce`` seconds."""
        while True:
            await asyncio.sleep(interval)
            if not self._stamps_changed():
                continue
            # debounce: wait until nothing changes for `debounce` seconds
            while True:
                before = {n: self._stamp(n) for n in self._stamps}
                await asyncio.sleep(debounce)
                if {n: self._stamp(n) for n in self._stamps} == before:
                    break
            try:
                result = self.reload()
                log.info("config reloaded %s", result)
            except ConfigError as exc:
                log.error("config reload rejected, keeping previous configuration: %s", exc)
                self._snapshot_stamps()  # do not retry until the file changes again


def _atomic_write(path: Path, text: str, mode: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with contextlib.suppress(FileNotFoundError):
        tmp.unlink()
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)
