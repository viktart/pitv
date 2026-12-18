"""APNs over HTTP/2 for Live Activity pushes (E10-S14, ADR-017). Opt-in: nothing here runs unless ``pitvctl push enable`` was used.

The only data sent to Apple is the Live Activity content and the device tokens; see ADR-017. ``httpx[http2]`` and ``cryptography`` are
imported lazily so a hub with push off never loads them.
"""

from __future__ import annotations

import base64
import json
import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

log = logging.getLogger("pitv.apns")

HOSTS = {"production": "https://api.push.apple.com", "sandbox": "https://api.sandbox.push.apple.com"}
JWT_REUSE_S = 40 * 60  # Apple rejects tokens older than an hour and refreshes more often than every 20 minutes


@dataclass(frozen=True)
class ApnsResult:
    status: int  # 200 = accepted; 0 = no answer
    reason: str | None = None

    @property
    def ok(self) -> bool:
        return self.status == 200

    @property
    def drop_token(self) -> bool:
        return self.status == 410 or self.reason in ("BadDeviceToken", "Unregistered", "DeviceTokenNotForTopic")

    @property
    def bad_credentials(self) -> bool:
        return self.status == 403 and self.reason in (None, "InvalidProviderToken", "ExpiredProviderToken", "BadCertificate", "Forbidden")


class ApnsBackend(Protocol):
    async def send(self, *, token: str, env: str, priority: int, payload: dict[str, Any]) -> ApnsResult: ...
    async def aclose(self) -> None: ...


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def sign_jwt(key_pem: bytes, key_id: str, team_id: str, now: float) -> str:
    """ES256 provider token. Raises ``ValueError`` when the key is not a P-256 private key."""
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

    try:
        key = serialization.load_pem_private_key(key_pem, password=None)
    except Exception as exc:
        raise ValueError("not a readable private key (.p8)") from exc
    if not isinstance(key, ec.EllipticCurvePrivateKey) or key.curve.name != "secp256r1":
        raise ValueError("the key is not an ES256 (P-256) key")
    header = _b64(json.dumps({"alg": "ES256", "kid": key_id}, separators=(",", ":")).encode())
    claims = _b64(json.dumps({"iss": team_id, "iat": int(now)}, separators=(",", ":")).encode())
    signing_input = f"{header}.{claims}".encode()
    r, s = decode_dss_signature(key.sign(signing_input, ec.ECDSA(hashes.SHA256())))
    return f"{header}.{claims}.{_b64(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}"


class HttpApns:
    def __init__(self, *, key_path: Path, key_id: str, team_id: str, bundle_id: str, hosts: dict[str, str] | None = None) -> None:
        import httpx

        self._key_path, self._key_id, self._team_id = key_path, key_id, team_id
        self._topic = f"{bundle_id}.push-type.liveactivity"
        self._hosts = hosts or HOSTS
        self._client = httpx.AsyncClient(http2=True, timeout=10.0)
        self._jwt: tuple[str, float] | None = None

    def _token(self) -> str:
        now = time.time()
        if self._jwt is None or now - self._jwt[1] > JWT_REUSE_S:
            self._jwt = (sign_jwt(self._key_path.read_bytes(), self._key_id, self._team_id, now), now)
        return self._jwt[0]

    async def send(self, *, token: str, env: str, priority: int, payload: dict[str, Any]) -> ApnsResult:
        import httpx

        headers = {
            "authorization": f"bearer {self._token()}",
            "apns-push-type": "liveactivity",
            "apns-topic": self._topic,
            "apns-priority": str(priority),
        }
        url = f"{self._hosts.get(env, self._hosts['production'])}/3/device/{token}"
        for attempt in (1, 2):  # a network error is retried once, then waits for the next change
            try:
                r = await self._client.post(url, headers=headers, content=json.dumps(payload, separators=(",", ":")))
            except httpx.HTTPError as exc:
                log.warning("apns request failed: %s", type(exc).__name__, extra={"token": token[-6:], "attempt": attempt})
                continue
            reason = None
            if r.status_code != 200:
                try:
                    reason = r.json().get("reason")
                except ValueError:
                    reason = None
            return ApnsResult(r.status_code, reason)
        return ApnsResult(0, "network")

    async def aclose(self) -> None:
        await self._client.aclose()
