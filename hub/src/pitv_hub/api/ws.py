"""WebSocket session: hello, ``cmd`` dispatch, pointer channel, heartbeat (E02-S04)."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import secrets
import time
from typing import TYPE_CHECKING, Any

from fastapi import WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from pydantic import TypeAdapter, ValidationError

from ..logsetup import request_id
from . import models as m
from .auth import bearer_from_headers, cookie_credential, token_from_query
from .commands import CommandContext

if TYPE_CHECKING:
    from ..app import HubContext, WsSession

log = logging.getLogger("pitv.ws")

IDLE_TIMEOUT_S = 15.0
CMD_RATE_PER_S = 50
CLOSE_IDLE = 4408
CLOSE_UNAUTHORIZED = 4401
CLOSE_SLOW_CLIENT = 4429

_CLIENT_MSG = TypeAdapter(m.ClientMessage)


class RateLimiter:
    """Token bucket: ``rate`` tokens/s with a burst of ``rate``."""

    def __init__(self, rate: float, clock: Any = time.monotonic) -> None:
        self.rate = rate
        self._tokens = rate
        self._clock = clock
        self._last = clock()

    def allow(self) -> bool:
        now = self._clock()
        self._tokens = min(self.rate, self._tokens + (now - self._last) * self.rate)
        self._last = now
        if self._tokens >= 1:
            self._tokens -= 1
            return True
        return False


async def _deny(websocket: WebSocket, status: int, code: str, message: str, details: dict[str, Any] | None = None) -> None:
    body = m.ErrorResponse(error=m.ErrorBody(code=code, message=message, details=details)).model_dump(mode="json", exclude_none=True)
    try:
        await websocket.send_denial_response(JSONResponse(body, status_code=status))
    except RuntimeError:  # server without the denial-response extension
        await websocket.close(code=1008)


async def ws_endpoint(websocket: WebSocket) -> None:
    from ..app import WsSession
    from .http import authenticate

    hub: HubContext = websocket.app.state.hub
    channel = websocket.app.state.channel

    token = bearer_from_headers(websocket.headers)
    if token is None:
        token = token_from_query(websocket.scope.get("query_string", b""))
        if token:
            log.warning("websocket authenticated via ?token= (clients should send an Authorization header)")
    try:
        if token is None and channel == "lan" and hub.config.bundle.config.web.enabled:
            token = cookie_credential(websocket.cookies, websocket.headers, method="GET", scheme=websocket.url.scheme, websocket=True)
        principal = authenticate(hub, channel, token)
    except m.ApiError as err:
        await _deny(websocket, err.status, err.code, err.message, err.details)
        return

    await websocket.accept()
    hub.activity.touch()  # someone opened the remote: poll closely for a while
    await hub.refresh_live_state()  # before subscribing to the event bus, so the hello stays the first frame
    sid = "s_" + secrets.token_hex(6)
    queue = hub.bus.subscribe(label=sid)
    session = WsSession(
        id=sid, principal=principal, websocket=websocket, queue=queue, remote_ip=websocket.client.host if websocket.client else None
    )
    hub.sessions.add(session)
    log.info("ws connected", extra={"session": sid, "device": principal.device_id})

    hello = m.Hello(
        hub=m.HelloHub(id=hub.info().id, name=hub.info().name, version=hub.info().version, api=hub.info().api),
        session=sid,
        device_id=principal.device_id,
        state=hub.state.snapshot(),
        push=hub.push_info(),
    )
    queue.put(hello.model_dump(mode="json"))

    limiter = RateLimiter(CMD_RATE_PER_S)
    recv = asyncio.create_task(_receive_loop(hub, session, limiter), name=f"ws-recv-{sid}")
    send = asyncio.create_task(_send_loop(session), name=f"ws-send-{sid}")
    try:
        done, pending = await asyncio.wait({recv, send}, return_when=asyncio.FIRST_COMPLETED)
        for t in pending:
            t.cancel()
        for t in pending:
            with contextlib.suppress(asyncio.CancelledError, WebSocketDisconnect, RuntimeError):
                await t
        for t in done:
            if t.exception() is not None and not isinstance(t.exception(), (WebSocketDisconnect, RuntimeError)):
                log.error("ws task failed", exc_info=t.exception())
    finally:
        hub.bus.unsubscribe(queue)
        hub.sessions.remove(session)
        for hook in hub.hooks.session_closed:
            try:
                await hook(session)
            except Exception:
                log.exception("session_closed hook failed")
        code = session.close_code or (CLOSE_SLOW_CLIENT if queue.overflowed else 1000)
        with contextlib.suppress(RuntimeError, WebSocketDisconnect):
            await websocket.close(code=code)
        log.info("ws closed", extra={"session": sid, "code": code})


async def _send_loop(session: WsSession) -> None:
    while True:
        payload = await session.queue.get()
        if payload is None:
            return
        await session.websocket.send_text(json.dumps(payload, separators=(",", ":"), ensure_ascii=False))


async def _receive_loop(hub: HubContext, session: WsSession, limiter: RateLimiter) -> None:
    ws = session.websocket
    while True:
        try:
            text = await asyncio.wait_for(ws.receive_text(), IDLE_TIMEOUT_S)
        except TimeoutError:
            log.info("ws idle timeout", extra={"session": session.id})
            session.close_code = CLOSE_IDLE
            return
        except (WebSocketDisconnect, RuntimeError):
            return
        await _handle_text(hub, session, limiter, text)


async def _handle_text(hub: HubContext, session: WsSession, limiter: RateLimiter, text: str) -> None:
    try:
        msg = _CLIENT_MSG.validate_json(text)
    except ValidationError:
        log.debug("ignoring unrecognized ws message", extra={"session": session.id})
        return
    if isinstance(msg, m.Ping):
        session.queue.put(m.Pong(ts=msg.ts, hub_ts=hub.clock.wall_ms()).model_dump(mode="json"))
    elif isinstance(msg, m.Cmd):
        await _run_command(hub, session, limiter, msg)
    else:
        hub.metrics.record_pointer()
        hub.activity.touch()
        if hub.hooks.pointer is not None:
            await hub.hooks.pointer(session, msg)


async def _run_command(hub: HubContext, session: WsSession, limiter: RateLimiter, cmd: m.Cmd) -> None:
    rid = "r_" + secrets.token_hex(4)
    tok = request_id.set(rid)
    t0 = time.perf_counter()
    try:
        if not limiter.allow():
            raise m.ApiError("locked", "Too many commands per second")
        ctx = CommandContext(hub=hub, principal=session.principal, session=session.id, remote_ip=session.remote_ip)
        result = await hub.commands.dispatch(cmd.cmd, cmd.args, ctx)
        ack = m.Ack(id=cmd.id, ok=True, result=result)
    except m.ApiError as err:
        ack = m.Ack(id=cmd.id, ok=False, error=err.body())
    except Exception:
        log.exception("command failed", extra={"cmd": cmd.cmd})
        ack = m.Ack(id=cmd.id, ok=False, error=m.ErrorBody(code="internal", message="Internal error"))
    finally:
        request_id.reset(tok)
    log.debug("cmd", extra={"cmd": cmd.cmd, "ok": ack.ok, "dur_ms": round((time.perf_counter() - t0) * 1000, 3), "req": rid})
    session.queue.put(ack.wire())
