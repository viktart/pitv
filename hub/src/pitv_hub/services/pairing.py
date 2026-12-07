"""Device store, admin token and pairing flow (E02-S05, FR-SEC-01…04, architecture §4.1).

* 6-digit code, shown only on the TV (``OverlayBackend.pairing_code``), valid 120 s.
* 5 wrong attempts → 60 s lockout (global: restarting a pairing does not reset it).
* At most 3 pairing starts per minute per source IP.
* Tokens are 32 random bytes (base64url). Only SHA-256 hashes are stored (``devices.json``, mode 0600).
"""

from __future__ import annotations

import base64
import contextlib
import hashlib
import hmac
import json
import logging
import os
import secrets
from collections import deque
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

from ..api.models import ApiError
from ..backends.base import OverlayBackend
from ..clock import Clock

log = logging.getLogger("pitv.pairing")

CODE_LENGTH = 6
CODE_TTL_S = 120
MAX_ATTEMPTS = 5
LOCKOUT_S = 60
STARTS_PER_MINUTE = 3
LAST_SEEN_INTERVAL_MS = 60_000


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_token() -> str:
    return base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii").rstrip("=")


def atomic_write_private(path: Path, text: str) -> None:
    """Write ``text`` to ``path`` atomically with mode 0600."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with contextlib.suppress(FileNotFoundError):
        tmp.unlink()
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


@dataclass
class StoredDevice:
    id: str
    name: str
    platform: str
    paired_at: int
    last_seen: int | None
    token_hash: str


class DeviceStore:
    def __init__(self, path: Path, clock: Clock) -> None:
        self.path = path
        self._clock = clock
        self._devices: dict[str, StoredDevice] = {}
        self._by_hash: dict[str, str] = {}
        self._dirty_since_save = False
        self.on_revoked: Callable[[str], None] | None = None

    def load(self) -> None:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        except (OSError, json.JSONDecodeError) as exc:
            log.error("cannot read devices file; starting with no devices", extra={"path": str(self.path), "error": str(exc)})
            return
        for raw in data.get("devices", []):
            dev = StoredDevice(**raw)
            self._devices[dev.id] = dev
            self._by_hash[dev.token_hash] = dev.id

    def _save(self) -> None:
        payload = {"version": 1, "devices": [asdict(d) for d in self._devices.values()]}
        atomic_write_private(self.path, json.dumps(payload, indent=2))

    def add(self, name: str, platform: str) -> tuple[StoredDevice, str]:
        token = new_token()
        dev = StoredDevice(
            id="d_" + secrets.token_hex(6),
            name=name,
            platform=platform,
            paired_at=self._clock.wall_ms(),
            last_seen=None,
            token_hash=hash_token(token),
        )
        self._devices[dev.id] = dev
        self._by_hash[dev.token_hash] = dev.id
        self._save()
        return dev, token

    def authenticate(self, token: str) -> StoredDevice | None:
        dev_id = self._by_hash.get(hash_token(token))
        return self._devices.get(dev_id) if dev_id else None

    def touch(self, device_id: str) -> None:
        """Update ``last_seen`` at most once a minute (and persist it)."""
        dev = self._devices.get(device_id)
        if dev is None:
            return
        now = self._clock.wall_ms()
        if dev.last_seen is None or now - dev.last_seen >= LAST_SEEN_INTERVAL_MS:
            dev.last_seen = now
            self._save()

    def revoke(self, device_id: str) -> bool:
        dev = self._devices.pop(device_id, None)
        if dev is None:
            return False
        self._by_hash.pop(dev.token_hash, None)
        self._save()
        log.info("device revoked", extra={"device": device_id, "device_name": dev.name})
        if self.on_revoked:
            self.on_revoked(device_id)
        return True

    def get(self, device_id: str) -> StoredDevice | None:
        return self._devices.get(device_id)

    def list(self) -> list[StoredDevice]:
        return sorted(self._devices.values(), key=lambda d: d.paired_at)


class AdminToken:
    """Local CLI credential (``admin.token``, 0600). Valid only on the Unix admin socket."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._token = ""

    def ensure(self) -> str:
        try:
            self._token = self.path.read_text(encoding="utf-8").strip()
        except FileNotFoundError:
            self._token = ""
        if not self._token:
            self._token = new_token()
            atomic_write_private(self.path, self._token + "\n")
        else:
            with contextlib.suppress(OSError):
                os.chmod(self.path, 0o600)
        return self._token

    def verify(self, presented: str) -> bool:
        return bool(self._token) and hmac.compare_digest(presented.encode(), self._token.encode())


@dataclass
class _Pending:
    pairing_id: str
    code: str
    device_name: str
    platform: str
    ip: str
    expires_at: float
    attempts_left: int = MAX_ATTEMPTS


@dataclass(frozen=True)
class PendingInfo:
    pairing_id: str
    device_name: str
    code: str
    expires_in: int


class PairingService:
    def __init__(self, devices: DeviceStore, overlay: OverlayBackend, clock: Clock) -> None:
        self._devices = devices
        self._overlay = overlay
        self._clock = clock
        self._pending: dict[str, _Pending] = {}
        self._starts: dict[str, deque[float]] = {}
        self._locked_until = 0.0

    # -- helpers
    def _purge_expired(self) -> None:
        now = self._clock.monotonic()
        for pid in [p for p, v in self._pending.items() if v.expires_at <= now]:
            del self._pending[pid]

    def _lock_remaining(self) -> int:
        return max(0, int(self._locked_until - self._clock.monotonic() + 0.999))

    def _raise_if_locked(self) -> None:
        remaining = self._lock_remaining()
        if remaining > 0:
            raise ApiError("locked", "Pairing is locked after too many wrong codes", details={"retry_after_s": remaining})

    # -- API
    async def start(self, ip: str, device_name: str, platform: str) -> tuple[str, int]:
        self._purge_expired()
        self._raise_if_locked()
        now = self._clock.monotonic()
        recent = self._starts.setdefault(ip, deque())
        while recent and now - recent[0] >= 60:
            recent.popleft()
        if len(recent) >= STARTS_PER_MINUTE:
            raise ApiError("locked", "Too many pairing requests; wait a minute", details={"retry_after_s": int(60 - (now - recent[0])) + 1})
        recent.append(now)
        # a new start cancels any earlier pending pairing from the same IP
        for pid in [p for p, v in self._pending.items() if v.ip == ip]:
            del self._pending[pid]
        pairing_id = "p_" + secrets.token_hex(8)
        code = f"{secrets.randbelow(10**CODE_LENGTH):0{CODE_LENGTH}d}"
        self._pending[pairing_id] = _Pending(pairing_id, code, device_name, platform, ip, now + CODE_TTL_S)
        await self._overlay.pairing_code(code, CODE_TTL_S)
        log.info("pairing started", extra={"device_name": device_name, "platform": platform, "ip": ip})
        return pairing_id, CODE_TTL_S

    async def confirm(self, pairing_id: str, code: str) -> tuple[StoredDevice, str]:
        self._purge_expired()
        self._raise_if_locked()
        pending = self._pending.get(pairing_id)
        if pending is None:
            raise ApiError("expired", "Pairing expired or unknown; start again")
        if not secrets.compare_digest(code.strip(), pending.code):
            pending.attempts_left -= 1
            if pending.attempts_left <= 0:
                del self._pending[pairing_id]
                self._locked_until = self._clock.monotonic() + LOCKOUT_S
                await self._overlay.pairing_locked(LOCKOUT_S)
                log.warning("pairing locked after wrong codes", extra={"ip": pending.ip})
                raise ApiError("locked", "Too many wrong codes; pairing locked for 60 s", details={"retry_after_s": LOCKOUT_S})
            raise ApiError("invalid_code", "Wrong code", details={"attempts_left": pending.attempts_left})
        del self._pending[pairing_id]
        dev, token = self._devices.add(pending.device_name, pending.platform)
        await self._overlay.clear()
        await self._overlay.toast(f"Paired: {dev.name}")
        log.info("device paired", extra={"device": dev.id, "device_name": dev.name, "platform": dev.platform})
        return dev, token

    def pending(self) -> list[PendingInfo]:
        """For ``pitvctl pair`` (admin socket only): the codes currently valid."""
        self._purge_expired()
        now = self._clock.monotonic()
        return [PendingInfo(p.pairing_id, p.device_name, p.code, int(p.expires_at - now)) for p in self._pending.values()]
