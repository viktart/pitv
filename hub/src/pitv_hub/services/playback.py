"""Playback orchestration: URL routing, queue, now-playing state, controls, retry (E04-S04…S12).

The service owns the hub-side view of what mpv is doing and publishes it as ``playback`` events:
status ``idle → loading → playing ⇄ paused → idle`` or ``error``. Position changes are throttled to
1 Hz and marked droppable; every other change is published immediately.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

import httpx

from ..api import models as m
from ..api.bridge import PageVideo
from ..api.commands import CommandContext
from ..backends.base import PlayerEnded, PlayerEvent, PlayerLog, PlayerOptions, PropertyChanged, ToastLevel
from ..formats import build_ytdl_format
from . import url_router
from .app_player import AppPlayer, app_state
from .apps import browser_argv
from .input import resolve_key
from .page_player import (
    active_player,
    check_selection,
    host_of,
    merge_style,
    mpv_style,
    mpv_tracks,
    next_track,
    page_state,
    same_look,
    style_for,
    style_label,
    track_label,
    tracks_of,
)
from .scrub import AppTarget, PageTarget, Scrubber

if TYPE_CHECKING:
    from ..app import HubContext

log = logging.getLogger("pitv.playback")

UPDATE_MIN_INTERVAL_S = 6 * 3600
STREAM_RETRIES = 2  # fresh extractions after a refused stream; the last one switches between HLS and the direct stream
CUT_SHORT_S = 10.0  # an end this far before the duration, after a refused stream, is not the real end (HLS skipped the rest)
POSITION_INTERVAL_S = 1.0
RESUME_MIN_S = 60.0
_EXTRACTION_MARKERS = ("unable to extract", "sign in", "video unavailable", "unsupported url", "http error", "nsig", "requested format")


@dataclass
class QueueItem:
    id: str
    url: str
    source: str = ""
    title: str | None = None
    thumbnail: str | None = None
    start: float | None = None
    sponsorblock: bool | None = None

    def to_model(self) -> m.PlaybackItem:
        return m.PlaybackItem(id=self.id, url=self.url, title=self.title, thumbnail=self.thumbnail, source=self.source or None)


@dataclass
class _Session:
    items: list[QueueItem] = field(default_factory=list)
    index: int = 0
    position: float | None = None
    duration: float | None = None
    paused: bool = False
    speed: float = 1.0
    loaded: bool = False
    buffering: bool = False
    live: bool = False
    extraction_error: str | None = None
    stream_error: str | None = None  # the CDN refused a stream URL (HTTP 403 ...): a fresh extraction usually gets working ones
    stream_retries: int = 0
    retried: bool = False
    tracks: m.Tracks | None = None  # mpv's subtitle and audio menus


def clamp_speed(v: float) -> float:
    return max(0.25, min(3.0, v))


class PlaybackService:
    def __init__(
        self,
        hub: HubContext,
        *,
        http_factory: Callable[[], httpx.AsyncClient] | None = None,
        ytdlp_update_argv: list[str] | None = None,
        ytdlp_path: str | None = None,
        tv_height: int | None = None,
        resume_file: Path | None = None,
    ) -> None:
        self.hub = hub
        self._http_factory = http_factory or (lambda: httpx.AsyncClient(timeout=2.0))
        self._update_argv = ytdlp_update_argv
        self._ytdlp_path = ytdlp_path
        self._tv_height = tv_height
        self._resume_file = resume_file or hub.config.state_dir / "resume.json"
        self._classifier = url_router.ytdlp_classifier()
        self._s = _Session()
        self._last_position_pub = -1e9
        self._last_update: float | None = None
        self._loading_shown = False
        self._oembed_cache: dict[str, tuple[str | None, str | None]] = {}
        self._tasks: set[asyncio.Task[Any]] = set()
        self._error: m.PlaybackError | None = None
        self._resume_from: float | None = None
        self._home_paused = False  # Home paused the video: it waits behind the launcher
        self._home_timer: asyncio.Task[None] | None = None
        self.app_open_timeout_s = 20.0  # E13-S10: no window of the app after this long = "did not open"
        self.app_poll_s = 0.5
        self.app_quick_exit_s = 5.0  # an app process that fails this soon after starting did not open either
        self._app_started: dict[str, float] = {}
        self.scrubber = Scrubber(hub, self)
        self.app_player = AppPlayer(hub, self.on_app_changed)  # the YouTube app's video (E13-S12)
        self._page_key: tuple[int, int, str] | None = None  # the page video on screen, for one log line per change
        self._style_file = self._resume_file.with_name("subtitle_style.json")
        self._look = self._load_style()  # how subtitles look, for both players; the delay is per video
        self._mpv_delay = 0.0
        self._style_pushed: tuple[int, int, str] | None = None
        self._went_fullscreen = False  # the hub put the browser in full screen (and so takes it out again)
        if hub.page_bridge is not None:
            hub.page_bridge.on_change = self.on_page_changed
        hub.backends.player.subscribe(self._on_player_event)
        hub.backends.process.subscribe(self._on_process_exit)

    # ------------------------------------------------------------------ helpers
    @property
    def cfg(self) -> Any:
        return self.hub.config.bundle.config.playback

    def _spawn(self, coro: Any) -> None:
        t = asyncio.create_task(coro)
        self._tasks.add(t)
        t.add_done_callback(self._tasks.discard)

    def _options(self, item: QueueItem, *, start: float | None = None, other_protocol: bool = False) -> PlayerOptions:
        """mpv.conf picks the YouTube client (pi/mpv/mpv.conf.block). ``other_protocol`` flips ``prefer_hls`` for the last retry.

        The last retry used to hand the choice of client back to yt-dlp. Its default client (``tv_samsung``) gives stream URLs that
        only become valid about 3 s after extraction (yt-dlp's ``available_at``); mpv 0.40 opens them at once and gets 403, so
        that retry nearly always failed (ADR-020, measured 2026-12-19).
        """
        sb = item.sponsorblock if item.sponsorblock is not None else self.cfg.sponsorblock.enabled
        prefer_hls = self.cfg.prefer_hls != other_protocol
        return PlayerOptions(
            ytdl_format=build_ytdl_format(self.cfg.max_height, self.cfg.codec_preference, self._tv_height, prefer_hls=prefer_hls),
            ytdl_path=self._ytdlp_path,
            start=item.start if start is None else start,
            script_opts=sponsorblock_script_opts(sb, self.cfg.sponsorblock.categories),
        )

    def _state(self, status: m.PlaybackStatus) -> m.PlaybackState:
        s = self._s
        cur = s.items[s.index] if s.items and s.index < len(s.items) else None
        return m.PlaybackState(
            status=status,
            item=cur.to_model() if cur else None,
            position=s.position if cur else None,
            duration=None if s.live else s.duration,
            paused=s.paused,
            speed=s.speed,
            live=s.live,
            queue=[i.to_model() for i in s.items[s.index + 1 :]],
            error=self._error if status == "error" else None,
            resume_from=self._resume_from,
            player="mpv",
            tracks=s.tracks if cur else None,
            subtitle_style=style_for(s.tracks, self._look, self._mpv_delay) if cur else None,
        )

    def _status(self) -> m.PlaybackStatus:
        s = self._s
        if self._error is not None:
            return "error"
        if not s.items:
            return "idle"
        if not s.loaded or s.buffering:
            return "loading"
        return "paused" if s.paused else "playing"

    def _publish(self, *, droppable: bool = False) -> None:
        state = self._current_state()
        self._note_page_video(state.player == "page")
        self.hub.state.set_playback(state, droppable=droppable)

    # ------------------------------------------------ the page video (E13-S11) and an app's (E13-S12)
    @property
    def page(self) -> PageVideo | None:
        return self.hub.page_bridge.video if self.hub.page_bridge is not None else None

    def _active(self) -> str:
        cfg = self.hub.config.bundle.config.browser
        app = self.app_player.video
        return active_player(
            self.page, self.hub.state.state.foreground.app_id, cfg.browsers[cfg.default].app_id, app.app_id if app else None
        )

    def _page_active(self) -> bool:
        return self._active() == "page"

    def _current_state(self) -> m.PlaybackState:
        """One ``state.playback``, three players: the app's video while the app is in front, the page video while the browser is,
        else mpv."""
        active = self._active()
        if active == "app" and self.app_player.video is not None:
            return app_state(self.app_player.video)
        if active == "page" and self.page is not None:
            return page_state(self.page, self._look)
        return self._state(self._status())

    def _note_page_video(self, on_screen: bool) -> None:
        v = self.page
        key = (v.tab, v.frame, v.origin) if on_screen and v is not None else None
        if key != self._page_key:
            self._page_key = key
            if v is not None and key is not None:  # the host only: never the page URL or its title
                log.info("page_video", extra={"origin": host_of(v.origin) or v.origin, "adapter": v.adapter or "-"})

    def on_page_changed(self) -> None:
        """The bridge reports: publish when what the phones see changed (a moved position alone may be dropped)."""
        if self.page is None:
            self.scrubber.page_gone()
        self._push_style()
        old = self.hub.state.state.playback
        state = self._current_state()
        if state == old or (state.player != "page" and old.player != "page"):
            return
        self._publish(droppable=state.model_copy(update={"position": old.position}) == old)

    def on_app_changed(self) -> None:
        """The app's media session was read and differs: publish (a moved position alone may be dropped)."""
        if self.app_player.video is None:
            self.scrubber.app_gone()
        old = self.hub.state.state.playback
        state = self._current_state()
        if state == old or (state.player != "app" and old.player != "app"):
            return
        self._publish(droppable=state.model_copy(update={"position": old.position}) == old)

    def on_foreground_changed(self) -> None:
        self.app_player.wake()
        old = self.hub.state.state.playback
        state = self._current_state()
        if state != old and (state.player != "mpv" or old.player in ("page", "app")):
            self._publish()

    # ------------------------------------------------------- subtitle settings
    def _load_style(self) -> m.SubtitleStyle:
        try:
            return m.SubtitleStyle.model_validate_json(self._style_file.read_text(encoding="utf-8")).model_copy(update={"delay": 0.0})
        except (OSError, ValueError):
            return m.SubtitleStyle()

    def _save_style(self, style: m.SubtitleStyle) -> None:
        self._look = style.model_copy(update={"delay": 0.0})
        with contextlib.suppress(OSError):
            self._style_file.parent.mkdir(parents=True, exist_ok=True)
            self._style_file.write_text(self._look.model_dump_json(), encoding="utf-8")

    def _push_style(self) -> None:
        """A video in a page that does not have the remembered look yet (a new page, frame or episode) gets it. Once per video."""
        video, bridge = self.page, self.hub.page_bridge
        if video is None or bridge is None or video.tracks is None or not video.tracks.subtitles:
            self._style_pushed = None
            return
        applied = video.subtitle_style or m.SubtitleStyle()
        key = (video.tab, video.frame, video.origin)
        if same_look(applied, self._look):
            self._style_pushed = None  # it has it; a source that loses it (the next episode) is told again
        elif self._style_pushed != key:
            self._style_pushed = key
            self._spawn(self._send_style(self._look.model_copy(update={"delay": applied.delay})))

    async def _send_style(self, style: m.SubtitleStyle) -> None:
        assert self.hub.page_bridge is not None
        try:
            await self.hub.page_bridge.command("subtitle_style", style.model_dump(mode="json"))
        except m.ApiError as exc:
            log.debug("subtitle settings not applied: %s", exc.message)

    async def _style_mpv(self, style: m.SubtitleStyle) -> None:
        for name, value in mpv_style(style):
            try:
                await self.hub.backends.player.command("set_property", name, value)
            except Exception as exc:  # an older mpv without this property keeps its own look
                log.debug("mpv did not take %s: %s", name, exc)

    # ------------------------------------------------------------- full screen
    async def _browser_fullscreen(self, on: bool) -> None:
        """The video covers the browser window (the extension); the window covers the TV (F11, as the owner would press it)."""
        cfg = self.hub.config.bundle.config.browser
        app_id = cfg.browsers[cfg.default].app_id
        window = next((w for w in await self.hub.backends.windows.list() if w.app_id == app_id), None)
        if window is not None and window.focused and window.fullscreen != on:
            await self.hub.backends.input.key(resolve_key("f11"), "tap")
        self._went_fullscreen = on

    async def _pause_page(self) -> None:
        """One player at a time: mpv is about to play, so a playing page video is paused first (best effort)."""
        video = self.page
        if video is None or video.status != "playing" or self.hub.page_bridge is None:
            return
        try:
            await self.hub.page_bridge.command("pause", timeout=0.3)
        except m.ApiError as exc:
            log.debug("could not pause the page video: %s", exc.message)

    async def _pause_mpv(self) -> None:
        if self.hub.backends.player.running and self._s.items and not self._s.paused:
            await self.hub.backends.player.command("set_property", "pause", True)

    async def _control_page(self, ctx: CommandContext, a: m.PlaybackArgs) -> None:
        if self.scrubber.active:
            await self.scrubber.finish(cancel=False)
        try:
            await self._page_op(a)
        except m.ApiError as err:
            if ctx.session and err.details and err.details.get("reason") == "blocked_by_browser":
                self.hub.sessions.tell(ctx.session, "toast", m.Toast(level="warn", message=err.message).model_dump(mode="json"))
            raise

    async def _page_op(self, a: m.PlaybackArgs) -> None:
        bridge, video = self.hub.page_bridge, self.page
        assert bridge is not None and video is not None
        number = a.number()
        op = a.op
        if op == "toggle":
            op = "pause" if video.status == "playing" else "play"
        if op in ("play", "pause", "stop"):
            if op == "play":
                await self._pause_mpv()
            await bridge.command(op)
            if op == "stop" and self._went_fullscreen:
                await self._browser_fullscreen(False)
        elif op == "seek":
            if a.value is not None and number is None:
                raise m.ApiError("invalid_args", "seek needs seconds")
            await bridge.command("seek", number if number is not None else float(self.cfg.seek_step_s))
        elif op == "seek_to":
            if number is None:
                raise m.ApiError("invalid_args", "seek_to needs a position in seconds")
            await bridge.command("seek_to", max(0.0, number))
        elif op == "speed":
            if number is None:
                raise m.ApiError("invalid_args", "speed needs a number between 0.25 and 3.0")
            await bridge.command("speed", clamp_speed(number))
        elif op in ("previous", "speed_step"):
            raise m.ApiError("not_implemented", "Not for a video in a web page")
        elif op == "next":
            try:
                await bridge.command("next")
            except m.ApiError as err:
                if err.details and err.details.get("reason") == "unsupported":
                    raise m.ApiError("not_implemented", "This page has no next episode to go to") from err
                raise
        elif op in ("subtitles", "audio_track"):
            kind: m.TrackKind = "subtitles" if op == "subtitles" else "audio"
            items = tracks_of(video.tracks, kind)
            if not items:
                raise m.ApiError("invalid_args", f"This video has no {kind} to choose", details={"reason": "no_tracks"})
            await self._select_page_track(m.SelectTrackValue(kind=kind, id=next_track(items, with_off=kind == "subtitles")))
        elif op == "select_track":
            await self._select_page_track(a.track())
        elif op == "fill":
            if not isinstance(a.value, bool):
                raise m.ApiError("invalid_args", "fill needs true or false")
            await bridge.command("fill", a.value)
            await self._browser_fullscreen(a.value)
            await self._toast(f"Full screen {'on' if a.value else 'off'}", ms=2000)
        elif op == "subtitle_style":
            if not tracks_of(video.tracks, "subtitles"):
                raise m.ApiError("invalid_args", "This video has no subtitles", details={"reason": "no_tracks"})
            value = a.style()
            delay = video.subtitle_style.delay if video.subtitle_style else 0.0
            before = self._look
            style = merge_style(before.model_copy(update={"delay": delay}), value)
            # Saved first: the page reports the new look right after its answer, and must not be told the old one again.
            self._save_style(style)
            self._style_pushed = (video.tab, video.frame, video.origin)
            try:
                await bridge.command("subtitle_style", style.model_dump(mode="json"))
            except m.ApiError:
                self._save_style(before)
                raise
            self._publish()
            await self._toast(style_label(value), ms=2000)

    async def _select_page_track(self, value: m.SelectTrackValue) -> None:
        bridge, video = self.hub.page_bridge, self.page
        assert bridge is not None and video is not None
        track = check_selection(video.tracks, value)
        await bridge.command("select_track", {"kind": value.kind, "id": value.id})
        await self._toast(track_label(value.kind, track), ms=2000)

    # ------------------------------------------------------------- play command
    async def play(self, ctx: CommandContext, req: m.PlayRequest) -> dict[str, Any]:
        cfg = self.cfg
        routed = url_router.route(req.url, self._classifier, cfg.playlist_behavior)
        mode = req.mode or cfg.default_share_mode
        if mode == "app":
            # The app handles playlists itself, so the link keeps its list (ADR-022). No app opens it: play it as "auto" would.
            app_url = url_router.route(req.url, self._classifier, "whole_playlist").normalized
            entry = self._app_for(req, app_url)
            if entry is not None:
                return await self._open_in_app(ctx, req, entry, app_url)
            mode = "auto"
        if mode in ("now", "queue") and not routed.playable:
            raise m.ApiError("unsupported_url", "This link cannot be played; use mode auto or browser")
        if mode == "browser" or (mode == "auto" and not routed.playable):
            await self._open_in_browser(routed.normalized)
            return m.PlayResponse(result="opened_in_browser", normalized_url=routed.normalized).model_dump(mode="json")

        item = QueueItem(
            id="q_" + secrets.token_hex(4), url=routed.normalized, source=req.source, start=req.start if req.start is not None else routed.start,
            sponsorblock=req.sponsorblock,
        )  # fmt: skip
        who = ctx.principal.name
        await self._pause_page()  # one player at a time
        await self._wake_tv()
        running = self.hub.backends.player.running
        if self.hub.apps_service is not None:
            await self.hub.apps_service.pause_link_apps()  # one player at a time (ADR-022)
        if mode == "queue" and running and self._s.items:
            self._s.items.append(item)
            await self.hub.backends.player.enqueue(item.url)
            self._publish()
            self._spawn(self._fill_metadata(item))
            await self._toast(f"Queued from {who}")
            return m.PlayResponse(result="queued", item_id=item.id, normalized_url=item.url).model_dump(mode="json")

        # play now (replace) — or start fresh
        was_home_paused = self._home_paused
        self._reset_session()
        self._s.items = [item]
        self._publish()  # status: loading, immediately
        await self._show_loading("Loading…")
        self._resume_from = self._load_resume(item.url) if item.start is None else None
        if running:
            await self.hub.backends.player.command("loadfile", item.url, "replace")
            if was_home_paused:
                await self._bring_back()  # new content replaces what Home paused: it must play, in front
        else:
            await self.hub.backends.player.start(item.url, self._options(item))
        self._spawn(self._fill_metadata(item))
        await self._toast(f"Received from {who}")
        return m.PlayResponse(result="starting", item_id=item.id, normalized_url=item.url).model_dump(mode="json")

    # ------------------------------------------------------------ apps (E13-S10, ADR-022)
    def _link_apps(self) -> list[Any]:
        return self.hub.apps_service.link_apps() if self.hub.apps_service is not None else []

    def _app_for(self, req: m.PlayRequest, url: str) -> Any | None:
        """The app that opens ``url``: the one named in the request (checked), else the first match in apps.yaml; None = none does."""
        process = self.hub.backends.process
        if req.app is None:
            return url_router.matching_app(url, self._link_apps(), process.available)
        entry = next((a for a in self.hub.config.bundle.apps if a.id == req.app), None)
        if entry is None or entry.hidden or not entry.url_args:
            raise m.ApiError("invalid_args", f"'{req.app}' is not an app that opens links")
        if not entry.opens(url):
            raise m.ApiError("invalid_args", f"'{req.app}' does not open this link")
        if not (entry.command and process.available(entry.command[0])):
            raise m.ApiError("invalid_args", f"'{req.app}' is not installed")
        return entry

    async def play_options(self, text: str) -> m.PlayOptions:
        """The choices a phone offers for a link, in the order to show them (ADR-022): an app that opens it comes first."""
        routed = url_router.route(text, self._classifier, "whole_playlist")
        options: list[m.PlayOption] = []
        entry = self._app_for(m.PlayRequest(url=text), routed.normalized)
        if entry is not None:
            options.append(m.PlayOption(mode="app", app=entry.id, title=entry.title))
        options += [m.PlayOption(mode="now"), m.PlayOption(mode="queue"), m.PlayOption(mode="browser")]
        return m.PlayOptions(normalized_url=routed.normalized, kind=routed.kind, options=options)

    async def _open_in_app(self, ctx: CommandContext, req: m.PlayRequest, entry: Any, url: str) -> dict[str, Any]:
        apps = self.hub.apps_service
        assert apps is not None
        url = url_router.with_start(url, req.start)
        await self._pause_page()
        await self._wake_tv()
        if self.hub.backends.player.running:
            # Like Home with home_behavior "pause": the place is kept, and the phone's Play brings mpv back (and silences the app).
            await self.hub.backends.player.command("set_property", "pause", True)
            self._home_paused = True
            self._arm_home_timer()
        argv, name = apps.open_link_argv(entry, url)
        await self._show_loading(f"Opening in {entry.title}…")
        self._app_started[name] = time.monotonic()
        await self.hub.backends.process.spawn(argv, None, name)
        self.app_player.expect_fresh(entry)  # what it loads now has a position of its own (E13-S12)
        self._spawn(self._watch_app_open(entry))
        log.info("play_app", extra={"app": entry.id, "host": urlsplit(url).netloc, "by": ctx.principal.name})
        return m.PlayResponse(result="opened_in_app", normalized_url=url, app=entry.id).model_dump(mode="json")

    async def _watch_app_open(self, entry: Any) -> None:
        """FR-PLAY-11 for apps: the loading text goes away when the app's window is in front; if none appears, say so."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self.app_open_timeout_s
        while loop.time() < deadline:
            try:
                if await self.hub.backends.windows.focused_app_id() == entry.app_id:
                    await self._hide_loading()
                    return
            except Exception as exc:
                log.debug("foreground check failed: %s", exc)
            await asyncio.sleep(self.app_poll_s)
        await self._app_failed(entry, "did not open")

    def _on_process_exit(self, ev: Any) -> None:
        started = self._app_started.pop(ev.name, None)
        if started is None or ev.code in (0, None) or time.monotonic() - started > self.app_quick_exit_s:
            return
        entry = next((a for a in self._link_apps() if ev.name == f"app:{a.id}" or ev.name.startswith(f"app:{a.id}:link:")), None)
        if entry is not None:
            self._spawn(self._app_failed(entry, "failed to start"))

    async def _app_failed(self, entry: Any, what: str) -> None:
        log.warning("app handoff failed", extra={"app": entry.id, "what": what})
        await self._hide_loading()
        await self._toast(f"{entry.title} {what}", "error")
        self.hub.bus.publish("toast", m.Toast(level="error", message=f"{entry.title} {what}"))

    async def _show_loading(self, text: str) -> None:
        """The overlay has no timeout for this text, so it is taken down again when the first frame arrives."""
        self._loading_shown = True
        try:
            await self.hub.backends.overlay.loading(text)
        except Exception:
            log.debug("overlay unavailable for loading text")

    async def _hide_loading(self) -> None:
        if self._loading_shown:
            self._loading_shown = False
            try:
                await self.hub.backends.overlay.clear()
            except Exception:
                log.debug("overlay unavailable to clear")

    async def _toast(self, text: str, level: ToastLevel = "info", ms: int = 3000) -> None:
        self._loading_shown = False  # a toast replaces the text and hides itself
        try:
            await self.hub.backends.overlay.toast(text, level, ms)
        except Exception:
            log.debug("overlay unavailable for toast")

    async def _open_in_browser(self, url: str) -> None:
        name = self.hub.config.bundle.config.browser.default
        await self.hub.backends.process.spawn([*browser_argv(self.hub, name), url], None, f"browser:{name}")

    async def _wake_tv(self) -> None:
        """E04-S10: wake the TV and make the Pi the active source when needed; never block playback."""
        if not self.hub.config.bundle.config.tv.wake_on_play:
            return
        cec = self.hub.backends.cec
        try:
            if not cec.available:
                log.debug("CEC unavailable; not waking the TV")
                return
            if await cec.power_status() != "on":
                await cec.wake()
            if not await cec.active_source():
                await cec.make_active_source()
        except Exception as exc:
            log.debug("wake on play failed: %s", exc)

    def _reset_session(self) -> None:
        self._disarm_home_timer()
        self._s = _Session()
        self._error = None
        self._resume_from = None
        self._last_position_pub = -1e9

    # --------------------------------------------------------------- metadata
    async def _fill_metadata(self, item: QueueItem) -> None:
        if "youtube.com" not in item.url and "youtu.be" not in item.url:
            return
        title, thumb = self._oembed_cache.get(item.url, (None, None))
        if item.url not in self._oembed_cache:
            try:
                async with self._http_factory() as c:
                    r = await c.get("https://www.youtube.com/oembed", params={"url": item.url, "format": "json"})
                if r.status_code == 200:
                    data = r.json()
                    title, thumb = data.get("title"), data.get("thumbnail_url")
            except (httpx.HTTPError, ValueError):
                log.debug("oembed lookup failed")
            self._oembed_cache[item.url] = (title, thumb)
        if (title or thumb) and item in self._s.items:
            item.title = title or item.title
            item.thumbnail = thumb or item.thumbnail
            self._publish()

    # ------------------------------------------------------------ player events
    def _on_player_event(self, ev: PlayerEvent) -> None:
        s = self._s
        if isinstance(ev, PropertyChanged):
            self._on_property(ev.name, ev.value)
        elif isinstance(ev, PlayerLog):
            text = ev.text.lower()
            if "http error 403" in text or "http error 410" in text:  # ffmpeg: the googlevideo URL was refused or has expired
                s.stream_error = ev.text
            if ev.prefix.startswith("ytdl") and (ev.level in ("error", "fatal") or any(k in text for k in _EXTRACTION_MARKERS)):
                s.extraction_error = ev.text
        elif isinstance(ev, PlayerEnded):
            self._spawn(self._on_ended(ev))

    def _on_property(self, name: str, value: Any) -> None:
        s = self._s
        if not s.items:
            return
        cur = s.items[s.index] if s.index < len(s.items) else None
        if name == "time-pos":
            if value is None:
                return
            first = not s.loaded
            if first:
                s.loaded = True
                s.live = s.duration is None
                self._spawn(self._hide_loading())
                self._mpv_delay = 0.0  # a delay belongs to one video
                if not same_look(self._look, m.SubtitleStyle()):
                    self._spawn(self._style_mpv(self._look))
                if self.hub.audio_service is not None:
                    self._spawn(self.hub.audio_service.apply_delay())
            s.position = float(value)
            now = self.hub.clock.monotonic()
            if first or now - self._last_position_pub >= POSITION_INTERVAL_S:
                self._last_position_pub = now
                self._publish(droppable=not first)
        elif name == "duration":
            s.duration = float(value) if value is not None else None
            if s.duration is not None and s.live:
                # YouTube's separate audio+video streams report the duration after the first position: not live after all.
                s.live = False
                self._publish()
        elif name == "pause":
            s.paused = bool(value)
            self._publish()
        elif name == "speed":
            s.speed = float(value)
            self._publish()
        elif name == "paused-for-cache":
            s.buffering = bool(value)
            self._publish()
        elif name == "track-list":
            tracks = mpv_tracks(value)
            if tracks != s.tracks:
                s.tracks = tracks
                self._publish()
        elif name in ("sid", "aid"):
            self._spawn(self._refresh_tracks())
        elif name == "media-title":
            if cur is not None and value and not cur.title:
                cur.title = str(value)
                self._publish()
        elif name == "playlist-pos" and isinstance(value, int) and 0 <= value < len(s.items) and value != s.index:
            s.index = value
            s.position, s.duration, s.loaded, s.live = None, None, False, False
            s.tracks = None
            s.stream_error = None  # a skipped HLS segment of the previous item says nothing about this one
            self._publish()

    async def _refresh_tracks(self) -> None:
        """A switched subtitle or audio track: read the list again for the check mark."""
        try:
            value = await self.hub.backends.player.get("track-list")
        except Exception as exc:
            log.debug("track list not read: %s", exc)
            return
        self._on_property("track-list", value)

    def _cut_short(self, ev: PlayerEnded) -> bool:
        """With HLS, FFmpeg skips segments that answer 403 (as after the stream URLs expire) and mpv then ends normally (exit 0)
        at the last good position. Measured on the Pi 2026-12-19: a 3:33 video refused from 0:21 on ended "eof" at 0:21."""
        s = self._s
        return (
            ev.reason == "eof" and s.stream_error is not None and not s.live and s.duration is not None and s.position is not None
            and s.duration - s.position > CUT_SHORT_S
        )  # fmt: skip

    async def _on_ended(self, ev: PlayerEnded) -> None:
        s = self._s
        failed = ev.reason == "error" or s.extraction_error is not None or self._cut_short(ev)
        if failed and s.items and ev.reason != "stopped":
            await self._handle_failure(ev)
            return
        self._save_resume()
        self.scrubber.player_gone()
        log.info("playback ended", extra={"reason": ev.reason})
        self._reset_session()
        self._publish()

    async def _handle_failure(self, ev: PlayerEnded) -> None:
        s = self._s
        item = s.items[s.index] if s.index < len(s.items) else s.items[0]
        detail = s.stream_error or s.extraction_error or ev.error or "playback failed"
        now = self.hub.clock.monotonic()
        if s.stream_error is not None and s.stream_retries < STREAM_RETRIES:
            # Not yt-dlp's fault, so no update: YouTube hands out stream URLs that answer 403 for part of the extractions
            # (2026-12-19: about 1 in 6 direct visionos streams). Ask again, and resume where it was; the last time with the other
            # kind of stream (HLS or direct), in case the trouble is with that kind.
            s.stream_retries += 1
            resume_at = s.position if s.loaded and s.position and not s.live else None
            log.warning("stream refused; extracting again", extra={"detail": detail[:160], "attempt": s.stream_retries})
            s.stream_error = s.extraction_error = None
            s.loaded = False
            self._publish()
            await self._show_loading("Loading…")
            try:
                await self.hub.backends.player.start(
                    item.url, self._options(item, start=resume_at, other_protocol=s.stream_retries >= STREAM_RETRIES)
                )
                return
            except Exception as exc:
                detail = f"restart failed: {exc}"
        can_update = self._update_argv is not None and (self._last_update is None or now - self._last_update >= UPDATE_MIN_INTERVAL_S)
        if not s.retried and can_update and s.stream_error is None:
            s.retried = True
            self._last_update = now
            log.warning("extraction failed; updating yt-dlp and retrying once", extra={"detail": detail})
            await self._show_loading("Updating yt-dlp…")
            assert self._update_argv is not None
            await self.hub.backends.process.run(self._update_argv, timeout=180)
            s.extraction_error = None
            s.loaded = False
            self._publish()
            await self._show_loading("Loading…")  # the update text must not stay on the TV while the video starts
            try:
                await self.hub.backends.player.start(item.url, self._options(item))
                return
            except Exception as exc:
                detail = f"restart failed: {exc}"
        message = "Could not play this video"
        log.error("playback failed", extra={"detail": detail})
        self._error = m.PlaybackError(code="extraction_failed", message=f"{message} ({detail[:120]})")
        self._publish()
        await self.hub.backends.overlay.toast(message, "error", 5000)
        self.hub.bus.publish("toast", m.Toast(level="error", message=message))
        # keep the item visible with status=error; a new play resets the session
        s.items, s.index = [item], 0

    # ------------------------------------------------------------------ resume
    def _load_resume(self, url: str) -> float | None:
        try:
            return float(json.loads(self._resume_file.read_text()).get(url)) or None
        except (OSError, ValueError, TypeError):
            return None

    def _save_resume(self) -> None:
        s = self._s
        if not s.items or s.position is None or s.duration is None or s.live:
            return
        url = s.items[min(s.index, len(s.items) - 1)].url
        try:
            data = json.loads(self._resume_file.read_text()) if self._resume_file.exists() else {}
        except (OSError, ValueError):
            data = {}
        if s.position > RESUME_MIN_S and s.duration - s.position > RESUME_MIN_S:
            data[url] = round(s.position, 1)
        else:
            data.pop(url, None)
        with contextlib.suppress(OSError):
            self._resume_file.parent.mkdir(parents=True, exist_ok=True)
            self._resume_file.write_text(json.dumps(data))
            os.chmod(self._resume_file, 0o600)

    # ---------------------------------------------------------------- controls
    def _require_running(self) -> None:
        if not self.hub.backends.player.running:
            raise m.ApiError("not_found", "Nothing is playing")

    async def _control_app(self, a: m.PlaybackArgs) -> None:
        """The YouTube app in front (E13-S12, ADR-024): its media session, and its own shortcuts for what that cannot do."""
        if self.scrubber.active:
            await self.scrubber.finish(cancel=False)
        video = self.app_player.video
        assert video is not None
        media, bus, info = self.hub.backends.media, video.bus_name, video.info
        op = a.op
        if op == "toggle":
            op = "pause" if info.status == "Playing" else "play"
        needs = {"seek": "seek", "seek_to": "seek", "next": "next", "previous": "previous", "subtitles": "subtitles", "speed_step": "speed_step"}
        if op in needs and needs[op] not in video.controls:
            raise m.ApiError("not_implemented", "This video cannot do that")
        if op == "play":
            await self._pause_mpv()  # one player at a time
            await self._pause_page()
            done = await media.play(bus)
        elif op in ("pause", "stop"):  # stop never closes the app
            done = await media.pause(bus)
        elif op in ("seek", "seek_to"):
            number = a.number()
            if op == "seek_to" and number is None:
                raise m.ApiError("invalid_args", "seek_to needs a position in seconds")
            if a.value is not None and number is None:
                raise m.ApiError("invalid_args", "seek needs seconds")
            assert info.length is not None and info.track_id is not None  # "seek" is in controls
            if op == "seek":
                # Not the session's ``Seek``: VacuumTube's answers success, does not move, and pauses the video (Pi, 2026-12-30).
                if info.position is None:
                    raise m.ApiError("not_implemented", "This video cannot do that")
                number = info.position + (number if number is not None else float(self.cfg.seek_step_s))
            assert number is not None
            done = await media.set_position(bus, info.track_id, max(0.0, min(number, info.length - 1.0)))
        elif op == "next":
            done = await media.next(bus)
        elif op == "previous":
            done = await media.previous(bus)
        elif op in ("subtitles", "speed_step"):
            await self._app_key(video.app, op, a.value)
            done = True
        else:
            raise m.ApiError("not_implemented", "The YouTube app cannot be told that from here")
        if not done:
            raise m.ApiError("unavailable", "The video in the app has gone away", details={"reason": "gone"})
        await self.app_player.refresh()

    async def _app_key(self, app: str, op: str, value: Any) -> None:
        """A shortcut of the app, named by apps.yaml. The phone names an operation, never a key (FR-SEC-06)."""
        entry = next(a for a in self.hub.config.bundle.apps if a.id == app)
        keys = entry.player_keys
        assert keys is not None  # the op is in controls
        if op == "subtitles":
            key = keys.subtitles
        else:
            steps = {"down": keys.speed_down, "up": keys.speed_up, "toggle": keys.speed_toggle}
            if not isinstance(value, str) or value not in steps:
                raise m.ApiError("invalid_args", "speed_step needs down, up or toggle")
            key = steps[value]
        if key is None:
            raise m.ApiError("not_implemented", "apps.yaml names no key for this")
        await self.hub.backends.input.key(resolve_key(key), "tap")

    async def control(self, ctx: CommandContext, a: m.PlaybackArgs) -> dict[str, Any]:
        p = self.hub.backends.player
        shown = self.hub.state.state.playback.player  # what the phones were told before this command
        fresh = a.op != "scrub" or a.scrub().phase == "begin"  # a scrub stays on the video it began with: no look per move
        if fresh and self.hub.windows_service is not None and (self.page is not None or self._link_apps()):
            await self.hub.windows_service.poll_once()  # which player is on screen; nobody may be polling the foreground
            await self.app_player.refresh(force=True)
        if a.op == "scrub":
            await self._scrub(ctx, a.scrub())
            return {}
        if self._page_active():
            await self._control_page(ctx, a)
            return {}
        if self._active() == "app":
            await self._control_app(a)
            return {}
        app_in_front = self.app_player.front() is not None
        if app_in_front and (a.op in ("previous", "speed_step") or (shown == "app" and a.op != "toggle")):
            raise m.ApiError("unavailable", "No video is open in the YouTube app", details={"reason": "gone"})
        if a.op in ("previous", "speed_step"):
            raise m.ApiError("not_implemented", "Only for a video in the YouTube app")
        if a.op == "fill":
            raise m.ApiError("invalid_args", "Fill works only with a video in a web page")
        if a.op == "stop":
            if p.running:
                await p.stop()
            return {}
        if a.op == "toggle" and self.hub.apps_service is not None and await self.hub.apps_service.link_app_in_front():
            # The YouTube app is in front (an mpv video, if there is one, waits paused behind it): the toggle controls what is on screen.
            await self.hub.backends.input.key(resolve_key("playpause"), "tap")
            return {}
        self._require_running()
        if self.scrubber.active:
            await self.scrubber.finish(cancel=False)  # any other playback command settles a scrub first
        v = a.value
        resuming = self._home_paused and a.op in ("toggle", "play")
        if a.op in ("toggle", "play") and self._s.paused:
            await self._pause_page()
        if a.op == "toggle":
            await p.command("cycle", "pause")
        elif a.op == "play":
            await p.command("set_property", "pause", False)
        elif a.op == "pause":
            await p.command("set_property", "pause", True)
        elif a.op in ("seek", "seek_to"):
            if a.op == "seek_to" and not isinstance(v, (int, float)):
                raise m.ApiError("invalid_args", "seek_to needs a position in seconds")
            if v is not None and not isinstance(v, (int, float)):
                raise m.ApiError("invalid_args", "seek needs seconds")
            if a.op == "seek_to":
                await p.command("seek", float(v), "absolute")  # type: ignore[arg-type]
            else:
                await p.command("seek", float(v) if v is not None else float(self.cfg.seek_step_s), "relative")
        elif a.op == "speed":
            if not isinstance(v, (int, float)):
                raise m.ApiError("invalid_args", "speed needs a number between 0.25 and 3.0")
            await p.command("set_property", "speed", clamp_speed(float(v)))
        elif a.op == "next":
            await p.command("playlist-next")
        elif a.op == "subtitle_style":
            if self._s.tracks is None or not self._s.tracks.subtitles:
                raise m.ApiError("invalid_args", "This video has no subtitles", details={"reason": "no_tracks"})
            change = a.style()
            style = merge_style(self._look.model_copy(update={"delay": self._mpv_delay}), change)
            await self._style_mpv(style)
            self._mpv_delay = style.delay
            self._save_style(style)
            self._publish()
            await self._toast(style_label(change), ms=2000)
        elif a.op == "subtitles":
            await p.command("cycle", "sub")
        elif a.op == "audio_track":
            await p.command("cycle", "audio")
        elif a.op == "select_track":
            value = a.track()
            track = check_selection(self._s.tracks, value)  # mpv has no quality list: that kind answers no_tracks
            prop = "sid" if value.kind == "subtitles" else "aid"
            await p.command("set_property", prop, int(value.id) if value.id is not None else "no")
            await self._show_text(track_label(value.kind, track))
        if a.op in ("toggle", "play", "pause", "seek", "seek_to") and not resuming:
            await self._osd(a.op, v)
        if resuming:
            await self._bring_back()
            await self._osd(a.op, v)
        return {}

    async def _scrub(self, ctx: CommandContext, value: m.ScrubValue) -> None:
        active = self._active()
        on = PageTarget(self.hub) if active == "page" else AppTarget(self.hub, self.app_player) if active == "app" else None
        if on is None and not (value.phase != "begin" and self.scrubber.active):
            self._require_running()
        await self.scrubber.handle(ctx.session, value, on)

    async def _show_text(self, text: str) -> None:
        try:
            await self.hub.backends.player.command("show-text", text, 2000)
        except Exception as exc:
            log.debug("OSD not shown: %s", exc)

    async def _osd(self, op: str, value: Any) -> None:
        """Show on the TV what the phone just did to the video: Paused / Playing or the jump, and the time (mpv expands the properties)."""
        where = "${time-pos} / ${duration}"
        if op == "seek":
            step = float(value) if isinstance(value, (int, float)) else float(self.cfg.seek_step_s)
            text = f"{'+' if step >= 0 else '-'}{abs(int(step))} s\n{where}"
        elif op == "seek_to":
            text = where
        else:
            text = f"${{?pause==yes:Paused}}${{?pause==no:Playing}}\n{where}"
        try:
            await self.hub.backends.player.command(
                "expand-properties", "show-text", text, 1500
            )  # over IPC, mpv expands ${...} only with this prefix
        except Exception as exc:
            log.debug("OSD not shown: %s", exc)

    async def queue(self, _ctx: CommandContext, a: m.QueueArgs) -> dict[str, Any]:
        s = self._s
        p = self.hub.backends.player
        if a.op != "list":
            self._require_running()
        if a.op == "remove":
            idx = self._index_of(a.item_id)
            if idx == s.index:
                raise m.ApiError("invalid_args", "Cannot remove the item that is playing; use playback stop/next")
            await p.command("playlist-remove", idx)
            del s.items[idx]
            if idx < s.index:
                s.index -= 1
        elif a.op == "clear":
            await p.command("playlist-clear")
            s.items = s.items[s.index : s.index + 1]
            s.index = 0
        elif a.op == "move":
            src = self._index_of(a.item_id)
            if a.index is None or not (s.index < a.index <= len(s.items)) or src == s.index:
                raise m.ApiError("invalid_args", "index must point into the upcoming queue")
            await p.command("playlist-move", src, a.index)
            item = s.items.pop(src)
            s.items.insert(a.index if a.index < src else a.index - 1, item)
        if a.op != "list":
            self._publish()
        return {"queue": [i.model_dump(mode="json") for i in self._state(self._status()).queue]}

    def _index_of(self, item_id: str | None) -> int:
        for i, it in enumerate(self._s.items):
            if it.id == item_id:
                return i
        raise m.ApiError("not_found", f"No queue item {item_id!r}")

    # ------------------------------------------------------------------- home
    async def on_home(self) -> None:
        """What Home does to playing media (E06 calls this): ``stop`` ends it, ``pause`` keeps the place, ``background`` leaves it.

        With ``pause``, video pauses and waits behind the launcher (the phone's play button, or sending new media, brings it
        back); after ``home_pause_timeout_min`` it is stopped for good so it does not hold memory for ever. Music and other
        audio-only media keep playing: sound without a picture is not confusing, and there is nothing to look at.
        """
        behavior = self.cfg.home_behavior
        if behavior != "background":
            await self._pause_page()
        player = self.hub.backends.player
        if not player.running:
            return
        if behavior == "stop":
            await player.stop()
        elif behavior == "pause" and await self._has_video():
            await player.command("set_property", "pause", True)
            self._home_paused = True
            self._arm_home_timer()

    async def _has_video(self) -> bool:
        """A selected video track that is not just cover art. When mpv cannot say, assume it is a video."""
        try:
            tracks = await self.hub.backends.player.get("track-list")
        except Exception:
            return True
        if not isinstance(tracks, list):
            return True
        return any(isinstance(t, dict) and t.get("type") == "video" and t.get("selected") and not t.get("albumart") for t in tracks)

    def _home_timeout_s(self) -> float:
        return float(self.cfg.home_pause_timeout_min) * 60.0

    def _arm_home_timer(self) -> None:
        self._disarm_home_timer(keep_flag=True)
        if self._home_timeout_s() > 0:
            self._home_timer = asyncio.create_task(self._stop_after_home_pause(), name="home-pause-timeout")

    def _disarm_home_timer(self, *, keep_flag: bool = False) -> None:
        if not keep_flag:
            self._home_paused = False
        timer, self._home_timer = self._home_timer, None
        if timer is not None and timer is not asyncio.current_task():
            timer.cancel()

    async def _stop_after_home_pause(self) -> None:
        await asyncio.sleep(self._home_timeout_s())
        if self._home_paused and self.hub.backends.player.running:
            log.info("stopping video paused by Home", extra={"minutes": self.cfg.home_pause_timeout_min})
            await self.hub.backends.player.stop()

    async def _bring_back(self) -> None:
        """Playback continues after Home paused it: unpause if needed, and put the player window in front again."""
        self._disarm_home_timer()
        await self._pause_page()
        if self.hub.apps_service is not None:
            await self.hub.apps_service.pause_link_apps()  # one player at a time (ADR-022)
        await self.hub.backends.player.command("set_property", "pause", False)
        try:
            await self.hub.backends.windows.focus("mpv")
        except Exception as exc:
            log.debug("could not focus the player: %s", exc)


def sponsorblock_script_opts(enabled: bool, categories: list[str]) -> dict[str, str]:
    """Options for the SponsorBlock mpv script chosen in E04-S11 (names verified on device; see ADR-002)."""
    return {"sponsorblock_minimal-enabled": "yes" if enabled else "no", "sponsorblock_minimal-categories": ",".join(categories)}


def register(hub: HubContext, **kwargs: Any) -> PlaybackService:
    svc = PlaybackService(hub, **kwargs)
    hub.commands.register("play", m.PlayRequest, svc.play)
    hub.commands.register("playback", m.PlaybackArgs, svc.control)
    hub.commands.register("queue", m.QueueArgs, svc.queue)
    hub.playback = svc

    async def closed(session: Any) -> None:
        await svc.scrubber.session_closed(session.id)

    hub.hooks.session_closed.append(closed)
    return svc
