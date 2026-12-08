from __future__ import annotations

from typing import Any

import httpx
import pytest

from pitv_hub import API_VERSION
from pitv_hub.api.http import create_app
from pitv_hub.app import HubContext

from .conftest import Live


async def test_info_needs_no_auth(live: Live) -> None:
    async with live.client() as c:
        r = await c.get("/api/v1/info")
    assert r.status_code == 200
    body = r.json()
    assert body["api"] == API_VERSION and body["min_client_api"] == 1
    assert body["name"] == "Pi TV" and body["tls"] is False
    assert body["id"] == live.hub.config.hub_id


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/v1/state"),
        ("POST", "/api/v1/play"),
        ("GET", "/api/v1/apps"),
        ("GET", "/api/v1/actions"),
        ("GET", "/api/v1/devices"),
        ("GET", "/api/v1/system/status"),
        ("POST", "/api/v1/system/reboot"),
        ("GET", "/api/v1/debug/screenshot"),
    ],
)
async def test_every_other_endpoint_requires_a_token(live: Live, method: str, path: str) -> None:
    async with live.client() as c:
        r = await c.request(method, path, json={} if method == "POST" else None)
        bad = await c.request(method, path, headers={"Authorization": "Bearer nope"}, json={} if method == "POST" else None)
    for resp in (r, bad):
        assert resp.status_code == 401
        assert resp.json()["error"]["code"] == "unauthorized"


async def test_pairing_flow_over_http(live: Live) -> None:
    _, token = await live.pair("Kuba's iPhone", "ios")
    async with live.client(token) as c:
        r = await c.get("/api/v1/devices")
        assert r.status_code == 200
        devices = r.json()["devices"]
        assert len(devices) == 1
        assert devices[0]["name"] == "Kuba's iPhone"
        assert devices[0]["is_self"] is True
        assert devices[0]["last_seen"] is not None


async def test_pair_errors_use_the_error_envelope(live: Live) -> None:
    async with live.client() as c:
        r = await c.post("/api/v1/pair/start", json={"device_name": "X", "platform": "ios"})
        pid = r.json()["pairing_id"]
        wrong = await c.post("/api/v1/pair/confirm", json={"pairing_id": pid, "code": "x"})
        assert wrong.status_code == 400
        assert wrong.json() == {"error": {"code": "invalid_code", "message": "Wrong code", "details": {"attempts_left": 4}}}
        gone = await c.post("/api/v1/pair/confirm", json={"pairing_id": "p_unknown", "code": "123456"})
        assert gone.status_code == 410 and gone.json()["error"]["code"] == "expired"


async def test_pair_start_rejects_incompatible_client_api(live: Live) -> None:
    async with live.client() as c:
        r = await c.post("/api/v1/pair/start", json={"device_name": "X", "platform": "ios", "client_api": 99})
    assert r.status_code == 426
    assert r.json()["error"]["code"] == "incompatible_api"


async def test_validation_errors_are_invalid_args(live: Live) -> None:
    async with live.client() as c:
        r = await c.post("/api/v1/pair/start", json={"platform": "ios"})
    assert r.status_code == 422
    err = r.json()["error"]
    assert err["code"] == "invalid_args"
    assert err["details"]["errors"][0]["loc"][-1] == "device_name"


async def test_unknown_route_is_not_found_envelope(live: Live) -> None:
    async with live.client() as c:
        r = await c.get("/api/v1/nope")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "not_found"


async def test_state_apps_actions_and_system_status(live: Live) -> None:
    _, token = await live.pair()
    async with live.client(token) as c:
        state = (await c.get("/api/v1/state")).json()
        assert state["playback"]["status"] == "idle"
        assert state["apps_version"] == 1
        apps = (await c.get("/api/v1/apps")).json()["apps"]
        assert [a["id"] for a in apps] == ["youtube", "browser", "desktop"]
        assert apps[0] == {"id": "youtube", "title": "YouTube", "icon": "smart_display", "kind": "command", "running": False}
        actions = (await c.get("/api/v1/actions")).json()["actions"]
        user = [a for a in actions if not a["id"].startswith("sys.")]
        assert [a["id"] for a in user] == ["hello", "danger"]
        assert user[1]["confirm"] is True
        assert {a["id"] for a in actions} >= {"sys.reboot", "sys.tv-off"}
        status = (await c.get("/api/v1/system/status")).json()
        assert status["hub_version"] == "0.1.0"
        assert status["throttled"] == "0x0"


async def test_system_ops_need_confirmation(live: Live) -> None:
    _, token = await live.pair()
    async with live.client(token) as c:
        no = await c.post("/api/v1/system/reboot", json={})
        assert no.status_code == 422
        assert live.hub.backends.system.calls == []  # type: ignore[attr-defined]
        yes = await c.post("/api/v1/system/restart_hub", json={"confirm": True})
        assert yes.status_code == 202
        assert live.hub.backends.system.calls == [("restart_hub", ())]  # type: ignore[attr-defined]
        bad = await c.post("/api/v1/system/format_disk", json={"confirm": True})
        assert bad.status_code == 404


async def test_action_run_over_http_needs_confirm_when_flagged(live: Live) -> None:
    _, token = await live.pair()
    async with live.client(token) as c:
        r = await c.post("/api/v1/actions/danger/run", json={})
        assert r.status_code == 422
        ok = await c.post("/api/v1/actions/danger/run", json={"confirm": True})
        assert ok.status_code == 202 and ok.json()["run_id"].startswith("r_")
        assert (await c.post("/api/v1/actions/nope/run", json={})).status_code == 404


async def test_screenshot_endpoint_is_404_unless_enabled(live: Live) -> None:
    _, token = await live.pair()
    async with live.client(token) as c:
        r = await c.get("/api/v1/debug/screenshot")
    assert r.status_code == 404


async def test_device_revocation_over_http(live: Live) -> None:
    dev_id, token = await live.pair()
    _, other = await live.pair("Second", "android")
    async with live.client(other) as c:
        assert (await c.delete(f"/api/v1/devices/{dev_id}")).status_code == 204
        assert (await c.delete(f"/api/v1/devices/{dev_id}")).status_code == 404
    async with live.client(token) as c:
        assert (await c.get("/api/v1/state")).status_code == 401


# ------------------------------------------------------------ source filter (FR-SEC-05)


def _spoofed(hub: HubContext, ip: str) -> httpx.AsyncClient:
    transport = httpx.ASGITransport(app=create_app(hub, "lan"), client=(ip, 5555))
    return httpx.AsyncClient(transport=transport, base_url="http://hub")


@pytest.mark.parametrize("ip", ["8.8.8.8", "100.64.1.2", "2001:4860:4860::8888", "172.32.0.1", "not-an-ip"])
async def test_non_local_sources_get_403(hub: HubContext, ip: str) -> None:
    async with _spoofed(hub, ip) as c:
        for path in ("/api/v1/info", "/api/v1/state"):
            r = await c.get(path)
            assert r.status_code == 403, (ip, path)
            assert r.json()["error"]["code"] == "forbidden_source"


@pytest.mark.parametrize(
    "ip",
    ["127.0.0.1", "::1", "10.1.2.3", "172.16.5.5", "172.31.255.254", "192.168.1.77", "fd12:3456::1", "fe80::1%eth0", "::ffff:192.168.1.5"],
)
async def test_local_sources_are_allowed(hub: HubContext, ip: str) -> None:
    async with _spoofed(hub, ip) as c:
        assert (await c.get("/api/v1/info")).status_code == 200


async def test_extra_allowed_networks_open_the_filter(dirs: Any, clock: Any) -> None:
    from pitv_hub.app import build_context

    cfg, state = dirs
    cfg.mkdir(parents=True)
    (cfg / "config.yaml").write_text('hub:\n  id: x\n  extra_allowed_networks: ["100.64.0.0/10"]\n')
    hub = build_context(config_dir=cfg, state_dir=state, fake=True, clock=clock)
    async with _spoofed(hub, "100.100.1.1") as c:
        assert (await c.get("/api/v1/info")).status_code == 200
    async with _spoofed(hub, "8.8.8.8") as c:
        assert (await c.get("/api/v1/info")).status_code == 403


# ------------------------------------------------------------------ admin channel


async def test_admin_channel_uses_admin_token_only(hub: HubContext) -> None:
    admin_app = create_app(hub, "admin")
    transport = httpx.ASGITransport(app=admin_app)  # no client address, like a Unix socket
    async with httpx.AsyncClient(transport=transport, base_url="http://hub") as c:
        assert (await c.get("/api/v1/state")).status_code == 401
        r = await c.get("/api/v1/state", headers={"Authorization": f"Bearer {hub.admin._token}"})
        assert r.status_code == 200
        # a device token is not an admin token
        _, tok = hub.devices.add("Phone", "ios")
        assert (await c.get("/api/v1/state", headers={"Authorization": f"Bearer {tok}"})).status_code == 401


async def test_lan_channel_has_no_admin_routes_and_rejects_admin_token(live: Live) -> None:
    token = live.hub.admin._token
    async with live.client(token) as c:
        assert (await c.get("/api/v1/state")).status_code == 401
        assert (await c.get("/api/v1/admin/pairing")).status_code in (401, 404)
        assert (await c.post("/api/v1/devices", json={"name": "x"})).status_code in (401, 404, 405)
