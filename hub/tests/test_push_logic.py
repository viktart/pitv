"""E10-S14: when a lock-screen card needs a push, and what the push says (pure functions)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from pitv_hub import push_logic as pl
from pitv_hub.api import models as m

CASES = json.loads((Path(__file__).resolve().parents[2] / "protocol" / "now-playing-cases.json").read_text())["cases"]
T0 = 1_000_000.0


def snap(**kw: Any) -> pl.Snapshot:
    base: dict[str, Any] = {
        "item_id": "q1", "title": "Film", "source": "YouTube", "live": False, "paused": False, "speed": 1.0,
        "position": 100.0, "duration": 3600.0, "volume": 40, "at": T0,
    }  # fmt: skip
    return pl.Snapshot(**{**base, **kw})


CARD = pl.Card("d1", "act-1", "aa" * 16, "sandbox")
CARD2 = pl.Card("d2", "act-2", "bb" * 16, "sandbox")
PHONE = pl.Phone("d1", "cc" * 16, "sandbox")


def plan(old: pl.Snapshot | None, new: pl.Snapshot | None, *, cards: list[pl.Card] | None = None, phones: list[pl.Phone] | None = None,
         now: float | None = None, last: float | None = None, no_titles: bool = False) -> list[pl.Push]:  # fmt: skip
    return pl.plan(old, new, cards=[CARD, CARD2] if cards is None else cards, phones=[PHONE] if phones is None else phones,
                   now=now if now is not None else (new.at if new else T0), no_titles=no_titles, hub_name="Pi TV", last_push_at=last)  # fmt: skip


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["name"])
def test_the_snapshot_follows_the_shared_table(case: dict[str, Any]) -> None:
    p = case["playback"]
    item = m.PlaybackItem(id="q1", url=p["url"], title=p["title"]) if p["url"] else None
    pb = m.PlaybackState(
        status=p["status"], item=item, position=p["position"], duration=p["duration"], paused=p["paused"], speed=p["speed"], live=p["live"]
    )
    got = pl.snapshot(pb, 40, T0)
    exp = case["expect"]
    if exp is None:
        assert got is None
        return
    assert got is not None
    assert (got.title, got.source, got.live, got.paused, got.speed) == (
        exp["title"],
        exp["source"],
        exp["live"],
        exp["paused"],
        exp["speed"],
    )
    assert got.position == exp["elapsed"] and got.duration == exp["duration"]


def test_nothing_changed_nothing_is_sent() -> None:
    old = snap()
    assert plan(old, snap(position=101.0, at=T0 + 1)) == []
    assert plan(None, None) == []


def test_pausing_updates_every_card_once_at_priority_10() -> None:
    out = plan(snap(), snap(paused=True, at=T0 + 5, position=105.0))
    assert [(p.kind, p.device_id, p.priority) for p in out] == [("update", "d1", 10), ("update", "d2", 10)]
    assert out[0].payload["aps"]["content-state"]["content"]["paused"] is True


def test_the_queue_advancing_is_one_update_per_card() -> None:
    out = plan(snap(), snap(item_id="q2", title="Next", position=0.0, at=T0 + 3))
    assert len(out) == 2 and all(p.payload["aps"]["content-state"]["content"]["title"] == "Next" for p in out)


def test_a_seek_is_a_jump_of_more_than_two_seconds_from_the_prediction() -> None:
    assert plan(snap(), snap(position=103.0, at=T0 + 1)) == [], "1 s later the position should be 101; 103 is within 2 s"
    assert len(plan(snap(), snap(position=400.0, at=T0 + 1))) == 2
    assert plan(snap(paused=True), snap(paused=True, position=100.5, at=T0 + 60)) == [], "a paused video does not move"


def test_speed_and_live_changes_update() -> None:
    assert len(plan(snap(), snap(speed=1.5, at=T0 + 1, position=101.0))) == 2
    assert len(plan(snap(), snap(live=True, position=None, duration=None, at=T0 + 1))) == 2


def test_a_volume_change_is_priority_5() -> None:
    out = plan(snap(), snap(volume=55, at=T0 + 1, position=101.0))
    assert [p.priority for p in out] == [5, 5]


def test_a_refresh_every_ten_minutes_while_playing_is_priority_5_and_never_while_paused() -> None:
    now = T0 + 601
    out = plan(snap(), snap(at=now, position=100.0 + 601), now=now, last=T0)
    assert [p.priority for p in out] == [5, 5]
    assert plan(snap(paused=True), snap(paused=True, at=now), now=now, last=T0) == []
    assert plan(snap(), snap(at=T0 + 60, position=160.0), now=T0 + 60, last=T0) == []


def test_idle_to_playing_starts_a_card_on_each_phone_without_one() -> None:
    other = pl.Phone("d3", "dd" * 16, "production")
    out = plan(None, snap(), cards=[CARD], phones=[PHONE, other])
    assert [(p.kind, p.device_id) for p in out] == [("start", "d3")], "d1 already has a card"
    aps = out[0].payload["aps"]
    assert aps["event"] == "start" and aps["attributes-type"] == "PiTVActivityAttributes" and aps["attributes"] == {"hubName": "Pi TV"}
    assert out[0].env == "production" and out[0].priority == 10


def test_stopping_ends_every_card_with_a_dismissal_date_ten_seconds_on() -> None:
    out = plan(snap(), None, now=T0 + 9)
    assert [(p.kind, p.device_id) for p in out] == [("end", "d1"), ("end", "d2")]
    assert out[0].payload["aps"]["dismissal-date"] == int(T0 + 9) + 10


def test_the_stale_date_is_the_earlier_of_the_end_plus_30_s_and_15_minutes() -> None:
    assert pl.stale_date(snap(position=0, duration=7200), T0) == int(T0 + 900)
    assert pl.stale_date(snap(position=50, duration=60), T0) == int(T0 + 10 + 30)
    assert pl.stale_date(snap(paused=True, position=50, duration=60), T0) == int(T0 + 900)
    assert pl.stale_date(snap(live=True, position=None, duration=None), T0) == int(T0 + 900)


def test_no_titles_hides_the_title_and_site() -> None:
    out = plan(snap(), snap(paused=True, at=T0 + 1, position=101.0), no_titles=True)
    c = out[0].payload["aps"]["content-state"]["content"]
    assert (c["title"], c["source"]) == ("Playing on Pi TV", "Pi TV")
    start = plan(None, snap(), cards=[], no_titles=True)[0].payload["aps"]
    assert start["alert"]["body"] == "Playing on Pi TV"


def test_the_content_state_uses_the_keys_and_unix_dates_the_card_decodes() -> None:
    c = pl.content_state(snap(), no_titles=False)
    assert set(c) == {"content", "message"} and set(c["content"]) == {
        "title",
        "source",
        "live",
        "paused",
        "speed",
        "elapsed",
        "duration",
        "as_of",
    }
    assert c["content"]["as_of"] == T0 and isinstance(c["content"]["as_of"], float)
