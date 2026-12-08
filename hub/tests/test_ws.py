from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Callable

import pytest
from websockets.asyncio.client import ClientConnection
from websockets.exceptions import ConnectionClosed, InvalidStatus

from pitv_hub.api import ws as ws_module
from pitv_hub.api.commands import CommandContext
from pitv_hub.api.models import Msg

from .conftest import Live, WsHelper

Helper = Callable[[ClientConnection], WsHelper]


async def test_upgrade_without_token_is_401(live: Live) -> None:
    with pytest.raises(InvalidStatus) as exc:
        async with live.connect(None):
            pass
    assert exc.value.response.status_code == 401
    assert json.loads(exc.value.response.body)["error"]["code"] == "unauthorized"


async def test_upgrade_with_bad_token_is_401(live: Live) -> None:
    with pytest.raises(InvalidStatus) as exc:
        async with live.connect("bad-token"):
            pass
    assert exc.value.response.status_code == 401


async def test_hello_has_full_state_snapshot(live: Live, ws_helper: Helper) -> None:
    dev_id, token = await live.pair()
    async with live.connect(token) as ws:
        hello = await ws_helper(ws).hello()
    assert hello["hub"] == {"id": live.hub.config.hub_id, "name": "Pi TV", "version": "0.1.0", "api": 1}
    assert hello["device_id"] == dev_id
    assert hello["session"].startswith("s_")
    state = hello["state"]
    assert state["foreground"] == {"app": "launcher", "app_id": "pitv-launcher"}
    assert state["playback"]["status"] == "idle"
    assert set(state) >= {"foreground", "playback", "volume", "tv", "mirroring", "apps_version", "actions_version"}


async def test_token_query_parameter_fallback(live: Live, ws_helper: Helper) -> None:
    from websockets.asyncio.client import connect

    _, token = await live.pair()
    async with connect(f"{live.ws_url}?token={token}") as ws:
        assert (await ws_helper(ws).hello())["t"] == "hello"


async def test_ping_pong(live: Live, ws_helper: Helper) -> None:
    _, token = await live.pair()
    async with live.connect(token) as ws:
        h = ws_helper(ws)
        await h.hello()
        await ws.send(json.dumps({"t": "ping", "ts": 1234}))
        pong = await h.recv()
        assert pong["t"] == "pong" and pong["ts"] == 1234 and isinstance(pong["hub_ts"], int)


async def test_unknown_command_and_invalid_args(live: Live, ws_helper: Helper) -> None:
    _, token = await live.pair()
    async with live.connect(token) as ws:
        h = ws_helper(ws)
        await h.hello()
        unknown = await h.cmd("rm_rf")
        assert unknown["ok"] is False and unknown["error"]["code"] == "unknown_command"
        invalid = await h.cmd("volume", {"op": "explode"})
        assert invalid["ok"] is False and invalid["error"]["code"] == "invalid_args"
        assert invalid["error"]["details"]["errors"]
        both = await h.cmd("key", {"key": "up", "combo": "ctrl+l"})
        assert both["error"]["code"] == "invalid_args"
        too_long = await h.cmd("text", {"text": "x" * 5000})
        assert too_long["error"]["code"] == "invalid_args"


async def test_catalog_commands_are_not_implemented_yet(live: Live, ws_helper: Helper) -> None:
    _, token = await live.pair()
    async with live.connect(token) as ws:
        h = ws_helper(ws)
        await h.hello()
        ack = await h.cmd("volume", {"op": "step", "value": 5})
        assert ack == {
            "t": "ack",
            "id": 1,
            "ok": False,
            "error": {"code": "not_implemented", "message": "Command 'volume' is not implemented in this hub version"},
        }


async def test_system_status_command_is_real(live: Live, ws_helper: Helper) -> None:
    _, token = await live.pair()
    async with live.connect(token) as ws:
        h = ws_helper(ws)
        await h.hello()
        ack = await h.cmd("system", {"op": "status"})
        assert ack["ok"] is True
        assert ack["result"]["hub_version"] == "0.1.0"


async def test_events_reach_every_connected_session(live: Live, ws_helper: Helper) -> None:
    _, t1 = await live.pair("One", "ios")
    _, t2 = await live.pair("Two", "android")
    async with live.connect(t1) as a, live.connect(t2) as b:
        ha, hb = ws_helper(a), ws_helper(b)
        await ha.hello()
        await hb.hello()
        live.hub.bus.publish("toast", {"level": "info", "message": "hi"})
        ea = await ha.wait_event("toast")
        eb = await hb.wait_event("toast")
        assert ea == eb == {"t": "evt", "evt": "toast", "data": {"level": "info", "message": "hi"}}


async def test_config_reload_pushes_apps_changed(live: Live, ws_helper: Helper, dirs: tuple) -> None:
    cfg, _ = dirs
    _, token = await live.pair()
    async with live.connect(token) as ws:
        h = ws_helper(ws)
        await h.hello()
        (cfg / "apps.yaml").write_text("apps:\n  - {id: new, title: New, kind: browser}\n")
        live.hub.config.reload()
        ev = await h.wait_event("apps_changed")
        assert ev["data"] == {"apps_version": 2}


async def test_revoked_device_gets_event_then_close_4401(live: Live, ws_helper: Helper) -> None:
    dev_id, token = await live.pair()
    _, other_token = await live.pair("Other", "android")
    async with live.connect(token) as ws, live.connect(other_token) as other:
        h, ho = ws_helper(ws), ws_helper(other)
        await h.hello()
        await ho.hello()
        live.hub.devices.revoke(dev_id)
        ev = await h.wait_event("device_revoked")
        assert ev["data"] == {"device_id": dev_id}
        with pytest.raises(ConnectionClosed) as exc:
            await h.recv()
        assert exc.value.rcvd is not None and exc.value.rcvd.code == 4401
        # the other device sees the event but stays connected
        assert (await ho.wait_event("device_revoked"))["data"] == {"device_id": dev_id}
        await other.send(json.dumps({"t": "ping", "ts": 1}))
        assert (await ho.recv())["t"] == "pong"
    # and the revoked token no longer authenticates
    with pytest.raises(InvalidStatus):
        async with live.connect(token):
            pass


async def test_closes_after_silence(live: Live, ws_helper: Helper, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ws_module, "IDLE_TIMEOUT_S", 0.3)
    _, token = await live.pair()
    async with live.connect(token) as ws:
        await ws_helper(ws).hello()
        t0 = time.monotonic()
        with pytest.raises(ConnectionClosed) as exc:
            await asyncio.wait_for(ws.recv(), 3)
        assert exc.value.rcvd is not None and exc.value.rcvd.code == ws_module.CLOSE_IDLE
        assert time.monotonic() - t0 < 2


async def test_pings_keep_the_connection_alive(live: Live, ws_helper: Helper, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ws_module, "IDLE_TIMEOUT_S", 0.4)
    _, token = await live.pair()
    async with live.connect(token) as ws:
        h = ws_helper(ws)
        await h.hello()
        for _ in range(6):
            await asyncio.sleep(0.15)
            await ws.send(json.dumps({"t": "ping", "ts": 1}))
            assert (await h.recv())["t"] == "pong"


async def test_junk_messages_are_ignored(live: Live, ws_helper: Helper) -> None:
    _, token = await live.pair()
    async with live.connect(token) as ws:
        h = ws_helper(ws)
        await h.hello()
        for junk in ("not json", '{"t":"future-thing"}', '{"t":"cmd"}', "[]"):
            await ws.send(junk)
        await ws.send(json.dumps({"t": "ping", "ts": 7}))
        assert (await h.recv())["t"] == "pong"


async def test_command_rate_limit(live: Live, ws_helper: Helper) -> None:
    _, token = await live.pair()
    async with live.connect(token) as ws:
        h = ws_helper(ws)
        await h.hello()
        for i in range(1, 121):
            await ws.send(json.dumps({"t": "cmd", "id": i, "cmd": "system", "args": {"op": "status"}}))
        codes = []
        for _ in range(120):
            msg = await h.recv(5)
            if msg["t"] == "ack":
                codes.append(None if msg["ok"] else msg["error"]["code"])
        assert "locked" in codes
        assert codes.count(None) >= 50


async def test_slow_client_is_closed_not_the_hub(live: Live, ws_helper: Helper) -> None:
    """A consumer that never reads overflows its bounded queue and is dropped (E02-S04)."""
    _, token = await live.pair()
    async with live.connect(token) as ws:
        await ws_helper(ws).hello()
        (session,) = list(live.hub.sessions._sessions.values())
        session.queue.maxsize = 5
        # fill with non-droppable events faster than the socket can drain (stop the sender by never yielding)
        for i in range(50):
            session.queue.put({"t": "evt", "evt": "toast", "data": {"level": "info", "message": str(i)}})
        assert session.queue.overflowed
    await asyncio.sleep(0.2)
    assert len(live.hub.sessions) == 0  # session cleaned up
    assert live.hub.bus.subscriber_count == 0


async def test_pointer_messages_are_counted_not_acked(live: Live, ws_helper: Helper) -> None:
    _, token = await live.pair()
    async with live.connect(token) as ws:
        h = ws_helper(ws)
        await h.hello()
        for _ in range(10):
            await ws.send(json.dumps({"t": "m", "dx": 1.5, "dy": -2}))
        await ws.send(json.dumps({"t": "ping", "ts": 1}))
        assert (await h.recv())["t"] == "pong"  # no acks for pointer messages
    assert live.hub.metrics.summarize_and_reset(1.0)["pointer_msgs_per_s"] == 10


async def test_session_closed_hook_runs_on_disconnect(live: Live, ws_helper: Helper) -> None:
    closed: list[str] = []

    async def hook(session: object) -> None:
        closed.append(session.principal.name)  # type: ignore[attr-defined]

    live.hub.hooks.session_closed.append(hook)
    _, token = await live.pair("Hooked", "ios")
    async with live.connect(token) as ws:
        await ws_helper(ws).hello()
    await asyncio.sleep(0.2)
    assert closed == ["Hooked"]


async def test_noop_command_hub_processing_p95_under_5ms(live: Live, ws_helper: Helper, monkeypatch: pytest.MonkeyPatch) -> None:
    """NFR-PERF-01 hub share: no-op command processing <= 5 ms p95 (E02-S04)."""
    monkeypatch.setattr(ws_module, "CMD_RATE_PER_S", 100_000)  # measure processing, not the rate limiter

    class Empty(Msg):
        pass

    async def noop(_ctx: CommandContext, _args: Empty) -> dict[str, object]:
        return {}

    live.hub.commands.register("noop", Empty, noop)
    _, token = await live.pair()
    rtts: list[float] = []
    async with live.connect(token) as ws:
        h = ws_helper(ws)
        await h.hello()
        for _ in range(500):
            t0 = time.perf_counter()
            ack = await h.cmd("noop")
            rtts.append((time.perf_counter() - t0) * 1000)
            assert ack["ok"] is True
    assert live.hub.metrics.recent_percentile(95) <= 5.0
    rtts.sort()
    assert rtts[int(len(rtts) * 0.95)] < 50  # loose loopback round-trip sanity check
