"""In-process event bus with bounded per-session queues, plus the shared state snapshot (E02-S04)."""

from __future__ import annotations

import asyncio
import logging
from collections import deque
from collections.abc import Callable
from typing import Any, Literal

from pydantic import BaseModel

from ..api import models as m

log = logging.getLogger("pitv.events")

QUEUE_MAX = 256


class SessionQueue:
    """Outbound queue for one WebSocket session.

    When full: incoming droppable messages (position ticks, pointer-related) are discarded; for a
    non-droppable message the oldest droppable one is evicted; if none is left the client is too
    slow and the session is flagged ``overflowed`` (the WS layer then closes it).
    """

    def __init__(self, maxsize: int = QUEUE_MAX, label: str = "") -> None:
        self.maxsize = maxsize
        self.label = label
        self._items: deque[tuple[dict[str, Any], bool]] = deque()
        self._wakeup = asyncio.Event()
        self.closed = False
        self.overflowed = False
        self.dropped = 0

    def put(self, payload: dict[str, Any], droppable: bool = False) -> Literal["ok", "dropped", "overflow"]:
        if self.closed:
            return "dropped"
        if len(self._items) >= self.maxsize:
            if droppable:
                self.dropped += 1
                return "dropped"
            for i, (_, was_droppable) in enumerate(self._items):
                if was_droppable:
                    del self._items[i]
                    self.dropped += 1
                    break
            else:
                self.overflowed = True
                log.warning("slow client: outbound queue full", extra={"session": self.label, "dropped": self.dropped})
                self._wakeup.set()
                return "overflow"
        self._items.append((payload, droppable))
        self._wakeup.set()
        return "ok"

    async def get(self) -> dict[str, Any] | None:
        """Next payload, or ``None`` once the queue is closed/overflowed and drained."""
        while True:
            if self._items:
                return self._items.popleft()[0]
            if self.closed or self.overflowed:
                return None
            self._wakeup.clear()
            await self._wakeup.wait()

    def close(self) -> None:
        self.closed = True
        self._wakeup.set()

    def __len__(self) -> int:
        return len(self._items)


class EventBus:
    def __init__(self) -> None:
        self._queues: set[SessionQueue] = set()

    def subscribe(self, label: str = "") -> SessionQueue:
        q = SessionQueue(label=label)
        self._queues.add(q)
        return q

    def unsubscribe(self, q: SessionQueue) -> None:
        self._queues.discard(q)
        q.close()

    @property
    def subscriber_count(self) -> int:
        return len(self._queues)

    def publish(self, evt: str, data: BaseModel | dict[str, Any], *, droppable: bool = False) -> None:
        payload_data = data.model_dump(mode="json") if isinstance(data, BaseModel) else data
        message = {"t": "evt", "evt": evt, "data": payload_data}
        for q in list(self._queues):
            q.put(message, droppable=droppable)


class StateStore:
    """Authoritative snapshot of hub state; every change also publishes the matching event."""

    def __init__(self, bus: EventBus) -> None:
        self._bus = bus
        self.state = m.State()
        self.on_change: list[Callable[[], None]] = []  # called after playback or volume changed (the Apple push planner listens)

    def snapshot(self) -> m.State:
        return self.state.model_copy(deep=True)

    def set_foreground(self, fg: m.Foreground) -> None:
        if fg != self.state.foreground:
            self.state.foreground = fg
            self._bus.publish("foreground", fg)

    def set_playback(self, pb: m.PlaybackState, *, droppable: bool = False) -> None:
        self.state.playback = pb
        self._bus.publish("playback", pb, droppable=droppable)
        for fn in self.on_change:
            fn()

    def set_volume(self, vol: m.VolumeState) -> None:
        if vol != self.state.volume:
            self.state.volume = vol
            self._bus.publish("volume", vol)
            for fn in self.on_change:
                fn()

    def set_tv(self, tv: m.TvState) -> None:
        if tv != self.state.tv:
            self.state.tv = tv
            self._bus.publish("tv", tv)

    def set_mirroring(self, mir: m.MirroringState) -> None:
        if mir != self.state.mirroring:
            self.state.mirroring = mir
            self._bus.publish("mirroring", mir)

    def set_apps_version(self, v: int) -> None:
        if v != self.state.apps_version:
            self.state.apps_version = v
            self._bus.publish("apps_changed", m.AppsChanged(apps_version=v))

    def set_actions_version(self, v: int) -> None:
        if v != self.state.actions_version:
            self.state.actions_version = v
            self._bus.publish("actions_changed", m.ActionsChanged(actions_version=v))
