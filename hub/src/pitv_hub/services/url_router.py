"""Extract, normalize and classify shared URLs (architecture.md §5.1, E04-S04)."""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal
from urllib.parse import parse_qsl, unquote_plus, urlencode, urlsplit, urlunsplit

from ..api.models import ApiError

if TYPE_CHECKING:
    from ..config import AppEntry

UrlClass = Literal["media", "ytdlp", "browser"]

_URL_RE = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)
_TRAILING = ".,;:!?)]}>'\""
_MEDIA_EXT = (".mp4", ".webm", ".mkv", ".m3u8", ".mp3", ".m4a", ".mov", ".ogg", ".opus", ".flac")
_YT_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtu.be",
    "www.youtu.be",
    "youtube-nocookie.com",
    "www.youtube-nocookie.com",
}
_STRIP_PARAMS = {"si", "feature", "pp", "fbclid", "gclid", "igshid"}

# Hosts yt-dlp is known to handle; used when yt_dlp cannot be imported in-process.
_KNOWN_HOSTS = (
    "youtube.com", "youtu.be", "vimeo.com", "dailymotion.com", "twitch.tv", "soundcloud.com", "bandcamp.com", "nebula.tv", "rumble.com",
    "odysee.com", "bilibili.com", "tiktok.com", "twitter.com", "x.com", "facebook.com", "instagram.com", "reddit.com", "streamable.com",
    "arte.tv", "ted.com", "ok.ru", "vk.com", "peertube.tv", "mixcloud.com", "archive.org", "bbc.co.uk", "ccc.de", "media.ccc.de", "svtplay.se",
)  # fmt: skip


@dataclass(frozen=True)
class RoutedUrl:
    original: str
    normalized: str
    kind: UrlClass
    is_playlist: bool = False
    start: float | None = None

    @property
    def playable(self) -> bool:
        return self.kind != "browser"


Classifier = Callable[[str], bool]


def extract_url(text: str) -> str:
    m = _URL_RE.search(text)
    if not m:
        raise ApiError("unsupported_url", "No http(s) URL found")
    url = m.group(0).rstrip(_TRAILING)
    # drop an unbalanced trailing ")" only when stripped above; keep balanced parentheses in paths
    if not urlsplit(url).netloc:
        raise ApiError("unsupported_url", "No http(s) URL found")
    return url


def parse_time(value: str) -> float | None:
    """``90``, ``90s``, ``1m30s``, ``1h2m3s`` -> seconds."""
    if value.isdigit():
        return float(value)
    m = re.fullmatch(r"(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?", value)
    if not m or not any(m.groups()):
        return None
    h, mi, s = (int(g) if g else 0 for g in m.groups())
    return float(h * 3600 + mi * 60 + s)


def _host(netloc: str) -> str:
    return netloc.rsplit("@", maxsplit=1)[-1].split(":", maxsplit=1)[0].lower()


def known_host_classifier(url: str) -> bool:
    host = _host(urlsplit(url).netloc)
    return any(host == h or host.endswith("." + h) for h in _KNOWN_HOSTS)


def ytdlp_classifier() -> Classifier:
    """Prefer yt-dlp's own extractors (in-process, no network) when importable; else the host table."""
    try:
        from yt_dlp.extractor import gen_extractor_classes
    except ImportError:
        return known_host_classifier
    extractors = [e for e in gen_extractor_classes() if e.IE_NAME != "generic"]

    def classify(url: str) -> bool:
        return any(e.suitable(url) for e in extractors)

    return classify


def _tracking(name: str) -> bool:
    return name in _STRIP_PARAMS or name.startswith("utm_")


def normalize(url: str, playlist_behavior: Literal["video_only", "whole_playlist"] = "video_only") -> tuple[str, bool, float | None]:
    """Returns (normalized url, is_playlist, start seconds)."""
    parts = urlsplit(url)
    host = _host(parts.netloc)
    path = parts.path
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if not _tracking(k)]
    # What stays of the query stays as it was written: re-encoding turned `?autoplay` into `?autoplay=`, and `%20` into `+`.
    kept = "&".join(p for p in parts.query.split("&") if p and not _tracking(unquote_plus(p.partition("=")[0])))
    start: float | None = None
    is_playlist = False

    if host in _YT_HOSTS:
        q = dict(query)
        vid: str | None = None
        if host.endswith("youtu.be"):
            vid = path.strip("/").split("/")[0] or None
        elif path.startswith(("/shorts/", "/live/", "/embed/", "/v/")):
            vid = path.split("/")[2] if len(path.split("/")) > 2 else None
        elif path == "/watch":
            vid = q.get("v")
        new_host = "music.youtube.com" if host == "music.youtube.com" else "www.youtube.com"
        t = q.get("t") or q.get("start")
        if t:
            start = parse_time(t)
        if vid:
            out: list[tuple[str, str]] = [("v", vid)]
            if t:
                out.append(("t", t))
            lst = q.get("list")
            if lst and playlist_behavior == "whole_playlist":
                out.append(("list", lst))
                is_playlist = True
            return urlunsplit(("https", new_host, "/watch", urlencode(out), "")), is_playlist, start
        if path == "/playlist" and q.get("list"):
            return urlunsplit(("https", new_host, "/playlist", urlencode([("list", q["list"])]), "")), True, None
        return urlunsplit(("https", new_host, path, kept, "")), False, start
    return urlunsplit((parts.scheme.lower(), parts.netloc, path, kept, "")), False, None


def classify(url: str, classifier: Classifier) -> UrlClass:
    path = urlsplit(url).path.lower()
    if path.endswith(_MEDIA_EXT):
        return "media"
    return "ytdlp" if classifier(url) else "browser"


def route(
    text: str, classifier: Classifier = known_host_classifier, playlist_behavior: Literal["video_only", "whole_playlist"] = "video_only"
) -> RoutedUrl:
    original = extract_url(text)
    normalized, is_playlist, start = normalize(original, playlist_behavior)
    return RoutedUrl(original, normalized, classify(normalized, classifier), is_playlist, start)


def matching_app(url: str, apps: Sequence[AppEntry], available: Callable[[str], bool]) -> AppEntry | None:
    """The first app (in apps.yaml order) that opens this normalized link: visible, installed, and listing a matching prefix (ADR-022)."""
    for app in apps:
        if app.hidden or app.kind != "command" or not app.command or not app.opens(url):
            continue
        if available(app.command[0]):
            return app
    return None


def with_start(url: str, start: float | None) -> str:
    """Add ``t=<seconds>`` for a start position when the link has none (the YouTube TV app honours it, E13-S10 spike)."""
    if start is None or start <= 0:
        return url
    parts = urlsplit(url)
    query = parse_qsl(parts.query, keep_blank_values=True)
    if any(k in ("t", "start") for k, _ in query):
        return url
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode([*query, ("t", str(int(start)))]), parts.fragment))
