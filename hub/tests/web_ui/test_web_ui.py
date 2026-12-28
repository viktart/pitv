"""The web client in a real browser (E15-S11): Playwright with WebKit as an iPhone and Chromium as a Pixel, phone-sized screens
and touch input, against a real hub with fake backends. What the page does is checked where it matters: in what the hub's fake
TV received."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from pitv_hub.backends.fake import FakeMedia, FakeVideo

from .conftest import Web

FIXTURES = Path(__file__).resolve().parents[3] / "protocol" / "fixtures"


def keys(web: Web) -> list[str]:
    return [args[0] for name, args in web.live.hub.backends.input.events if name == "key"]


async def settle(seconds: float = 0.4) -> None:
    await asyncio.sleep(seconds)


async def pad_centre(web: Web, selector: str) -> tuple[float, float]:
    x, y, w, h = await web.page.eval(
        f"(() => {{ const r = document.querySelector({selector!r}).getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; }})()"
    )
    return x + w / 2, y + h / 2


# ------------------------------------------------------------------------------------------------------------ pairing


async def test_pairing_then_the_remote(web: Web) -> None:
    page = web.page
    await web.open_remote()
    assert await page.exists("Up") and await page.exists("Volume up")
    device = web.live.hub.devices.list()[0]
    assert device.platform == "web" and device.name == "Test browser"
    assert "Pair with Pi TV" not in await page.text()


async def test_a_wrong_code_keeps_the_pairing_and_the_right_one_finishes_it(web: Web) -> None:
    page = web.page
    await page.goto(web.url)
    await page.wait_text("Pair with Pi TV")
    await page.fill("This device's name", "Guest phone")
    await page.tap("Show the code on the TV")
    await page.wait_for_control("6-digit code from the TV")
    code = web.live.overlay.pairing[0]
    wrong = "000000" if code != "000000" else "111111"
    await page.fill("6-digit code from the TV", wrong)
    await page.wait_text("Wrong code")
    assert "Connected" not in await page.text() and not web.live.hub.devices.list()
    await page.fill("6-digit code from the TV", code)
    await page.wait_text("Connected")
    assert [d.name for d in web.live.hub.devices.list()] == ["Guest phone"]


async def test_the_browser_stays_paired_after_a_reload(web: Web) -> None:
    await web.open_remote()
    await web.page.goto(web.url)
    await web.page.wait_text("Connected")
    assert "Pair with Pi TV" not in await web.page.text()
    assert len(web.live.hub.devices.list()) == 1


async def test_a_removed_browser_is_taken_back_to_pairing(web: Web) -> None:
    await web.open_remote()
    web.live.hub.devices.revoke(web.live.hub.devices.list()[0].id)
    await web.page.wait_text("This browser was removed from the TV")
    await web.page.wait_text("Pair with Pi TV")


async def test_losing_the_hub_shows_a_banner_and_the_remote_comes_back(web: Web) -> None:
    page = web.page
    await web.open_remote()
    await page.set_offline(True)
    web.live.hub.sessions.close_device(web.live.hub.devices.list()[0].id, 1012)
    await page.wait_text("Reconnecting")
    await page.wait_text("Lost the TV")
    await page.set_offline(False)
    await page.wait_text("Connected", timeout=8)
    await page.wait_no_text("Lost the TV")


# ------------------------------------------------------------------------------------------------------------- remote


async def test_remote_buttons_reach_the_tv(web: Web) -> None:
    page, hub = web.page, web.live.hub
    await web.open_remote()
    for name in ("Up", "Down", "Left", "Right", "OK", "Back"):
        await page.tap(name)
    await page.tap("Volume up")
    await page.tap("Mute")
    await page.tap("Play/Pause")
    await page.tap("Home")
    await settle()
    assert keys(web) == ["KEY_UP", "KEY_DOWN", "KEY_LEFT", "KEY_RIGHT", "KEY_ENTER", "KEY_ESC", "KEY_PLAYPAUSE"]
    assert hub.backends.audio.called("step") == [(5,)] and hub.backends.audio.called("set_mute") == [(True,)]
    assert ("focus", ("pitv-launcher",)) in hub.backends.windows.calls
    await page.wait_text("Muted")


async def test_holding_an_arrow_repeats_it_and_lifting_stops(web: Web) -> None:
    page = web.page
    await web.open_remote()
    x, y = await page.centre("Down")
    await page.touch_start([(x, y)])
    await settle(1.1)
    await page.touch_end()
    pressed = keys(web).count("KEY_DOWN")
    assert pressed >= 3, f"held for 1.1 s but only {pressed} presses"
    await settle(0.6)
    assert keys(web).count("KEY_DOWN") == pressed, "kept repeating after the finger lifted"


async def test_touch_surface_swipes_move_and_a_tap_selects(web: Web) -> None:
    page = web.page
    await web.open_remote()
    await page.tap("Touch")
    cx, cy = await pad_centre(web, ".touch-surface")
    await page.drag((cx - 60, cy), (cx + 60, cy))
    await settle()
    assert "KEY_RIGHT" in keys(web) and "KEY_LEFT" not in keys(web)
    web.live.hub.backends.input.events.clear()
    await page.tap_at(cx, cy)
    await settle()
    assert keys(web) == ["KEY_ENTER"]


async def start_video(web: Web, duration: float = 1200.0, position: float = 300.0) -> None:
    """A seekable video playing in mpv, in front of everything, as the hub's state says."""
    from pitv_hub.api.auth import ADMIN_PRINCIPAL
    from pitv_hub.api.commands import CommandContext

    hub = web.live.hub
    player = hub.backends.player
    player.duration_s = duration  # type: ignore[attr-defined]
    player.start_delay_s = 0.05  # type: ignore[attr-defined]
    ctx = CommandContext(hub=hub, principal=ADMIN_PRINCIPAL, session="test")
    await hub.commands.dispatch("play", {"url": "https://example.org/film.mp4", "mode": "now", "start": position}, ctx)
    hub.backends.windows.open("mpv")  # type: ignore[attr-defined]
    for _ in range(40):
        s = hub.state.snapshot()
        if s.foreground.app == "mpv" and s.playback.status == "playing" and s.playback.duration:
            return
        await asyncio.sleep(0.1)


async def test_the_touch_surface_scrubs_a_playing_video_and_taps_skip(web: Web) -> None:
    page, hub = web.page, web.live.hub
    await web.open_remote()
    await page.tap("Touch")
    await start_video(web)
    await settle(0.6)  # the page has the new playback and foreground
    cx, cy = await pad_centre(web, ".touch-surface")
    player = hub.backends.player
    player.calls.clear()  # type: ignore[attr-defined]
    await page.drag((cx - 60, cy), (cx + 60, cy), steps=16)
    await settle(0.8)
    seeks = [a for n, a in player.calls if n == "command" and a and a[0] == "seek"]  # type: ignore[attr-defined]
    assert seeks, "no seek reached the player"
    assert seeks[-1][2] == "absolute+exact" and seeks[-1][1] > 300, f"scrub did not land forward: {seeks[-1]}"
    assert "KEY_RIGHT" not in keys(web), "a scrub must not be a stand-in for the Right key"
    # a tap on the right edge skips 10 s, a tap in the middle is OK
    x0, _y0, w, _h = await page.eval(
        "(() => { const r = document.querySelector('.touch-surface').getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; })()"
    )
    player.calls.clear()  # type: ignore[attr-defined]
    await page.tap_at(x0 + w * 0.9, cy)
    await settle(0.5)
    assert [a for n, a in player.calls if n == "command" and a and a[0] == "seek"][-1][1:] == (10.0, "relative")  # type: ignore[attr-defined]
    web.live.hub.backends.input.events.clear()
    await page.tap_at(cx, cy)
    await settle(0.4)
    assert keys(web) == ["KEY_ENTER"]


async def test_a_tv_without_cec_shows_no_tv_buttons_and_says_why(web: Web) -> None:
    """FR-CTRL-10: a browser has no infrared, so with no HDMI-CEC the TV buttons are gone, not greyed out."""
    page, hub = web.page, web.live.hub
    hub.backends.cec._available = False  # type: ignore[attr-defined]
    await hub.audio_service.refresh_tv()  # type: ignore[union-attr]
    await web.open_remote()
    await page.tap("TV & audio")
    await page.wait_text("TV control isn't available")
    visible = await page.eval("[...document.querySelectorAll('[data-tv]')].filter((b) => !b.hidden && b.offsetParent !== null).length")
    assert visible == 0


async def test_a_tv_with_cec_keeps_its_buttons(web: Web) -> None:
    page = web.page
    await web.open_remote()
    await page.tap("TV & audio")
    await page.wait_for_control("Turn on")
    assert "TV control isn't available" not in await page.eval("document.body.innerText")


async def test_pairing_a_bluetooth_speaker_from_the_tv_and_audio_sheet(web: Web) -> None:
    from pitv_hub.backends.base import BluetoothError, BtDevice

    page, hub = web.page, web.live.hub
    bt = hub.backends.bluetooth
    bt.nearby = {"AA:BB:CC:DD:EE:01": BtDevice("AA:BB:CC:DD:EE:01", "Kitchen speaker", audio=True)}  # type: ignore[attr-defined]
    await web.open_remote()
    await page.tap("TV & audio")
    await page.wait_for_control("Scan for speakers")
    await page.tap("Scan for speakers")
    await page.wait_text("Kitchen speaker")
    await page.wait_text("Not paired")
    bt.fail = BluetoothError("not_in_pairing_mode", "The device did not answer. Put it in pairing mode and try again.")  # type: ignore[attr-defined]
    await page.tap("Pair")
    await page.wait_text("Put it in pairing mode")  # the failure is said in plain words
    await page.tap("Pair")
    await page.wait_for_control("Disconnect")
    assert bt.known["AA:BB:CC:DD:EE:01"].connected  # type: ignore[attr-defined]
    await page.tap("Disconnect")
    await page.wait_for_control("Connect")


async def test_the_volume_ceiling_and_audio_delay_are_set_from_the_sheet(web: Web) -> None:
    page, hub = web.page, web.live.hub
    await web.open_remote()
    await page.tap("TV & audio")
    await page.wait_for_control("Audio delay")
    await page.eval(
        "(() => { const el = document.getElementById('audio-delay'); el.value = '200'; el.dispatchEvent(new Event('change')); })()"
    )
    await settle(0.6)
    assert hub.audio_service.settings.delay_ms == {"HDMI": 200}  # type: ignore[union-attr]
    await page.eval(
        "(() => { const el = document.getElementById('max-volume'); el.value = '60'; el.dispatchEvent(new Event('change')); })()"
    )
    await settle(0.6)
    assert hub.audio_service.settings.max_volume == 60  # type: ignore[union-attr]


# ---------------------------------------------------------------------------------------------------------- trackpad


async def test_trackpad_gestures_become_motion_clicks_and_scrolling(web: Web) -> None:
    page = web.page
    events = web.live.hub.backends.input.events
    await web.open_remote()
    await page.tap("Trackpad")
    cx, cy = await pad_centre(web, ".trackpad")

    await page.drag((cx, cy), (cx + 100, cy + 40))  # one finger moves the pointer
    await settle(0.5)
    moves = [a for n, a in events if n == "pointer"]
    assert moves and sum(dx for dx, _ in moves) > 60 and sum(dy for _, dy in moves) > 20 and not [n for n, _ in events if n == "button"]

    events.clear()
    await page.tap_at(cx, cy)  # tap clicks
    await settle(0.6)
    assert [(n, a) for n, a in events if n == "button"] == [("button", ("left", "down")), ("button", ("left", "up"))]

    events.clear()
    await page.drag((cx, cy), (cx, cy + 120), fingers=2)  # two fingers scroll
    await settle(0.5)
    assert any(n == "scroll" for n, _ in events) and not any(n == "pointer" for n, _ in events)

    events.clear()
    await page.touch_start([(cx, cy), (cx + 40, cy)])  # two-finger tap right-clicks
    await settle(0.05)
    await page.touch_end()
    await settle(0.6)
    assert ("button", ("right", "down")) in events and ("button", ("right", "up")) in events

    events.clear()
    await page.touch_start([(cx, cy)])  # hold, then move: drag
    await settle(0.7)
    await page.touch_move([(cx + 30, cy)])
    await settle(0.05)
    await page.touch_move([(cx + 70, cy + 10)])
    await settle(0.1)
    await page.touch_end()
    await settle(0.4)
    order = [a for n, a in events if n == "button"]
    assert order == [("left", "down"), ("left", "up")] and any(n == "pointer" for n, _ in events)
    assert [n for n, _ in events].index("pointer") > [n for n, _ in events].index("button"), "moved before the button was down"

    events.clear()
    for name in ("Click", "Right click", "Scroll down"):
        await page.tap(name)
    await settle()
    assert [a for n, a in events if n == "button"] == [("left", "down"), ("left", "up"), ("right", "down"), ("right", "up")]
    assert any(n == "scroll" for n, _ in events)


# --------------------------------------------------------------------------------------------------------- keyboard


async def test_keyboard_live_compose_and_special_keys(web: Web) -> None:
    page, hub = web.page, web.live.hub
    await web.open_remote()
    await page.tap("Keyboard")
    await page.focus("Type here: it appears on the TV as you type")
    await page.type_keys("tv ")
    await settle(0.5)
    assert hub.backends.text.typed == ["t", "v", " "]

    await page.tap("Compose")
    await page.fill("Write here, then tap Send", "zażółć gęślą jaźń 😀")
    await page.tap("Send")
    await settle(0.6)
    assert hub.backends.text.typed[-1] == "zażółć gęślą jaźń 😀"

    hub.backends.input.events.clear()
    await page.tap("Escape")
    await page.tap("Control L")
    await settle()
    events = hub.backends.input.events
    assert ("key", ("KEY_ESC", "tap")) in events
    assert any(n == "combo" and a[0] == ("KEY_LEFTCTRL", "KEY_L") for n, a in events), events


# ------------------------------------------------------------------------------------------------ apps and actions


async def test_apps_launch_from_the_grid(web: Web) -> None:
    page, hub = web.page, web.live.hub
    await web.open_remote()
    await page.tap("Apps")
    for name in ("YouTube", "Browser", "Desktop"):
        await page.wait_for_control(name)
    await page.tap("YouTube")
    await settle(0.8)
    assert hub.backends.process.called("spawn")[-1][1] == "app:youtube"
    assert not await page.exists("YouTube"), "the sheet should close after a launch"


async def test_actions_run_and_dangerous_ones_ask_first(web: Web) -> None:
    page, hub = web.page, web.live.hub

    def runs(argv: tuple[str, ...]) -> int:
        return sum(1 for a in hub.backends.process.called("run") if a[0] == argv)

    await web.open_remote()
    await page.tap("Actions")
    await page.tap("Say hello")
    await page.wait_text("Say hello: done")
    assert runs(("echo", "hello from the fake hub")) == 1

    await page.tap("Fake dangerous thing")
    await page.wait_text("Run “Fake dangerous thing” on the TV?")
    await page.tap("Cancel")
    await settle(0.5)
    assert runs(("true",)) == 0, "cancelling must not run it"

    await page.tap("Fake dangerous thing")
    await page.wait_text("Run “Fake dangerous thing” on the TV?")
    await page.tap("Run", within="dialog.confirm")
    await settle(0.8)
    assert runs(("true",)) == 1


# ---------------------------------------------------------------------------------------------------------- settings


async def test_settings_remove_a_device_and_forget_this_tv(web: Web) -> None:
    page, hub = web.page, web.live.hub
    other, _ = hub.devices.add("Old iPad", "ios")
    await web.open_remote()
    await page.tap("Settings")
    await page.wait_text("Old iPad")
    await page.tap("Remove Old iPad")
    await page.wait_text("Remove Old iPad?")
    await page.tap("Cancel")
    await settle(0.3)
    assert hub.devices.get(other.id) is not None
    await page.tap("Remove Old iPad")
    await page.tap("Remove", within="dialog.confirm")
    await page.wait_no_text("Old iPad")
    assert hub.devices.get(other.id) is None

    await page.tap("Forget this TV")
    await page.tap("Forget", within="dialog.confirm")
    await page.wait_text("This browser was forgotten")
    await page.wait_text("Pair with Pi TV")
    assert hub.devices.list() == []


# ------------------------------------------------------------------------------------------------------ send a link


async def test_a_link_handed_to_send_is_never_played_without_a_tap(web: Web) -> None:
    page, hub = web.page, web.live.hub
    await web.pair("/send?url=https%3A%2F%2Fyoutu.be%2Fabc%3Fsi%3Dx")  # unpaired: pairs first, then returns to the link
    await page.wait_text("Send to Pi TV")
    await page.wait_text("https://youtu.be/abc?si=x")
    await settle(1)
    assert hub.backends.player.called("load") == [] and hub.backends.player.calls == []
    await page.tap("Play now")
    await page.wait_text("Playing on the TV.")
    assert hub.backends.player.calls, "nothing reached the player after the tap"


@pytest.mark.parametrize(
    ("query", "shown"),
    [
        ("?text=Great%20video!%20https%3A%2F%2Fyoutu.be%2Fq1w2e3.", "https://youtu.be/q1w2e3"),
        ("#https://www.youtube.com/watch?v=abc&list=PL1&t=30s", "https://www.youtube.com/watch?v=abc&list=PL1&t=30s"),
    ],
)
async def test_send_finds_the_link_in_text_and_after_the_hash(web: Web, query: str, shown: str) -> None:
    await web.pair("/send" + query)
    await web.page.wait_text(shown)


async def test_send_ignores_anything_that_is_not_a_web_link(web: Web) -> None:
    page = web.page
    await web.pair("/send?url=javascript%3Aalert(1)")
    await page.wait_text("No link was found in this address")
    assert await page.is_disabled("Play now") and await page.is_disabled("Add to queue")


async def test_send_sheet_reports_what_the_hub_says(web: Web) -> None:
    page = web.page
    await web.open_remote()
    await page.tap("Send link")
    await page.fill("Link to send", "no link in this text")
    await page.wait_text("No link found in that text.")
    assert await page.is_disabled("Play now")
    await page.fill("Link to send", "Have a look (https://www.example.org/watch/42), it is great.")
    await page.wait_text("Will send: https://www.example.org/watch/42")
    await page.tap("Play now")  # an ordinary website cannot be played, only opened
    await page.wait_text("The TV cannot play that link")
    assert await page.exists("Link to send"), "the sheet stays open so another choice can be made"
    await page.tap("Open in browser")
    await page.wait_text("Opened in the browser on the TV.")
    await page.wait_no_text("Will send")


CHOICE_LABELS = "[...document.querySelectorAll('[data-role=choices] button')].map((b) => b.textContent)"


async def test_a_youtube_link_lists_open_in_youtube_first_and_opens_the_app(web: Web) -> None:
    page, hub = web.page, web.live.hub
    await web.pair("/send?url=https%3A%2F%2Fyoutu.be%2FaqzKEbpKQ12%3Fsi%3Dx")
    await page.wait_text("Open in YouTube")
    # the default "automatic" adds a Send to the TV button; the app still comes first
    assert await page.eval(CHOICE_LABELS) == ["Open in YouTube", "Send to the TV", "Play now", "Add to queue", "Open in browser"]
    await page.tap("Open in YouTube")
    await page.wait_text("Opened in YouTube on the TV.")
    spawned = [list(call[0]) for call in hub.backends.process.called("spawn")]
    assert spawned == [
        ["vacuumtube", "--ozone-platform=wayland", "--fullscreen", "--deeplink", "https://www.youtube.com/watch?v=aqzKEbpKQ12"]
    ]


async def test_any_other_link_keeps_the_three_buttons_in_the_old_order(web: Web) -> None:
    page = web.page
    await web.pair("/send?url=https%3A%2F%2Fexample.com%2Fpage")
    await page.wait_for(
        "!document.querySelector('[data-role=choices-loading]') && document.querySelectorAll('[data-role=choices] button').length === 4",
        timeout=6,
        what="the buttons",
    )
    assert await page.eval(CHOICE_LABELS) == ["Send to the TV", "Play now", "Add to queue", "Open in browser"], "as before"


async def test_a_revoked_browser_sending_a_link_is_sent_to_pairing(web: Web) -> None:
    page = web.page
    await web.pair("/send?url=https%3A%2F%2Fyoutu.be%2Fabc")
    await page.wait_text("https://youtu.be/abc")
    web.live.hub.devices.revoke(web.live.hub.devices.list()[0].id)
    await page.tap("Play now")
    await page.wait_text("Pair this browser first, then send the link again.")


# ----------------------------------------------------------------------------------------- accessibility and speed


async def test_every_control_has_an_accessible_name(web: Web) -> None:
    page, live = web.page, web.live
    await page.goto(web.url)
    await page.wait_text("Pair with Pi TV")
    assert await page.unnamed_controls() == [], "pairing: name step"
    await page.fill("This device's name", "Screen reader test")
    await page.tap("Show the code on the TV")
    await page.wait_for_control("6-digit code from the TV")
    assert await page.unnamed_controls() == [], "pairing: code step"
    await page.fill("6-digit code from the TV", live.overlay.pairing[0])
    await page.wait_text("Connected")

    # something playing, so the player and queue controls exist too
    _, token = await live.pair("Helper", "ios")
    async with live.client(token) as c:
        r = await c.post("/api/v1/play", json={"url": "https://youtu.be/abc", "mode": "now", "source": "test"})
        assert r.status_code == 202, r.text
        await c.post("/api/v1/play", json={"url": "https://youtu.be/def", "mode": "queue", "source": "test"})
    await page.wait_for_control("Now playing")

    async def check(label: str) -> None:
        bad = await page.unnamed_controls()
        assert bad == [], f"{label}: controls without a name: {bad}"

    await check("remote, d-pad")
    for surface in ("Touch", "Trackpad", "D-pad"):
        await page.tap(surface)
        await check(f"remote, {surface}")
    for opener in ("Now playing", "Keyboard", "Apps", "Actions", "TV & audio", "Send link", "Settings"):
        await page.tap(opener)
        await settle(0.5)
        await check(opener)
        await page.tap("Close")
        await settle(0.2)


async def test_the_page_is_interactive_within_a_second_on_the_lan(web: Web) -> None:
    page = web.page
    await page.goto(web.url)
    await page.wait_text("Pair with Pi TV")
    timing: dict[str, Any] = await page.eval(
        "(() => { const n = performance.getEntriesByType('navigation')[0]; return {interactive: n.domInteractive, loaded: n.loadEventEnd, resources: performance.getEntriesByType('resource').length}; })()"
    )
    assert timing["loaded"] < 1000, timing


async def test_the_session_cookie_is_http_only_and_the_page_never_sees_a_token(web: Web) -> None:
    page = web.page
    await web.open_remote()
    assert await page.eval("document.cookie") == ""
    cookies = await page.cookies()
    session = next(c for c in cookies if c["name"] == "pitv_session")
    assert session["httpOnly"] is True and session["sameSite"] == "Strict" and session["path"] == "/api/v1"
    token = session["value"]
    assert token not in await page.eval("document.documentElement.outerHTML")
    assert token not in str(await page.eval("JSON.stringify(Object.entries(localStorage))"))


async def test_the_accessibility_check_itself_notices_an_unnamed_control(web: Web) -> None:
    """The check above must be able to fail: a button, a field and a link without names are all reported."""
    page = web.page
    await page.goto(web.url)
    await page.wait_text("Pair with Pi TV")
    assert await page.unnamed_controls() == []
    await page.eval(
        "document.body.insertAdjacentHTML('beforeend', '<button></button><input><a href=\"#\"></a><button aria-label=\"Named\"></button>')"
    )
    unnamed = await page.unnamed_controls()
    assert sorted(line.split()[1].rstrip(":") for line in unnamed) == ["button", "link", "textbox"], unnamed


async def test_each_test_runs_in_the_engine_it_names(web: Web, device: object) -> None:
    """A WebKit run must really be WebKit (and a Chromium run Chromium), or half the suite would prove nothing."""
    ua = await web.page.eval("navigator.userAgent")
    chromium = "Chrome/" in ua
    assert chromium == (web.page.engine == "chromium"), ua
    assert ("iPhone" in ua) == (web.page.engine == "webkit"), ua
    assert await web.page.eval("matchMedia('(pointer: coarse)').matches"), "a touch device"


# ---------------------------------------------------------------------------------------------------- page video (E13-S11)


async def start_page_video(web: Web) -> tuple[list[dict[str, Any]], Callable[[], None]]:
    """Stand in for the browser extension: report the fixture's video, answer each operation, and keep what was asked.
    Returns what was asked and how to disconnect."""
    bridge, hub = web.live.hub.page_bridge, web.live.hub
    assert bridge is not None
    state = json.loads((FIXTURES / "bridge" / "bridge_page_state.json").read_text())["state"]
    asked: list[dict[str, Any]] = []
    tasks: set[asyncio.Task[None]] = set()

    async def answer(msg: dict[str, Any]) -> None:
        if msg["op"] == "select_track":
            for t in state["tracks"][msg["value"]["kind"]]:
                t["selected"] = t["id"] == msg["value"]["id"]
        elif msg["op"] == "fill":
            state["fill"] = msg["value"]
        elif msg["op"] == "subtitle_style":
            state["subtitle_style"] = msg["value"]
        await bridge.handle(link, json.dumps({"t": "page_ack", "id": msg["id"], "ok": True}))
        await bridge.handle(link, json.dumps({"t": "page_state", "state": state}))

    async def send(text: str) -> None:
        msg = json.loads(text)
        asked.append(msg)
        task = asyncio.create_task(answer(msg))
        tasks.add(task)
        task.add_done_callback(tasks.discard)

    async def close(code: int) -> None:
        pass

    link = bridge.attach(send, close)
    hub.backends.windows.open("brave-browser")  # type: ignore[attr-defined]
    await bridge.handle(link, json.dumps({"t": "page_state", "state": state}))
    return asked, lambda: bridge.detach(link)


MENUS = "[...document.querySelectorAll('.track-menu select')].map(s => [s.getAttribute('aria-label'), s.options[s.selectedIndex]?.text])"


async def test_a_page_video_has_subtitle_audio_and_quality_menus(web: Web) -> None:
    page = web.page
    await web.open_remote()
    asked, disconnect = await start_page_video(web)
    await page.wait_for_control("Now playing")
    await page.tap("Now playing")
    await page.wait_text("In browser")
    await page.wait_for(f"JSON.stringify({MENUS}).includes('720p')", what="the menus")
    assert await page.eval(MENUS) == [["Subtitles", "English full"], ["Audio", "Studio One"], ["Quality", "720p"]]
    await page.eval(
        "(() => { const s = document.querySelector('.track-menu select[data-menu=subtitles]');"
        " s.selectedIndex = [...s.options].findIndex(o => o.text === 'Polski pełne'); s.dispatchEvent(new Event('change')); })()"
    )
    await page.wait_for(f"{MENUS}[0][1] === 'Polski pełne'", what="the chosen subtitle")
    assert asked[-1]["op"] == "select_track" and asked[-1]["value"] == {"kind": "subtitles", "id": "2:Polski pełne"}
    await page.eval("document.querySelector('.fill-screen input').click()")
    await page.wait_for("document.querySelector('.fill-screen input').checked", what="fill on")
    assert asked[-1]["op"] == "fill" and asked[-1]["value"] is True

    disconnect()  # the browser closed
    await page.wait_for("!document.querySelector('.track-menu') || document.querySelector('.player').hidden", timeout=2, what="menus gone")


async def test_the_player_has_volume_subtitle_settings_and_close_app(web: Web) -> None:
    page = web.page
    await web.open_remote()
    asked, disconnect = await start_page_video(web)
    await page.wait_for_control("Now playing")
    await page.wait_for("!document.querySelector('[data-role=close-app]').hidden", what="Close app in the top bar")
    await page.tap("Now playing")
    await page.wait_for("!document.querySelector('.subtitle-style').hidden", what="subtitle settings")
    await page.eval("document.querySelector('.subtitle-style summary').click()")
    await page.eval(
        "(() => { const up = document.querySelector('.subtitle-style [aria-label=\\'Size up\\']');"
        " for (const type of ['pointerdown', 'pointerup']) up.dispatchEvent(new PointerEvent(type, {bubbles: true})); })()"
    )
    await page.wait_for("document.querySelector('[data-value=size]').textContent === '125%'", what="the new size")
    assert asked[-1]["op"] == "subtitle_style" and asked[-1]["value"]["size"] == 125
    assert await page.eval("!!document.querySelector('.sheet .volume [aria-label=\"Volume up\"]')")
    disconnect()


# ------------------------------------------------------------------------------------------------ the YouTube app (E13-S12)


APP_ID = "rocks.shy.VacuumTube"
STRIP_BUTTONS = (
    "[...document.querySelectorAll('.app-strip-buttons button')].filter(b => b.offsetParent).map(b => b.getAttribute('aria-label'))"
)
DPAD_TOP = "document.querySelector('.dpad-ok').getBoundingClientRect().top"


def app_video(web: Web, **kw: Any) -> str:
    media = web.live.hub.backends.media
    assert isinstance(media, FakeMedia)
    bus = media.add("vacuumtube", "Playing")
    media.set_video(bus, FakeVideo(**{"title": "Big Buck Bunny", "artist": "Blender", **kw}))
    return bus


async def test_the_youtube_app_has_a_strip_that_does_not_move_the_dpad(web: Web) -> None:
    page, hub = web.page, web.live.hub
    await web.open_remote()
    hub.backends.windows.open(APP_ID)  # type: ignore[attr-defined]
    await page.wait_text("Controls for a video in YouTube show here.")
    top = await page.eval(DPAD_TOP)

    bus = app_video(web)
    await page.wait_text("Big Buck Bunny")
    assert await page.eval(DPAD_TOP) == top, "the D-pad moved when the video started"
    assert await page.eval(STRIP_BUTTONS) == [
        "Back 10 seconds", "Pause", "Forward 10 seconds", "Next video", "Subtitles on or off", "Slower", "Faster"
    ]  # fmt: skip
    assert await page.eval("document.documentElement.scrollWidth <= window.innerWidth"), "the strip is wider than the screen"
    assert not await page.unnamed_controls()

    await page.tap("Subtitles on or off", within=".app-strip")
    await page.tap("Slower", within=".app-strip")
    await page.tap("Faster", within=".app-strip")
    await settle()
    assert keys(web) == ["KEY_C", "KEY_A", "KEY_D"]
    await page.eval(
        "(() => { const r = document.querySelector('.app-strip .scrubber'); r.value = 120; r.dispatchEvent(new Event('input'));"
        " r.dispatchEvent(new Event('change')); })()"
    )
    await settle()
    assert 119 <= hub.backends.media.position(bus) <= 125  # type: ignore[attr-defined]
    await page.tap("Pause", within=".app-strip")
    await page.wait_for(f"({STRIP_BUTTONS}).includes('Play')", what="paused")
    await page.tap("Next video", within=".app-strip")
    await page.wait_text("Video 2")

    await page.eval("document.querySelector('.app-strip-title').click()")
    await page.wait_text("In YouTube")
    assert await page.eval(
        "['.chips', '.track-menus', '.fill-screen'].every(s => !document.querySelector('.sheet ' + s)?.offsetParent)"
    ), "no speed value, menus or full screen switch"
    assert "Queue is empty" not in await page.text() and "Blender" in await page.text()
    await page.tap("Previous video", within=".sheet")
    await page.wait_text("Video 1")


async def test_only_the_controls_the_hub_lists_are_shown(web: Web) -> None:
    page, hub = web.page, web.live.hub
    await web.open_remote()
    hub.backends.windows.open(APP_ID)  # type: ignore[attr-defined]
    apps = hub.config.bundle.apps
    i = next(i for i, a in enumerate(apps) if a.id == "youtube")
    apps[i] = apps[i].model_copy(update={"player_keys": None})
    app_video(web, can_seek=False, can_go_next=False, length=None)
    await page.wait_text("Big Buck Bunny")
    assert await page.eval(STRIP_BUTTONS) == ["Pause"]
    assert await page.eval("!document.querySelector('.app-strip .scrubber')?.offsetParent"), "no length, no seek bar"
