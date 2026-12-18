"""When the iPhone's lock-screen card needs an Apple push, and what it carries (E10-S14, ADR-017).

Pure functions: old and new playback state in, the pushes to send out. The service (``services/push.py``) debounces, sends and
keeps the tokens; nothing here touches the network or a clock.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Literal
from urllib.parse import urlparse

from .api import models as m

STALE_CAP_S = 15 * 60  # a card with push is wrong for at most this long if the hub goes quiet
END_GRACE_S = 30
REFRESH_S = 10 * 60  # a refresh while playing, so the stale date moves on
SEEK_JUMP_S = 2.0
DISMISS_S = 10
ATTRIBUTES_TYPE = "PiTVActivityAttributes"

Kind = Literal["start", "update", "end"]


@dataclass(frozen=True)
class Snapshot:
    """What a card shows. ``at`` is wall-clock seconds when ``position`` was true."""

    item_id: str | None
    title: str
    source: str
    live: bool
    paused: bool
    speed: float
    position: float | None
    duration: float | None
    volume: int
    at: float


@dataclass(frozen=True)
class Card:
    device_id: str
    activity_id: str
    token: str
    env: str


@dataclass(frozen=True)
class Phone:
    """An iPhone that can be started a card by push."""

    device_id: str
    token: str
    env: str


@dataclass(frozen=True)
class Push:
    kind: Kind
    token: str
    env: str
    device_id: str
    activity_id: str | None
    priority: int
    payload: dict[str, Any]


def site_name(url: str) -> str:
    """Same rule as `LiveActivityContent.siteName` in PiTVKit."""
    host = (urlparse(url).hostname or "").lower()
    if not host:
        return "Pi TV"
    bare = host.removeprefix("www.")
    return {
        "youtube.com": "YouTube", "youtu.be": "YouTube", "m.youtube.com": "YouTube", "music.youtube.com": "YouTube",
        "vimeo.com": "Vimeo", "player.vimeo.com": "Vimeo", "twitch.tv": "Twitch",
    }.get(bare, bare)  # fmt: skip


def snapshot(pb: m.PlaybackState, volume: int, at: float) -> Snapshot | None:
    """``None`` when nothing is loaded (idle or error): there is no card."""
    if pb.status not in ("playing", "paused", "loading"):
        return None
    url = pb.item.url if pb.item else ""
    title = (pb.item.title or "").strip() if pb.item else ""
    return Snapshot(
        item_id=pb.item.id if pb.item else None,
        title=title or url or "Pi TV",
        source=site_name(url),
        live=pb.live,
        paused=pb.paused or pb.status == "paused",
        speed=pb.speed,
        position=None if pb.live else max(pb.position or 0.0, 0.0),
        duration=None if pb.live or not pb.duration or pb.duration <= 0 else pb.duration,
        volume=volume,
        at=at,
    )


def predicted_position(s: Snapshot, now: float) -> float | None:
    if s.position is None:
        return None
    return s.position if s.paused else s.position + max(now - s.at, 0.0) * s.speed


def stale_date(s: Snapshot, now: float) -> int:
    cap = now + STALE_CAP_S
    if s.paused or s.position is None or s.duration is None or s.speed <= 0:
        return math.floor(cap)
    end = s.at + max(s.duration - s.position, 0.0) / s.speed
    return math.floor(min(cap, end + END_GRACE_S))


def content_state(s: Snapshot, *, no_titles: bool) -> dict[str, Any]:
    """The JSON the card's ``ContentState`` decodes (keys as in `LiveActivityContent`'s Codable, dates as Unix seconds)."""
    return {
        "content": {
            "title": "Playing on Pi TV" if no_titles else s.title,
            "source": "Pi TV" if no_titles else s.source,
            "live": s.live,
            "paused": s.paused,
            "speed": s.speed,
            "elapsed": s.position,
            "duration": s.duration,
            "as_of": s.at,
        },
        "message": None,
    }


def change_kinds(old: Snapshot | None, new: Snapshot | None, now: float) -> set[str]:
    """What differs between two snapshots, in the words of the rules: start, end, item, play_pause, speed, seek, volume."""
    if old is None and new is None:
        return set()
    if old is None:
        return {"start"}
    if new is None:
        return {"end"}
    kinds: set[str] = set()
    if new.item_id != old.item_id or new.title != old.title or new.live != old.live or new.duration != old.duration:
        kinds.add("item")
    if new.paused != old.paused:
        kinds.add("play_pause")
    if new.speed != old.speed:
        kinds.add("speed")
    predicted, actual = predicted_position(old, new.at), new.position
    if predicted is not None and actual is not None and abs(actual - predicted) > SEEK_JUMP_S:
        kinds.add("seek")
    if new.volume != old.volume:
        kinds.add("volume")
    return kinds


def plan(
    old: Snapshot | None,
    new: Snapshot | None,
    *,
    cards: list[Card],
    phones: list[Phone],
    now: float,
    no_titles: bool,
    hub_name: str,
    last_push_at: float | None = None,
) -> list[Push]:
    """Every push the change from ``old`` to ``new`` calls for. At most one per card, and one start per phone without a card."""
    kinds = change_kinds(old, new, now)
    if new is None:
        if old is None:
            return []
        return [Push("end", c.token, c.env, c.device_id, c.activity_id, 10, _end_payload(old, now, no_titles)) for c in cards]
    state = content_state(new, no_titles=no_titles)
    stale = stale_date(new, now)
    pushes: list[Push] = []
    if "start" in kinds:
        carded = {c.device_id for c in cards}
        for p in phones:
            if p.device_id in carded:
                continue
            body = "Playing on Pi TV" if no_titles else new.title
            payload = {
                "aps": {
                    "timestamp": math.floor(now), "event": "start", "content-state": state, "stale-date": stale,
                    "attributes-type": ATTRIBUTES_TYPE, "attributes": {"hubName": hub_name},
                    "alert": {"title": "Pi TV", "body": body},
                }
            }  # fmt: skip
            pushes.append(Push("start", p.token, p.env, p.device_id, None, 10, payload))
        return pushes
    refresh = last_push_at is not None and not new.paused and now - last_push_at >= REFRESH_S
    if not kinds and not refresh:
        return []
    priority = 5 if kinds <= {"volume"} else 10
    payload = {"aps": {"timestamp": math.floor(now), "event": "update", "content-state": state, "stale-date": stale}}
    return [Push("update", c.token, c.env, c.device_id, c.activity_id, priority, payload) for c in cards]


def _end_payload(last: Snapshot, now: float, no_titles: bool) -> dict[str, Any]:
    return {
        "aps": {
            "timestamp": math.floor(now), "event": "end", "dismissal-date": math.floor(now) + DISMISS_S,
            "content-state": content_state(last, no_titles=no_titles),
        }
    }  # fmt: skip
