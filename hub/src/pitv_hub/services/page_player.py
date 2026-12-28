"""Pure helpers for the players behind one ``state.playback``: mpv, a video in a web page (E13-S11, ADR-023) and an app's
(E13-S12, ADR-024, whose state is in ``app_player``)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Literal
from urllib.parse import urlsplit

from ..api import models as m
from ..api.bridge import PageVideo

Player = Literal["mpv", "page", "app"]


def active_player(page: PageVideo | None, foreground_app_id: str, browser_app_id: str, app_window: str | None = None) -> Player:
    """The page video is what the phone controls only while the browser that holds it is in front, and an app's video (whose
    window is ``app_window``) only while that app is.

    Otherwise mpv: a video paused behind them is kept and comes back when mpv is in front again.
    """
    if app_window and foreground_app_id == app_window:
        return "app"
    if page is not None and browser_app_id and foreground_app_id == browser_app_id:
        return "page"
    return "mpv"


def host_of(url: str) -> str:
    try:
        return urlsplit(url).hostname or ""
    except ValueError:
        return ""


def page_state(v: PageVideo, style: m.SubtitleStyle | None = None) -> m.PlaybackState:
    paused = v.status in ("paused", "ended")
    status: m.PlaybackStatus = "loading" if v.status == "loading" else "paused" if paused else "playing"
    title = v.media_title or v.top_title or host_of(v.top_url)
    return m.PlaybackState(
        status=status,
        item=m.PlaybackItem(id="page", url=v.top_url, title=title or None, thumbnail=v.artwork, source="browser"),
        position=v.position,
        duration=None if v.live else v.duration,
        paused=paused,
        speed=v.speed,
        live=v.live,
        queue=[],
        player="page",
        tracks=v.tracks,
        page=m.PageInfo(origin=host_of(v.origin) or v.origin, top_host=host_of(v.top_url), fill=v.fill, adapter=v.adapter),
        subtitle_style=style_for(v.tracks, style or m.SubtitleStyle(), v.subtitle_style.delay if v.subtitle_style else 0.0),
    )


def style_for(tracks: m.Tracks | None, look: m.SubtitleStyle, delay: float) -> m.SubtitleStyle | None:
    """The settings shown for a video: the remembered look and this video's delay. None without subtitles."""
    if tracks is None or not tracks.subtitles:
        return None
    return look.model_copy(update={"delay": delay})


def merge_style(current: m.SubtitleStyle, value: m.SubtitleStyleValue) -> m.SubtitleStyle:
    base = m.SubtitleStyle() if value.reset else current
    return base.model_copy(update=value.model_dump(exclude_none=True, exclude={"reset"}))


def same_look(a: m.SubtitleStyle, b: m.SubtitleStyle) -> bool:
    return a.model_copy(update={"delay": 0.0}) == b.model_copy(update={"delay": 0.0})


def style_label(value: m.SubtitleStyleValue) -> str:
    """What the TV shows for a change the phone made."""
    if value.reset:
        return "Subtitle settings reset"
    if value.size is not None:
        return f"Subtitle size {value.size} %"
    if value.lift is not None:
        return f"Subtitle height +{value.lift}" if value.lift else "Subtitle height normal"
    if value.delay is not None:
        return f"Subtitle delay {value.delay:+.1f} s" if value.delay else "Subtitle delay off"
    if value.background is not None:
        return f"Subtitle background {value.background}"
    return "Yellow subtitles" if value.yellow else "Subtitle color default"


def mpv_style(s: m.SubtitleStyle) -> list[tuple[str, Any]]:
    """The mpv properties for these settings. A text line is about 5 % of the picture height."""
    return [
        ("sub-scale", s.size / 100),
        ("sub-pos", 100 - 5 * s.lift),
        ("sub-color", "#FFFF00" if s.yellow else "#FFFFFF"),
        ("sub-border-style", "background-box" if s.background == "on" else "outline-and-shadow"),
        ("sub-back-color", "#C0000000" if s.background == "on" else "#00000000"),
        ("sub-delay", s.delay),
    ]


def mpv_tracks(track_list: Any) -> m.Tracks | None:
    """mpv's ``track-list`` as menus. mpv has no quality switch. None when mpv did not say."""
    if not isinstance(track_list, list):
        return None
    out: dict[str, list[m.Track]] = {"sub": [], "audio": []}
    for t in track_list:
        if not isinstance(t, dict) or t.get("type") not in out or not isinstance(t.get("id"), int):
            continue
        label = str(t.get("title") or t.get("lang") or f"#{t['id']}")
        lang = str(t["lang"]) if t.get("lang") else None
        out[t["type"]].append(m.Track(id=str(t["id"]), label=label[: m.TRACK_LABEL_MAX], lang=lang, selected=bool(t.get("selected"))))
    return m.Tracks(subtitles=out["sub"][: m.TRACKS_MAX], audio=out["audio"][: m.TRACKS_MAX])


def tracks_of(tracks: m.Tracks | None, kind: m.TrackKind) -> list[m.Track] | None:
    return getattr(tracks, kind) if tracks is not None else None


def check_selection(tracks: m.Tracks | None, value: m.SelectTrackValue) -> m.Track | None:
    """The track the value names (None = subtitles off), or ``invalid_args`` with ``details.reason``."""
    items = tracks_of(tracks, value.kind)
    if items is None:
        raise m.ApiError("invalid_args", f"This video has no {value.kind} to choose", details={"reason": "no_tracks"})
    if value.id is None:
        if value.kind != "subtitles":
            raise m.ApiError("invalid_args", "Only subtitles can be turned off", details={"reason": "unknown_track"})
        return None
    found = next((t for t in items if t.id == value.id), None)
    if found is None:
        raise m.ApiError("invalid_args", "No such track", details={"reason": "unknown_track"})
    return found


def next_track(items: Sequence[m.Track], *, with_off: bool) -> str | None:
    """The id after the selected one, for the cycle ops. Subtitles cycle through Off too."""
    ids: list[str | None] = [t.id for t in items]
    if with_off:
        ids.append(None)
    current = next((t.id for t in items if t.selected), None)
    at = ids.index(current) if current in ids else -1
    return ids[(at + 1) % len(ids)]


MENU_NAMES: dict[m.TrackKind, str] = {
    "subtitles": "Subtitles",
    "audio": "Audio",
    "quality": "Quality",
    "season": "Season",
    "episode": "Episode",
}


def track_label(kind: m.TrackKind, track: m.Track | None) -> str:
    """What the TV shows for a change the phone made."""
    return f"{MENU_NAMES[kind]}: {track.label}" if track else f"{MENU_NAMES[kind]} off"
