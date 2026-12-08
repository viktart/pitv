"""Input service against the fake backends (E05-S02…S07)."""

from __future__ import annotations

import asyncio
import random
from types import SimpleNamespace
from typing import Any

import pytest

from pitv_hub.api import models as m
from pitv_hub.api.auth import ADMIN_PRINCIPAL
from pitv_hub.api.commands import CommandContext
from pitv_hub.app import HubContext
from pitv_hub.backends.fake import FakeInput, FakePlayer, FakeText
from pitv_hub.services.input import HELD_KEY_TIMEOUT_S, KEY_TABLE, InputService, resolve_combo, resolve_key


@pytest.fixture
def svc(hub: HubContext) -> InputService:
    assert hub.input is not None
    return hub.input


@pytest.fixture
def fake(hub: HubContext) -> FakeInput:
    assert isinstance(hub.backends.input, FakeInput)
    return hub.backends.input


def sess(sid: str = "s_1") -> Any:
    return SimpleNamespace(id=sid)


def ctx(hub: HubContext, sid: str | None = "s_1") -> CommandContext:
    return CommandContext(hub=hub, principal=ADMIN_PRINCIPAL, session=sid)


async def key(hub: HubContext, sid: str | None = "s_1", **kw: Any) -> None:
    await hub.commands.dispatch("key", kw, ctx(hub, sid))


# ------------------------------------------------------------------ key table


@pytest.mark.parametrize("name", m.NAMED_KEYS)
def test_every_protocol_key_name_resolves_or_is_special(name: str) -> None:
    if name == "menu":
        return  # handled via config
    assert resolve_key(name).startswith("KEY_")


@pytest.mark.parametrize(
    ("name", "code"), [("ok", "KEY_ENTER"), ("back", "KEY_ESC"), ("up", "KEY_UP"), ("home_key", "KEY_HOME"), ("a", "KEY_A"), ("7", "KEY_7")]
)
def test_key_mapping(name: str, code: str) -> None:
    assert resolve_key(name) == code


@pytest.mark.parametrize("bad", ["home", "desktop", "bogus", "ä", ""])
def test_unknown_and_nav_names_are_invalid_args(bad: str) -> None:
    with pytest.raises(m.ApiError) as e:
        resolve_key(bad)
    assert e.value.code == "invalid_args"
    if bad == "home":
        assert "nav" in e.value.message


def test_combo_resolution_and_validation() -> None:
    assert resolve_combo("ctrl+l") == ["KEY_LEFTCTRL", "KEY_L"]
    assert resolve_combo("Ctrl+Shift+T") == ["KEY_LEFTCTRL", "KEY_LEFTSHIFT", "KEY_T"]
    for bad in ["l", "a+b", "ctrl+", "ctrl+nope"]:
        with pytest.raises(m.ApiError):
            resolve_combo(bad)


def test_key_table_has_no_duplicate_targets_for_distinct_special_keys() -> None:
    assert KEY_TABLE["ok"] == KEY_TABLE["enter"]
    assert KEY_TABLE["back"] == KEY_TABLE["esc"]


# --------------------------------------------------------------- key commands


async def test_tap_down_up_and_combo(hub: HubContext, fake: FakeInput) -> None:
    await key(hub, key="ok")
    await key(hub, combo="ctrl+l")
    assert fake.events == [("key", ("KEY_ENTER", "tap")), ("combo", (("KEY_LEFTCTRL", "KEY_L"),))]


async def test_home_key_command_is_rejected_with_pointer_to_nav(hub: HubContext) -> None:
    with pytest.raises(m.ApiError) as e:
        await key(hub, key="home")
    assert e.value.code == "invalid_args"


async def test_menu_sends_configured_context_combo(hub: HubContext, fake: FakeInput) -> None:
    await key(hub, key="menu")
    assert fake.events[-1] == ("combo", (("KEY_LEFTSHIFT", "KEY_F10"),))


async def test_playpause_toggles_mpv_when_running_else_sends_key(hub: HubContext, fake: FakeInput) -> None:
    await key(hub, key="playpause")
    assert fake.events[-1] == ("key", ("KEY_PLAYPAUSE", "tap"))
    player = hub.backends.player
    assert isinstance(player, FakePlayer)
    await player.start("https://example.com/a.mp4", SimpleNamespace(start=None))  # type: ignore[arg-type]
    n = len(fake.events)
    await key(hub, key="playpause")
    assert len(fake.events) == n  # no key emitted
    assert any(
        (r[0] == "command" and r[1:] == ("cycle", "pause")) or (r[0] == "command" and r[1] == ("cycle", "pause")) for r in player.calls
    )
    await player.stop()


async def test_text_goes_to_text_backend_and_empty_is_noop(hub: HubContext) -> None:
    assert isinstance(hub.backends.text, FakeText)
    await hub.commands.dispatch("text", {"text": "zażółć gęślą jaźń 😀"}, ctx(hub))
    await hub.commands.dispatch("text", {"text": ""}, ctx(hub))
    assert hub.backends.text.typed == ["zażółć gęślą jaźń 😀"]


def test_text_over_4096_bytes_is_rejected() -> None:
    with pytest.raises(ValueError):
        m.TextArgs(text="ż" * 2049)


# ------------------------------------------------------------------- pointer


async def test_moves_are_summed_and_fractions_carried(svc: InputService, fake: FakeInput) -> None:
    s = sess()
    for _ in range(4):
        await svc.on_pointer(s, m.PointerMove(dx=0.5, dy=-0.25))
    await svc.flush()
    assert fake.events == [("pointer", (2, -1))]


async def test_fractional_remainder_is_not_lost(svc: InputService, fake: FakeInput) -> None:
    s = sess()
    total_x = 0
    for _ in range(12):
        await svc.on_pointer(s, m.PointerMove(dx=0.25, dy=0))
        await svc.flush()
        total_x += sum(e[1][0] for e in fake.events if e[0] == "pointer")
        fake.events.clear()
    assert total_x == 3  # 12 * 0.25 = 3.0, emitted as integers over time


async def test_negative_fractions_truncate_toward_zero_and_carry(svc: InputService, fake: FakeInput) -> None:
    s = sess()
    await svc.on_pointer(s, m.PointerMove(dx=-0.6, dy=0))
    await svc.flush()
    assert fake.events == []
    await svc.on_pointer(s, m.PointerMove(dx=-0.6, dy=0))
    await svc.flush()
    assert fake.events == [("pointer", (-1, 0))]


async def test_pointer_scale_applies(hub: HubContext, svc: InputService, fake: FakeInput) -> None:
    hub.config.bundle.config.input.pointer_scale = 2.0
    await svc.on_pointer(sess(), m.PointerMove(dx=3, dy=1))
    await svc.flush()
    assert fake.events == [("pointer", (6, 2))]


async def test_connections_have_independent_remainders(svc: InputService, fake: FakeInput) -> None:
    await svc.on_pointer(sess("a"), m.PointerMove(dx=0.6, dy=0))
    await svc.on_pointer(sess("b"), m.PointerMove(dx=0.6, dy=0))
    await svc.flush()
    assert fake.events == []
    await svc.on_pointer(sess("a"), m.PointerMove(dx=0.6, dy=0))
    await svc.flush()
    assert fake.events == [("pointer", (1, 0))]


async def test_scroll_emits_hi_res_units(svc: InputService, fake: FakeInput) -> None:
    await svc.on_pointer(sess(), m.PointerScroll(dx=0, dy=-0.5))
    await svc.on_pointer(sess(), m.PointerScroll(dx=0, dy=1.0))
    await svc.flush()
    assert fake.events == [("scroll", (0, 60))]


async def test_button_flushes_pending_motion_first(svc: InputService, fake: FakeInput) -> None:
    s = sess()
    await svc.on_pointer(s, m.PointerMove(dx=5, dy=5))
    await svc.on_pointer(s, m.PointerButton(b="left", a="click"))
    assert fake.events == [("pointer", (5, 5)), ("button", ("left", "down")), ("button", ("left", "up"))]


async def test_double_click_is_two_clicks(svc: InputService, fake: FakeInput) -> None:
    await svc.on_pointer(sess(), m.PointerButton(b="right", a="double"))
    assert [e[1] for e in fake.events] == [("right", "down"), ("right", "up")] * 2


async def test_drag_down_move_up(svc: InputService, fake: FakeInput) -> None:
    s = sess()
    await svc.on_pointer(s, m.PointerButton(b="left", a="down"))
    assert fake.held_buttons == {"left"}
    await svc.on_pointer(s, m.PointerMove(dx=4, dy=0))
    await svc.on_pointer(s, m.PointerButton(b="left", a="up"))
    assert fake.held_buttons == set()


async def test_background_loop_flushes_on_its_own(svc: InputService, fake: FakeInput) -> None:
    svc.start()
    try:
        await svc.on_pointer(sess(), m.PointerMove(dx=7, dy=0))
        await asyncio.sleep(0.05)
        assert fake.events == [("pointer", (7, 0))]
    finally:
        await svc.stop()


async def test_burst_is_coalesced(svc: InputService, fake: FakeInput) -> None:
    s = sess()
    for _ in range(50):
        await svc.on_pointer(s, m.PointerMove(dx=1, dy=0))
    await svc.flush()
    assert fake.events == [("pointer", (50, 0))]
    assert svc.stats()["coalesced"] == 49


# -------------------------------------------------------------------- safety


async def test_disconnect_releases_only_that_connections_keys(hub: HubContext, svc: InputService, fake: FakeInput) -> None:
    await key(hub, "a", key="space", action="down")
    await key(hub, "b", key="tab", action="down")
    await svc.on_pointer(sess("a"), m.PointerButton(b="left", a="down"))
    await svc.release_session("a")
    assert fake.held_keys == {"KEY_TAB"}
    assert fake.held_buttons == set()


async def test_held_key_without_keepalive_expires_after_10s(hub: HubContext, svc: InputService, fake: FakeInput, clock: Any) -> None:
    await key(hub, key="right", action="down")
    clock.advance(HELD_KEY_TIMEOUT_S - 1)
    await svc._expire_held()
    assert fake.held_keys == {"KEY_RIGHT"}
    await key(hub, key="right", action="down")  # keepalive
    clock.advance(HELD_KEY_TIMEOUT_S - 1)
    await svc._expire_held()
    assert fake.held_keys == {"KEY_RIGHT"}
    clock.advance(2)
    await svc._expire_held()
    assert fake.held_keys == set()


async def test_fuzz_nothing_stays_pressed_after_release(hub: HubContext, svc: InputService, fake: FakeInput) -> None:
    rng = random.Random(1234)
    sids = ["a", "b", "c"]
    names = ["up", "down", "space", "tab", "ok", "f5"]
    for _ in range(600):
        sid = rng.choice(sids)
        op = rng.choice(["kdown", "kup", "bdown", "bup", "move", "disconnect"])
        if op == "kdown":
            await key(hub, sid, key=rng.choice(names), action="down")
        elif op == "kup":
            await key(hub, sid, key=rng.choice(names), action="up")
        elif op == "bdown":
            await svc.on_pointer(sess(sid), m.PointerButton(b=rng.choice(["left", "right", "middle"]), a="down"))
        elif op == "bup":
            await svc.on_pointer(sess(sid), m.PointerButton(b=rng.choice(["left", "right", "middle"]), a="up"))
        elif op == "move":
            await svc.on_pointer(sess(sid), m.PointerMove(dx=rng.uniform(-5, 5), dy=rng.uniform(-5, 5)))
        else:
            await svc.release_session(sid)
    for sid in sids:
        await svc.release_session(sid)
    assert fake.held_keys == set()
    assert fake.held_buttons == set()


async def test_hub_stop_releases_everything(hub: HubContext, svc: InputService, fake: FakeInput) -> None:
    await key(hub, key="up", action="down")
    await svc.stop()
    assert fake.held_keys == set()
