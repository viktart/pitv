"""``PageBridge``: the hub's end of the browser extension (E13-S11, ADR-023).

It keeps the latest page video, sends operations and waits for their answer. One connection at a time: a newer one replaces the older.
Nothing is logged but hosts: never a page URL, a title or a token.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from pydantic import ValidationError

from ..api import bridge as b
from ..api import models as m

if TYPE_CHECKING:
    from ..app import HubContext

log = logging.getLogger("pitv.page")

ACK_TIMEOUT_S = 1.5
STALE_S = 10.0  # a playing video reports at least once a second: silence for this long means it is gone
BAD_LOG_INTERVAL_S = 60.0
BLOCKED_MESSAGE = "The browser needs a tap on the video first"


@dataclass(eq=False)
class Link:
    send: Callable[[str], Awaitable[None]]
    close: Callable[..., Awaitable[None]]


class PageBridge:
    def __init__(self, hub: HubContext) -> None:
        self.hub = hub
        self.ack_timeout_s = ACK_TIMEOUT_S
        self.stale_s = STALE_S
        self.video: b.PageVideo | None = None
        self.ext_version: str | None = None
        self.browser: str | None = None
        self.on_change: Callable[[], None] | None = None
        self._link: Link | None = None
        self._next_id = 0
        self._waiting: dict[int, asyncio.Future[b.BridgeAck]] = {}
        self._watchdog: asyncio.TimerHandle | None = None
        self._last_bad_log = -BAD_LOG_INTERVAL_S
        self._tasks: set[asyncio.Task[Any]] = set()

    @property
    def connected(self) -> bool:
        return self._link is not None

    # ------------------------------------------------------------ connection
    def attach(self, send: Callable[[str], Awaitable[None]], close: Callable[..., Awaitable[None]]) -> Link:
        link = Link(send, close)
        old, self._link = self._link, link
        if old is not None:
            self._fail_waiting()
            self._spawn(self._close(old, b.CLOSE_REPLACED))
            self._set_video(None)
        self.ext_version = self.browser = None
        log.info("page bridge connected", extra={"replaced": old is not None})
        return link

    def detach(self, link: Link) -> None:
        if link is not self._link:
            return  # replaced: the new one is in charge
        self._link = None
        self.ext_version = self.browser = None
        self._fail_waiting()
        self._set_video(None)
        log.info("page bridge disconnected")

    async def _close(self, link: Link, code: int) -> None:
        with contextlib.suppress(Exception):
            await link.close(code=code)

    def _spawn(self, coro: Any) -> None:
        t = asyncio.create_task(coro)
        self._tasks.add(t)
        t.add_done_callback(self._tasks.discard)

    # -------------------------------------------------------------- incoming
    async def handle(self, link: Link, text: str) -> None:
        if link is not self._link:
            return
        try:
            if len(text.encode("utf-8")) > b.MAX_MESSAGE:
                raise ValueError("too large")
            msg = b.INCOMING.validate_json(text)
        except (ValueError, ValidationError):
            now = self.hub.clock.monotonic()
            if now - self._last_bad_log >= BAD_LOG_INTERVAL_S:
                self._last_bad_log = now
                log.warning("page bridge: dropped a message that is not valid or too large", extra={"bytes": len(text)})
            return
        if isinstance(msg, b.BridgeHello):
            self.ext_version, self.browser = msg.ext_version, msg.browser
        elif isinstance(msg, b.BridgeAck):
            fut = self._waiting.pop(msg.id, None)
            if fut is not None and not fut.done():
                fut.set_result(msg)
        else:
            await self._on_state(msg.state)

    async def _on_state(self, video: b.PageVideo | None) -> None:
        before = self.video
        appeared_or_changed = (video is None) != (before is None) or (
            video is not None and before is not None and (video.tab, video.frame, video.status) != (before.tab, before.frame, before.status)
        )
        if appeared_or_changed:
            self.hub.activity.touch()
            # Which player is on screen depends on the foreground, and nobody may be polling it (no phone connected).
            if self.hub.windows_service is not None:
                self.video = video  # so the foreground hook sees the new video
                await self.hub.windows_service.poll_once()
        self._set_video(video)

    def _set_video(self, video: b.PageVideo | None) -> None:
        self.video = video
        self._arm_watchdog()
        if self.on_change is not None:
            self.on_change()

    def _arm_watchdog(self) -> None:
        if self._watchdog is not None:
            self._watchdog.cancel()
            self._watchdog = None
        if self.video is not None and self.video.status == "playing":
            self._watchdog = asyncio.get_running_loop().call_later(self.stale_s, self._stale)

    def _stale(self) -> None:
        self._watchdog = None
        log.info("page video dropped: no report while playing")
        self._set_video(None)

    # -------------------------------------------------------------- commands
    async def command(self, op: str, value: Any = None, *, timeout: float | None = None) -> dict[str, Any]:
        """Send one operation and wait for the extension's answer.

        Raises ``unavailable`` (no extension, no video, or the browser refused; ``details.reason`` is ``blocked_by_browser``,
        ``gone`` or ``unsupported``) or ``timeout``.
        """
        link = self._link
        if link is None or (self.video is None and op != "dump"):
            raise m.ApiError("unavailable", "There is no page video to control", details={"reason": "gone"})
        self._next_id += 1
        cid = self._next_id
        fut: asyncio.Future[b.BridgeAck] = asyncio.get_running_loop().create_future()
        self._waiting[cid] = fut
        try:
            await link.send(json.dumps(b.BridgeCmd(id=cid, op=op, value=value).model_dump(mode="json"), separators=(",", ":")))
            ack = await asyncio.wait_for(fut, timeout if timeout is not None else self.ack_timeout_s)
        except TimeoutError as exc:
            raise m.ApiError("timeout", "The browser did not answer") from exc
        except (ConnectionError, RuntimeError, OSError) as exc:
            raise m.ApiError("unavailable", "The browser is gone", details={"reason": "gone"}) from exc
        finally:
            self._waiting.pop(cid, None)
        if ack.ok:
            return ack.data or {}
        if ack.error == "timeout":
            raise m.ApiError("timeout", "The browser did not answer")
        if ack.error == "blocked":
            raise m.ApiError("unavailable", BLOCKED_MESSAGE, details={"reason": "blocked_by_browser"})
        if ack.error == "gone":
            raise m.ApiError("unavailable", "The video is gone", details={"reason": "gone"})
        raise m.ApiError("unavailable", "This player cannot do that", details={"reason": "unsupported"})

    def _fail_waiting(self) -> None:
        for fut in self._waiting.values():
            if not fut.done():
                fut.set_exception(ConnectionError("page bridge closed"))
        self._waiting.clear()

    # ---------------------------------------------------------------- status
    def status(self) -> dict[str, Any]:
        return {
            "connected": self.connected,
            "ext_version": self.ext_version,
            "browser": self.browser,
            "video": self.video.model_dump(mode="json") if self.video else None,
        }

    def close(self) -> None:
        if self._watchdog is not None:
            self._watchdog.cancel()
            self._watchdog = None
