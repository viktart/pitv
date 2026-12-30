"""E13-S12: the YouTube app's video as a third player: its media session, its shortcuts and its picture (ADR-024)."""

from __future__ import annotations

import asyncio
import logging
import os
import types
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from pitv_hub.api import models as m
from pitv_hub.api.auth import ADMIN_PRINCIPAL
from pitv_hub.api.commands import CommandContext
from pitv_hub.app import HubContext
from pitv_hub.backends import mpris
from pitv_hub.backends.base import RunResult
from pitv_hub.backends.fake import FakeInput, FakeMedia, FakeOverlay, FakePlayer, FakeProcess, FakeVideo, FakeWindows
from pitv_hub.clock import ManualClock
from pitv_hub.config import AppEntry, default_apps
from pitv_hub.services.playback import PlaybackService

APP_ID = "rocks.shy.VacuumTube"
ART = "file:///tmp/art"
PNG = b"\x89PNG\r\n\x1a\n" + b"picture"
TITLE = "A Secret Title"
OPS_ALL = ["seek", "next", "previous", "subtitles", "speed_step"]


async def cmd(hub: HubContext, name: str, **args: Any) -> dict[str, Any]:
    return await hub.commands.dispatch(name, args, CommandContext(hub=hub, principal=ADMIN_PRINCIPAL, session="s_1"))


async def op(hub: HubContext, name: str, value: Any = None) -> None:
    await cmd(hub, "playback", op=name, value=value)


async def refused(hub: HubContext, name: str, value: Any = None) -> m.ApiError:
    with pytest.raises(m.ApiError) as err:
        await op(hub, name, value)
    return err.value


@pytest.fixture
def media(hub: HubContext) -> FakeMedia:
    assert isinstance(hub.backends.media, FakeMedia)
    return hub.backends.media


@pytest.fixture
def windows(hub: HubContext) -> FakeWindows:
    assert isinstance(hub.backends.windows, FakeWindows)
    return hub.backends.windows


@pytest.fixture
def player(hub: HubContext) -> FakePlayer:
    assert isinstance(hub.backends.player, FakePlayer)
    return hub.backends.player


@pytest.fixture
def keys(hub: HubContext) -> FakeInput:
    assert isinstance(hub.backends.input, FakeInput)
    return hub.backends.input


def playback(hub: HubContext) -> PlaybackService:
    assert hub.playback is not None
    return hub.playback


def shown(hub: HubContext) -> m.PlaybackState:
    return hub.state.state.playback


async def look(hub: HubContext) -> m.PlaybackState:
    """What the follower does on its tick, without waiting for it."""
    assert hub.windows_service is not None
    await hub.windows_service.poll_once()
    await playback(hub).app_player.refresh(force=True)
    return shown(hub)


def open_video(media: FakeMedia, windows: FakeWindows, **kw: Any) -> str:
    bus = media.add("vacuumtube", "Playing")
    media.pictures[ART] = PNG
    media.set_video(bus, FakeVideo(**{"title": TITLE, "artist": "A Channel", "length": 1000.0, "art_url": ART, **kw}))
    windows.open(APP_ID)
    return bus


async def watching(hub: HubContext, media: FakeMedia, windows: FakeWindows, position: float, **kw: Any) -> str:
    """A video the hub saw start, now at ``position``: its numbers can be trusted."""
    bus = open_video(media, windows, **kw)
    await look(hub)
    media.videos[bus].position, media.videos[bus].since = position, media.clock()
    return bus


def pressed(keys: FakeInput) -> list[str]:
    return [args[0] for kind, args in keys.events if kind == "key"]


# ------------------------------------------------------------------ which player


async def test_the_video_of_the_app_in_front_is_what_plays(hub: HubContext, media: FakeMedia, windows: FakeWindows) -> None:
    await watching(hub, media, windows, 12.0)
    state = await look(hub)
    assert state.player == "app" and state.status == "playing" and not state.paused
    assert state.item is not None and (state.item.id, state.item.url, state.item.title, state.item.source) == ("app", "", TITLE, "app")
    assert (state.position, state.duration, state.speed, state.live, state.queue) == (12.0, 1000.0, 1.0, False, [])
    assert state.app_player == m.AppPlayerInfo(app="youtube", artist="A Channel", controls=OPS_ALL)
    assert state.tracks is None and state.page is None and state.subtitle_style is None
    assert state.item.thumbnail is not None and state.item.thumbnail.startswith("/api/v1/artwork/")


async def test_the_position_moves_with_the_video(hub: HubContext, media: FakeMedia, windows: FakeWindows, clock: ManualClock) -> None:
    open_video(media, windows)
    await look(hub)
    clock.advance(5)
    assert (await look(hub)).position == 5.0


async def test_a_web_picture_is_passed_on_and_an_unreadable_one_is_left_out(
    hub: HubContext, media: FakeMedia, windows: FakeWindows
) -> None:
    open_video(media, windows, art_url="https://i.example.com/a.jpg")
    state = await look(hub)
    assert state.item is not None and state.item.thumbnail == "https://i.example.com/a.jpg"
    open_video(media, windows, art_url="file:///tmp/not-written-yet")
    media.found = dict(list(media.found.items())[-1:])
    state = await look(hub)
    assert state.item is not None and state.item.thumbnail is None


@pytest.mark.parametrize("why", ["no title", "stopped", "gone"])
async def test_without_a_video_the_app_is_not_a_player(hub: HubContext, media: FakeMedia, windows: FakeWindows, why: str) -> None:
    bus = media.add("vacuumtube", "Stopped" if why == "stopped" else "Playing")
    if why != "no title":
        media.set_video(bus, FakeVideo())
    if why == "gone":
        media.found.clear()
    windows.open(APP_ID)
    state = await look(hub)
    assert state.player in (None, "mpv") and state.status == "idle"  # None: nothing was published yet


async def test_another_programs_session_is_not_the_apps(hub: HubContext, media: FakeMedia, windows: FakeWindows) -> None:
    media.set_video(media.add("brave", "Playing"), FakeVideo())
    windows.open(APP_ID)
    assert (await look(hub)).player in (None, "mpv")


async def test_an_mpv_video_behind_the_app_comes_back_when_the_app_is_left(
    hub: HubContext, media: FakeMedia, windows: FakeWindows, player: FakePlayer
) -> None:
    await cmd(hub, "play", url="https://example.org/film.mp4", mode="now")
    await player.command("set_property", "pause", True)
    open_video(media, windows)
    assert (await look(hub)).player == "app"
    windows.open("mpv")
    state = await look(hub)
    assert state.player == "mpv" and state.item is not None and state.item.url == "https://example.org/film.mp4"
    await player.stop()


# ------------------------------------------------------------------ control


async def test_play_pause_and_toggle(hub: HubContext, media: FakeMedia, windows: FakeWindows, keys: FakeInput) -> None:
    bus = open_video(media, windows)
    await op(hub, "toggle")
    assert media.found[bus].status == "Paused" and shown(hub).status == "paused"
    await op(hub, "toggle")
    assert media.found[bus].status == "Playing" and shown(hub).status == "playing"
    await op(hub, "pause")
    await op(hub, "play")
    assert media.found[bus].status == "Playing"
    assert not pressed(keys), "the media key is not needed any more"


async def test_stop_pauses_and_never_closes_the_app(hub: HubContext, media: FakeMedia, windows: FakeWindows) -> None:
    bus = open_video(media, windows)
    await op(hub, "stop")
    assert media.found[bus].status == "Paused"
    assert await windows.focused_app_id() == APP_ID and not windows.called("close")


async def test_seek_and_seek_to(hub: HubContext, media: FakeMedia, windows: FakeWindows) -> None:
    bus = await watching(hub, media, windows, 100.0)
    await op(hub, "pause")
    await op(hub, "seek", -10)
    assert media.position(bus) == 90.0 and shown(hub).position == 90.0
    await op(hub, "seek")  # the configured step
    assert media.position(bus) == 100.0
    await op(hub, "seek_to", 500)
    assert media.position(bus) == 500.0
    await op(hub, "seek_to", 99999)
    assert media.position(bus) == 999.0, "just before the end"
    assert (await refused(hub, "seek_to")).code == "invalid_args"


async def test_next_and_previous(hub: HubContext, media: FakeMedia, windows: FakeWindows) -> None:
    open_video(media, windows)
    await op(hub, "next")
    assert shown(hub).item is not None and shown(hub).item.title == "Video 2"  # type: ignore[union-attr]
    await op(hub, "previous")
    assert shown(hub).item.title == "Video 1"  # type: ignore[union-attr]


async def test_subtitles_and_speed_steps_are_the_apps_shortcuts(
    hub: HubContext, media: FakeMedia, windows: FakeWindows, keys: FakeInput
) -> None:
    open_video(media, windows)
    await op(hub, "subtitles")
    for step in ("down", "up", "toggle"):
        await op(hub, "speed_step", step)
    assert pressed(keys) == ["KEY_C", "KEY_A", "KEY_D", "KEY_P"]
    assert shown(hub).speed == 1.0
    for bad in (None, "faster", 2):
        assert (await refused(hub, "speed_step", bad)).code == "invalid_args"


@pytest.mark.parametrize("name", ["speed", "audio_track", "select_track", "subtitle_style", "fill"])
async def test_what_the_app_cannot_be_told(hub: HubContext, media: FakeMedia, windows: FakeWindows, name: str) -> None:
    open_video(media, windows)
    assert (await refused(hub, name, 1.5)).code == "not_implemented"


async def test_a_control_the_video_does_not_offer(hub: HubContext, media: FakeMedia, windows: FakeWindows) -> None:
    open_video(media, windows, can_seek=False, can_go_next=False, can_go_previous=False)
    state = await look(hub)
    assert state.app_player is not None and state.app_player.controls == ["subtitles", "speed_step"]
    for name, value in (("seek", 10), ("seek_to", 10), ("next", None), ("previous", None)):
        assert (await refused(hub, name, value)).code == "not_implemented", name


async def test_no_key_in_apps_yaml_no_control(hub: HubContext, media: FakeMedia, windows: FakeWindows, keys: FakeInput) -> None:
    apps = hub.config.bundle.apps
    i = next(i for i, a in enumerate(apps) if a.id == "youtube")
    apps[i] = apps[i].model_copy(update={"player_keys": None})
    open_video(media, windows)
    state = await look(hub)
    assert state.app_player is not None and state.app_player.controls == ["seek", "next", "previous"]
    assert (await refused(hub, "subtitles")).code == "not_implemented"
    assert (await refused(hub, "speed_step", "up")).code == "not_implemented"
    assert not pressed(keys)


async def test_no_shortcut_goes_out_without_a_video_in_front(
    hub: HubContext, media: FakeMedia, windows: FakeWindows, keys: FakeInput
) -> None:
    open_video(media, windows)
    await look(hub)
    windows.open("pitv-launcher")  # Home
    for name, value in (("subtitles", None), ("speed_step", "up")):
        with pytest.raises(m.ApiError):
            await op(hub, name, value)
    assert not pressed(keys)


async def test_a_session_that_went_away_says_so(hub: HubContext, media: FakeMedia, windows: FakeWindows, keys: FakeInput) -> None:
    open_video(media, windows)
    await look(hub)
    media.found.clear()  # the video ended or was left; the app is still in front
    err = await refused(hub, "seek", 10)
    assert err.code == "unavailable" and err.details == {"reason": "gone"}
    assert shown(hub).player == "mpv"
    for name, value in (("previous", None), ("speed_step", "up")):
        assert (await refused(hub, name, value)).details == {"reason": "gone"}
    assert not pressed(keys)
    await op(hub, "toggle")  # as before E13-S12: the media key
    assert pressed(keys) == ["KEY_PLAYPAUSE"]


async def test_a_command_the_session_does_not_take_says_gone(
    hub: HubContext, media: FakeMedia, windows: FakeWindows, monkeypatch: pytest.MonkeyPatch
) -> None:
    open_video(media, windows)

    async def no(bus_name: str) -> bool:
        return False

    monkeypatch.setattr(media, "next", no)
    err = await refused(hub, "next")
    assert err.code == "unavailable" and err.details == {"reason": "gone"}


@pytest.mark.parametrize("name", ["previous", "speed_step"])
async def test_the_new_ops_are_for_the_app_only(hub: HubContext, player: FakePlayer, keys: FakeInput, name: str) -> None:
    assert (await refused(hub, name, "up")).code == "not_implemented"
    await cmd(hub, "play", url="https://example.org/film.mp4", mode="now")
    assert (await refused(hub, name, "up")).code == "not_implemented"
    assert not pressed(keys)
    await player.stop()


async def test_the_phones_play_pauses_mpv_first(hub: HubContext, media: FakeMedia, windows: FakeWindows, player: FakePlayer) -> None:
    await cmd(hub, "play", url="https://example.org/film.mp4", mode="now")
    bus = open_video(media, windows)
    await op(hub, "pause")
    await op(hub, "play")
    assert player._pause and media.found[bus].status == "Playing"
    await player.stop()


async def test_scrubbing_moves_the_apps_video(
    hub: HubContext, media: FakeMedia, windows: FakeWindows, clock: ManualClock
) -> None:
    bus = await watching(hub, media, windows, 100.0)
    await op(hub, "scrub", {"phase": "begin", "position": 100})
    assert media.found[bus].status == "Paused"
    before = len(windows.called("focused_app_id"))
    await op(hub, "scrub", {"phase": "move", "position": 300})
    assert len(windows.called("focused_app_id")) == before, "a move does not look at the windows again"
    await asyncio.sleep(0.05)
    await op(hub, "scrub", {"phase": "end", "position": 300})
    assert media.position(bus) == 300.0 and media.found[bus].status == "Playing"
    overlay = hub.backends.overlay
    assert isinstance(overlay, FakeOverlay) and any("5:00" in text for text, _ in overlay.toasts)


async def test_a_scrub_is_dropped_when_the_video_goes(hub: HubContext, media: FakeMedia, windows: FakeWindows) -> None:
    open_video(media, windows)
    await op(hub, "scrub", {"phase": "begin", "position": 10})
    media.found.clear()
    await look(hub)
    assert not playback(hub).scrubber.active


# ------------------------------------------------------------------ following


async def test_the_session_is_followed_only_with_a_client_and_the_app_in_front(
    hub: HubContext, media: FakeMedia, windows: FakeWindows, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("pitv_hub.services.app_player.POLL_S", 0.01)
    bus = open_video(media, windows)
    assert hub.windows_service is not None
    await hub.windows_service.poll_once()
    app = playback(hub).app_player
    app.start()
    try:
        await asyncio.sleep(0.05)
        assert not media.called("read"), "no client is connected"
        with_client = hub.bus.subscribe()
        await asyncio.sleep(0.05)
        assert shown(hub).player == "app"
        clock.advance(3)
        await asyncio.sleep(0.05)
        assert shown(hub).position == 3.0, "the position is read again"
        await media.pause(bus)  # paused with the TV's remote
        await asyncio.sleep(0.05)
        assert shown(hub).status == "paused"
        windows.open("pitv-launcher")
        await hub.windows_service.poll_once()
        assert shown(hub).player == "mpv", "at once, not at the next tick"
        await asyncio.sleep(0.05)
        reads = len(media.called("read"))
        await asyncio.sleep(0.05)
        assert len(media.called("read")) == reads, "the app is not in front"
        hub.bus.unsubscribe(with_client)
    finally:
        await app.stop()


async def test_sessions_are_not_listed_on_every_read_while_there_is_none(
    hub: HubContext, media: FakeMedia, windows: FakeWindows, clock: ManualClock
) -> None:
    windows.open(APP_ID)
    assert hub.windows_service is not None
    await hub.windows_service.poll_once()
    app = playback(hub).app_player
    for _ in range(5):
        await app.refresh()
        clock.advance(1)
    assert len(media.called("players")) == 2


async def test_the_log_never_has_the_title_or_the_artists_name(
    hub: HubContext, media: FakeMedia, windows: FakeWindows, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    open_video(media, windows)
    for name, value in (("pause", None), ("seek", 5), ("next", None), ("subtitles", None)):
        await op(hub, name, value)
    logged = "\n".join(f"{r.getMessage()} {r.__dict__}" for r in caplog.records)
    assert "app_video" in logged and TITLE not in logged and "A Channel" not in logged


# ------------------------------------------------------------------ the picture over HTTP


async def test_the_picture_needs_a_token(live: Any) -> None:
    media = live.hub.backends.media
    open_video(media, live.hub.backends.windows)
    state = await look(live.hub)
    assert state.item is not None and state.item.thumbnail is not None
    _, token = await live.pair()
    async with live.client() as anonymous:
        assert (await anonymous.get(state.item.thumbnail)).status_code == 401
    async with live.client(token) as c:
        r = await c.get(state.item.thumbnail)
        assert r.status_code == 200 and r.content == PNG and r.headers["content-type"] == "image/png"
        assert r.headers["x-content-type-options"] == "nosniff"
        assert (await c.get("/api/v1/artwork/" + "0" * 32)).status_code == 404


# ------------------------------------------------------------------ apps.yaml


def entry(**kw: Any) -> AppEntry:
    base: dict[str, Any] = {
        "id": "yt", "title": "YouTube", "command": ["vacuumtube"], "open_urls": ["https://www.youtube.com/watch?"],
        "url_args": ["--deeplink", "{url}"],
    }  # fmt: skip
    return AppEntry(**{**base, **kw})


def test_the_default_youtube_keys() -> None:
    keys = next(a for a in default_apps() if a.id == "youtube").player_keys
    assert keys is not None and (keys.subtitles, keys.speed_down, keys.speed_up, keys.speed_toggle) == ("c", "a", "d", "p")


@pytest.mark.parametrize("keys", [{"subtitles": "ctrl+c"}, {"speed_up": "nonsense"}, {"rewind": "j"}])
def test_bad_player_keys_are_refused(keys: dict[str, str]) -> None:
    with pytest.raises(ValidationError):
        entry(player_keys=keys)


def test_player_keys_are_only_for_apps_that_open_links() -> None:
    with pytest.raises(ValidationError, match="player_keys"):
        AppEntry(id="x", title="X", command=["x"], player_keys={"subtitles": "c"})


# ------------------------------------------------------------------ the real backend


def test_the_sessions_properties_are_read() -> None:
    info = mpris.parse_info(
        {
            "PlaybackStatus": "Playing", "Position": 1_212_985_837, "CanSeek": True, "CanGoNext": True, "CanGoPrevious": False,
            "Rate": 1.0,
            "Metadata": {
                "mpris:length": 3_335_367_708, "mpris:trackid": "/org/chromium/MediaPlayer2/TrackList/TrackAB",
                "mpris:artUrl": "file:///tmp/.org.chromium.Chromium.abc", "xesam:title": "T", "xesam:artist": ["C"], "xesam:album": "",
            },
        }
    )  # fmt: skip
    assert (info.status, info.title, info.artist) == ("Playing", "T", "C")
    assert info.position == pytest.approx(1212.985837) and info.length == pytest.approx(3335.367708)
    assert (info.can_seek, info.can_go_next, info.can_go_previous) == (True, True, False)


def test_a_session_with_nothing_to_say() -> None:
    info = mpris.parse_info({})
    assert (info.status, info.title, info.artist, info.position, info.length, info.art_url) == ("Stopped", "", None, None, None, None)


def test_variants_are_unwrapped() -> None:
    def v(value: Any) -> Any:
        return types.SimpleNamespace(signature="v", value=value)

    assert mpris._unwrap({"Metadata": v({"xesam:artist": v(["a"])}), "Position": v(1)}) == {
        "Metadata": {"xesam:artist": ["a"]},
        "Position": 1,
    }


def test_only_a_small_picture_under_the_allowed_folder_is_read(tmp_path: Path) -> None:
    root = tmp_path / "tmp"
    root.mkdir()
    good = root / "art"
    good.write_bytes(PNG)
    secret = tmp_path / "secret"
    secret.write_bytes(PNG)
    (root / "link").symlink_to(secret)
    (root / "text").write_bytes(b"not a picture")
    (root / "big").write_bytes(PNG + b"0" * mpris.ART_MAX_BYTES)
    os.mkfifo(root / "pipe")
    roots = (root,)
    assert mpris.read_picture(good.as_uri(), roots) == PNG
    for bad in (
        secret.as_uri(),
        f"{root.as_uri()}/../secret",
        f"{root.as_uri()}/link",
        f"{root.as_uri()}/text",
        f"{root.as_uri()}/big",
        f"{root.as_uri()}/pipe",
        f"{root.as_uri()}/missing",
        root.as_uri(),
        "https://example.com/a.png",
        "file://otherhost/etc/passwd",
    ):
        assert mpris.read_picture(bad, roots) is None, bad


async def test_commands_go_to_busctl_as_argv(hub: HubContext) -> None:
    procs = hub.backends.process
    assert isinstance(procs, FakeProcess)
    backend = mpris.BusctlMediaBackend(procs)
    bus = "org.mpris.MediaPlayer2.chromium.instance1"
    assert await backend.set_position(bus, "/org/chromium/Track1", 12.5)
    assert await backend.play(bus) and await backend.next(bus) and await backend.previous(bus) and await backend.pause(bus)
    head = ["busctl", "--user", "call", "--", bus, "/org/mpris/MediaPlayer2", "org.mpris.MediaPlayer2.Player"]
    argvs = [list(c[0]) for c in procs.called("run")]
    assert argvs[0] == [*head, "SetPosition", "ox", "/org/chromium/Track1", "12500000"]
    assert [a[-1] for a in argvs[1:]] == ["Play", "Next", "Previous", "Pause"]
    assert not await backend.set_position(bus, "not a path", 1)
    procs.default_result = RunResult(1, "gone")
    assert not await backend.play(bus)
    for other in ("org.freedesktop.systemd1", ":1.5"):
        with pytest.raises(ValueError):
            await backend.play(other)
        with pytest.raises(ValueError):
            await backend.read(other)


# ------------------------------------------------------------------ seen on the Pi (2026-12-28)


async def test_the_pages_own_title_without_artwork_is_not_a_video(hub: HubContext, media: FakeMedia, windows: FakeWindows) -> None:
    """While YouTube goes from one video to the next, the session says the page's title, "YouTube on TV", and has no artwork."""
    open_video(media, windows, title="YouTube on TV", art_url=None, position=0.0)
    assert (await look(hub)).player in (None, "mpv")


async def test_the_video_stays_over_the_moment_between_two_videos(
    hub: HubContext, media: FakeMedia, windows: FakeWindows, clock: ManualClock
) -> None:
    bus = open_video(media, windows)
    await look(hub)
    media.set_video(bus, FakeVideo(title="YouTube on TV", art_url=None, track=2))
    clock.advance(1)
    state = await look(hub)
    assert state.player == "app" and state.item is not None and state.item.title == TITLE, "no flicker to an idle player"
    media.set_video(bus, FakeVideo(title="The Next One", art_url=ART, track=3))
    clock.advance(1)
    assert (await look(hub)).item.title == "The Next One"  # type: ignore[union-attr]
    media.set_video(bus, FakeVideo(title="YouTube on TV", art_url=None, track=4))  # and this one is not followed by a video
    clock.advance(1)
    await look(hub)
    clock.advance(5)
    assert (await look(hub)).player == "mpv"


async def test_a_relative_seek_never_uses_the_sessions_seek(hub: HubContext, media: FakeMedia, windows: FakeWindows) -> None:
    """On the Pi (2026-12-30) VacuumTube's ``Seek`` answered success, did not move and paused the video. ``SetPosition`` works."""
    bus = await watching(hub, media, windows, 100.0)
    await op(hub, "seek", 10)
    assert not media.called("seek"), "it pauses the video and does not move"
    assert media.found[bus].status == "Playing" and media.position(bus) == pytest.approx(110.0, abs=1)
    await op(hub, "seek", -500)
    assert media.position(bus) == pytest.approx(0.0, abs=1), "not before the start"


async def test_a_video_the_app_went_on_to_by_itself_has_no_position_or_seek(
    hub: HubContext, media: FakeMedia, windows: FakeWindows, keys: FakeInput
) -> None:
    """On the Pi (2026-12-30), after next or autoplay the session counts on from the old video: position and length were both
    1089 s too big, while ``SetPosition`` takes time within the video. A seek from those numbers lands anywhere."""
    bus = open_video(media, windows)
    await look(hub)
    media.set_video(bus, FakeVideo(title="The Next One", art_url=ART, position=1089.0, length=1951.0, track=2))
    state = await look(hub)
    assert state.item is not None and state.item.title == "The Next One"
    assert (state.position, state.duration) == (None, None)
    assert state.app_player is not None and state.app_player.controls == ["next", "previous", "subtitles", "speed_step"]
    for name, value in (("seek", -10), ("seek_to", 30)):
        assert (await refused(hub, name, value)).code == "not_implemented", name
    assert not media.called("set_position")
    await op(hub, "subtitles")
    assert pressed(keys) == ["KEY_C"], "the rest still works"
    assert (await look(hub)).duration is None, "and stays so while the position runs"


async def test_a_link_the_hub_opened_is_trusted_wherever_youtube_resumes_it(
    hub: HubContext, media: FakeMedia, windows: FakeWindows, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("pitv_hub.services.app_player.EXPECT_POLL_S", 0.01)
    await cmd(hub, "play", url="https://www.youtube.com/watch?v=abc", mode="app")
    open_video(media, windows, position=617.0)
    await asyncio.sleep(0.08)  # no phone is connected: the hub looks by itself after opening a link
    state = await look(hub)
    assert (state.position, state.duration) == (617.0, 1000.0)
    assert state.app_player is not None and "seek" in state.app_player.controls


async def test_the_speed_is_the_one_the_session_reports(
    hub: HubContext, media: FakeMedia, windows: FakeWindows, clock: ManualClock
) -> None:
    bus = open_video(media, windows)
    await look(hub)
    media.videos[bus].rate = 1.5
    clock.advance(10)
    state = await look(hub)
    assert state.speed == 1.5 and state.position == 15.0
    await op(hub, "pause")
    assert shown(hub).speed == 1.0, "a paused session says 0"


async def test_a_live_stream_is_live_and_cannot_be_seeked(hub: HubContext, media: FakeMedia, windows: FakeWindows) -> None:
    """On the Pi (2026-12-30) live streams reported 50400 s whatever they were, and a seek back 10 minutes went somewhere else."""
    await cmd(hub, "play", url="https://www.youtube.com/watch?v=abc", mode="app")
    open_video(media, windows, position=46815.0, length=50400.0)
    state = await look(hub)
    assert state.live and (state.position, state.duration) == (None, None)
    assert state.app_player is not None and "seek" not in state.app_player.controls
    assert (await refused(hub, "seek", -600)).code == "not_implemented"


async def test_a_phone_that_connects_is_told_the_state_as_it_is_now(hub: HubContext, media: FakeMedia, windows: FakeWindows) -> None:
    """Without a client nothing follows the session, so what was published last can be old (seen on the Pi: "playing" after a pause)."""
    bus = open_video(media, windows)
    await look(hub)
    await media.pause(bus)  # with the TV's remote, while no phone is connected
    assert shown(hub).status == "playing"
    await hub.refresh_live_state()
    assert shown(hub).status == "paused"
