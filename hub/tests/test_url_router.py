from __future__ import annotations

import pytest

from pitv_hub.api.models import ApiError
from pitv_hub.formats import build_ytdl_format
from pitv_hub.services.url_router import RoutedUrl, normalize, parse_time, route

YT = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"

# (input text, playlist_behavior, normalized, kind)
CASES: list[tuple[str, str, str, str]] = [
    ("https://www.youtube.com/watch?v=dQw4w9WgXcQ", "video_only", YT, "ytdlp"),
    ("https://youtu.be/dQw4w9WgXcQ", "video_only", YT, "ytdlp"),
    ("https://youtu.be/dQw4w9WgXcQ?si=abcdef", "video_only", YT, "ytdlp"),
    ("https://youtu.be/dQw4w9WgXcQ?t=90", "video_only", YT + "&t=90", "ytdlp"),
    ("https://youtu.be/dQw4w9WgXcQ?si=x&t=1m30s", "video_only", YT + "&t=1m30s", "ytdlp"),
    ("https://m.youtube.com/watch?v=dQw4w9WgXcQ", "video_only", YT, "ytdlp"),
    ("https://youtube.com/watch?v=dQw4w9WgXcQ&feature=share&pp=abc", "video_only", YT, "ytdlp"),
    ("https://www.youtube.com/watch?v=dQw4w9WgXcQ&utm_source=x&utm_medium=y", "video_only", YT, "ytdlp"),
    ("https://www.youtube.com/shorts/dQw4w9WgXcQ", "video_only", YT, "ytdlp"),
    ("https://youtube.com/shorts/dQw4w9WgXcQ?si=zz", "video_only", YT, "ytdlp"),
    ("https://www.youtube.com/live/dQw4w9WgXcQ?si=zz", "video_only", YT, "ytdlp"),
    ("https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=PL123&index=4", "video_only", YT, "ytdlp"),
    ("https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=PL123&index=4", "whole_playlist", YT + "&list=PL123", "ytdlp"),
    ("https://www.youtube.com/playlist?list=PL123&si=q", "video_only", "https://www.youtube.com/playlist?list=PL123", "ytdlp"),
    ("https://music.youtube.com/watch?v=abc123XYZ_-&si=q", "video_only", "https://music.youtube.com/watch?v=abc123XYZ_-", "ytdlp"),
    ("https://vimeo.com/76979871", "video_only", "https://vimeo.com/76979871", "ytdlp"),
    ("https://www.twitch.tv/somechannel", "video_only", "https://www.twitch.tv/somechannel", "ytdlp"),
    ("https://soundcloud.com/artist/track?utm_source=x", "video_only", "https://soundcloud.com/artist/track", "ytdlp"),
    ("https://example.com/video.mp4", "video_only", "https://example.com/video.mp4", "media"),
    ("https://example.com/path/stream.m3u8?token=abc", "video_only", "https://example.com/path/stream.m3u8?token=abc", "media"),
    ("https://cdn.example.org/a/b/clip.WEBM", "video_only", "https://cdn.example.org/a/b/clip.WEBM", "media"),
    ("https://example.com/song.mp3", "video_only", "https://example.com/song.mp3", "media"),
    ("https://example.com/song.m4a", "video_only", "https://example.com/song.m4a", "media"),
    ("https://example.com/movie.mkv", "video_only", "https://example.com/movie.mkv", "media"),
    ("Check this out: https://youtu.be/dQw4w9WgXcQ it's great", "video_only", YT, "ytdlp"),
    ("https://youtu.be/dQw4w9WgXcQ.", "video_only", YT, "ytdlp"),
    ("(see https://youtu.be/dQw4w9WgXcQ)", "video_only", YT, "ytdlp"),
    ("Look!\nhttps://vimeo.com/76979871\nand more https://example.com", "video_only", "https://vimeo.com/76979871", "ytdlp"),
    ("https://en.wikipedia.org/wiki/Raspberry_Pi", "video_only", "https://en.wikipedia.org/wiki/Raspberry_Pi", "browser"),
    ("https://www.nytimes.com/2026/01/01/article.html?utm_campaign=z&id=7", "video_only", "https://www.nytimes.com/2026/01/01/article.html?id=7", "browser"),
    ("http://example.com/page", "video_only", "http://example.com/page", "browser"),
    ("HTTPS://YOUTU.BE/dQw4w9WgXcQ", "video_only", YT, "ytdlp"),
]  # fmt: skip


@pytest.mark.parametrize(("text", "behavior", "normalized", "kind"), CASES)
def test_route(text: str, behavior: str, normalized: str, kind: str) -> None:
    r = route(text, playlist_behavior=behavior)  # type: ignore[arg-type]
    assert isinstance(r, RoutedUrl)
    assert r.normalized == normalized
    assert r.kind == kind


def test_fixture_list_has_at_least_30_urls() -> None:
    assert len(CASES) >= 30


@pytest.mark.parametrize("garbage", ["", "hello world", "ftp://example.com/x", "youtu.be/dQw4w9WgXcQ", "http://", "javascript:alert(1)"])
def test_garbage_is_unsupported_url(garbage: str) -> None:
    with pytest.raises(ApiError) as e:
        route(garbage)
    assert e.value.code == "unsupported_url"
    assert e.value.status == 422


def test_start_time_is_extracted() -> None:
    assert route("https://youtu.be/dQw4w9WgXcQ?t=90").start == 90
    assert route("https://youtu.be/dQw4w9WgXcQ?t=1m30s").start == 90
    assert route("https://youtu.be/dQw4w9WgXcQ").start is None


def test_playlist_flag() -> None:
    assert route("https://www.youtube.com/playlist?list=PL1").is_playlist
    assert route("https://www.youtube.com/watch?v=a&list=PL1", playlist_behavior="whole_playlist").is_playlist
    assert not route("https://www.youtube.com/watch?v=a&list=PL1").is_playlist


@pytest.mark.parametrize(
    ("raw", "secs"), [("90", 90.0), ("90s", 90.0), ("1m30s", 90.0), ("1h2m3s", 3723.0), ("2m", 120.0), ("abc", None), ("", None)]
)
def test_parse_time(raw: str, secs: float | None) -> None:
    assert parse_time(raw) == secs


def test_custom_classifier_decides_ytdlp_vs_browser() -> None:
    assert route("https://weird.example/watch/1", classifier=lambda _u: True).kind == "ytdlp"
    assert route("https://vimeo.com/1", classifier=lambda _u: False).kind == "browser"


# ------------------------------------------------------------------ format builder

H = "[height<=1080]"


HLS = "[protocol^=m3u8]"


def test_default_format_matches_the_architecture_string() -> None:
    f = build_ytdl_format(1080, ["avc1", "vp9", "av01"])
    assert f.startswith(
        f"bv*{H}[vcodec^=avc1]{HLS}+ba{HLS}/bv*{H}[vcodec^=avc1]+ba[acodec^=mp4a]/bv*{H}[vcodec~='^vp0?9']{HLS}+ba{HLS}/bv*{H}[vcodec~='^vp0?9']+ba/"
    )
    assert f.endswith(f"/bv*{H}+ba/b{H}/b")


def test_without_hls_the_format_has_only_direct_streams() -> None:
    """``prefer_hls: false`` (and the hub's last retry) give the string used before ADR-020's HLS change."""
    f = build_ytdl_format(1080, ["avc1", "vp9", "av01"], prefer_hls=False)
    assert f == (f"bv*{H}[vcodec^=avc1]+ba[acodec^=mp4a]/bv*{H}[vcodec~='^vp0?9']+ba/bv*{H}[vcodec^=av01]+ba/bv*{H}+ba/b{H}/b")


def test_hls_is_tried_before_the_direct_stream_of_the_same_codec() -> None:
    """Measured 2026-12-19 on the Pi: a direct YouTube stream read with one open-ended request (mpv 0.40, FFmpeg 7.1) comes at
    about 0.8 MB/s and is sometimes refused; HLS segments arrive at full speed. Codec order still comes first (CPU decode)."""
    clauses = build_ytdl_format(1080, ["vp9", "avc1"]).split("/")
    assert clauses[:4] == [
        f"bv*{H}[vcodec~='^vp0?9']{HLS}+ba{HLS}",
        f"bv*{H}[vcodec~='^vp0?9']+ba",
        f"bv*{H}[vcodec^=avc1]{HLS}+ba{HLS}",
        f"bv*{H}[vcodec^=avc1]+ba[acodec^=mp4a]",
    ]


@pytest.mark.parametrize(
    ("order", "first_tokens"),
    [
        (["avc1", "vp9", "av01"], ["avc1", "vp0?9", "av01"]),
        (["vp9", "avc1", "av01"], ["vp0?9", "avc1", "av01"]),
        (["av01", "vp9", "avc1"], ["av01", "vp0?9", "avc1"]),
        (["vp9"], ["vp0?9"]),
    ],
)
def test_codec_preference_order_is_respected(order: list[str], first_tokens: list[str]) -> None:
    for prefer_hls in (True, False):
        clauses = build_ytdl_format(1080, order, prefer_hls=prefer_hls).split("/")
        codec_clauses = clauses[::2] if prefer_hls else clauses  # with HLS each codec has two clauses
        for clause, token in zip(codec_clauses, first_tokens, strict=False):
            assert token in clause


def test_height_is_capped_by_tv_output_and_config() -> None:
    assert "height<=720" in build_ytdl_format(1080, ["avc1"], tv_height=720)
    assert "height<=1080" in build_ytdl_format(2160, ["avc1"], tv_height=1080)
    assert "height<=2160" in build_ytdl_format(2160, ["avc1"], tv_height=2160)
    assert "height<=1080" in build_ytdl_format(1080, ["avc1"], tv_height=2160)


@pytest.mark.parametrize(
    ("url", "kept"),
    [
        ("https://example.com/p?autoplay", "https://example.com/p?autoplay"),
        ("https://example.com/p?q=a%20b&sig=x%2Fy%3D%3D", "https://example.com/p?q=a%20b&sig=x%2Fy%3D%3D"),
        ("https://example.com/p?b&utm_source=share&c=1&si=abc", "https://example.com/p?b&c=1"),
        ("https://www.youtube.com/results?search_query=a%20b&si=abc", "https://www.youtube.com/results?search_query=a%20b"),
    ],
)
def test_only_tracking_parameters_leave_an_address(url: str, kept: str) -> None:
    """Found on the Pi (E13-S11): `?autoplay` reached the browser as `?autoplay=`, and the page no longer recognised it."""
    assert normalize(url)[0] == kept
