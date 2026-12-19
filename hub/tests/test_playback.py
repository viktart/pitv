"""Playback service against the fake player (E04-S04…S12)."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest

from pitv_hub.api.models import ApiError
from pitv_hub.backends.fake import FakePlayer
from tests.conftest import Live

YT = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
YT2 = "https://www.youtube.com/watch?v=aaaaaaaaaaa"


@pytest.fixture
async def rig(live: Live) -> tuple[Live, str]:
    player = live.hub.backends.player
    assert isinstance(player, FakePlayer)
    player.start_delay_s = 0.05
    player.tick_s = 0.02
    live.hub.playback._http_factory = _no_http  # type: ignore[union-attr]  # no network in tests
    _, token = await live.pair()
    return live, token


def _no_http() -> Any:
    import httpx

    return httpx.AsyncClient(transport=httpx.MockTransport(lambda _r: httpx.Response(404)))


async def _wait(cond: Any, timeout: float = 3.0) -> None:
    end = asyncio.get_running_loop().time() + timeout
    while not cond():
        assert asyncio.get_running_loop().time() < end, "condition not reached"
        await asyncio.sleep(0.01)


def _pb(live: Live) -> Any:
    return live.hub.state.snapshot().playback


async def _cmd(live: Live, name: str, **args: Any) -> dict[str, Any]:
    from pitv_hub.api.auth import ADMIN_PRINCIPAL
    from pitv_hub.api.commands import CommandContext

    return await live.hub.commands.dispatch(name, args, CommandContext(hub=live.hub, principal=ADMIN_PRINCIPAL))


async def _play(live: Live, token: str, url: str, **kw: Any) -> dict[str, Any]:
    async with live.client(token) as c:
        r = await c.post("/api/v1/play", json={"url": url, **kw})
    assert r.status_code == 202, r.text
    body: dict[str, Any] = r.json()
    return body


async def test_play_goes_loading_then_playing_and_normalizes(rig: tuple[Live, str]) -> None:
    live, token = rig
    body = await _play(live, token, "https://youtu.be/dQw4w9WgXcQ?si=zzz")
    assert body["result"] == "starting"
    assert body["normalized_url"] == YT
    assert _pb(live).status == "loading"
    await _wait(lambda: _pb(live).status == "playing")
    assert _pb(live).item.url == YT
    assert _pb(live).duration == 120.0
    opts = live.hub.backends.player.last_options  # type: ignore[attr-defined]
    assert opts is not None and "avc1" in (opts.ytdl_format or "")


async def test_pause_seek_speed_controls(rig: tuple[Live, str]) -> None:
    live, token = rig
    await _play(live, token, YT)
    await _wait(lambda: _pb(live).status == "playing")
    await _cmd(live, "playback", op="pause")
    await _wait(lambda: _pb(live).status == "paused")
    await _cmd(live, "playback", op="play")
    await _wait(lambda: _pb(live).status == "playing")
    await _cmd(live, "playback", op="speed", value=99)
    await _wait(lambda: _pb(live).speed == 3.0)  # clamped
    with pytest.raises(ApiError) as e:
        await _cmd(live, "playback", op="speed", value="x")
    assert e.value.code == "invalid_args"
    await _cmd(live, "playback", op="seek_to", value=50)
    live.hub.clock.advance(2)  # position updates are throttled to 1 Hz on the hub clock
    await _wait(lambda: (_pb(live).position or 0) >= 50)


async def test_controls_without_playback_are_not_found(rig: tuple[Live, str]) -> None:
    live, _ = rig
    with pytest.raises(ApiError) as e:
        await _cmd(live, "playback", op="pause")
    assert e.value.code == "not_found"


async def test_queue_add_move_remove_and_auto_advance(rig: tuple[Live, str]) -> None:
    live, token = rig
    player = live.hub.backends.player
    assert isinstance(player, FakePlayer)
    player.duration_s = 0.3
    await _play(live, token, YT)
    r = await _play(live, token, YT2, mode="queue")
    assert r["result"] == "queued"
    third = await _play(live, token, "https://vimeo.com/76979871", mode="queue")
    assert [i.url for i in _pb(live).queue] == [YT2, "https://vimeo.com/76979871"]
    await _cmd(live, "queue", op="move", item_id=third["item_id"], index=1)
    assert _pb(live).queue[0].url == "https://vimeo.com/76979871"
    await _cmd(live, "queue", op="remove", item_id=third["item_id"])
    assert len(_pb(live).queue) == 1
    await _wait(lambda: _pb(live).item is not None and _pb(live).item.url == YT2)
    assert _pb(live).queue == []
    await _wait(lambda: _pb(live).status == "idle", timeout=5)


async def test_stop_returns_to_idle(rig: tuple[Live, str]) -> None:
    live, token = rig
    await _play(live, token, YT)
    await _wait(lambda: _pb(live).status == "playing")
    await _cmd(live, "playback", op="stop")
    await _wait(lambda: _pb(live).status == "idle")
    assert _pb(live).item is None


async def test_non_media_link_opens_browser_in_auto_mode(rig: tuple[Live, str]) -> None:
    live, token = rig
    body = await _play(live, token, "https://en.wikipedia.org/wiki/Raspberry_Pi")
    assert body["result"] == "opened_in_browser"
    assert _pb(live).status == "idle"


async def test_forced_now_mode_on_non_media_is_unsupported(rig: tuple[Live, str]) -> None:
    live, token = rig
    async with live.client(token) as c:
        r = await c.post("/api/v1/play", json={"url": "https://en.wikipedia.org/wiki/X", "mode": "now"})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "unsupported_url"


async def test_crash_reports_idle_and_hub_survives(rig: tuple[Live, str]) -> None:
    live, token = rig
    await _play(live, token, YT)
    await _wait(lambda: _pb(live).status == "playing")
    live.hub.backends.player.crash()  # type: ignore[attr-defined]
    await _wait(lambda: _pb(live).status == "idle")
    async with live.client(token) as c:
        assert (await c.get("/api/v1/info")).status_code == 200


async def test_extraction_failure_updates_ytdlp_once_then_errors(rig: tuple[Live, str]) -> None:
    live, token = rig
    svc = live.hub.playback
    assert svc is not None
    svc._update_argv = ["yt-dlp-update"]
    from pitv_hub.backends.base import PlayerEnded, PlayerLog

    await _play(live, token, YT)
    await _wait(lambda: _pb(live).status == "playing")
    svc._on_player_event(PlayerLog("error", "ytdl_hook", "ERROR: Unable to extract"))
    svc._on_player_event(PlayerEnded("error", "mpv exited with status 2"))
    await _wait(lambda: any(c[0] == "run" for c in live.hub.backends.process.calls))  # type: ignore[attr-defined]
    runs = [c for c in live.hub.backends.process.calls if c[0] == "run"]  # type: ignore[attr-defined]
    assert list(runs[0][1][0]) == ["yt-dlp-update"]
    # second failure: no further update within the throttle window, ends in error
    await _wait(lambda: _pb(live).status in ("loading", "playing"))
    svc._on_player_event(PlayerLog("error", "ytdl_hook", "ERROR: Unable to extract"))
    svc._on_player_event(PlayerEnded("error", "mpv exited with status 2"))
    await _wait(lambda: _pb(live).status == "error")
    assert len([c for c in live.hub.backends.process.calls if c[0] == "run"]) == 1  # type: ignore[attr-defined]
    assert _pb(live).error is not None


def _starts(live: Live) -> list[Any]:
    return [c for c in live.hub.backends.player.calls if c[0] == "start"]  # type: ignore[attr-defined]


async def test_refused_stream_extracts_again_without_updating_ytdlp(rig: tuple[Live, str]) -> None:
    """Found on the Pi (2026-12-19): YouTube answers 403 for the stream URLs of part of the extractions. That is not yt-dlp being
    out of date: it used to show "Updating yt-dlp…" and fail. Now the hub extracts again (the last time with the other kind of
    stream, HLS or direct) and only then reports the error. The update is never run for it."""
    live, token = rig
    svc = live.hub.playback
    assert svc is not None
    svc._update_argv = ["yt-dlp-update"]
    from pitv_hub.backends.base import PlayerEnded, PlayerLog

    await _play(live, token, YT)
    await _wait(lambda: _pb(live).status == "playing")
    assert len(_starts(live)) == 1
    for attempt in (2, 3):
        svc._on_player_event(PlayerLog("error", "ffmpeg", "https: HTTP error 403 Forbidden"))
        svc._on_player_event(PlayerEnded("error", "mpv exited with status 2"))
        await _wait(lambda attempt=attempt: len(_starts(live)) == attempt)
        await _wait(lambda: _pb(live).status == "playing")
    first, again, last = (call[1][1] for call in _starts(live))
    assert again.ytdl_format == first.ytdl_format and again.extra_args == ()  # the same again: most fresh extractions work
    assert "m3u8" in first.ytdl_format and "m3u8" not in last.ytdl_format  # last try: the direct stream instead of HLS
    # ...and still mpv.conf's YouTube client. yt-dlp's own default (tv_samsung) gives URLs that are refused for the first ~3 s
    # (available_at), which mpv 0.40 does not wait for, so that retry used to fail nearly every time.
    assert "--ytdl-raw-options=" not in last.extra_args
    svc._on_player_event(PlayerLog("error", "ffmpeg", "https: HTTP error 403 Forbidden"))
    svc._on_player_event(PlayerEnded("error", "mpv exited with status 2"))
    await _wait(lambda: _pb(live).status == "error")
    assert len(_starts(live)) == 3
    assert not [c for c in live.hub.backends.process.calls if c[0] == "run"]  # type: ignore[attr-defined]
    assert "403" in _pb(live).error.message


async def test_refused_stream_in_the_middle_resumes_where_it_was(rig: tuple[Live, str]) -> None:
    live, token = rig
    svc = live.hub.playback
    assert svc is not None
    from pitv_hub.backends.base import PlayerEnded, PlayerLog

    await _play(live, token, YT)
    await _wait(lambda: _pb(live).status == "playing")
    svc._on_property("duration", 600.0)
    svc._on_property("time-pos", 123.0)
    svc._on_player_event(PlayerLog("error", "ffmpeg", "https: HTTP error 403 Forbidden"))
    svc._on_player_event(PlayerEnded("error", "mpv exited with status 2"))
    await _wait(lambda: len(_starts(live)) == 2)
    assert _starts(live)[1][1][1].start == 123.0


async def test_hls_cut_short_by_refused_segments_extracts_again_and_resumes(rig: tuple[Live, str]) -> None:
    """Found on the Pi (2026-12-19): with HLS, FFmpeg skips segments that answer 403 (as after the URLs expire) and mpv then
    exits normally at the last good position, so the video just stopped at 0:21 of 3:33. That now counts as a refused stream."""
    live, token = rig
    svc = live.hub.playback
    assert svc is not None
    from pitv_hub.backends.base import PlayerEnded, PlayerLog

    await _play(live, token, YT)
    await _wait(lambda: _pb(live).status == "playing")
    svc._on_property("duration", 213.0)
    svc._on_property("time-pos", 20.3)
    svc._on_player_event(PlayerLog("warn", "ffmpeg", "https: HTTP error 403 Forbidden"))
    svc._on_player_event(PlayerLog("warn", "ffmpeg/demuxer", "hls: Failed to open segment 4 of playlist 0"))
    svc._on_player_event(PlayerEnded("eof"))
    await _wait(lambda: len(_starts(live)) == 2)
    assert _starts(live)[1][1][1].start == 20.3


async def test_video_played_to_the_end_ends_normally_despite_a_skipped_segment(rig: tuple[Live, str]) -> None:
    live, token = rig
    svc = live.hub.playback
    assert svc is not None
    from pitv_hub.backends.base import PlayerEnded, PlayerLog

    await _play(live, token, YT)
    await _wait(lambda: _pb(live).status == "playing")
    svc._on_property("duration", 213.0)
    svc._on_player_event(PlayerLog("warn", "ffmpeg", "https: HTTP error 403 Forbidden"))  # one segment skipped, early on
    svc._on_property("time-pos", 210.0)
    svc._on_player_event(PlayerEnded("eof"))
    await _wait(lambda: _pb(live).status == "idle")
    assert len(_starts(live)) == 1


async def test_loading_text_is_taken_down_when_the_first_frame_arrives(rig: tuple[Live, str]) -> None:
    """The overlay's loading text has no timeout: after "Updating yt-dlp…" it used to stay on the TV for the whole video."""
    live, token = rig
    svc = live.hub.playback
    assert svc is not None
    svc._update_argv = ["yt-dlp-update"]
    from pitv_hub.backends.base import PlayerEnded, PlayerLog

    overlay = live.hub.backends.overlay
    await _play(live, token, YT)
    await _wait(lambda: _pb(live).status == "playing")
    svc._on_player_event(PlayerLog("error", "ytdl_hook", "ERROR: Unable to extract"))
    svc._on_player_event(PlayerEnded("error", "mpv exited with status 2"))
    await _wait(lambda: len(_starts(live)) == 2)
    await _wait(lambda: _pb(live).status == "playing")
    await _wait(lambda: overlay.calls[-1][0] == "clear")  # type: ignore[attr-defined]
    texts = [c[1][0] for c in overlay.calls if c[0] == "loading"]  # type: ignore[attr-defined]
    assert texts[-2:] == ["Updating yt-dlp…", "Loading…"]  # the update text is replaced before the video starts


async def test_duration_arriving_after_the_first_position_clears_live(rig: tuple[Live, str]) -> None:
    """Found on the Pi: mpv reported `duration` after the first `time-pos`, so every YouTube video stayed 'live'."""
    live, _ = rig
    await _cmd(live, "play", url=YT)
    svc = live.hub.playback
    assert svc is not None
    await _wait(lambda: bool(svc._s.items))
    svc._s.loaded, svc._s.duration, svc._s.live = False, None, False
    svc._on_property("time-pos", 1.0)
    assert svc._s.live is True
    svc._on_property("duration", 600.0)
    assert svc._s.live is False and svc._s.duration == 600.0
