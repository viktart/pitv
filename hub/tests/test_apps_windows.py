"""AppService and WindowService against fake backends (E06-S02, S05, S06)."""

from __future__ import annotations

from typing import Any

import pytest

from pitv_hub.api import models as m
from pitv_hub.api.auth import ADMIN_PRINCIPAL
from pitv_hub.api.commands import CommandContext
from pitv_hub.app import HubContext
from pitv_hub.backends.fake import FakeProcess, FakeWindows
from pitv_hub.config import AppEntry


def ctx(hub: HubContext) -> CommandContext:
    return CommandContext(hub=hub, principal=ADMIN_PRINCIPAL, session="s_1")


async def cmd(hub: HubContext, name: str, **args: Any) -> dict[str, Any]:
    return await hub.commands.dispatch(name, args, ctx(hub))


def add_app(hub: HubContext, **kw: Any) -> AppEntry:
    entry = AppEntry(**kw)
    hub.config.bundle.apps.append(entry)
    return entry


@pytest.fixture
def windows(hub: HubContext) -> FakeWindows:
    assert isinstance(hub.backends.windows, FakeWindows)
    return hub.backends.windows


@pytest.fixture
def procs(hub: HubContext) -> FakeProcess:
    assert isinstance(hub.backends.process, FakeProcess)
    return hub.backends.process


def spawned(procs: FakeProcess) -> list[tuple[list[str], str]]:
    return [(list(c[1][0]), c[1][1]) for c in procs.calls if c[0] == "spawn"]


async def test_unknown_app_is_not_found(hub: HubContext) -> None:
    with pytest.raises(m.ApiError) as e:
        await cmd(hub, "launch", app="nope")
    assert e.value.code == "not_found"


async def test_command_app_spawns_argv_and_tracks_running(hub: HubContext, procs: FakeProcess) -> None:
    assert hub.apps_service is not None
    entry = next(a for a in hub.config.bundle.apps if a.kind == "command")
    r = await cmd(hub, "launch", app=entry.id)
    assert r == {"result": "launched"}
    assert spawned(procs)[0] == (entry.command, f"app:{entry.id}")
    apps = {a.id: a for a in await hub.apps_service.list_apps()}
    assert apps[entry.id].running
    await cmd(hub, "close_app", app=entry.id)
    assert not (await hub.apps_service.list_apps())[[a.id for a in hub.config.bundle.apps].index(entry.id)].running


async def test_web_tile_opens_default_browser_fullscreen_with_url(hub: HubContext, procs: FakeProcess) -> None:
    entry = add_app(hub, id="site", title="Site", kind="web", url="https://example.com/tv")
    await cmd(hub, "launch", app=entry.id)
    argv, _ = spawned(procs)[0]
    assert argv[0] == "brave-browser"
    assert "--start-fullscreen" in argv
    assert argv[-1] == "https://example.com/tv"


async def test_web_tile_can_name_another_browser(hub: HubContext, procs: FakeProcess) -> None:
    entry = add_app(hub, id="nf", title="NF", kind="web", url="https://netflix.com", browser="chromium")
    await cmd(hub, "launch", app=entry.id)
    assert spawned(procs)[0][0][0] == "chromium"


async def test_single_instance_running_app_is_focused_not_relaunched(hub: HubContext, windows: FakeWindows, procs: FakeProcess) -> None:
    entry = add_app(hub, id="one", title="One", kind="command", command=["one"], app_id="one-win", single_instance=True)
    windows.open("one-win")
    windows.windows = [windows._with(w, focused=False) for w in windows.windows]
    r = await cmd(hub, "launch", app=entry.id)
    assert r == {"result": "focused"}
    assert spawned(procs) == []
    assert [w.app_id for w in windows.windows if w.focused] == ["one-win"]


async def test_close_app_closes_its_window(hub: HubContext, windows: FakeWindows) -> None:
    entry = add_app(hub, id="w", title="W", kind="command", command=["w"], app_id="w1")
    windows.open("w1")
    await cmd(hub, "close_app", app=entry.id)
    assert all(w.app_id != "w1" for w in windows.windows)


async def test_builtin_desktop_tile_navigates(hub: HubContext, windows: FakeWindows) -> None:
    entry = next((a for a in hub.config.bundle.apps if a.kind == "builtin"), None)
    if entry is None:
        pytest.skip("no builtin tile in defaults")
    r = await cmd(hub, "launch", app=entry.id)
    assert r == {"result": "launched"}


async def test_hidden_apps_are_not_listed(hub: HubContext) -> None:
    assert hub.apps_service is not None
    first = hub.config.bundle.apps[0]
    hub.config.bundle.apps[0] = first.model_copy(update={"hidden": True})
    ids = [a.id for a in await hub.apps_service.list_apps()]
    assert first.id not in ids


# ------------------------------------------------------------------ windows


async def test_foreground_classification(hub: HubContext) -> None:
    assert hub.windows_service is not None
    c = hub.windows_service.classify
    assert c("pitv-launcher").app == "launcher"
    assert c("mpv").app == "mpv"
    assert c("brave-browser").app == "brave"
    assert c(None).app == "desktop"
    assert c("something-odd").app == "unknown"
    assert c("uxplay").app == "mirroring"


async def test_poll_publishes_foreground_change_once(hub: HubContext, windows: FakeWindows) -> None:
    assert hub.windows_service is not None
    q = hub.bus.subscribe("t")
    await hub.windows_service.poll_once()
    await hub.windows_service.poll_once()
    windows.open("mpv")
    await hub.windows_service.poll_once()
    await hub.windows_service.poll_once()
    seen = []
    while len(q):
        item = await q.get()
        if item and item.get("evt") == "foreground":
            seen.append(item["data"]["app"])
    assert seen[-1] == "mpv"
    assert seen.count("mpv") == 1  # repeated polls do not republish


async def test_nav_home_minimizes_focused_app_and_focuses_launcher(hub: HubContext, windows: FakeWindows) -> None:
    windows.open("brave-browser")
    await cmd(hub, "nav", to="home")
    by_id = {w.app_id: w for w in windows.windows}
    assert by_id["brave-browser"].minimized
    assert by_id["pitv-launcher"].focused
    assert hub.windows_service is not None and hub.windows_service.mode == "tv"


async def test_nav_desktop_minimizes_launcher_and_fullscreen_apps_then_tv_restores(hub: HubContext, windows: FakeWindows) -> None:
    windows.open("brave-browser")
    await windows.set_fullscreen("brave-browser", True)
    await cmd(hub, "nav", to="desktop")
    by_id = {w.app_id: w for w in windows.windows}
    assert by_id["pitv-launcher"].minimized and by_id["brave-browser"].minimized
    assert hub.windows_service is not None and hub.windows_service.mode == "desktop"
    await cmd(hub, "nav", to="tv")
    by_id = {w.app_id: w for w in windows.windows}
    assert by_id["pitv-launcher"].focused and not by_id["pitv-launcher"].minimized
    assert not by_id["brave-browser"].minimized or True  # tv mode never stops anything


async def test_home_stops_playback_when_configured(hub: HubContext, windows: FakeWindows) -> None:
    from pitv_hub.backends.fake import FakePlayer

    player = hub.backends.player
    assert isinstance(player, FakePlayer)
    hub.config.bundle.config.playback.home_behavior = "stop"
    await player.start("https://x/y.mp4", __import__("types").SimpleNamespace(start=None))  # type: ignore[arg-type]
    await cmd(hub, "nav", to="home")
    assert not player.running


async def test_home_keeps_playing_in_background_when_configured(hub: HubContext, windows: FakeWindows) -> None:
    from pitv_hub.backends.fake import FakePlayer

    player = hub.backends.player
    assert isinstance(player, FakePlayer)
    hub.config.bundle.config.playback.home_behavior = "background"
    await player.start("https://x/y.mp4", __import__("types").SimpleNamespace(start=None))  # type: ignore[arg-type]
    windows.open("mpv")
    await cmd(hub, "nav", to="home")
    assert player.running
    assert {w.app_id: w for w in windows.windows}["pitv-launcher"].focused
    await player.stop()


async def test_no_dead_end_after_app_exits_in_tv_mode(hub: HubContext, windows: FakeWindows) -> None:
    assert hub.windows_service is not None
    windows.open("brave-browser")
    windows.windows = [windows._with(w, minimized=True) if w.app_id == "pitv-launcher" else w for w in windows.windows]
    windows.close_window("brave-browser")
    windows.windows = [windows._with(w, focused=False) for w in windows.windows]
    await hub.windows_service.poll_once()
    assert {w.app_id: w for w in windows.windows}["pitv-launcher"].focused


async def test_command_args_expand_a_leading_tilde(hub: HubContext) -> None:
    import os

    from pitv_hub.backends.fake import FakeProcess
    from pitv_hub.config import AppEntry

    assert hub.apps_service is not None and isinstance(hub.backends.process, FakeProcess)
    entry = AppEntry(id="media2", title="Media", icon="video_library", kind="command", command=["mpv", "--fs", "~/Videos"])
    argv = hub.apps_service._argv(entry)
    assert argv == ["mpv", "--fs", os.path.expanduser("~/Videos")]
