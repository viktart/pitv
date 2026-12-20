"""E13-S10: "Open in YouTube": links handed to an app from apps.yaml (ADR-022), the choices the hub orders, and one player at a time."""

from __future__ import annotations

import asyncio
import logging
import re
import types
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from pitv_hub.api import models as m
from pitv_hub.api.auth import ADMIN_PRINCIPAL
from pitv_hub.api.commands import CommandContext
from pitv_hub.app import HubContext
from pitv_hub.backends.fake import FakeInput, FakeMedia, FakeOverlay, FakePlayer, FakeProcess, FakeWindows
from pitv_hub.backends.mpris import parse_players, parse_status
from pitv_hub.config import AppEntry, default_apps
from pitv_hub.services.url_router import matching_app, route, with_start

YT_ID = "dQw4w9WgXcQ"
YT = f"https://www.youtube.com/watch?v={YT_ID}"
APP_ID = "rocks.shy.VacuumTube"


def ctx(hub: HubContext) -> CommandContext:
    return CommandContext(hub=hub, principal=ADMIN_PRINCIPAL, session="s_1")


async def cmd(hub: HubContext, name: str, **args: Any) -> dict[str, Any]:
    return await hub.commands.dispatch(name, args, ctx(hub))


async def play_app(hub: HubContext, url: str, **kw: Any) -> dict[str, Any]:
    return await cmd(hub, "play", url=url, mode="app", **kw)


@pytest.fixture
def procs(hub: HubContext) -> FakeProcess:
    assert isinstance(hub.backends.process, FakeProcess)
    return hub.backends.process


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
def overlay(hub: HubContext) -> FakeOverlay:
    assert isinstance(hub.backends.overlay, FakeOverlay)
    return hub.backends.overlay


def spawned(procs: FakeProcess) -> list[tuple[list[str], str]]:
    return [(list(c[0]), c[1]) for c in procs.called("spawn")]


async def start_mpv(player: FakePlayer, windows: FakeWindows) -> None:
    await player.start("https://example.org/film.mp4", types.SimpleNamespace(start=None))  # type: ignore[arg-type]
    windows.open("mpv")
    await asyncio.sleep(0.01)


# ------------------------------------------------------------------ apps.yaml entries


def entry(**kw: Any) -> AppEntry:
    base: dict[str, Any] = {
        "id": "yt", "title": "YouTube", "command": ["vacuumtube"], "open_urls": ["https://www.youtube.com/watch?"],
        "url_args": ["--deeplink", "{url}"],
    }  # fmt: skip
    return AppEntry(**{**base, **kw})


def test_a_valid_entry_builds_argv_with_the_link_as_one_item() -> None:
    e = entry()
    assert e.url_argv(YT) == ["vacuumtube", "--deeplink", YT]
    assert e.opens(YT + "&t=5") and not e.opens("https://music.youtube.com/watch?v=x")


@pytest.mark.parametrize(
    ("kw", "message"),
    [
        ({"open_urls": None}, "go together"),
        ({"url_args": None}, "go together"),
        ({"kind": "web", "url": "https://x", "command": None}, "only for kind 'command'"),
        ({"open_urls": ["http://www.youtube.com/watch?"]}, "https://"),
        ({"open_urls": ["www.youtube.com/"]}, "https://"),
        ({"open_urls": []}, "https://"),
        ({"url_args": ["--deeplink", "x"]}, "exactly once"),
        ({"url_args": ["{url}", "{url}"]}, "exactly once"),
        ({"url_args": ["--deeplink={url}"]}, "exactly once"),
        ({"command": ["vacuumtube", "{url}"]}, "must not contain"),
    ],
)
def test_bad_entries_are_refused_with_a_clear_message(kw: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        entry(**kw)


def test_the_default_youtube_entry_starts_full_screen_by_flag_and_labwc_has_no_toggle_rule() -> None:
    """Regression (found on the Pi): VacuumTube remembers its full-screen setting, so a labwc ToggleFullscreen rule for it flipped the
    window back to windowed every other launch, and the hub's DISPLAY=:0 kept Electron from running as a Wayland client. The tile and
    the links share the command; --fullscreen is VacuumTube's forced mode, which it does not remember."""
    yt = next(a for a in default_apps() if a.id == "youtube")
    assert yt.command == ["vacuumtube", "--ozone-platform=wayland", "--fullscreen"]
    assert yt.url_args == ["--deeplink", "{url}"]
    rules = (Path(__file__).resolve().parents[2] / "pi/labwc/rc-pitv.xml.block").read_text()
    without_comments = re.sub(r"<!--.*?-->", "", rules, flags=re.DOTALL)
    assert "rocks.shy.VacuumTube" not in without_comments, "a window rule for VacuumTube would toggle it again"


def test_the_default_youtube_entry_opens_watch_and_playlist_links_only() -> None:
    yt = next(a for a in default_apps() if a.id == "youtube")
    assert yt.url_args is not None and "--deeplink" in yt.url_args
    assert yt.opens("https://www.youtube.com/watch?v=abc") and yt.opens("https://www.youtube.com/playlist?list=PL1")
    assert not yt.opens("https://www.youtube.com/@someone") and not yt.opens("https://music.youtube.com/watch?v=abc")


# ------------------------------------------------------------------ router


@pytest.mark.parametrize(
    ("text", "matches"),
    [
        (f"https://youtu.be/{YT_ID}?si=x", True),
        (f"https://www.youtube.com/shorts/{YT_ID}", True),
        (f"https://www.youtube.com/live/{YT_ID}", True),
        (f"https://m.youtube.com/watch?v={YT_ID}&t=1m30s", True),
        ("https://www.youtube.com/playlist?list=PL123", True),
        (f"https://www.youtube.com/watch?v={YT_ID}&list=PL123", True),
        (f"https://music.youtube.com/watch?v={YT_ID}", False),
        ("https://www.youtube.com/@someone", False),
        ("https://www.youtube.com/feed/subscriptions", False),
        ("https://vimeo.com/76979871", False),
        ("https://example.com/video.mp4", False),
    ],
)
def test_which_links_the_youtube_app_opens(text: str, matches: bool) -> None:
    found = matching_app(route(text, playlist_behavior="whole_playlist").normalized, default_apps(), lambda _x: True)
    assert (found is not None) is matches


def test_matching_skips_hidden_unavailable_and_takes_the_first_in_order() -> None:
    apps = [entry(id="a", command=["missing"], title="A"), entry(id="b", hidden=True, title="B"), entry(id="c", title="C"), entry(id="d")]
    found = matching_app(YT, apps, lambda exe: exe != "missing")
    assert found is not None and found.id == "c"
    assert matching_app(YT, apps, lambda _x: False) is None


@pytest.mark.parametrize(
    ("url", "start", "expected"),
    [
        (YT, None, YT),
        (YT, 0, YT),
        (YT, 90.7, YT + "&t=90"),
        (YT + "&t=5", 90, YT + "&t=5"),
        (YT + "&start=5", 90, YT + "&start=5"),
    ],
)
def test_with_start_adds_t_only_when_the_link_has_none(url: str, start: float | None, expected: str) -> None:
    assert with_start(url, start) == expected


# ------------------------------------------------------------------ MPRIS parsing

BUSCTL_LIST = """\
:1.8                                           1337 mpris-proxy     owel :1.8          user@1000.service -       -
org.mpris.MediaPlayer2.chromium.instance12616 12616 vacuumtube      owel :1.526        user@1000.service -       -
org.freedesktop.DBus                               - -              -    -             -                 -       -
"""


def test_mpris_players_are_found_in_the_busctl_listing() -> None:
    assert parse_players(BUSCTL_LIST) == [("org.mpris.MediaPlayer2.chromium.instance12616", "vacuumtube")]


@pytest.mark.parametrize(
    ("out", "status"),
    [('s "Playing"\n', "Playing"), ('s "Paused"', "Paused"), ('s "Stopped"', "Stopped"), ("", "Stopped"), ('s "Weird"', "Stopped")],
)
def test_mpris_status_parsing(out: str, status: str) -> None:
    assert parse_status(out) == status


# ------------------------------------------------------------------ the hub: mode app


async def test_the_link_opens_in_the_app_with_exact_argv(hub: HubContext, procs: FakeProcess) -> None:
    r = await play_app(hub, f"https://youtu.be/{YT_ID}?si=abc")
    assert r == {"result": "opened_in_app", "item_id": None, "normalized_url": YT, "app": "youtube"}
    assert spawned(procs) == [(["vacuumtube", "--ozone-platform=wayland", "--fullscreen", "--deeplink", YT], "app:youtube")]


async def test_a_start_time_is_added_and_a_playlist_link_keeps_its_list(hub: HubContext, procs: FakeProcess) -> None:
    await play_app(hub, f"{YT}&list=PL123&index=4", start=42)
    argv = spawned(procs)[0][0]
    assert argv[-1] == f"{YT}&t=42&list=PL123" or argv[-1] == f"{YT}&list=PL123&t=42"
    assert "&list=PL123" in argv[-1] and "t=42" in argv[-1]


async def test_a_hostile_link_stays_one_argv_item_that_starts_with_https(hub: HubContext, procs: FakeProcess) -> None:
    await play_app(hub, "look: https://www.youtube.com/watch?v=--version;rm%20-rf%20/ and more; $(reboot)")
    argv = spawned(procs)[0][0]
    assert len(argv) == 5 and argv[:4] == ["vacuumtube", "--ozone-platform=wayland", "--fullscreen", "--deeplink"]
    assert argv[4].startswith("https://www.youtube.com/watch?v=") and " " not in argv[4]


async def test_a_running_app_gets_the_link_from_a_second_short_lived_process(hub: HubContext, procs: FakeProcess) -> None:
    await play_app(hub, YT)
    await play_app(hub, YT.replace(YT_ID, "aqz-KE-bpKQ"))
    names = [n for _a, n in spawned(procs)]
    assert names[0] == "app:youtube" and names[1].startswith("app:youtube:link:")


@pytest.mark.parametrize("text", ["https://example.com/page", "https://vimeo.com/76979871", "https://music.youtube.com/watch?v=abc"])
async def test_a_link_no_app_opens_plays_the_way_auto_would(hub: HubContext, procs: FakeProcess, text: str) -> None:
    r = await play_app(hub, text)
    assert r["result"] in ("starting", "opened_in_browser") and r.get("app") is None
    assert not any(n.startswith("app:") for _a, n in spawned(procs))


async def test_without_the_app_installed_the_link_falls_back_to_mpv(hub: HubContext, procs: FakeProcess, player: FakePlayer) -> None:
    procs.missing.add("vacuumtube")
    r = await play_app(hub, YT)
    assert r["result"] == "starting" and player.running
    await player.stop()


async def test_the_default_share_mode_is_not_app(hub: HubContext) -> None:
    assert hub.config.bundle.config.playback.default_share_mode == "auto"


@pytest.mark.parametrize(
    ("app", "why"),
    [("nope", "not an app"), ("browser", "not an app"), ("steamlink", "not an app")],
)
async def test_an_app_that_cannot_open_links_is_refused(hub: HubContext, app: str, why: str) -> None:
    with pytest.raises(m.ApiError) as e:
        await play_app(hub, YT, app=app)
    assert e.value.code == "invalid_args" and why in e.value.message


async def test_a_named_app_must_open_this_link_and_be_installed(hub: HubContext, procs: FakeProcess) -> None:
    hub.config.bundle.apps.append(entry(id="other", open_urls=["https://vimeo.com/"], title="Other"))
    with pytest.raises(m.ApiError, match="does not open this link"):
        await play_app(hub, YT, app="other")
    hub.config.bundle.apps.append(entry(id="gone", command=["gone"], title="Gone"))
    procs.missing.add("gone")
    with pytest.raises(m.ApiError, match="not installed"):
        await play_app(hub, YT, app="gone")
    hub.config.bundle.apps[:] = [a for a in hub.config.bundle.apps if a.id != "youtube"] + [entry(id="mine", title="Mine")]
    r = await play_app(hub, YT, app="mine")
    assert r["app"] == "mine"


# ------------------------------------------------------------------ one player at a time


async def test_opening_in_the_app_pauses_mpv_and_the_phones_play_brings_it_back_and_silences_the_app(
    hub: HubContext, player: FakePlayer, windows: FakeWindows, media: FakeMedia
) -> None:
    await start_mpv(player, windows)
    await play_app(hub, YT)
    assert player._pause and hub.playback is not None and hub.playback._home_paused
    bus = media.add("vacuumtube", "Playing")
    await cmd(hub, "playback", op="play")
    assert not player._pause, "mpv plays again"
    assert media.called("pause") == [(bus,)], "and the app is silenced"
    await player.stop()


async def test_play_now_silences_the_app_first(hub: HubContext, media: FakeMedia, player: FakePlayer) -> None:
    bus = media.add("vacuumtube", "Playing")
    other = media.add("brave", "Playing")
    await cmd(hub, "play", url="https://example.com/film.mp4", mode="now")
    assert media.called("pause") == [(bus,)], "only the app's own session, and only while it plays"
    assert other in media.found and media.found[other].status == "Playing"
    await player.stop()


async def test_a_paused_app_is_left_alone(hub: HubContext, media: FakeMedia, player: FakePlayer) -> None:
    media.add("vacuumtube", "Paused")
    await cmd(hub, "play", url="https://example.com/film.mp4", mode="now")
    assert media.called("pause") == []
    await player.stop()


async def test_home_pauses_the_app_but_not_with_home_behavior_background(hub: HubContext, media: FakeMedia, windows: FakeWindows) -> None:
    bus = media.add("vacuumtube", "Playing")
    windows.open(APP_ID)
    await cmd(hub, "nav", to="home")
    assert media.called("pause") == [(bus,)]
    media.found[bus] = types.SimpleNamespace(**{**media.found[bus].__dict__, "status": "Playing"})  # type: ignore[assignment]
    hub.config.bundle.config.playback.home_behavior = "background"
    await cmd(hub, "nav", to="home")
    assert len(media.called("pause")) == 1


async def test_the_remote_play_pause_goes_to_the_app_when_it_is_in_front(
    hub: HubContext, player: FakePlayer, windows: FakeWindows, media: FakeMedia
) -> None:
    await start_mpv(player, windows)
    await play_app(hub, YT)  # mpv is paused behind
    windows.open(APP_ID)
    assert isinstance(hub.backends.input, FakeInput)
    await cmd(hub, "key", key="playpause")
    assert player._pause, "mpv is not toggled"
    assert ("key", ("KEY_PLAYPAUSE", "tap")) in hub.backends.input.events
    windows.open("mpv")
    await cmd(hub, "key", key="playpause")
    assert not player._pause, "with mpv in front the key still drives mpv"
    await player.stop()


# ------------------------------------------------------------------ did it open? (FR-PLAY-11)


async def test_the_loading_text_shows_and_goes_when_the_apps_window_is_in_front(
    hub: HubContext, overlay: FakeOverlay, windows: FakeWindows
) -> None:
    assert hub.playback is not None
    hub.playback.app_poll_s = 0.01
    await play_app(hub, YT)
    assert overlay.called("loading") == [("Opening in YouTube…",)]
    windows.open(APP_ID)
    for _ in range(100):
        if overlay.called("clear"):
            break
        await asyncio.sleep(0.01)
    assert overlay.called("clear") and not overlay.toasts


async def test_no_window_in_time_is_an_error_on_the_tv_and_to_the_sender(hub: HubContext, overlay: FakeOverlay) -> None:
    assert hub.playback is not None
    hub.playback.app_open_timeout_s, hub.playback.app_poll_s = 0.05, 0.01
    q = hub.bus.subscribe("t")
    await play_app(hub, YT)
    for _ in range(100):
        if overlay.toasts:
            break
        await asyncio.sleep(0.01)
    assert overlay.toasts == [("YouTube did not open", "error")]
    seen = [payload for payload, _droppable in q._items]
    assert any(e.get("evt") == "toast" and e["data"] == {"level": "error", "message": "YouTube did not open"} for e in seen)


async def test_a_quick_failing_exit_is_reported_and_a_clean_exit_is_not(hub: HubContext, procs: FakeProcess, overlay: FakeOverlay) -> None:
    assert hub.playback is not None
    hub.playback.app_open_timeout_s = 30
    await play_app(hub, YT)
    await play_app(hub, YT)  # the second one is a link process; a clean exit (the app took the link) is fine
    link = next(n for _a, n in spawned(procs) if ":link:" in n)
    procs.exit(link, 0)
    await asyncio.sleep(0.02)
    assert not overlay.toasts
    procs.exit("app:youtube", 1)
    for _ in range(100):
        if overlay.toasts:
            break
        await asyncio.sleep(0.01)
    assert overlay.toasts == [("YouTube failed to start", "error")]


# ------------------------------------------------------------------ the choices (GET /api/v1/play/options)


async def test_the_app_comes_first_for_a_youtube_link_and_the_classic_three_follow(hub: HubContext) -> None:
    assert hub.playback is not None
    o = await hub.playback.play_options(f"https://youtu.be/{YT_ID}?si=x")
    assert o.normalized_url == YT and o.kind == "ytdlp"
    assert [(p.mode, p.app, p.title) for p in o.options] == [
        ("app", "youtube", "YouTube"), ("now", None, None), ("queue", None, None), ("browser", None, None),
    ]  # fmt: skip


@pytest.mark.parametrize("text", ["https://example.com/video.mp4", "https://vimeo.com/76979871", "https://example.com/page"])
async def test_any_other_link_gets_exactly_the_classic_three(hub: HubContext, text: str) -> None:
    assert hub.playback is not None
    assert [p.mode for p in (await hub.playback.play_options(text)).options] == ["now", "queue", "browser"]


async def test_a_hidden_or_missing_app_is_not_offered(hub: HubContext, procs: FakeProcess) -> None:
    assert hub.playback is not None
    procs.missing.add("vacuumtube")
    assert [p.mode for p in (await hub.playback.play_options(YT)).options] == ["now", "queue", "browser"]
    procs.missing.clear()
    next(a for a in hub.config.bundle.apps if a.id == "youtube").hidden = True
    assert [p.mode for p in (await hub.playback.play_options(YT)).options] == ["now", "queue", "browser"]


async def test_options_over_http_need_auth_and_a_link(live: Any) -> None:
    async with live.client() as anon:
        assert (await anon.get("/api/v1/play/options", params={"url": YT})).status_code == 401
    _id, token = await live.pair()
    async with live.client(token) as c:
        r = await c.get("/api/v1/play/options", params={"url": f"Watch this {YT} please"})
        assert r.status_code == 200
        assert r.json()["options"][0] == {"mode": "app", "app": "youtube", "title": "YouTube"}
        assert (await c.get("/api/v1/play/options", params={"url": "no link in here"})).status_code == 422
        assert (await c.get("/api/v1/play/options")).status_code == 422


async def test_play_with_mode_app_over_http_and_no_token_in_the_logs(
    live: Any, procs: FakeProcess, caplog: pytest.LogCaptureFixture
) -> None:
    _id, token = await live.pair()
    caplog.set_level(logging.DEBUG)
    async with live.client(token) as c:
        r = await c.post("/api/v1/play", json={"url": YT, "mode": "app", "source": "share-ios"})
    assert r.status_code == 202 and r.json()["result"] == "opened_in_app"
    lines = [rec.getMessage() for rec in caplog.records if "play_app" in rec.getMessage()]
    assert lines, "one log line per handoff"
    assert token not in caplog.text and "Authorization" not in caplog.text and "dQw4w9WgXcQ" not in " ".join(lines)


# ------------------------------------------------------------------ doctor and CLI


async def test_doctor_hints_when_the_app_is_installed_but_apps_yaml_has_no_link_entry(hub: HubContext) -> None:
    from pitv_hub.doctor import run_checks

    def status() -> Any:
        return next(r for r in results if r.id == "apps.link_app")

    results = await run_checks(hub)
    assert status().status == "ok" and "youtube" in status().detail
    hub.config.bundle.apps[:] = [a for a in hub.config.bundle.apps if a.id != "youtube"]
    results = await run_checks(hub)
    assert status().status == "warn" and "open_urls" in status().fix


def test_pitvctl_play_offers_mode_app_and_app() -> None:
    from typer.testing import CliRunner

    from pitv_hub.cli import app as cli

    out = CliRunner().invoke(cli, ["play", "--help"]).output
    assert "--app" in out and "app" in out.split("--mode")[1]


# ------------------------------------------------------------------ the fake hub (client tests rely on it)


async def test_the_fake_hub_opens_the_apps_window_and_a_playing_session(monkeypatch: pytest.MonkeyPatch, dirs: tuple[Any, Any]) -> None:
    from pitv_hub.app import build_context

    monkeypatch.setenv("PITV_FAKE_APP_WINDOWS", "1")
    cfg, state = dirs
    h = build_context(config_dir=cfg, state_dir=state, fake=True)
    assert isinstance(h.backends.windows, FakeWindows) and isinstance(h.backends.media, FakeMedia)
    await cmd(h, "play", url=YT, mode="app")
    focused = await h.backends.windows.focused()
    assert focused is not None and focused.app_id == APP_ID
    assert [p.status for p in await h.backends.media.players()] == ["Playing"]
    await cmd(h, "nav", to="home")
    assert [p.status for p in await h.backends.media.players()] == ["Paused"], "Home silences the app, as on the Pi"


async def test_the_phones_toggle_controls_the_app_when_it_is_in_front_and_mpv_otherwise(
    hub: HubContext, player: FakePlayer, windows: FakeWindows, media: FakeMedia
) -> None:
    await start_mpv(player, windows)
    await play_app(hub, YT)
    windows.open(APP_ID)
    assert isinstance(hub.backends.input, FakeInput)
    await cmd(hub, "playback", op="toggle")
    assert ("key", ("KEY_PLAYPAUSE", "tap")) in hub.backends.input.events and player._pause, "the app got the key, mpv stayed paused"
    windows.open("pitv-launcher")  # Home: nothing of the app is in front, the toggle is mpv's again
    await cmd(hub, "playback", op="toggle")
    assert not player._pause
    await player.stop()
