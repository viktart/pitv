"""Source-IP filter (FR-SEC-05) and bearer authentication (FR-SEC-01)."""

from __future__ import annotations

import ipaddress
import json
import logging
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from urllib.parse import parse_qs

from starlette.types import ASGIApp, Receive, Scope, Send

from .models import ApiError

log = logging.getLogger("pitv.auth")

IPNetwork = ipaddress.IPv4Network | ipaddress.IPv6Network

_LOCAL_NETWORKS: tuple[IPNetwork, ...] = tuple(
    ipaddress.ip_network(n)
    for n in (
        "127.0.0.0/8",
        "10.0.0.0/8",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "::1/128",
        "fc00::/7",
        "fe80::/10",
    )
)


def parse_networks(items: Iterable[str]) -> list[IPNetwork]:
    return [ipaddress.ip_network(i, strict=False) for i in items]


def normalize_ip(raw: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    host = raw.split("%", 1)[0]  # strip IPv6 zone id
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return None
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        return ip.ipv4_mapped
    return ip


def is_allowed_source(raw: str, extra: Iterable[IPNetwork] = ()) -> bool:
    """Loopback, RFC 1918, IPv6 ULA/link-local and ``extra`` networks (e.g. Tailscale 100.64.0.0/10)."""
    ip = normalize_ip(raw)
    if ip is None:
        return False
    return any(ip in net for net in (*_LOCAL_NETWORKS, *extra) if net.version == ip.version)


@dataclass(frozen=True)
class Principal:
    device_id: str
    name: str
    platform: str
    is_admin: bool = False


ADMIN_PRINCIPAL = Principal(device_id="admin", name="pitvctl", platform="cli", is_admin=True)


class SourceFilterMiddleware:
    """Rejects non-local source addresses with 403 ``forbidden_source`` for HTTP and WebSocket.

    Connections without a client address (Unix socket) are accepted: the admin socket's
    filesystem permissions and ``admin.token`` protect it.
    """

    def __init__(self, app: ASGIApp, extra_networks: Callable[[], list[IPNetwork]]) -> None:
        self.app = app
        self._extra = extra_networks

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        client = scope.get("client")
        if client is not None and not is_allowed_source(str(client[0]), self._extra()):
            log.warning("rejected non-local source", extra={"ip": client[0]})
            await self._deny(scope, receive, send)
            return
        await self.app(scope, receive, send)

    @staticmethod
    async def _deny(scope: Scope, receive: Receive, send: Send) -> None:
        body = json.dumps({"error": {"code": "forbidden_source", "message": "Source address not allowed"}}).encode()
        if scope["type"] == "websocket":
            await receive()  # websocket.connect
            await send({"type": "websocket.close", "code": 1008})
            return
        headers = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]
        await send({"type": "http.response.start", "status": 403, "headers": headers})
        await send({"type": "http.response.body", "body": body})


SESSION_COOKIE = "pitv_session"
SESSION_MAX_AGE_S = 365 * 24 * 3600
_SAFE_METHODS = ("GET", "HEAD")


def origin_error() -> ApiError:
    return ApiError("forbidden_source", "Cross-origin request refused", details={"reason": "origin"})


def cookie_credential(
    cookies: Mapping[str, str], headers: Mapping[str, str], *, method: str, scheme: str, websocket: bool = False
) -> str | None:
    """The session token from the ``pitv_session`` cookie, after the Origin check (FR-WCL-03/04, ADR-015).

    Browsers attach cookies on their own, so a cookie request must prove it comes from the hub's own page: its
    ``Origin`` must equal ``<scheme>://<Host>``. Requests that change state and every WebSocket upgrade must carry
    one. Plain GET/HEAD may omit it (browsers do not send ``Origin`` on same-origin GETs) but a wrong one is refused.
    Returns None when there is no cookie. ``scheme`` is ``http``/``https`` or ``ws``/``wss``.
    """
    token = cookies.get(SESSION_COOKIE)
    if not token:
        return None
    origin = headers.get("origin")
    host = headers.get("host")
    if origin is None:
        if websocket or method.upper() not in _SAFE_METHODS:
            raise origin_error()
    else:
        http_scheme = "https" if scheme in ("https", "wss") else "http"
        if not host or origin.lower() != f"{http_scheme}://{host}".lower():
            raise origin_error()
    return token


def bearer_from_headers(headers: Mapping[str, str]) -> str | None:
    value = headers.get("authorization")
    if not value:
        return None
    parts = value.split(None, 1)
    if len(parts) == 2 and parts[0].lower() == "bearer" and parts[1].strip():
        return parts[1].strip()
    return None


def token_from_query(query_string: bytes) -> str | None:
    vals = parse_qs(query_string.decode("latin-1")).get("token")
    return vals[0] if vals else None


def unauthorized() -> ApiError:
    return ApiError("unauthorized", "Missing, invalid or revoked token")
