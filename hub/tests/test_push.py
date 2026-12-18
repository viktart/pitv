"""E10-S14: the push service on the fake APNs, the provider token, and the HTTP/2 sender against a local test server."""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
from pathlib import Path
from typing import Any

import pytest

from pitv_hub.api import models as m
from pitv_hub.api.auth import ADMIN_PRINCIPAL, Principal
from pitv_hub.api.commands import CommandContext
from pitv_hub.app import HubContext
from pitv_hub.backends.apns import ApnsResult, HttpApns, sign_jwt
from pitv_hub.backends.fake import FakeApns
from pitv_hub.services import push as push_service
from pitv_hub.services.push import PushService, PushSettings

PHONE = Principal(device_id="d_phone", name="Test phone", platform="ios")
TOKEN_A = "a1" * 32
TOKEN_B = "b2" * 32


def make_key() -> bytes:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    key = ec.generate_private_key(ec.SECP256R1())
    return key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())


async def cmd(hub: HubContext, principal: Principal = PHONE, **args: Any) -> dict[str, Any]:
    return await hub.commands.dispatch("push", args, CommandContext(hub=hub, principal=principal, session="s"))


@pytest.fixture
def apns() -> FakeApns:
    return FakeApns()


@pytest.fixture
def svc(hub: HubContext, apns: FakeApns) -> PushService:
    assert hub.push_service is not None
    hub.push_service._backend = apns
    return hub.push_service


def turn_on(svc: PushService, *, no_titles: bool = False) -> None:
    svc.settings = PushSettings(enabled=True, key_id="KEY123", team_id="TEAM123", bundle_id="com.example.app", no_titles=no_titles)


def play(hub: HubContext, *, paused: bool = False, title: str = "Film", position: float = 10.0) -> None:
    item = m.PlaybackItem(id="q1", url="https://www.youtube.com/watch?v=x", title=title)
    hub.state.set_playback(
        m.PlaybackState(status="paused" if paused else "playing", item=item, position=position, duration=600.0, paused=paused)
    )


async def settle() -> None:
    await asyncio.sleep(push_service.DEBOUNCE_S + 0.15)


# ----------------------------------------------------------------------------------------------------------- off by default


async def test_push_is_off_by_default_and_nothing_is_planned_or_loaded(hub: HubContext, svc: PushService, apns: FakeApns) -> None:
    assert hub.push_info().enabled is False and hub.info().push == m.PushInfo(enabled=False)
    play(hub)
    await settle()
    assert apns.pushed == [] and svc._flush_task is None
    with pytest.raises(m.ApiError) as e:
        await cmd(hub, op="register", kind="start", token=TOKEN_A)
    assert e.value.code == "unavailable"


# ------------------------------------------------------------------------------------------------------------- registration


async def test_a_phone_registers_start_and_update_tokens_and_unregisters(hub: HubContext, svc: PushService) -> None:
    turn_on(svc)
    await cmd(hub, op="register", kind="start", token=TOKEN_A.upper(), env="sandbox")
    await cmd(hub, op="register", kind="update", token=TOKEN_B, activity_id="act-1")
    dev = svc.settings.devices["d_phone"]
    assert dev.start is not None and dev.start.token == TOKEN_A and dev.cards["act-1"].token == TOKEN_B
    assert (hub.config.state_dir / "push.json").stat().st_mode & 0o777 == 0o600
    await cmd(hub, op="unregister", kind="update", activity_id="act-1")
    await cmd(hub, op="unregister", kind="start")
    assert svc.settings.devices["d_phone"].cards == {} and svc.settings.devices["d_phone"].start is None


@pytest.mark.parametrize(
    "args", [{"kind": "start", "token": "zz"}, {"kind": "start"}, {"kind": "update", "token": TOKEN_A}, {"token": TOKEN_A}]
)
async def test_a_bad_registration_is_invalid_args(hub: HubContext, svc: PushService, args: dict[str, Any]) -> None:
    turn_on(svc)
    with pytest.raises(m.ApiError) as e:
        await cmd(hub, op="register", **args)
    assert e.value.code == "invalid_args"


async def test_only_pitvctl_can_run_the_admin_ops(hub: HubContext, svc: PushService) -> None:
    for op in ("status", "reload", "test", "disable"):
        with pytest.raises(m.ApiError) as e:
            await cmd(hub, op=op)
        assert e.value.code == "forbidden"


async def test_revoking_a_device_deletes_its_tokens(hub: HubContext, svc: PushService) -> None:
    turn_on(svc)
    await cmd(hub, op="register", kind="start", token=TOKEN_A)
    hub._on_device_revoked("d_phone")
    assert "d_phone" not in svc.settings.devices
    assert "d_phone" not in (hub.config.state_dir / "push.json").read_text()


# ---------------------------------------------------------------------------------------------------------------- sending


async def test_start_update_and_end_reach_apple_in_order_with_one_push_per_card(hub: HubContext, svc: PushService, apns: FakeApns) -> None:
    turn_on(svc)
    await cmd(hub, op="register", kind="start", token=TOKEN_A, env="sandbox")
    play(hub)  # idle -> playing: push-to-start
    await settle()
    assert [p["payload"]["aps"]["event"] for p in apns.pushed] == ["start"]
    await cmd(hub, op="register", kind="update", token=TOKEN_B, activity_id="act-1")  # the app adopts the card
    apns.pushed.clear()
    play(hub, paused=True, position=12.0)
    play(hub, paused=True, position=12.0, title="Film")  # two changes inside the debounce window
    await settle()
    assert [p["payload"]["aps"]["event"] for p in apns.pushed] == ["update"], "debounced into one push for the one card"
    assert apns.pushed[0]["token"] == TOKEN_B and apns.pushed[0]["priority"] == 10 and apns.pushed[0]["env"] == "production"
    apns.pushed.clear()
    hub.state.set_playback(m.PlaybackState(status="idle"))
    await settle()
    assert [p["payload"]["aps"]["event"] for p in apns.pushed] == ["end"]
    assert svc.settings.devices["d_phone"].cards == {}, "an ended card's token is dead"


async def test_a_410_drops_the_token_and_403_stops_sending_until_enable(hub: HubContext, svc: PushService, apns: FakeApns) -> None:
    turn_on(svc)
    await cmd(hub, op="register", kind="start", token=TOKEN_A)
    await cmd(hub, op="register", kind="update", token=TOKEN_B, activity_id="act-1")
    play(hub)
    await settle()
    apns.pushed.clear()
    apns.result = ApnsResult(410, "Unregistered")
    play(hub, paused=True, position=11.0)
    await settle()
    assert "act-1" not in svc.settings.devices["d_phone"].cards, "410: the token is dropped"
    apns.result = ApnsResult(403, "InvalidProviderToken")
    await cmd(hub, op="register", kind="update", token=TOKEN_B, activity_id="act-2")
    apns.pushed.clear()
    play(hub, title="Another", position=0.0)
    await settle()
    assert svc.settings.error is not None and svc.status()["state"] == "error"
    apns.pushed.clear()
    play(hub, title="Third", position=0.0)
    await settle()
    assert apns.pushed == [], "nothing is sent after Apple refused the key"


async def test_a_failing_backend_never_breaks_the_hub(hub: HubContext, svc: PushService, apns: FakeApns) -> None:
    turn_on(svc)
    await cmd(hub, op="register", kind="start", token=TOKEN_A)

    async def boom(**_: Any) -> Any:
        raise RuntimeError("network down")

    apns.send = boom  # type: ignore[method-assign]
    play(hub)
    await settle()
    assert svc.settings.enabled and svc.settings.error is None


async def test_status_never_shows_the_key_or_tokens_and_logs_only_a_token_tail(
    hub: HubContext, svc: PushService, caplog: pytest.LogCaptureFixture
) -> None:
    turn_on(svc)
    with caplog.at_level(logging.DEBUG):
        await cmd(hub, op="register", kind="start", token=TOKEN_A)
    s = await cmd(hub, ADMIN_PRINCIPAL, op="status")
    assert s["state"] == "on" and s["iphones"] == 1 and s["bundle_id"] == "com.example.app"
    assert TOKEN_A not in json.dumps(s) and TOKEN_A not in caplog.text
    assert [r.token for r in caplog.records if hasattr(r, "token")] == ["…" + TOKEN_A[-6:]], "the log carries only the last 6 characters"
    assert not any(TOKEN_A in str(v) for r in caplog.records for v in vars(r).values())


async def test_the_test_push_starts_a_card_on_every_registered_phone(hub: HubContext, svc: PushService, apns: FakeApns) -> None:
    turn_on(svc)
    await cmd(hub, op="register", kind="start", token=TOKEN_A)
    r = await cmd(hub, ADMIN_PRINCIPAL, op="test")
    assert list(r["results"].values()) == ["200 ok"]
    assert apns.pushed[0]["payload"]["aps"]["content-state"]["content"]["title"] == "Pi TV push test"


async def test_disable_ends_cards_and_deletes_the_key_and_every_token(hub: HubContext, svc: PushService, apns: FakeApns) -> None:
    turn_on(svc)
    svc.key_path.parent.mkdir(parents=True)
    svc.key_path.write_bytes(make_key())
    await cmd(hub, op="register", kind="start", token=TOKEN_A)
    await cmd(hub, op="register", kind="update", token=TOKEN_B, activity_id="act-1")
    play(hub)
    await settle()
    apns.pushed.clear()
    await cmd(hub, ADMIN_PRINCIPAL, op="disable")
    assert [p["payload"]["aps"]["event"] for p in apns.pushed] == ["end"]
    assert not svc.key_path.exists() and not (hub.config.state_dir / "push.json").exists()
    assert hub.push_info().enabled is False


# ----------------------------------------------------------------------------------------------------- provider token


def test_the_provider_token_is_an_es256_jwt_that_the_public_key_verifies() -> None:
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

    pem = make_key()
    jwt = sign_jwt(pem, "KEY123", "TEAM123", 1_700_000_000)
    head, claims, sig = jwt.split(".")

    def dec(part: str) -> bytes:
        return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))

    assert json.loads(dec(head)) == {"alg": "ES256", "kid": "KEY123"}
    assert json.loads(dec(claims)) == {"iss": "TEAM123", "iat": 1_700_000_000}
    raw = dec(sig)
    assert len(raw) == 64
    key = serialization.load_pem_private_key(pem, password=None)
    assert isinstance(key, ec.EllipticCurvePrivateKey)
    key.public_key().verify(
        encode_dss_signature(int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big")),
        f"{head}.{claims}".encode(),
        ec.ECDSA(hashes.SHA256()),
    )


def test_a_key_that_is_not_p256_is_refused() -> None:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    other = ec.generate_private_key(ec.SECP384R1()).private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    with pytest.raises(ValueError, match="P-256"):
        sign_jwt(other, "K", "T", 0)
    with pytest.raises(ValueError):
        sign_jwt(b"not a key", "K", "T", 0)


# --------------------------------------------------------------------------------------------------- HTTP/2 test server


class H2Server:
    """A cleartext HTTP/2 server (prior knowledge) that records what the sender posts and answers with ``status``."""

    def __init__(self, status: int = 200, body: bytes = b"") -> None:
        self.status, self.body = status, body
        self.requests: list[tuple[dict[str, str], bytes]] = []
        self.server: asyncio.Server | None = None

    async def start(self) -> str:
        self.server = await asyncio.start_server(self._serve, "127.0.0.1", 0)
        return f"http://127.0.0.1:{self.server.sockets[0].getsockname()[1]}"

    async def stop(self) -> None:
        assert self.server is not None
        self.server.close()
        await self.server.wait_closed()

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        import h2.config
        import h2.connection
        import h2.events

        conn = h2.connection.H2Connection(config=h2.config.H2Configuration(client_side=False))
        conn.initiate_connection()
        writer.write(conn.data_to_send())
        headers: dict[int, dict[str, str]] = {}
        data: dict[int, bytes] = {}
        try:
            while True:
                chunk = await reader.read(65535)
                if not chunk:
                    break
                for ev in conn.receive_data(chunk):
                    if isinstance(ev, h2.events.RequestReceived):
                        headers[ev.stream_id] = {k.decode(): v.decode() for k, v in ev.headers}  # type: ignore[union-attr]
                        data[ev.stream_id] = b""
                    elif isinstance(ev, h2.events.DataReceived):
                        data[ev.stream_id] += ev.data
                        conn.acknowledge_received_data(ev.flow_controlled_length, ev.stream_id)
                    elif isinstance(ev, h2.events.StreamEnded):
                        self.requests.append((headers[ev.stream_id], data[ev.stream_id]))
                        conn.send_headers(ev.stream_id, [(":status", str(self.status)), ("content-length", str(len(self.body)))])
                        conn.send_data(ev.stream_id, self.body, end_stream=True)
                writer.write(conn.data_to_send())
                await writer.drain()
        except ConnectionError:
            pass
        finally:
            writer.close()


async def test_the_http2_sender_posts_the_right_headers_signature_and_payload(tmp_path: Path) -> None:
    key_path = tmp_path / "AuthKey.p8"
    key_path.write_bytes(make_key())
    os.chmod(key_path, 0o600)
    server = H2Server()
    base = await server.start()
    sender = HttpApns(
        key_path=key_path, key_id="KEY123", team_id="TEAM123", bundle_id="com.example.app", hosts={"sandbox": base, "production": base}
    )
    try:
        import httpx

        sender._client = httpx.AsyncClient(http1=False, http2=True, timeout=5.0)  # prior-knowledge h2c, as the test server speaks
        payload = {"aps": {"event": "update", "content-state": {"x": 1}}}
        r = await sender.send(token=TOKEN_A, env="sandbox", priority=5, payload=payload)
        assert r.ok
        ((hdr, body),) = server.requests
        assert hdr[":path"] == f"/3/device/{TOKEN_A}" and hdr[":method"] == "POST"
        assert hdr["apns-push-type"] == "liveactivity" and hdr["apns-topic"] == "com.example.app.push-type.liveactivity"
        assert hdr["apns-priority"] == "5" and hdr["authorization"].startswith("bearer ") and hdr["authorization"].count(".") == 2
        assert json.loads(body) == payload
        await sender.send(token=TOKEN_B, env="sandbox", priority=10, payload=payload)
        assert server.requests[1][0]["authorization"] == hdr["authorization"], "the provider token is reused, not re-signed per push"
    finally:
        await sender.aclose()
        await server.stop()


async def test_the_http2_sender_reports_apples_reason(tmp_path: Path) -> None:
    key_path = tmp_path / "AuthKey.p8"
    key_path.write_bytes(make_key())
    server = H2Server(410, b'{"reason":"Unregistered"}')
    base = await server.start()
    sender = HttpApns(key_path=key_path, key_id="K", team_id="T", bundle_id="com.example.app", hosts={"sandbox": base, "production": base})
    try:
        import httpx

        sender._client = httpx.AsyncClient(http1=False, http2=True, timeout=5.0)
        r = await sender.send(token=TOKEN_A, env="production", priority=10, payload={})
        assert (r.status, r.reason, r.drop_token) == (410, "Unregistered", True)
    finally:
        await sender.aclose()
        await server.stop()
