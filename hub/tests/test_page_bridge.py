"""Page video (E13-S11, ADR-023): the bridge route, which player is "now playing", the operations and one-player rules."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Any

import pytest
import uvicorn
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import ConnectionClosed, InvalidStatus

from pitv_hub.api import bridge as b
from pitv_hub.api import models as m
from pitv_hub.api.http import create_app
from pitv_hub.app import HubContext
from pitv_hub.backends.fake import FakeOverlay, FakePlayer, FakeWindows
from pitv_hub.clock import ManualClock
from pitv_hub.services.page_player import active_player, mpv_tracks, next_track, page_state

from .conftest import Live, WsHelper

FIXTURES = Path(__file__).resolve().parents[2] / "protocol" / "fixtures" / "bridge"
BROWSER = "brave-browser"
URL = "https://films.example.com/film/42?secret=abc"


def video(**changes: Any) -> dict[str, Any]:
    state: dict[str, Any] = json.loads((FIXTURES / "bridge_page_state.json").read_text())["state"]
    state["top_url"] = URL
    state.update(changes)
    return state


def test_bridge_fixtures_match_the_models() -> None:
    names = sorted(p.name for p in FIXTURES.glob("*.json"))
    assert len(names) == 6
    for name in names:
        raw = json.loads((FIXTURES / name).read_text())
        model: m.Msg = b.BridgeCmd.model_validate(raw) if raw["t"] == "page_cmd" else b.INCOMING.validate_python(raw)
        dumped = model.model_dump(mode="json")
        for key, value in raw.items():
            assert (dumped[key] is None) == (value is None), (name, key)


@pytest.mark.parametrize(
    ("page", "foreground", "expected"),
    [
        (True, BROWSER, "page"),
        (True, "pitv-launcher", "mpv"),
        (True, "mpv", "mpv"),
        (True, "chromium", "mpv"),
        (False, BROWSER, "mpv"),
        (False, "", "mpv"),
    ],
)
def test_active_player(page: bool, foreground: str, expected: str) -> None:
    v = b.PageVideo.model_validate(video()) if page else None
    assert active_player(v, foreground, BROWSER) == expected


def test_page_state_maps_a_video_onto_playback() -> None:
    st = page_state(b.PageVideo.model_validate(video(media_title=None)))
    assert st.player == "page" and st.status == "playing" and st.paused is False
    assert st.item is not None and st.item.id == "page" and st.item.title == "A Film - Films" and st.item.source == "browser"
    assert st.queue == [] and st.page is not None
    assert (st.page.origin, st.page.top_host) == ("player.example.com", "films.example.com")
    live = page_state(b.PageVideo.model_validate(video(live=True, status="ended")))
    assert live.duration is None and live.live and live.paused and live.status == "paused"
    assert page_state(b.PageVideo.model_validate(video(status="loading"))).status == "loading"


def test_reported_tracks_are_bounded_and_artwork_must_be_a_web_address() -> None:
    many = [{"id": str(i), "label": "x" * 200, "selected": False} for i in range(80)]
    v = b.PageVideo.model_validate(video(tracks={"subtitles": many}, artwork="data:image/png;base64,AAAA"))
    assert v.tracks is not None and v.tracks.subtitles is not None
    assert len(v.tracks.subtitles) == 50 and len(v.tracks.subtitles[0].label) == 80 and v.tracks.audio is None
    assert v.artwork is None


def test_mpv_tracks_from_the_track_list() -> None:
    tracks = mpv_tracks(
        [
            {"type": "video", "id": 1},
            {"type": "audio", "id": 1, "lang": "en", "selected": True},
            {"type": "audio", "id": 2, "title": "Commentary", "lang": "en"},
            {"type": "sub", "id": 1},
        ]
    )
    assert tracks is not None and tracks.quality is None
    assert [(t.id, t.label, t.selected) for t in tracks.audio or []] == [("1", "en", True), ("2", "Commentary", False)]
    assert [(t.id, t.label) for t in tracks.subtitles or []] == [("1", "#1")]
    assert mpv_tracks(None) is None


def test_next_track_cycles_and_subtitles_pass_through_off() -> None:
    items = [m.Track(id="a", label="A", selected=True), m.Track(id="b", label="B")]
    assert next_track(items, with_off=False) == "b"
    items = [m.Track(id="a", label="A"), m.Track(id="b", label="B", selected=True)]
    assert next_track(items, with_off=False) == "a"
    assert next_track(items, with_off=True) is None
    assert next_track([m.Track(id="a", label="A")], with_off=True) == "a"  # nothing selected = Off


# ------------------------------------------------------------- live: admin route


class Extension:
    """The extension's end of the bridge: records the operations and answers them."""

    def __init__(self, ws: ClientConnection) -> None:
        self.ws = ws
        self.ops: list[tuple[str, Any]] = []
        self.error: str | None = None
        self.silent = False
        self.state: dict[str, Any] = video()
        self.task = asyncio.create_task(self._serve())

    async def _serve(self) -> None:
        with contextlib.suppress(ConnectionClosed):
            async for raw in self.ws:
                msg = json.loads(raw)
                self.ops.append((msg["op"], msg.get("value")))
                if self.silent:
                    continue
                ok = self.error is None
                await self.ws.send(json.dumps({"t": "page_ack", "id": msg["id"], "ok": ok, **({} if ok else {"error": self.error})}))

    async def report(self, **changes: Any) -> None:
        self.state.update(changes)
        await self.ws.send(json.dumps({"t": "page_state", "state": self.state}))

    async def gone(self) -> None:
        await self.ws.send(json.dumps({"t": "page_state", "state": None}))

    @property
    def names(self) -> list[str]:
        return [o for o, _ in self.ops]


class Admin:
    def __init__(self, hub: HubContext, port: int) -> None:
        self.hub = hub
        self.url = f"ws://127.0.0.1:{port}{b.PATH}"
        self.base = f"http://127.0.0.1:{port}"

    def connect(self, token: str | None = None) -> Any:
        token = token if token is not None else self.hub.admin.path.read_text().strip()
        return connect(self.url, additional_headers={"Authorization": f"Bearer {token}"}, open_timeout=5)


@pytest.fixture
async def admin(hub: HubContext) -> AsyncIterator[Admin]:
    config = uvicorn.Config(create_app(hub, "admin"), host="127.0.0.1", port=0, log_config=None, lifespan="off")
    server = uvicorn.Server(config)
    server.capture_signals = contextlib.nullcontext  # type: ignore[method-assign,assignment]
    task = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.01)
    try:
        yield Admin(hub, server.servers[0].sockets[0].getsockname()[1])
    finally:
        server.should_exit = True
        await task


async def until(condition: Callable[[], object], timeout: float = 3.0) -> None:
    async with asyncio.timeout(timeout):
        while not condition():
            await asyncio.sleep(0.01)


def windows(hub: HubContext) -> FakeWindows:
    assert isinstance(hub.backends.windows, FakeWindows)
    return hub.backends.windows


def player(hub: HubContext) -> FakePlayer:
    assert isinstance(hub.backends.player, FakePlayer)
    return hub.backends.player


async def front(hub: HubContext, app_id: str) -> None:
    windows(hub).close_window(app_id)
    windows(hub).open(app_id, app_id)
    assert hub.windows_service is not None
    await hub.windows_service.poll_once()


@contextlib.asynccontextmanager
async def extension(admin: Admin, *, in_front: bool = True) -> AsyncIterator[Extension]:
    async with admin.connect() as ws:
        ext = Extension(ws)
        try:
            if in_front:
                await front(admin.hub, BROWSER)
            await ext.report()
            await until(lambda: admin.hub.page_bridge is not None and admin.hub.page_bridge.video is not None)
            yield ext
        finally:
            ext.task.cancel()


def playback(hub: HubContext) -> m.PlaybackState:
    return hub.state.state.playback


async def test_the_lan_port_has_no_bridge_even_with_the_admin_token(live: Live) -> None:
    token = live.hub.admin.path.read_text().strip()
    url = f"ws://127.0.0.1:{live.port}{b.PATH}"
    with pytest.raises(InvalidStatus) as err:
        await connect(url, additional_headers={"Authorization": f"Bearer {token}"}, open_timeout=5)
    assert err.value.response.status_code == 404
    async with live.client(token) as c:
        assert (await c.get(b.PATH)).status_code == 404


async def test_the_bridge_needs_the_admin_token(admin: Admin) -> None:
    _dev, device_token = admin.hub.devices.add("phone", "ios")
    for token in (device_token, "nonsense", ""):
        with pytest.raises(InvalidStatus) as err:
            await admin.connect(token)
        assert err.value.response.status_code == 401


async def test_a_newer_connection_replaces_the_older(admin: Admin) -> None:
    async with admin.connect() as first:
        await until(lambda: admin.hub.page_bridge is not None and admin.hub.page_bridge.connected)
        async with admin.connect() as second:
            with pytest.raises(ConnectionClosed) as closed:
                await asyncio.wait_for(first.recv(), 3)
            assert closed.value.rcvd is not None and closed.value.rcvd.code == 4409
            await second.send(json.dumps({"t": "page_state", "state": video()}))
            assert admin.hub.page_bridge is not None
            await until(lambda: admin.hub.page_bridge.video is not None)  # type: ignore[union-attr]
            assert admin.hub.page_bridge.connected


async def test_bad_messages_are_dropped_and_logged_once(admin: Admin, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.WARNING, "pitv.page")
    async with admin.connect() as ws:
        for junk in ("not json", json.dumps({"t": "eval", "code": "1"}), "x" * (b.MAX_MESSAGE + 1)):
            await ws.send(junk)
        await ws.send(json.dumps({"t": "page_state", "state": video()}))
        assert admin.hub.page_bridge is not None
        await until(lambda: admin.hub.page_bridge.video is not None)  # type: ignore[union-attr]
    assert sum("dropped a message" in r.message for r in caplog.records) == 1


async def test_the_page_video_is_now_playing_only_while_the_browser_is_in_front(admin: Admin) -> None:
    hub = admin.hub
    async with extension(admin, in_front=False):
        assert playback(hub).player != "page"
        await front(hub, BROWSER)
        assert playback(hub).player == "page" and playback(hub).position == 613.5
        await front(hub, "pitv-launcher")
        assert playback(hub).player == "mpv" and playback(hub).status == "idle"
        await front(hub, BROWSER)
        assert playback(hub).player == "page"
    await until(lambda: playback(hub).player == "mpv")  # the extension disconnected


async def test_a_playing_video_that_stops_reporting_is_dropped(admin: Admin) -> None:
    hub = admin.hub
    assert hub.page_bridge is not None
    hub.page_bridge.stale_s = 0.2
    async with extension(admin) as ext:
        await until(lambda: playback(hub).player == "mpv")
        await ext.report(status="paused")  # a paused video has nothing to report: it stays
        await until(lambda: playback(hub).player == "page")
        await asyncio.sleep(0.4)
        assert playback(hub).player == "page"


async def test_events_reach_phones_and_the_page_url_and_token_are_never_logged(
    live: Live, admin: Admin, ws_helper: Callable[[ClientConnection], WsHelper], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, "pitv")
    _dev, token = await live.pair()
    async with live.connect(token) as raw:
        phone = ws_helper(raw)
        await phone.hello()
        async with extension(admin):
            while (evt := await phone.wait_event("playback"))["data"]["player"] != "page":
                pass
            assert evt["data"]["tracks"]["quality"][2]["label"] == "1080p"
            assert evt["data"]["page"]["top_host"] == "films.example.com"
    # the hub's own records only: the test's WebSocket clients log every frame at DEBUG
    text = " ".join(json.dumps({k: str(v) for k, v in r.__dict__.items()}) for r in caplog.records if r.name.startswith("pitv"))
    admin_token = admin.hub.admin.path.read_text().strip()
    assert "page_video" in text and "player.example.com" in text
    assert "secret=abc" not in text and "/film/42" not in text and admin_token not in text and token not in text


async def command(hub: HubContext, args: dict[str, Any], session: str | None = None) -> dict[str, Any]:
    from pitv_hub.api.auth import ADMIN_PRINCIPAL
    from pitv_hub.api.commands import CommandContext

    return await hub.commands.dispatch("playback", args, CommandContext(hub=hub, principal=ADMIN_PRINCIPAL, session=session))


async def error_of(hub: HubContext, args: dict[str, Any]) -> m.ApiError:
    with pytest.raises(m.ApiError) as err:
        await command(hub, args)
    return err.value


async def test_each_operation_reaches_the_extension(admin: Admin) -> None:
    hub = admin.hub
    async with extension(admin) as ext:
        await command(hub, {"op": "toggle"})
        await ext.report(status="paused")
        await until(lambda: playback(hub).status == "paused")
        for args in (
            {"op": "toggle"},
            {"op": "pause"},
            {"op": "play"},
            {"op": "seek"},
            {"op": "seek", "value": -30},
            {"op": "seek_to", "value": 120},
            {"op": "speed", "value": 9},
            {"op": "fill", "value": True},
            {"op": "stop"},
        ):
            await command(hub, args)
        assert ext.ops == [
            ("pause", None),
            ("play", None),
            ("pause", None),
            ("play", None),
            ("seek", 10.0),
            ("seek", -30.0),
            ("seek_to", 120.0),
            ("speed", 3.0),
            ("fill", True),
            ("stop", None),
        ]
        for bad in ({"op": "seek_to"}, {"op": "speed", "value": True}, {"op": "fill", "value": 1}, {"op": "seek", "value": "far"}):
            assert (await error_of(hub, bad)).code == "invalid_args"


async def test_choosing_and_cycling_tracks(admin: Admin) -> None:
    hub = admin.hub
    assert isinstance(hub.backends.overlay, FakeOverlay)
    async with extension(admin) as ext:
        await command(hub, {"op": "select_track", "value": {"kind": "subtitles", "id": "2:Polski pełne"}})
        await command(hub, {"op": "select_track", "value": {"kind": "subtitles", "id": None}})
        await command(hub, {"op": "subtitles"})  # English full is selected: the next one
        await command(hub, {"op": "audio_track"})
        assert [v["id"] for _, v in ext.ops] == ["2:Polski pełne", None, "2:Polski pełne", "Studio One (dub)"]
        shown = [a[0] for a in hub.backends.overlay.called("toast")]
        assert shown[:2] == ["Subtitles: Polski pełne", "Subtitles off"] and shown[3] == "Audio: Studio One (dub)"
        unknown = await error_of(hub, {"op": "select_track", "value": {"kind": "audio", "id": "nope"}})
        assert unknown.code == "invalid_args" and unknown.details == {"reason": "unknown_track"}
        assert (await error_of(hub, {"op": "select_track", "value": {"kind": "audio", "id": None}})).code == "invalid_args"
        await ext.report(tracks={"subtitles": None, "audio": None, "quality": None})
        await until(lambda: playback(hub).tracks is not None and playback(hub).tracks.quality is None)  # type: ignore[union-attr]
        none = await error_of(hub, {"op": "select_track", "value": {"kind": "quality", "id": "720p"}})
        assert none.details == {"reason": "no_tracks"}
        assert (await error_of(hub, {"op": "subtitles"})).details == {"reason": "no_tracks"}


async def test_errors_from_the_extension(admin: Admin) -> None:
    hub = admin.hub
    assert hub.page_bridge is not None
    async with extension(admin) as ext:
        ext.error = "unsupported"
        assert (await error_of(hub, {"op": "next"})).code == "not_implemented"
        ext.error = "gone"
        gone = await error_of(hub, {"op": "pause"})
        assert gone.code == "unavailable" and gone.details == {"reason": "gone"}
        ext.error = "blocked"
        session_events: list[tuple[str, str, dict[str, Any]]] = []
        hub.sessions.tell = lambda sid, evt, data: session_events.append((sid, evt, data))  # type: ignore[method-assign]
        with pytest.raises(m.ApiError) as blocked:
            await command(hub, {"op": "play"}, session="s_1")
        assert blocked.value.code == "unavailable" and blocked.value.details == {"reason": "blocked_by_browser"}
        assert session_events == [("s_1", "toast", {"level": "warn", "message": "The browser needs a tap on the video first"})]
        ext.error, ext.silent = None, True
        hub.page_bridge.ack_timeout_s = 0.1
        assert (await error_of(hub, {"op": "pause"})).code == "timeout"


async def test_after_a_reconnect_operations_work_again(admin: Admin) -> None:
    hub = admin.hub
    async with extension(admin):
        pass
    await until(lambda: playback(hub).player == "mpv")
    assert (await error_of(hub, {"op": "toggle"})).code == "not_found"  # no page video and nothing in mpv
    async with extension(admin) as ext:
        await command(hub, {"op": "pause"})
        assert ext.names == ["pause"]


async def test_scrubbing_a_page_video_seeks_at_most_four_times_a_second(admin: Admin) -> None:
    hub = admin.hub
    async with extension(admin) as ext:
        await command(hub, {"op": "scrub", "value": {"phase": "begin", "position": 600}})
        for i in range(10):
            await command(hub, {"op": "scrub", "value": {"phase": "move", "position": 610 + i}})
            await asyncio.sleep(0.02)
        assert ext.names.count("seek_to") <= 2
        await command(hub, {"op": "scrub", "value": {"phase": "end", "position": 619}})
        assert ext.ops[0] == ("pause", None) and ext.ops[-2:] == [("seek_to", 619.0), ("play", None)]
        await command(hub, {"op": "scrub", "value": {"phase": "begin"}})
        await command(hub, {"op": "scrub", "value": {"phase": "move", "position": 30}})
        await command(hub, {"op": "scrub", "value": {"phase": "cancel"}})
        assert ext.ops[-2] == ("seek_to", 613.5)
        await ext.report(live=True)
        await until(lambda: playback(hub).live)
        assert (await error_of(hub, {"op": "scrub", "value": {"phase": "begin"}})).code == "invalid_args"


async def play(hub: HubContext, url: str) -> None:
    from pitv_hub.api.auth import ADMIN_PRINCIPAL
    from pitv_hub.api.commands import CommandContext

    await hub.commands.dispatch("play", {"url": url, "mode": "now"}, CommandContext(hub=hub, principal=ADMIN_PRINCIPAL))


async def test_starting_and_resuming_mpv_pauses_the_page_video_first(admin: Admin) -> None:
    hub = admin.hub
    order: list[str] = []
    async with extension(admin) as ext:
        fake = player(hub)
        start = fake.start

        async def started(url: str, opts: Any) -> None:
            order.extend([*ext.names, "mpv start"])
            await start(url, opts)

        fake.start = started  # type: ignore[method-assign]
        await play(hub, "https://example.com/video.mp4")
        assert order == ["pause", "mpv start"]
        await fake.stop()


async def test_home_pauses_the_page_video_unless_background(admin: Admin) -> None:
    hub = admin.hub
    assert hub.windows_service is not None
    windows(hub).open("pitv-launcher", "launcher")
    async with extension(admin) as ext:
        hub.config.bundle.config.playback.home_behavior = "background"
        await hub.windows_service.navigate("home")
        assert ext.names == []
        await front(hub, BROWSER)
        hub.config.bundle.config.playback.home_behavior = "pause"
        await hub.windows_service.navigate("home")
        assert ext.names == ["pause"]
        assert playback(hub).player == "mpv"


async def test_a_silent_browser_does_not_delay_home(admin: Admin) -> None:
    hub = admin.hub
    assert hub.windows_service is not None and isinstance(hub.clock, ManualClock)
    windows(hub).open("pitv-launcher", "launcher")
    async with extension(admin) as ext:
        ext.silent = True
        async with asyncio.timeout(1.0):
            await hub.windows_service.navigate("home")
        assert ext.names == ["pause"]


async def test_mpv_has_the_same_menus(hub: HubContext) -> None:
    fake = player(hub)
    fake.start_delay_s = 0.01
    fake.tracks = [
        {"type": "video", "id": 1, "selected": True},
        {"type": "audio", "id": 1, "lang": "en", "selected": True},
        {"type": "audio", "id": 2, "title": "Commentary"},
        {"type": "sub", "id": 1, "lang": "en"},
    ]
    await play(hub, "https://example.com/video.mp4")
    await until(lambda: playback(hub).tracks is not None and playback(hub).status == "playing")
    tracks = playback(hub).tracks
    assert playback(hub).player == "mpv" and tracks is not None and tracks.quality is None
    assert [t.label for t in tracks.audio or []] == ["en", "Commentary"]
    await command(hub, {"op": "select_track", "value": {"kind": "audio", "id": "2"}})
    await until(lambda: [t.selected for t in playback(hub).tracks.audio] == [False, True])  # type: ignore[union-attr]
    await command(hub, {"op": "select_track", "value": {"kind": "subtitles", "id": "1"}})
    await command(hub, {"op": "select_track", "value": {"kind": "subtitles", "id": None}})
    sets = [a for a in fake.called("command") if a[0] == "set_property" and a[1] in ("sid", "aid")]
    assert [(a[1], a[2]) for a in sets] == [("aid", 2), ("sid", 1), ("sid", "no")]
    assert (await error_of(hub, {"op": "select_track", "value": {"kind": "quality", "id": "1"}})).details == {"reason": "no_tracks"}
    assert (await error_of(hub, {"op": "fill", "value": True})).code == "invalid_args"
    await fake.stop()


async def test_page_status_and_dump(admin: Admin) -> None:
    import httpx

    headers = {"Authorization": f"Bearer {admin.hub.admin.path.read_text().strip()}"}
    async with httpx.AsyncClient(base_url=admin.base, headers=headers, timeout=5) as c:
        assert (await c.get("/api/v1/admin/page")).json()["connected"] is False
        assert (await c.post("/api/v1/admin/page/dump")).status_code == 503
        async with extension(admin) as ext:
            st = (await c.get("/api/v1/admin/page")).json()
            assert st["connected"] and st["video"]["adapter"] == "venom"
            assert (await c.post("/api/v1/admin/page/dump")).status_code == 200
            assert ext.names == ["dump"]


async def test_a_binary_frame_is_ignored(admin: Admin) -> None:
    async with extension(admin) as ext:
        await ext.ws.send(b"\x00\x01")
        await ext.report(status="paused")
        await until(lambda: playback(admin.hub).status == "paused")
        assert admin.hub.page_bridge is not None and admin.hub.page_bridge.connected
