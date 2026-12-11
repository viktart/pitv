"""E15-S03: browser pairing with an HttpOnly session cookie, the Origin rule, logout, and log hygiene."""

from __future__ import annotations

import io
import json
import logging
from http.cookies import SimpleCookie
from typing import Any

import httpx
import pytest
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed, InvalidStatus

from pitv_hub.api.auth import SESSION_COOKIE, cookie_credential
from pitv_hub.api.http import create_app
from pitv_hub.api.models import ApiError
from pitv_hub.app import HubContext, build_context
from pitv_hub.logsetup import configure_logging, redact

from .conftest import Live

COOKIE_PAIRING = {"session": "cookie"}


async def cookie_pair(
    live: Live, *, origin: str | None = "own", name: str = "Browser", body: dict[str, Any] | None = None
) -> httpx.Response:
    """Real pairing flow as a browser does it; returns the confirm response."""
    async with live.client() as c:
        r = await c.post("/api/v1/pair/start", json={"device_name": name, "platform": "web"})
        assert r.status_code == 200, r.text
        assert live.overlay.pairing is not None
        payload = {"pairing_id": r.json()["pairing_id"], "code": live.overlay.pairing[0], **(COOKIE_PAIRING if body is None else body)}
        headers = {} if origin is None else {"Origin": live.base if origin == "own" else origin}
        return await c.post("/api/v1/pair/confirm", json=payload, headers=headers)


def session_value(resp: httpx.Response) -> str:
    jar: SimpleCookie = SimpleCookie()
    jar.load(resp.headers["set-cookie"])
    return jar[SESSION_COOKIE].value


def browser(live: Live, token: str, origin: str | None = "own") -> httpx.AsyncClient:
    headers = {"Cookie": f"{SESSION_COOKIE}={token}"}
    if origin is not None:
        headers["Origin"] = live.base if origin == "own" else origin
    return httpx.AsyncClient(base_url=live.base, headers=headers, timeout=5)


async def paired_browser(live: Live) -> tuple[str, str]:
    """(device_id, cookie token) for a freshly paired web device."""
    r = await cookie_pair(live)
    assert r.status_code == 200, r.text
    return r.json()["device_id"], session_value(r)


# ------------------------------------------------------------------------- pairing


async def test_cookie_pairing_sets_a_httponly_cookie_and_keeps_the_token_out_of_the_body(live: Live) -> None:
    r = await cookie_pair(live)
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"device_id", "hub"} and "token" not in body
    cookie = r.headers["set-cookie"].lower()
    for part in (f"{SESSION_COOKIE}=", "httponly", "samesite=strict", "path=/api/v1", "max-age=31536000"):
        assert part in cookie, (part, cookie)
    assert "secure" not in cookie  # plain-http hub
    assert r.headers["cache-control"] == "no-store"
    token = session_value(r)
    dev = live.hub.devices.authenticate(token)  # the cookie value is the device token
    assert dev is not None and dev.id == body["device_id"] and dev.platform == "web"


async def test_native_pairing_is_unchanged(live: Live) -> None:
    async with live.client() as c:
        r = await c.post("/api/v1/pair/start", json={"device_name": "Phone", "platform": "ios"})
        assert live.overlay.pairing is not None
        done = await c.post("/api/v1/pair/confirm", json={"pairing_id": r.json()["pairing_id"], "code": live.overlay.pairing[0]})
    assert done.status_code == 200 and done.json()["token"] and "set-cookie" not in done.headers


async def test_the_cookie_is_secure_when_the_hub_serves_tls(dirs: Any, clock: Any) -> None:
    cfg, state = dirs
    cfg.mkdir(parents=True)
    (cfg / "config.yaml").write_text("hub:\n  id: x\n  tls: true\n")
    hub = build_context(config_dir=cfg, state_dir=state, fake=True, clock=clock)
    async with _asgi(hub, "https://pitv.local:8765") as c:
        r = await c.post("/api/v1/pair/start", json={"device_name": "B", "platform": "web"})
        done = await c.post(
            "/api/v1/pair/confirm",
            json={"pairing_id": r.json()["pairing_id"], "code": _code(hub), "session": "cookie"},
            headers={"Origin": "https://pitv.local:8765"},
        )
    assert done.status_code == 200, done.text
    assert "secure" in done.headers["set-cookie"].lower()


def _code(hub: HubContext) -> str:
    overlay: Any = hub.backends.overlay
    return str(overlay.pairing[0])


def _asgi(hub: HubContext, base: str, ip: str = "192.168.1.50", channel: str = "lan") -> httpx.AsyncClient:
    transport = httpx.ASGITransport(app=create_app(hub, channel), client=(ip, 5555))  # type: ignore[arg-type]
    return httpx.AsyncClient(transport=transport, base_url=base)


@pytest.mark.parametrize("origin", [None, "http://evil.example", "null", "http://127.0.0.1:1", "https://127.0.0.1"])
async def test_cookie_pairing_needs_the_hubs_own_origin(live: Live, origin: str | None) -> None:
    r = await cookie_pair(live, origin=origin)
    assert r.status_code == 403 and "set-cookie" not in r.headers
    assert r.json()["error"] == {"code": "forbidden_source", "message": "Cross-origin request refused", "details": {"reason": "origin"}}
    assert live.hub.devices.list() == []  # nothing was paired


async def test_a_wrong_origin_does_not_spend_a_pairing_attempt(live: Live) -> None:
    async with live.client() as c:
        r = await c.post("/api/v1/pair/start", json={"device_name": "B", "platform": "web"})
        assert live.overlay.pairing is not None
        payload = {"pairing_id": r.json()["pairing_id"], "code": live.overlay.pairing[0], "session": "cookie"}
        assert (await c.post("/api/v1/pair/confirm", json=payload, headers={"Origin": "http://evil.example"})).status_code == 403
        assert (await c.post("/api/v1/pair/confirm", json=payload, headers={"Origin": live.base})).status_code == 200


async def test_cookie_pairing_is_refused_when_the_web_client_is_off(dirs: Any, clock: Any) -> None:
    cfg, state = dirs
    cfg.mkdir(parents=True)
    (cfg / "config.yaml").write_text("hub:\n  id: x\nweb:\n  enabled: false\n")
    hub = build_context(config_dir=cfg, state_dir=state, fake=True, clock=clock)
    async with _asgi(hub, "http://pitv.local:8765") as c:
        r = await c.post("/api/v1/pair/start", json={"device_name": "B", "platform": "web"})
        done = await c.post(
            "/api/v1/pair/confirm",
            json={"pairing_id": r.json()["pairing_id"], "code": _code(hub), "session": "cookie"},
            headers={"Origin": "http://pitv.local:8765"},
        )
    assert done.status_code == 422 and done.json()["error"]["code"] == "invalid_args" and "set-cookie" not in done.headers


# -------------------------------------------------------------------- cookie auth (HTTP)


async def test_the_cookie_authenticates_http_routes(live: Live) -> None:
    dev_id, token = await paired_browser(live)
    async with browser(live, token) as c:
        r = await c.get("/api/v1/devices")
        assert r.status_code == 200 and r.json()["devices"][0] == {
            **r.json()["devices"][0],
            "id": dev_id,
            "platform": "web",
            "is_self": True,
        }
        assert (await c.get("/api/v1/state")).status_code == 200
        assert (await c.delete("/api/v1/devices/d_nope")).status_code == 404  # a POST-like request with the right Origin gets through
    async with browser(live, token, origin=None) as c:
        assert (await c.get("/api/v1/state")).status_code == 200  # same-origin GETs carry no Origin in browsers


@pytest.mark.parametrize("origin", ["http://evil.example", "null", "http://127.0.0.1:1", "https://127.0.0.1"])
async def test_a_wrong_origin_is_refused_even_for_get(live: Live, origin: str) -> None:
    _, token = await paired_browser(live)
    async with browser(live, token, origin=origin) as c:
        r = await c.get("/api/v1/state")
    assert r.status_code == 403 and r.json()["error"]["details"] == {"reason": "origin"}


async def test_state_changing_requests_need_an_origin(live: Live) -> None:
    _, token = await paired_browser(live)
    async with browser(live, token, origin=None) as c:
        for method, path in (
            ("POST", "/api/v1/apps/x/launch"),
            ("DELETE", "/api/v1/devices/d_nope"),
            ("POST", "/api/v1/system/restart_hub"),
        ):
            r = await c.request(method, path, json={} if method == "POST" else None)
            assert r.status_code == 403 and r.json()["error"]["details"] == {"reason": "origin"}, (method, path)
    assert live.hub.backends.system.calls == []  # type: ignore[attr-defined]  # nothing ran


async def test_bearer_clients_are_unaffected_by_the_origin_rule(live: Live) -> None:
    _, token = await live.pair("Phone", "ios")
    async with live.client(token) as c:
        assert (await c.get("/api/v1/state", headers={"Origin": "http://evil.example"})).status_code == 200
        assert (await c.delete("/api/v1/devices/d_nope")).status_code == 404  # no Origin at all, still fine


async def test_an_authorization_header_wins_over_the_cookie(live: Live) -> None:
    _, token = await paired_browser(live)
    async with browser(live, token) as c:
        assert (await c.get("/api/v1/state", headers={"Authorization": "Bearer nope"})).status_code == 401


async def test_cookie_and_native_sessions_live_side_by_side(live: Live) -> None:
    web_id, web_token = await paired_browser(live)
    ios_id, ios_token = await live.pair("Phone", "ios")
    async with browser(live, web_token) as web, live.client(ios_token) as ios:
        assert (await web.get("/api/v1/state")).status_code == 200
        assert (await ios.get("/api/v1/state")).status_code == 200
        platforms = {d["id"]: d["platform"] for d in (await ios.get("/api/v1/devices")).json()["devices"]}
        assert platforms == {web_id: "web", ios_id: "ios"}
        assert (await ios.delete(f"/api/v1/devices/{web_id}")).status_code == 204  # the phone revokes the browser
        assert (await web.get("/api/v1/state")).status_code == 401
        assert (await ios.get("/api/v1/state")).status_code == 200


async def test_the_web_client_switch_turns_cookie_auth_off_but_not_bearer(live: Live) -> None:
    _, web_token = await paired_browser(live)
    _, ios_token = await live.pair("Phone", "ios")
    cfg = live.hub.config.config_dir
    (cfg / "config.yaml").write_text("hub:\n  id: x\nweb:\n  enabled: false\n")
    live.hub.config.reload()
    async with browser(live, web_token) as web, live.client(ios_token) as ios:
        r = await web.get("/api/v1/state")
        assert r.status_code == 401 and r.json()["error"]["code"] == "unauthorized"
        assert (await ios.get("/api/v1/state")).status_code == 200
        assert (
            await ios.get("/api/v1/state", headers={"Cookie": f"{SESSION_COOKIE}={web_token}"})
        ).status_code == 200  # bearer still decides
    (cfg / "config.yaml").write_text("hub:\n  id: x\n")
    live.hub.config.reload()
    async with browser(live, web_token) as web:
        assert (await web.get("/api/v1/state")).status_code == 200


async def test_the_admin_socket_never_accepts_the_cookie(live: Live) -> None:
    _, token = await paired_browser(live)
    transport = httpx.ASGITransport(app=create_app(live.hub, "admin"))
    async with httpx.AsyncClient(transport=transport, base_url="http://hub") as c:
        r = await c.get("/api/v1/state", headers={"Cookie": f"{SESSION_COOKIE}={token}", "Origin": "http://hub"})
    assert r.status_code == 401


# ---------------------------------------------------------------------------- logout


async def test_logout_clears_the_cookie_and_keeps_the_device(live: Live) -> None:
    dev_id, token = await paired_browser(live)
    async with browser(live, token) as c:
        r = await c.post("/api/v1/session/logout")
        assert r.status_code == 204 and r.content == b""
        cleared = r.headers["set-cookie"].lower()
        assert f"{SESSION_COOKIE}=" in cleared and "max-age=0" in cleared and "path=/api/v1" in cleared and "httponly" in cleared
        assert (await c.get("/api/v1/state")).status_code == 200  # we kept sending the old value: the device is still paired
    assert live.hub.devices.authenticate(token) is not None and dev_id


async def test_logout_with_revoke_revokes_the_device(live: Live) -> None:
    dev_id, token = await paired_browser(live)
    async with browser(live, token) as c:
        r = await c.post("/api/v1/session/logout", json={"revoke": True})
        assert r.status_code == 204 and "max-age=0" in r.headers["set-cookie"].lower()
        assert (await c.get("/api/v1/state")).status_code == 401
    assert live.hub.devices.authenticate(token) is None
    assert dev_id not in {d.id for d in live.hub.devices.list()}


async def test_logout_needs_a_session_and_the_origin(live: Live) -> None:
    _, token = await paired_browser(live)
    async with live.client() as anon:
        assert (await anon.post("/api/v1/session/logout")).status_code == 401
    async with browser(live, token, origin=None) as c:
        r = await c.post("/api/v1/session/logout", json={"revoke": True})
        assert r.status_code == 403
    assert live.hub.devices.authenticate(token) is not None  # nothing was revoked


# -------------------------------------------------------------------- WebSocket upgrade


async def test_websocket_accepts_the_cookie_with_the_hubs_origin(live: Live) -> None:
    dev_id, token = await paired_browser(live)
    async with connect(live.ws_url, additional_headers={"Cookie": f"{SESSION_COOKIE}={token}", "Origin": live.base}, open_timeout=5) as ws:
        hello = json.loads(await ws.recv())
    assert hello["t"] == "hello" and hello["device_id"] == dev_id


@pytest.mark.parametrize("origin", [None, "http://evil.example", "null", "https://127.0.0.1"])
async def test_websocket_refuses_the_cookie_without_the_hubs_origin(live: Live, origin: str | None) -> None:
    _, token = await paired_browser(live)
    headers = {"Cookie": f"{SESSION_COOKIE}={token}"}
    if origin is not None:
        headers["Origin"] = origin
    with pytest.raises(InvalidStatus) as exc:
        await connect(live.ws_url, additional_headers=headers, open_timeout=5).__aenter__()
    assert exc.value.response.status_code == 403
    assert json.loads(exc.value.response.body or b"{}")["error"]["details"] == {"reason": "origin"}


async def test_websocket_bearer_still_ignores_origin(live: Live) -> None:
    _, token = await live.pair("Phone", "ios")
    headers = {"Authorization": f"Bearer {token}", "Origin": "http://evil.example"}
    async with connect(live.ws_url, additional_headers=headers, open_timeout=5) as ws:
        assert json.loads(await ws.recv())["t"] == "hello"


async def test_websocket_cookie_needs_the_web_client_switch(live: Live) -> None:
    _, token = await paired_browser(live)
    cfg = live.hub.config.config_dir
    (cfg / "config.yaml").write_text("hub:\n  id: x\nweb:\n  enabled: false\n")
    live.hub.config.reload()
    with pytest.raises(InvalidStatus) as exc:
        await connect(
            live.ws_url, additional_headers={"Cookie": f"{SESSION_COOKIE}={token}", "Origin": live.base}, open_timeout=5
        ).__aenter__()
    assert exc.value.response.status_code == 401


async def test_revoking_a_cookie_device_closes_its_socket_with_4401(live: Live) -> None:
    dev_id, token = await paired_browser(live)
    async with connect(live.ws_url, additional_headers={"Cookie": f"{SESSION_COOKIE}={token}", "Origin": live.base}, open_timeout=5) as ws:
        await ws.recv()  # hello
        async with live.client() as c:
            _, other = await live.pair("Phone", "ios")
            assert (await c.delete(f"/api/v1/devices/{dev_id}", headers={"Authorization": f"Bearer {other}"})).status_code == 204
        events = []
        with pytest.raises(ConnectionClosed) as exc:
            while True:
                events.append(json.loads(await ws.recv()))
        assert exc.value.rcvd is not None and exc.value.rcvd.code == 4401
    assert any(e.get("evt") == "device_revoked" and e["data"] == {"device_id": dev_id} for e in events)


# ------------------------------------------------------------------- unit and log hygiene


def test_cookie_credential_rules() -> None:
    cookies = {SESSION_COOKIE: "tok"}
    own = {"host": "pitv.local:8765", "origin": "http://pitv.local:8765"}
    assert cookie_credential({}, own, method="POST", scheme="http") is None  # no cookie, nothing to check
    assert cookie_credential(cookies, own, method="POST", scheme="http") == "tok"
    assert cookie_credential(cookies, {"host": "pitv.local:8765"}, method="GET", scheme="http") == "tok"
    assert cookie_credential(cookies, {"host": "pitv.local:8765"}, method="HEAD", scheme="http") == "tok"
    assert cookie_credential(cookies, {"host": "pitv.local", "origin": "HTTP://PITV.LOCAL"}, method="POST", scheme="http") == "tok"
    assert (
        cookie_credential(cookies, {"host": "pitv.local:8765", "origin": "https://pitv.local:8765"}, method="POST", scheme="https") == "tok"
    )
    assert cookie_credential(cookies, {"host": "h:1", "origin": "http://h:1"}, method="GET", scheme="ws", websocket=True) == "tok"
    assert cookie_credential(cookies, {"host": "h:1", "origin": "https://h:1"}, method="GET", scheme="wss", websocket=True) == "tok"
    bad: list[tuple[dict[str, str], str, bool]] = [
        ({"host": "h:1"}, "POST", False),  # no Origin on a state change
        ({"host": "h:1"}, "GET", True),  # no Origin on a WebSocket
        ({"host": "h:1", "origin": "http://h:2"}, "GET", False),
        ({"host": "h:1", "origin": "https://h:1"}, "GET", False),  # scheme differs from the request's
        ({"host": "h:1", "origin": "null"}, "GET", False),
        ({"origin": "http://h:1"}, "GET", False),  # no Host header to compare with
    ]
    for headers, method, ws in bad:
        with pytest.raises(ApiError) as exc:
            cookie_credential(cookies, headers, method=method, scheme="http", websocket=ws)
        assert exc.value.code == "forbidden_source" and exc.value.details == {"reason": "origin"}, (headers, method, ws)


def test_redact_scrubs_cookie_headers_and_the_session_cookie() -> None:
    for text in (
        "Cookie: pitv_session=SECRET123",
        "Set-Cookie: pitv_session=SECRET123; HttpOnly; Path=/api/v1",
        "headers={'cookie': 'pitv_session=SECRET123'}",
        "GET /x pitv_session=SECRET123 HTTP/1.1",
        'cookie="pitv_session=SECRET123"',
    ):
        assert "SECRET123" not in redact(text), text


class _Raw(logging.Handler):
    """Collects what the hub's own loggers emit *before* the redaction filter sees it."""

    def __init__(self) -> None:
        super().__init__(logging.DEBUG)
        self.items: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        extras = {k: v for k, v in record.__dict__.items() if k not in _STD}
        self.items.append(f"{record.name} {record.getMessage()} {extras}")


_STD = set(logging.LogRecord("", 0, "", 0, "", None, None).__dict__) | {"message", "asctime", "taskName"}


async def test_no_cookie_tokens_in_the_logs(live: Live) -> None:
    buf = io.StringIO()
    handler = configure_logging("DEBUG", stream=buf)
    raw = _Raw()
    # uvicorn's own DEBUG trace of the WebSocket handshake prints request headers (also Authorization); the redaction
    # filter covers that (see `out` below) and it is off at INFO. What the hub's own code logs must be clean even unfiltered.
    hub_loggers = [logging.getLogger("pitv")]
    for lg in hub_loggers:
        lg.addHandler(raw)
        lg.setLevel(logging.DEBUG)
    try:
        dev_id, token = await paired_browser(live)
        async with browser(live, token) as c:
            await c.get("/api/v1/state")
            await c.get("/api/v1/devices")
            await c.post("/api/v1/session/logout")
        async with connect(
            live.ws_url, additional_headers={"Cookie": f"{SESSION_COOKIE}={token}", "Origin": live.base}, open_timeout=5
        ) as ws:
            await ws.recv()
        async with browser(live, "wrong-cookie-value") as c:
            await c.get("/api/v1/state")
        async with browser(live, token, origin="http://evil.example") as c:
            await c.get("/api/v1/state")
        live.hub.devices.revoke(dev_id)
    finally:
        logging.getLogger().removeHandler(handler)
        for lg in hub_loggers:
            lg.removeHandler(raw)
    out = buf.getvalue()
    assert out, "expected log output"
    assert "device paired" in out
    assert token not in out and "wrong-cookie-value" not in out  # nowhere, not even in the test client's own trace
    hub_lines = "\n".join(raw.items)
    assert "device paired" in hub_lines  # the collector saw the hub's records
    assert token not in hub_lines and "wrong-cookie-value" not in hub_lines  # the hub never emitted it, redaction or not
    assert "cookie" not in hub_lines.lower()
