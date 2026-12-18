"""Scrubbing from the touch surface (E10-S11): pause, OSD, coalesced previews, end/cancel, timeout, takeover, disconnect."""

from __future__ import annotations

import asyncio
import types
from typing import Any

import pytest

from pitv_hub.api import models as m
from pitv_hub.api.auth import ADMIN_PRINCIPAL
from pitv_hub.api.commands import CommandContext
from pitv_hub.app import HubContext
from pitv_hub.backends.fake import FakePlayer
from pitv_hub.services import scrub as scrub_mod


async def cmd(hub: HubContext, session: str = "s1", **value: Any) -> dict[str, Any]:
    return await hub.commands.dispatch(
        "playback", {"op": "scrub", "value": value}, CommandContext(hub=hub, principal=ADMIN_PRINCIPAL, session=session)
    )


@pytest.fixture
def player(hub: HubContext) -> FakePlayer:
    assert isinstance(hub.backends.player, FakePlayer)
    return hub.backends.player


async def playing(
    hub: HubContext, player: FakePlayer, *, duration: float = 600.0, position: float = 100.0, url: str = "https://example.org/f.mp4"
) -> None:
    player.duration_s = duration
    await player.start(url, types.SimpleNamespace(start=position))  # type: ignore[arg-type]
    hub.playback._s.items = [__import__("pitv_hub.services.playback", fromlist=["QueueItem"]).QueueItem(id="q1", url=url)]  # type: ignore[union-attr]
    await asyncio.sleep(0.01)
    s = hub.playback._s  # type: ignore[union-attr]
    s.loaded, s.duration, s.position, s.live, s.paused = True, duration, position, False, False
    player.calls.clear()


def commands(player: FakePlayer, name: str) -> list[tuple[Any, ...]]:
    return [args for n, args in player.calls if n == "command" and args and args[0] == name]


async def test_begin_pauses_and_shows_the_osd(hub: HubContext, player: FakePlayer) -> None:
    await playing(hub, player)
    await cmd(hub, phase="begin", position=100)
    assert player._pause
    texts = commands(player, "show-text")
    assert texts and texts[-1][1].startswith("1:40 / 10:00  (+0:00)")
    await cmd(hub, phase="cancel")


async def test_begin_with_nothing_seekable_is_invalid_args(hub: HubContext, player: FakePlayer) -> None:
    with pytest.raises(m.ApiError) as e:
        await cmd(hub, phase="begin", position=1)
    assert e.value.code in ("not_found", "invalid_args")
    await playing(hub, player)
    hub.playback._s.live = True  # type: ignore[union-attr]
    with pytest.raises(m.ApiError) as e2:
        await cmd(hub, phase="begin", position=1)
    assert e2.value.code == "invalid_args"


async def test_a_bad_scrub_value_is_invalid_args(hub: HubContext, player: FakePlayer) -> None:
    await playing(hub, player)
    with pytest.raises(m.ApiError) as e:
        await hub.commands.dispatch(
            "playback", {"op": "scrub", "value": 5}, CommandContext(hub=hub, principal=ADMIN_PRINCIPAL, session="s")
        )
    assert e.value.code == "invalid_args"
    with pytest.raises(m.ApiError) as e2:
        await cmd(hub, phase="move", position=5)  # no scrub running
    assert e2.value.code == "invalid_args"


async def test_end_seeks_exactly_and_restores_playing(hub: HubContext, player: FakePlayer) -> None:
    await playing(hub, player)
    await cmd(hub, phase="begin", position=100)
    await cmd(hub, phase="move", position=250)
    await asyncio.sleep(0.02)
    await cmd(hub, phase="end", position=250)
    seeks = commands(player, "seek")
    assert seeks[-1] == ("seek", 250.0, "absolute+exact")
    assert not player._pause
    assert not hub.playback.scrubber.active  # type: ignore[union-attr]


async def test_scrub_while_paused_stays_paused(hub: HubContext, player: FakePlayer) -> None:
    await playing(hub, player)
    player._pause = True
    hub.playback._s.paused = True  # type: ignore[union-attr]
    await cmd(hub, phase="begin", position=100)
    await cmd(hub, phase="move", position=130)
    await cmd(hub, phase="end")
    assert player._pause


async def test_cancel_returns_to_where_it_started(hub: HubContext, player: FakePlayer) -> None:
    await playing(hub, player)
    await cmd(hub, phase="begin", position=100)
    await cmd(hub, phase="move", position=400)
    await asyncio.sleep(0.02)
    await cmd(hub, phase="cancel")
    assert commands(player, "seek")[-1] == ("seek", 100.0, "absolute+exact")
    assert not player._pause


async def test_target_is_clamped_to_zero_and_one_second_before_the_end(hub: HubContext, player: FakePlayer) -> None:
    await playing(hub, player, duration=300)
    await cmd(hub, phase="begin", position=100)
    await cmd(hub, phase="move", position=9999)
    await cmd(hub, phase="end")
    assert commands(player, "seek")[-1][1] == 299.0
    await cmd(hub, phase="begin", position=299)
    await cmd(hub, phase="move", position=-50)
    await cmd(hub, phase="end")
    assert commands(player, "seek")[-1][1] == 0.0


async def test_previews_are_coalesced_one_in_flight_latest_target_next(hub: HubContext, player: FakePlayer) -> None:
    await playing(hub, player)
    gate = asyncio.Event()
    original = player.command
    in_flight = 0
    peak = 0

    async def slow(name: str, *args: Any) -> Any:
        nonlocal in_flight, peak
        if name == "seek" and str(args[1]).endswith("keyframes"):
            in_flight += 1
            peak = max(peak, in_flight)
            await gate.wait()
            in_flight -= 1
        return await original(name, *args)

    player.command = slow  # type: ignore[method-assign]
    await cmd(hub, phase="begin", position=100)
    await cmd(hub, phase="move", position=110)
    await asyncio.sleep(0.01)  # the first preview is now in flight, held by the gate
    for pos in (120, 130, 140, 150):
        await cmd(hub, phase="move", position=pos)
    await asyncio.sleep(0.02)
    gate.set()
    await asyncio.sleep(0.05)
    previews = [c for c in commands(player, "seek") if c[2] == "absolute+keyframes"]
    assert peak == 1
    assert [c[1] for c in previews] == [110.0, 150.0], "the first went out at once; the ones in between were skipped"
    await cmd(hub, phase="cancel")


async def test_network_stream_without_previews_only_seeks_on_end(hub: HubContext, player: FakePlayer) -> None:
    hub.config.bundle.config.playback.scrub_preview = "local"
    await playing(hub, player, url="https://example.org/f.mp4")
    await cmd(hub, phase="begin", position=100)
    await cmd(hub, phase="move", position=200)
    await asyncio.sleep(0.02)
    assert commands(player, "seek") == []
    assert commands(player, "show-text"), "the OSD still follows"
    await cmd(hub, phase="end")
    assert commands(player, "seek") == [("seek", 200.0, "absolute+exact")]


async def test_a_scrub_that_goes_quiet_ends_by_itself_at_the_last_target(
    hub: HubContext, player: FakePlayer, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(scrub_mod, "SCRUB_IDLE_S", 0.05)
    await playing(hub, player)
    await cmd(hub, phase="begin", position=100)
    await cmd(hub, phase="move", position=180)
    await asyncio.sleep(0.2)
    assert not hub.playback.scrubber.active  # type: ignore[union-attr]
    assert commands(player, "seek")[-1] == ("seek", 180.0, "absolute+exact")
    assert not player._pause


async def test_a_disconnect_ends_the_scrub(hub: HubContext, player: FakePlayer) -> None:
    await playing(hub, player)
    await cmd(hub, session="phone", phase="begin", position=100)
    await cmd(hub, session="phone", phase="move", position=160)
    await hub.playback.scrubber.session_closed("someone-else")  # type: ignore[union-attr]
    assert hub.playback.scrubber.active  # type: ignore[union-attr]
    await hub.playback.scrubber.session_closed("phone")  # type: ignore[union-attr]
    assert not hub.playback.scrubber.active  # type: ignore[union-attr]
    assert commands(player, "seek")[-1] == ("seek", 160.0, "absolute+exact")


async def test_a_second_client_takes_over_and_keeps_the_original_paused_state(hub: HubContext, player: FakePlayer) -> None:
    await playing(hub, player)
    await cmd(hub, session="a", phase="begin", position=100)
    await cmd(hub, session="b", phase="begin", position=100)
    await cmd(hub, session="b", phase="move", position=200)
    await cmd(hub, session="b", phase="end")
    assert not player._pause, "it was playing before the first scrub, so it plays again"


async def test_another_playback_command_settles_the_scrub(hub: HubContext, player: FakePlayer) -> None:
    await playing(hub, player)
    await cmd(hub, phase="begin", position=100)
    await cmd(hub, phase="move", position=150)
    await hub.commands.dispatch("playback", {"op": "speed", "value": 1.5}, CommandContext(hub=hub, principal=ADMIN_PRINCIPAL, session="s1"))
    assert not hub.playback.scrubber.active  # type: ignore[union-attr]


def test_osd_text_shows_target_total_change_and_a_bar() -> None:
    t = scrub_mod.osd_text(754, 624, 2700)
    assert t.startswith("12:34 / 45:00  (+2:10)\n")
    assert scrub_mod.osd_text(30, 75, 3600).startswith("0:30 / 1:00:00  (-0:45)")


def shown(player: FakePlayer) -> list[str]:
    return [a[1] for a in commands(player, "show-text")]


async def test_every_play_pause_and_seek_shows_what_happened_on_the_tv(hub: HubContext, player: FakePlayer) -> None:
    """Asked for on the owner's phone: the TV shows each pause, play and jump with the time, not only scrubs."""

    async def pb(op: str, value: Any = None) -> None:
        await hub.commands.dispatch("playback", {"op": op, "value": value}, CommandContext(hub=hub, principal=ADMIN_PRINCIPAL, session="s"))

    await playing(hub, player)
    await pb("toggle")
    assert shown(player)[-1] == "${?pause==yes:Paused}${?pause==no:Playing}\n${time-pos} / ${duration}"
    await pb("seek", 10)
    assert shown(player)[-1] == "+10 s\n${time-pos} / ${duration}"
    await pb("seek", -10)
    assert shown(player)[-1].startswith("-10 s")
    await pb("seek_to", 200)
    assert shown(player)[-1] == "${time-pos} / ${duration}"
    n = len(shown(player))
    await pb("speed", 1.25)
    assert len(shown(player)) == n, "only play, pause and seeks are announced"


async def test_a_finished_scrub_shows_the_time_it_landed_on(hub: HubContext, player: FakePlayer) -> None:
    await playing(hub, player)
    await cmd(hub, phase="begin", position=100)
    await cmd(hub, phase="move", position=250)
    await cmd(hub, phase="end")
    assert shown(player)[-1] == "${time-pos} / ${duration}"
