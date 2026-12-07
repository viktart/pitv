from __future__ import annotations

import asyncio
import sys

import pytest

from pitv_hub.backends import build_backends
from pitv_hub.backends.base import BackendUnavailableError, PlayerEnded, PlayerEvent, PlayerLog, PlayerOptions, PropertyChanged
from pitv_hub.backends.fake import FakeAudio, FakeInput, FakePlayer, FakeProcess, FakeWindows


class Collector:
    def __init__(self, player: FakePlayer) -> None:
        self.events: list[PlayerEvent] = []
        player.subscribe(self.events.append)

    def props(self, name: str) -> list[object]:
        return [e.value for e in self.events if isinstance(e, PropertyChanged) and e.name == name]

    def ended(self) -> list[PlayerEnded]:
        return [e for e in self.events if isinstance(e, PlayerEnded)]


FAST = {"start_delay_s": 0.02, "tick_s": 0.02}


async def test_player_starts_after_delay_advances_and_ends_at_duration() -> None:
    p = FakePlayer(duration_s=0.2, **FAST)
    c = Collector(p)
    await p.start("https://youtu.be/abc", PlayerOptions())
    assert p.running
    assert c.props("time-pos") == []  # nothing before the start delay
    await asyncio.sleep(0.5)
    assert c.props("duration")[0] == 0.2
    pos = c.props("time-pos")
    assert pos[0] == 0.0 and pos == sorted(pos) and pos[-1] <= 0.2
    assert c.ended() == [PlayerEnded("eof")]
    assert not p.running


async def test_player_pause_speed_seek_and_stop() -> None:
    p = FakePlayer(duration_s=100, **FAST)
    c = Collector(p)
    await p.start("u", PlayerOptions(start=5.0))
    await asyncio.sleep(0.1)
    await p.command("cycle", "pause")
    paused_at = await p.get("time-pos")
    await asyncio.sleep(0.1)
    assert await p.get("time-pos") == paused_at
    assert c.props("pause")[-1] is True
    await p.command("set_property", "speed", 1.25)
    assert await p.get("speed") == 1.25
    await p.command("seek", 10)
    assert await p.get("time-pos") == pytest.approx(paused_at + 10)
    await p.command("seek", 50, "absolute")
    assert await p.get("time-pos") == 50
    await p.stop()
    assert c.ended() == [PlayerEnded("stopped")]
    assert not p.running


async def test_player_queue_plays_items_in_order_then_exits() -> None:
    p = FakePlayer(duration_s=0.1, **FAST)
    c = Collector(p)
    await p.start("a", PlayerOptions())
    await p.enqueue("b")
    await asyncio.sleep(0.6)
    titles = c.props("media-title")
    assert len(titles) == 2
    assert [e.value for e in c.events if isinstance(e, PropertyChanged) and e.name == "playlist-pos"] == [0, 1]
    assert c.ended() == [PlayerEnded("eof")]


async def test_player_extraction_failure_and_crash_are_reported() -> None:
    p = FakePlayer(fail_urls={"bad"}, **FAST)
    c = Collector(p)
    await p.start("bad", PlayerOptions())
    await asyncio.sleep(0.2)
    assert any(isinstance(e, PlayerLog) and "unable to extract" in e.text for e in c.events)
    assert c.ended() == [PlayerEnded("error", "extraction failed")]
    p2 = FakePlayer(**FAST)
    c2 = Collector(p2)
    await p2.start("ok", PlayerOptions())
    await asyncio.sleep(0.1)
    p2.crash()
    assert c2.ended() == [PlayerEnded("crashed", "segfault")]


async def test_live_urls_have_no_duration() -> None:
    p = FakePlayer(**FAST)
    c = Collector(p)
    await p.start("https://youtube.com/live/xyz", PlayerOptions())
    await asyncio.sleep(0.1)
    assert c.props("duration") == [None]
    await p.stop()


async def test_input_fake_tracks_held_keys_and_releases_all() -> None:
    i = FakeInput()
    await i.key("KEY_LEFTCTRL", "down")
    await i.button("left", "down")
    assert i.held_keys == {"KEY_LEFTCTRL"} and i.held_buttons == {"left"}
    await i.release_all()
    assert not i.held_keys and not i.held_buttons


async def test_windows_fake_focus_minimize_close() -> None:
    w = FakeWindows()
    w.open("mpv")
    focused = await w.focused()
    assert focused is not None and focused.app_id == "mpv"
    assert await w.minimize("mpv") is True
    assert await w.focus("pitv-launcher") is True
    assert (await w.focused()).app_id == "pitv-launcher"  # type: ignore[union-attr]
    assert await w.close("mpv") is True
    assert await w.focus("mpv") is False


async def test_audio_fake_clamps_and_switches_sinks() -> None:
    a = FakeAudio()
    assert (await a.set_volume(200)).level == 150
    assert (await a.step(-200)).level == 0
    assert (await a.set_default_sink("60")).sink.name == "Analog"  # type: ignore[union-attr]
    with pytest.raises(KeyError):
        await a.set_default_sink("nope")


async def test_process_fake_spawn_terminate_run_and_timeout() -> None:
    p = FakeProcess()
    exits: list[object] = []
    p.subscribe(exits.append)
    await p.spawn(["mpv"], None, "mpv")
    assert p.is_running("mpv")
    await p.terminate("mpv")
    assert not p.is_running("mpv") and len(exits) == 1
    assert (await p.run(["echo", "x"], timeout=1)).exit_code == 0
    p.run_delay_s = 1.0
    assert (await p.run(["sleep", "5"], timeout=0.05)).timed_out is True


async def test_unavailable_backends_fail_clearly_and_factory_needs_no_evdev() -> None:
    real = build_backends(fake=False)
    assert real.fake is False
    with pytest.raises(BackendUnavailableError, match="input backend"):
        await real.input.key("KEY_UP")  # type: ignore[call-arg]
    assert real.cec.available is False
    assert "evdev" not in sys.modules


async def test_fake_factory_builds_every_backend() -> None:
    b = build_backends(fake=True)
    assert b.fake
    for name in ("player", "input", "text", "windows", "audio", "cec", "process", "overlay", "mirror", "system"):
        assert getattr(b, name) is not None
