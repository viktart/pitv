"""Home pauses playing video and keeps its place (OQ-05): resume, the auto-stop, music, and the other two behaviours."""

from __future__ import annotations

import asyncio
import types
from typing import Any

import pytest

from pitv_hub.api.auth import ADMIN_PRINCIPAL
from pitv_hub.api.commands import CommandContext
from pitv_hub.app import HubContext
from pitv_hub.backends.fake import FakePlayer, FakeWindows


async def cmd(hub: HubContext, name: str, **args: Any) -> dict[str, Any]:
    return await hub.commands.dispatch(name, args, CommandContext(hub=hub, principal=ADMIN_PRINCIPAL, session="s"))


@pytest.fixture
def player(hub: HubContext) -> FakePlayer:
    assert isinstance(hub.backends.player, FakePlayer)
    return hub.backends.player


@pytest.fixture
def windows(hub: HubContext) -> FakeWindows:
    assert isinstance(hub.backends.windows, FakeWindows)
    return hub.backends.windows


async def start(player: FakePlayer, windows: FakeWindows, url: str = "https://example.org/film.mp4") -> None:
    await player.start(url, types.SimpleNamespace(start=None))  # type: ignore[arg-type]
    windows.open("mpv")
    await asyncio.sleep(0.01)


def paused(player: FakePlayer) -> bool:
    return bool(player._pause)


def test_pause_is_the_default_with_a_half_hour_timeout(hub: HubContext) -> None:
    cfg = hub.config.bundle.config.playback
    assert cfg.home_behavior == "pause" and cfg.home_pause_timeout_min == 30


async def test_home_pauses_video_and_keeps_the_player_alive_behind_the_launcher(
    hub: HubContext, player: FakePlayer, windows: FakeWindows
) -> None:
    await start(player, windows)
    await cmd(hub, "nav", to="home")
    assert player.running and paused(player), "paused, not stopped"
    by_id = {w.app_id: w for w in windows.windows}
    assert by_id["pitv-launcher"].focused and by_id["mpv"].minimized
    assert hub.playback is not None and hub.playback._home_timer is not None, "the auto-stop is armed"
    await player.stop()


async def test_play_from_the_phone_resumes_and_brings_the_video_back_to_the_front(
    hub: HubContext, player: FakePlayer, windows: FakeWindows
) -> None:
    await start(player, windows)
    await cmd(hub, "nav", to="home")
    await cmd(hub, "playback", op="play")
    assert not paused(player)
    assert ("focus", ("mpv",)) in windows.calls
    assert hub.playback is not None and hub.playback._home_timer is None and not hub.playback._home_paused
    await player.stop()


async def test_the_toggle_button_resumes_too(hub: HubContext, player: FakePlayer, windows: FakeWindows) -> None:
    await start(player, windows)
    await cmd(hub, "nav", to="home")
    await cmd(hub, "playback", op="toggle")
    assert not paused(player) and ("focus", ("mpv",)) in windows.calls
    await player.stop()


async def test_an_ordinary_pause_and_play_do_not_move_windows(hub: HubContext, player: FakePlayer, windows: FakeWindows) -> None:
    await start(player, windows)
    windows.calls.clear()
    await cmd(hub, "playback", op="pause")
    await cmd(hub, "playback", op="play")
    assert ("focus", ("mpv",)) not in windows.calls, "only a pause caused by Home brings the window back"
    await player.stop()


async def test_sending_new_media_while_home_paused_plays_it_in_front(hub: HubContext, player: FakePlayer, windows: FakeWindows) -> None:
    await start(player, windows)
    await cmd(hub, "nav", to="home")
    assert paused(player)
    await cmd(hub, "play", url="https://example.org/other.mp4", mode="now", source="test")
    await asyncio.sleep(0.2)
    assert not paused(player), "the new item must not start paused"
    assert ("focus", ("mpv",)) in windows.calls
    assert hub.playback is not None and hub.playback._home_timer is None
    await player.stop()


async def test_video_left_paused_by_home_is_stopped_after_the_timeout(
    hub: HubContext, player: FakePlayer, windows: FakeWindows, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert hub.playback is not None
    monkeypatch.setattr(hub.playback, "_home_timeout_s", lambda: 0.05)
    await start(player, windows)
    await cmd(hub, "nav", to="home")
    assert player.running
    await asyncio.sleep(0.3)
    assert not player.running, "stopped for good after the timeout"


async def test_resuming_in_time_cancels_the_timeout(
    hub: HubContext, player: FakePlayer, windows: FakeWindows, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert hub.playback is not None
    monkeypatch.setattr(hub.playback, "_home_timeout_s", lambda: 0.15)
    await start(player, windows)
    await cmd(hub, "nav", to="home")
    await cmd(hub, "playback", op="play")
    await asyncio.sleep(0.4)
    assert player.running and not paused(player)
    await player.stop()


async def test_a_timeout_of_zero_never_stops_it(hub: HubContext, player: FakePlayer, windows: FakeWindows) -> None:
    hub.config.bundle.config.playback.home_pause_timeout_min = 0
    await start(player, windows)
    await cmd(hub, "nav", to="home")
    assert paused(player) and hub.playback is not None and hub.playback._home_timer is None
    await player.stop()


async def test_music_keeps_playing_when_home_is_pressed(hub: HubContext, player: FakePlayer, windows: FakeWindows) -> None:
    player.audio_only = True
    await start(player, windows, "https://example.org/song.mp3")
    await cmd(hub, "nav", to="home")
    assert player.running and not paused(player)
    assert hub.playback is not None and hub.playback._home_timer is None
    await player.stop()


async def test_stopping_by_hand_clears_what_home_did(hub: HubContext, player: FakePlayer, windows: FakeWindows) -> None:
    await start(player, windows)
    await cmd(hub, "nav", to="home")
    await cmd(hub, "playback", op="stop")
    await asyncio.sleep(0.05)
    assert not player.running
    assert hub.playback is not None and not hub.playback._home_paused and hub.playback._home_timer is None


@pytest.mark.parametrize(("behavior", "running"), [("stop", False), ("background", True)])
async def test_the_older_behaviours_are_unchanged(
    hub: HubContext, player: FakePlayer, windows: FakeWindows, behavior: str, running: bool
) -> None:
    hub.config.bundle.config.playback.home_behavior = behavior  # type: ignore[assignment]
    await start(player, windows)
    await cmd(hub, "nav", to="home")
    assert player.running is running and not paused(player), "neither of them pauses"
    await player.stop()


async def test_home_with_nothing_playing_does_nothing_to_playback(hub: HubContext, player: FakePlayer) -> None:
    await cmd(hub, "nav", to="home")
    assert not player.running
