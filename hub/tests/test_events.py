from __future__ import annotations

import asyncio
import logging

import pytest

from pitv_hub.services.events import EventBus, SessionQueue, StateStore


def msg(n: int) -> dict[str, int]:
    return {"n": n}


def test_queue_drops_incoming_droppable_when_full() -> None:
    q = SessionQueue(maxsize=2)
    assert q.put(msg(1)) == "ok"
    assert q.put(msg(2)) == "ok"
    assert q.put(msg(3), droppable=True) == "dropped"
    assert len(q) == 2 and q.dropped == 1


def test_queue_evicts_oldest_droppable_for_important_message() -> None:
    q = SessionQueue(maxsize=3)
    q.put(msg(1))
    q.put(msg(2), droppable=True)
    q.put(msg(3), droppable=True)
    assert q.put(msg(4)) == "ok"  # evicts msg 2 (oldest droppable)
    assert [m[0]["n"] for m in q._items] == [1, 3, 4]
    assert q.dropped == 1


def test_queue_overflow_flags_slow_client_and_logs(caplog: pytest.LogCaptureFixture) -> None:
    q = SessionQueue(maxsize=2, label="s_test")
    q.put(msg(1))
    q.put(msg(2))
    with caplog.at_level(logging.WARNING, logger="pitv.events"):
        assert q.put(msg(3)) == "overflow"
    assert q.overflowed
    assert any("slow client" in r.getMessage() for r in caplog.records)


async def test_get_returns_items_then_none_after_close() -> None:
    q = SessionQueue()
    q.put(msg(1))
    assert await q.get() == msg(1)
    waiter = asyncio.create_task(q.get())
    await asyncio.sleep(0.01)
    assert not waiter.done()
    q.close()
    assert await waiter is None


def test_bus_fans_out_to_every_subscriber_and_unsubscribes() -> None:
    bus = EventBus()
    a, b = bus.subscribe("a"), bus.subscribe("b")
    bus.publish("toast", {"level": "info", "message": "hi"})
    assert len(a) == 1 and len(b) == 1
    bus.unsubscribe(a)
    bus.publish("toast", {"level": "info", "message": "again"})
    assert len(a) == 1 and len(b) == 2  # `a` got nothing after unsubscribing
    assert bus.subscriber_count == 1


def test_state_store_publishes_only_real_changes() -> None:
    from pitv_hub.api import models as m

    bus = EventBus()
    q = bus.subscribe()
    store = StateStore(bus)
    store.set_volume(m.VolumeState(level=30))
    store.set_volume(m.VolumeState(level=30))  # unchanged -> no event
    assert len(q) == 1
    store.set_apps_version(2)
    assert store.snapshot().apps_version == 2
    assert len(q) == 2
