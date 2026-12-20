"""Input service: named keys, combos, held-key tracking, pointer coalescing, text (E05-S02…S07).

Pointer messages (``m``/``s``/``b``) arrive at up to 250 msg/s per connection. They are accumulated per
connection and flushed every ``TICK_S`` (8 ms). Fractions are carried in the connection state so slow
drags are not lost. A button event flushes pending motion first so click positions are exact.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from ..api import models as m
from ..api.commands import CommandContext

if TYPE_CHECKING:
    from ..app import HubContext, WsSession

log = logging.getLogger("pitv.input")

TICK_S = 0.008
HELD_KEY_TIMEOUT_S = 10.0
DOUBLE_CLICK_GAP_S = 0.08
WHEEL_HI_RES = 120

# Remote key name -> evdev key name. ``menu`` and ``playpause`` are handled specially (see ``InputService.key``).
KEY_TABLE: dict[str, str] = {
    "up": "KEY_UP",
    "down": "KEY_DOWN",
    "left": "KEY_LEFT",
    "right": "KEY_RIGHT",
    "ok": "KEY_ENTER",
    "enter": "KEY_ENTER",
    "back": "KEY_ESC",
    "esc": "KEY_ESC",
    "backspace": "KEY_BACKSPACE",
    "tab": "KEY_TAB",
    "space": "KEY_SPACE",
    "delete": "KEY_DELETE",
    "home_key": "KEY_HOME",
    "end": "KEY_END",
    "page_up": "KEY_PAGEUP",
    "page_down": "KEY_PAGEDOWN",
    "playpause": "KEY_PLAYPAUSE",
    **{f"f{i}": f"KEY_F{i}" for i in range(1, 13)},
}
MODIFIERS: dict[str, str] = {
    "ctrl": "KEY_LEFTCTRL",
    "control": "KEY_LEFTCTRL",
    "shift": "KEY_LEFTSHIFT",
    "alt": "KEY_LEFTALT",
    "super": "KEY_LEFTMETA",
    "meta": "KEY_LEFTMETA",
}
NOT_KEYS = {"home", "desktop", "tv"}


def resolve_key(name: str) -> str:
    """Name from the protocol (or a single character) -> evdev name; raises ``invalid_args``."""
    n = name.strip().lower()
    if n in NOT_KEYS:
        raise m.ApiError("invalid_args", f"'{n}' is not a key; use the nav command (nav {n})")
    if n in KEY_TABLE:
        return KEY_TABLE[n]
    if n in MODIFIERS:
        return MODIFIERS[n]
    if len(n) == 1 and ((n.isalpha() and n.isascii()) or n.isdigit()):
        return f"KEY_{n.upper()}"
    raise m.ApiError("invalid_args", f"Unknown key '{name}'")


def resolve_combo(combo: str) -> list[str]:
    parts = [p for p in combo.lower().split("+") if p]
    if len(parts) < 2 or len(parts) > 5:
        raise m.ApiError("invalid_args", "A combo needs 2 to 5 keys, e.g. ctrl+l")
    if any(p not in MODIFIERS for p in parts[:-1]):
        raise m.ApiError("invalid_args", "All but the last key of a combo must be modifiers (ctrl, shift, alt, super)")
    return [resolve_key(p) for p in parts]


@dataclass
class _Conn:
    rx: float = 0.0  # pending (unflushed) motion, in pixels
    ry: float = 0.0
    sx: float = 0.0  # pending scroll, hi-res units
    sy: float = 0.0
    scroll_notch_x: int = 0  # hi-res units accumulated toward a legacy full notch
    scroll_notch_y: int = 0
    held_keys: dict[str, float] = field(default_factory=dict)  # evdev name -> last keepalive (monotonic)
    held_buttons: set[str] = field(default_factory=set)
    coalesced: int = 0
    received: int = 0


class InputService:
    def __init__(self, hub: HubContext) -> None:
        self.hub = hub
        self._conns: dict[str, _Conn] = {}
        self._dirty: set[str] = set()
        self._task: asyncio.Task[None] | None = None
        self._lock = asyncio.Lock()  # serializes backend emission so events stay ordered

    @property
    def _cfg(self) -> Any:
        return self.hub.config.bundle.config.input

    def _conn(self, sid: str) -> _Conn:
        return self._conns.setdefault(sid, _Conn())

    # ------------------------------------------------------------- lifecycle
    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self._loop(), name="input-flush")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None
        await self.hub.backends.input.release_all()
        self._conns.clear()

    async def _loop(self) -> None:
        while True:
            await asyncio.sleep(TICK_S)
            await self.flush()
            await self._expire_held()

    # --------------------------------------------------------------- pointer
    async def on_pointer(self, session: WsSession, msg: m.PointerMove | m.PointerScroll | m.PointerButton) -> None:
        c = self._conn(session.id)
        c.received += 1
        if isinstance(msg, m.PointerMove):
            if c.rx or c.ry:
                c.coalesced += 1
            c.rx += msg.dx * self._cfg.pointer_scale
            c.ry += msg.dy * self._cfg.pointer_scale
            self._dirty.add(session.id)
        elif isinstance(msg, m.PointerScroll):
            c.sx += msg.dx * WHEEL_HI_RES * self._cfg.scroll_scale
            c.sy += msg.dy * WHEEL_HI_RES * self._cfg.scroll_scale
            self._dirty.add(session.id)
        else:
            await self.flush(session.id)
            await self._button(c, msg)

    async def flush(self, only: str | None = None) -> None:
        """Emit accumulated motion/scroll. Integer parts are sent; the fraction stays in the connection."""
        ids = [only] if only else list(self._dirty)
        async with self._lock:
            for sid in ids:
                self._dirty.discard(sid)
                c = self._conns.get(sid)
                if c is None:
                    continue
                ix, iy = int(c.rx), int(c.ry)  # truncate toward zero; the remainder stays
                c.rx -= ix
                c.ry -= iy
                if ix or iy:
                    await self.hub.backends.input.pointer(ix, iy)
                hx, hy = int(c.sx), int(c.sy)
                c.sx -= hx
                c.sy -= hy
                if hx or hy:
                    await self.hub.backends.input.scroll(hx, hy)

    async def _button(self, c: _Conn, msg: m.PointerButton) -> None:
        b, a = msg.b, msg.a
        inp = self.hub.backends.input
        async with self._lock:
            if a == "down":
                c.held_buttons.add(b)
                await inp.button(b, "down")
            elif a == "up":
                c.held_buttons.discard(b)
                await inp.button(b, "up")
            else:
                for i in range(2 if a == "double" else 1):
                    if i:
                        await asyncio.sleep(DOUBLE_CLICK_GAP_S)
                    await inp.button(b, "down")
                    await inp.button(b, "up")

    async def _link_app_in_front(self) -> bool:
        """The YouTube app is in front (it may play over a paused mpv): Play/Pause belongs to the app, so it goes out as the media key."""
        svc = self.hub.apps_service
        return svc is not None and await svc.link_app_in_front()

    # ------------------------------------------------------------------ keys
    async def key(self, ctx: CommandContext, a: m.KeyArgs) -> dict[str, Any]:
        inp = self.hub.backends.input
        sid = ctx.session or "admin"
        if a.combo:
            await inp.combo(resolve_combo(a.combo))
            return {}
        assert a.key is not None
        name = a.key.strip().lower()
        if name == "playpause" and self.hub.backends.player.running and a.action == "tap" and not await self._link_app_in_front():
            await self.hub.backends.player.command("cycle", "pause")
            return {}
        if name == "menu":
            combo = resolve_combo(self._cfg.menu_key) if "+" in self._cfg.menu_key else [resolve_key(self._cfg.menu_key)]
            if len(combo) == 1:
                await inp.key(combo[0], "tap")
            else:
                await inp.combo(combo)
            return {}
        code = resolve_key(name)
        c = self._conn(sid)
        if a.action == "down":
            c.held_keys[code] = self.hub.clock.monotonic()  # a repeated down is a keepalive
        elif a.action == "up":
            c.held_keys.pop(code, None)
        await inp.key(code, a.action)
        return {}

    async def text(self, _ctx: CommandContext, a: m.TextArgs) -> dict[str, Any]:
        if a.text:
            await self.hub.backends.text.type_text(a.text)
        return {}

    # ---------------------------------------------------------------- safety
    async def release_session(self, sid: str) -> None:
        """Release everything a connection still holds (disconnect, E05-S07)."""
        c = self._conns.pop(sid, None)
        self._dirty.discard(sid)
        if c is None:
            return
        inp = self.hub.backends.input
        async with self._lock:
            for code in list(c.held_keys):
                await inp.key(code, "up")
            for b in list(c.held_buttons):
                await inp.button(b, "up")  # type: ignore[arg-type]
        log.debug("released held input", extra={"session": sid, "keys": len(c.held_keys), "buttons": len(c.held_buttons)})

    async def _expire_held(self) -> None:
        now = self.hub.clock.monotonic()
        for sid, c in list(self._conns.items()):
            for code, ts in list(c.held_keys.items()):
                if now - ts > HELD_KEY_TIMEOUT_S:
                    del c.held_keys[code]
                    log.warning("held key expired without keepalive", extra={"session": sid})
                    await self.hub.backends.input.key(code, "up")

    def stats(self) -> dict[str, int]:
        return {"received": sum(c.received for c in self._conns.values()), "coalesced": sum(c.coalesced for c in self._conns.values())}


def register(hub: HubContext) -> InputService:
    svc = InputService(hub)
    hub.commands.register("key", m.KeyArgs, svc.key)
    hub.commands.register("text", m.TextArgs, svc.text)
    hub.hooks.pointer = svc.on_pointer

    async def closed(session: WsSession) -> None:
        await svc.release_session(session.id)

    hub.hooks.session_closed.append(closed)
    hub.input = svc
    return svc
