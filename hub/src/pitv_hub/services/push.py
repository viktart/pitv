"""Apple push for the iPhone lock-screen card (E10-S14, ADR-017). Off by default: nothing is sent, and nothing is loaded, until the
owner runs ``pitvctl push enable``.

iPhones register two kinds of token over the LAN (push-to-start, and one per card). The hub watches playback, turns each change into
at most one push per card (``push_logic.plan``), debounced to 500 ms, and sends it in the background: playback and the WebSocket
never wait for Apple. Tokens and the key never appear in logs (only a token's last 6 characters) or in ``status``.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import re
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, Field

from .. import push_logic as pl
from ..api import models as m
from ..api.commands import CommandContext
from ..backends.apns import ApnsBackend, ApnsResult, HttpApns, sign_jwt

if TYPE_CHECKING:
    from ..app import HubContext

log = logging.getLogger("pitv.push")

DEBOUNCE_S = 0.5
TEST_CARD_S = 30  # the test card is given a 30 s video; it goes by its stale date
_HEX = re.compile(r"[0-9a-fA-F]{16,200}")


class TokenRef(BaseModel):
    token: str
    env: str = "production"


class PushDevice(BaseModel):
    start: TokenRef | None = None
    cards: dict[str, TokenRef] = Field(default_factory=dict)  # activity_id -> update token


class PushSettings(BaseModel):
    enabled: bool = False
    key_id: str = ""
    team_id: str = ""
    bundle_id: str = ""
    no_titles: bool = False
    error: str | None = None  # set when Apple refused the key: nothing is sent until `pitvctl push enable` runs again
    last_result: str | None = None
    devices: dict[str, PushDevice] = Field(default_factory=dict)


def tail(token: str) -> str:
    return "…" + token[-6:]


class PushService:
    def __init__(self, hub: HubContext, backend: ApnsBackend | None = None) -> None:
        self.hub = hub
        self._backend = backend
        self.settings = self._load()
        self._latest: pl.Snapshot | None = None
        self._sent: pl.Snapshot | None = None
        self._last_push_at: float | None = None
        self._flush_task: asyncio.Task[None] | None = None
        hub.state.on_change.append(self._changed)

    # ------------------------------------------------------------- files
    @property
    def _file(self) -> Path:
        return self.hub.config.state_dir / "push.json"

    @property
    def key_path(self) -> Path:
        return self.hub.config.state_dir / "apns" / "AuthKey.p8"

    def _load(self) -> PushSettings:
        try:
            return PushSettings.model_validate_json((self.hub.config.state_dir / "push.json").read_text())
        except (OSError, ValueError):
            return PushSettings()

    def _save(self) -> None:
        self._file.parent.mkdir(parents=True, exist_ok=True)
        self._file.write_text(self.settings.model_dump_json())
        os.chmod(self._file, 0o600)

    @property
    def enabled(self) -> bool:
        return self.settings.enabled

    @property
    def sending(self) -> bool:
        return self.settings.enabled and self.settings.error is None

    def _backend_or_none(self) -> ApnsBackend | None:
        if self._backend is None and self.settings.enabled and self.key_path.exists():
            self._backend = HttpApns(
                key_path=self.key_path, key_id=self.settings.key_id, team_id=self.settings.team_id, bundle_id=self.settings.bundle_id
            )
        return self._backend

    # ------------------------------------------------------------ commands
    async def handle(self, ctx: CommandContext, a: m.PushArgs) -> dict[str, Any]:
        if a.op in ("register", "unregister"):
            return self._register(ctx, a)
        if not ctx.principal.is_admin:
            raise m.ApiError("forbidden", "Only pitvctl on the Pi can do that")
        if a.op == "reload":
            self.settings = self._load()
            await self._drop_backend()
            return self.status()
        if a.op == "test":
            return await self._test()
        if a.op == "disable":
            await self.disable()
        return self.status()

    def _register(self, ctx: CommandContext, a: m.PushArgs) -> dict[str, Any]:
        if not self.settings.enabled:
            raise m.ApiError("unavailable", "Apple push is not turned on for this hub")
        device = ctx.principal.device_id
        if ctx.principal.is_admin or not a.kind:
            raise m.ApiError("invalid_args", "register and unregister need a paired device and a kind")
        if a.op == "register":
            if not a.token or not _HEX.fullmatch(a.token):
                raise m.ApiError("invalid_args", "token must be hex")
            if a.kind == "update" and not a.activity_id:
                raise m.ApiError("invalid_args", "an update token needs the activity_id")
            entry = self.settings.devices.setdefault(device, PushDevice())
            ref = TokenRef(token=a.token.lower(), env=a.env)
            if a.kind == "start":
                entry.start = ref
            else:
                entry.cards[a.activity_id or ""] = ref
            log.info("push token registered", extra={"device": device, "kind": a.kind, "token": tail(a.token)})
        else:
            known = self.settings.devices.get(device)
            if known is not None:
                if a.kind == "start":
                    known.start = None
                else:
                    known.cards.pop(a.activity_id or "", None)
        self._save()
        return {}

    def forget_device(self, device_id: str) -> None:
        if self.settings.devices.pop(device_id, None) is not None:
            self._save()

    def status(self) -> dict[str, Any]:
        s = self.settings
        state = "off" if not s.enabled else "error" if s.error else "on"
        return {
            "state": state,
            "bundle_id": s.bundle_id or None,
            "no_titles": s.no_titles,
            "iphones": sum(1 for d in s.devices.values() if d.start),
            "cards": sum(len(d.cards) for d in s.devices.values()),
            "last_result": s.last_result,
            "error": s.error,
        }

    # ----------------------------------------------------------- planning
    def _changed(self) -> None:
        """Called on every playback or volume change: nothing at all happens while push is off."""
        if not self.sending:
            return
        st = self.hub.state.snapshot()
        self._latest = pl.snapshot(st.playback, st.volume.level, self.hub.clock.wall_ms() / 1000)
        if self._flush_task is None or self._flush_task.done():
            self._flush_task = asyncio.get_running_loop().create_task(self._flush(), name="push-flush")

    async def _flush(self) -> None:
        await asyncio.sleep(DEBOUNCE_S)  # coalesce the changes of half a second into one push
        new, old = self._latest, self._sent
        self._sent = new
        if not self.sending:
            return
        now = self.hub.clock.wall_ms() / 1000
        cards = [pl.Card(d, aid, c.token, c.env) for d, dev in self.settings.devices.items() for aid, c in dev.cards.items()]
        phones = [pl.Phone(d, dev.start.token, dev.start.env) for d, dev in self.settings.devices.items() if dev.start]
        pushes = pl.plan(
            old, new, cards=cards, phones=phones, now=now, no_titles=self.settings.no_titles, hub_name=self.hub.info().name,
            last_push_at=self._last_push_at,
        )  # fmt: skip
        if not pushes:
            return
        self._last_push_at = now
        await self._deliver(pushes)
        if new is None:  # the cards were ended: their update tokens are dead now
            for dev in self.settings.devices.values():
                dev.cards.clear()
            self._save()

    async def _deliver(self, pushes: list[pl.Push]) -> dict[str, ApnsResult]:
        backend = self._backend_or_none()
        if backend is None:
            return {}
        results = await asyncio.gather(*(self._send_one(backend, p) for p in pushes))
        out = dict(zip((p.device_id for p in pushes), results, strict=True))
        bad = [r for r in results if r.bad_credentials]
        if bad:
            self.settings.error = f"Apple refused the key ({bad[0].status} {bad[0].reason or ''}). Run pitvctl push enable again.".strip()
            log.error("apns refused the provider token; push stopped")
        self.settings.last_result = f"{time.strftime('%F %T')} {results[-1].status} {results[-1].reason or 'ok'}"
        self._save()
        return out

    async def _send_one(self, backend: ApnsBackend, p: pl.Push) -> ApnsResult:
        try:
            r = await backend.send(token=p.token, env=p.env, priority=p.priority, payload=p.payload)
        except Exception as exc:  # sending must never take playback down
            log.warning("apns send failed: %s", type(exc).__name__, extra={"token": tail(p.token)})
            return ApnsResult(0, "error")
        if r.drop_token:
            dev = self.settings.devices.get(p.device_id)
            if dev is not None:
                if p.kind == "start":
                    dev.start = None
                elif p.activity_id:
                    dev.cards.pop(p.activity_id, None)
            log.info("apns dropped a token", extra={"token": tail(p.token), "status": r.status})
        return r

    # --------------------------------------------------------------- admin
    async def _test(self) -> dict[str, Any]:
        if not self.sending:
            raise m.ApiError("unavailable", "Apple push is not on (pitvctl push status)")
        now = time.time()
        snap = pl.Snapshot(None, "Pi TV push test", "Pi TV", False, False, 1.0, 0.0, float(TEST_CARD_S), 0, now)
        phones = [pl.Phone(d, dev.start.token, dev.start.env) for d, dev in self.settings.devices.items() if dev.start]
        pushes = pl.plan(None, snap, cards=[], phones=phones, now=now, no_titles=False, hub_name="Pi TV")
        results = await self._deliver(pushes)
        return {"results": {f"iphone-{i + 1}": f"{r.status} {r.reason or 'ok'}" for i, r in enumerate(results.values())}}

    async def disable(self) -> None:
        if self.sending:
            cards = [pl.Card(d, aid, c.token, c.env) for d, dev in self.settings.devices.items() for aid, c in dev.cards.items()]
            if cards and self._sent is not None:
                await self._deliver(
                    pl.plan(self._sent, None, cards=cards, phones=[], now=time.time(), no_titles=self.settings.no_titles, hub_name="")
                )
        await self._drop_backend()
        self.settings = PushSettings()
        self._file.unlink(missing_ok=True)
        with contextlib.suppress(OSError):
            self.key_path.unlink(missing_ok=True)
        self._sent = self._latest = None

    async def _drop_backend(self) -> None:
        backend, self._backend = self._backend, None
        if backend is not None:
            await backend.aclose()

    def check_key(self) -> str | None:
        """A sentence when the stored key cannot sign a token (for `doctor`), else None."""
        try:
            sign_jwt(self.key_path.read_bytes(), self.settings.key_id, self.settings.team_id, time.time())
        except (OSError, ValueError) as exc:
            return str(exc)
        return None

    async def stop(self) -> None:
        if self._flush_task is not None:
            self._flush_task.cancel()
        await self._drop_backend()


def register(hub: HubContext, backend: ApnsBackend | None = None) -> PushService:
    svc = PushService(hub, backend)
    hub.commands.register("push", m.PushArgs, svc.handle)
    hub.push_service = svc
    return svc
