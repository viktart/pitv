"""Owner feedback 2026-12-23: season/episode menus, subtitle settings, full screen and closing whatever is in front."""

# ruff: noqa: F811  (the fixtures imported from test_page_bridge are used by name)
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest

from pitv_hub.api import models as m
from pitv_hub.api.auth import ADMIN_PRINCIPAL
from pitv_hub.api.commands import CommandContext
from pitv_hub.app import HubContext, build_context
from pitv_hub.backends.base import PlayerOptions, WindowInfo
from pitv_hub.config import default_actions
from pitv_hub.services.page_player import merge_style, mpv_style

from .test_page_bridge import (  # noqa: F401  (fixtures)
    Admin,
    admin,
    command,
    error_of,
    extension,
    playback,
    player,
    until,
    video,
    windows,
)

SUBS = {"subtitles": [{"id": "0:English", "label": "English", "selected": True}]}


def test_the_default_actions_have_no_restart_browser_button() -> None:
    # It only killed Brave: nothing started it again (owner, 2026-12-23).
    assert not [a for a in default_actions() if "brave" in " ".join(a.command or [])]


def front_window(hub: HubContext, app_id: str, *, fullscreen: bool = False) -> None:
    windows(hub).windows = [
        WindowInfo("pitv-launcher", "Pi TV", fullscreen=True),
        WindowInfo(app_id, app_id, focused=True, fullscreen=fullscreen),
    ]


@pytest.mark.parametrize("app_id", ["brave-browser", "lxterminal", "some.unknown.app"])
async def test_close_without_an_app_closes_what_is_in_front(hub: HubContext, app_id: str) -> None:
    front_window(hub, app_id)
    await command_close(hub)
    assert [w.app_id for w in windows(hub).windows] == ["pitv-launcher"]


async def test_close_without_an_app_stops_the_player_when_it_is_in_front(hub: HubContext) -> None:
    await player(hub).start("https://example.com/v", PlayerOptions(ytdl_format="best"))
    front_window(hub, "mpv")
    await command_close(hub)
    assert not player(hub).running


async def test_close_never_closes_the_launcher(hub: HubContext) -> None:
    with pytest.raises(m.ApiError) as err:
        await command_close(hub)
    assert err.value.code == "invalid_args" and err.value.details == {"reason": "nothing"}
    assert [w.app_id for w in windows(hub).windows] == ["pitv-launcher"]


async def command_close(hub: HubContext) -> None:
    await hub.commands.dispatch("close_app", {}, CommandContext(hub=hub, principal=ADMIN_PRINCIPAL))


def test_subtitle_settings_merge_and_reset() -> None:
    current = m.SubtitleStyle(size=150, lift=2, delay=1.0)
    changed = merge_style(current, m.SubtitleStyleValue(delay=-0.5))
    assert changed == m.SubtitleStyle(size=150, lift=2, delay=-0.5)
    assert merge_style(current, m.SubtitleStyleValue(reset=True)) == m.SubtitleStyle()
    assert dict(mpv_style(m.SubtitleStyle(size=150, lift=2, background="on", yellow=True, delay=1.5))) == {
        "sub-scale": 1.5,
        "sub-pos": 90,
        "sub-color": "#FFFF00",
        "sub-border-style": "background-box",
        "sub-back-color": "#C0000000",
        "sub-delay": 1.5,
    }


async def test_full_screen_fills_the_video_and_the_window(admin: Admin) -> None:
    hub = admin.hub
    async with extension(admin) as ext:
        front_window(hub, "brave-browser")
        await ext.report()
        await until(lambda: playback(hub).player == "page")
        await command(hub, {"op": "fill", "value": True})
        assert ext.names[-1] == "fill" and hub.backends.input.events[-1] == ("key", ("KEY_F11", "tap"))  # type: ignore[attr-defined]
        front_window(hub, "brave-browser", fullscreen=True)
        presses = len(hub.backends.input.events)  # type: ignore[attr-defined]
        await command(hub, {"op": "fill", "value": True})
        assert len(hub.backends.input.events) == presses  # type: ignore[attr-defined]  # already full screen: F11 would leave it
        await command(hub, {"op": "stop"})
        assert len(hub.backends.input.events) == presses + 1  # type: ignore[attr-defined]


async def test_subtitle_settings_reach_the_page_and_are_remembered(admin: Admin) -> None:
    hub = admin.hub
    async with extension(admin) as ext:
        await ext.report(tracks=SUBS)
        await until(lambda: playback(hub).subtitle_style == m.SubtitleStyle())
        await command(hub, {"op": "subtitle_style", "value": {"size": 150}})
        sent: dict[str, Any] = ext.ops[-1][1]
        assert ext.names[-1] == "subtitle_style" and sent["size"] == 150
        assert playback(hub).subtitle_style is not None and playback(hub).subtitle_style.size == 150  # type: ignore[union-attr]
        # The next episode is a new source without the look: it is told once, not at every report.
        before = len(ext.ops)
        await ext.report(tracks=SUBS, frame=9)
        await ext.report(tracks=SUBS, frame=9, position=12.0)
        await until(lambda: len(ext.ops) > before)
        assert ext.names[before:] == ["subtitle_style"]
    assert '"size":150' in (hub.playback._style_file).read_text()  # type: ignore[union-attr]


async def test_subtitle_settings_need_subtitles(admin: Admin) -> None:
    async with extension(admin) as ext:
        await ext.report(tracks=None)
        await until(lambda: playback(admin.hub).tracks is None)
        assert playback(admin.hub).subtitle_style is None
        err = await error_of(admin.hub, {"op": "subtitle_style", "value": {"size": 150}})
        assert err.details == {"reason": "no_tracks"}


async def test_season_and_episode_are_chosen_like_other_tracks(admin: Admin) -> None:
    two = [{"id": "1 season", "label": "1 season", "selected": True}, {"id": "2 season", "label": "2 season"}]
    async with extension(admin) as ext:
        await ext.report(tracks={"season": two, "episode": two})
        await until(lambda: getattr(playback(admin.hub).tracks, "season", None) is not None)
        await command(admin.hub, {"op": "select_track", "value": {"kind": "season", "id": "2 season"}})
        assert ext.ops[-1][1] == {"kind": "season", "id": "2 season"}


async def test_the_new_look_is_not_undone_by_the_report_that_follows_the_answer(admin: Admin) -> None:
    # The extension answers and reports its new style at once; the hub used to compare that report with the old look.
    hub = admin.hub
    bridge = hub.page_bridge
    assert bridge is not None
    state = video(tracks=SUBS)
    sent: list[int] = []

    async def send(text: str) -> None:
        msg = json.loads(text)
        sent.append(msg["value"]["size"])

        async def answer() -> None:
            await bridge.handle(link, json.dumps({"t": "page_ack", "id": msg["id"], "ok": True}))
            await bridge.handle(link, json.dumps({"t": "page_state", "state": {**state, "subtitle_style": msg["value"]}}))

        tasks.append(asyncio.create_task(answer()))

    async def close(code: int) -> None:
        pass

    tasks: list[asyncio.Task[None]] = []
    link = bridge.attach(send, close)
    front_window(hub, "brave-browser")
    await bridge.handle(link, json.dumps({"t": "page_state", "state": state}))
    await until(lambda: playback(hub).player == "page")
    await command(hub, {"op": "subtitle_style", "value": {"size": 150}})
    await asyncio.sleep(0.05)
    assert sent == [150]
    bridge.detach(link)


async def test_the_fake_hubs_app_ends_with_its_window(dirs: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    # The phone apps' tests close an app against `pitv-hub --fake`: it stayed "running" for ever.
    monkeypatch.setenv("PITV_FAKE_APP_WINDOWS", "1")
    hub = build_context(config_dir=dirs[0], state_dir=dirs[1], fake=True)
    ctx = CommandContext(hub=hub, principal=ADMIN_PRINCIPAL)
    assert hub.apps_service is not None
    await hub.commands.dispatch("launch", {"app": "youtube"}, ctx)
    await hub.commands.dispatch("close_app", {"app": "youtube"}, ctx)
    await hub.apps_service.refresh()
    assert not hub.apps_service.is_running(hub.apps_service.entry("youtube"))
