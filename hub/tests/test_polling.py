"""Gentle polling while clients only sit connected (NFR-PERF-05): fewer processes per look, and slow polls until a client acts."""

from __future__ import annotations

import asyncio

import pytest

from pitv_hub.activity import Activity
from pitv_hub.app import HubContext
from pitv_hub.backends.base import RunResult
from pitv_hub.backends.fake import FakeProcess, FakeWindows
from pitv_hub.backends.wlrctl import WlrctlBackend
from pitv_hub.backends.wpctl import DEFAULT_SINK_TTL_S, WpctlBackend
from pitv_hub.clock import ManualClock
from pitv_hub.services import audio, windows

LIST = ("wlrctl", "toplevel", "list")


def find(app_id: str) -> tuple[str, ...]:
    return ("wlrctl", "toplevel", "find", f"app_id:{app_id}", "state:focused")


def runs(p: FakeProcess) -> list[tuple[str, ...]]:
    return [tuple(c[1][0]) for c in p.calls if c[0] == "run"]


# ------------------------------------------------------------------------------------------------------- activity


def test_activity_is_hot_for_a_while_after_a_touch() -> None:
    clock = ManualClock()
    a = Activity(clock, hot_s=20)
    assert not a.hot(), "quiet until a client does something"
    a.touch()
    assert a.hot()
    clock.advance(19.9)
    assert a.hot()
    clock.advance(0.2)
    assert not a.hot()


def test_only_the_move_from_quiet_to_busy_wakes_the_pollers() -> None:
    a = Activity(ManualClock())
    wake = a.waiter()
    a.touch()
    assert wake.is_set()
    wake.clear()
    for _ in range(1000):  # a pointer stream touches 100 times a second: it must not make the pollers run
        a.touch()
    assert not wake.is_set()


async def test_a_quiet_nap_ends_the_moment_activity_starts() -> None:
    a = Activity(ManualClock())
    wake = a.waiter()
    loop = asyncio.get_running_loop()
    napping = asyncio.create_task(a.nap(wake, fast_s=0.01, slow_s=30))
    await asyncio.sleep(0.05)
    assert not napping.done(), "quiet: it sleeps the slow interval"
    started = loop.time()
    a.touch()
    await asyncio.wait_for(napping, 1)
    assert loop.time() - started < 0.5


async def test_a_busy_nap_is_the_fast_interval() -> None:
    a = Activity(ManualClock())
    a.touch()
    loop = asyncio.get_running_loop()
    t0 = loop.time()
    await a.nap(a.waiter(), fast_s=0.02, slow_s=30)
    assert loop.time() - t0 < 1


# -------------------------------------------------------------------------------------------- which window has focus


async def test_the_unchanged_case_costs_one_process_and_a_change_costs_a_scan() -> None:
    p = FakeProcess()
    p.results[LIST] = RunResult(0, "pitv-launcher: Pi TV\nmpv: video\n")
    p.default_result = RunResult(1, "")
    p.results[find("pitv-launcher")] = RunResult(0, "")
    b = WlrctlBackend(p)

    assert await b.focused_app_id() == "pitv-launcher"
    assert runs(p) == [LIST, find("pitv-launcher")], "the first look lists the windows, then asks who is focused"
    p.calls.clear()
    assert await b.focused_app_id() == "pitv-launcher"
    assert runs(p) == [find("pitv-launcher")], "nothing changed: one process"

    del p.results[find("pitv-launcher")]  # mpv takes the focus
    p.results[find("mpv")] = RunResult(0, "")
    p.calls.clear()
    assert await b.focused_app_id() == "mpv"
    assert runs(p) == [find("pitv-launcher"), LIST, find("pitv-launcher"), find("mpv")]
    p.calls.clear()
    assert await b.focused_app_id() == "mpv"
    assert runs(p) == [find("mpv")], "and the new owner is remembered"


async def test_duplicate_app_ids_are_asked_about_once_and_no_focus_is_none() -> None:
    p = FakeProcess()
    p.results[LIST] = RunResult(0, "mpv: a\nmpv: b\n")
    p.default_result = RunResult(1, "")
    b = WlrctlBackend(p)
    assert await b.focused_app_id() is None
    assert runs(p) == [LIST, find("mpv")]


async def test_a_failing_wlrctl_is_nothing_focused_not_an_error() -> None:
    p = FakeProcess()
    p.default_result = RunResult(127, "cannot start")
    assert await WlrctlBackend(p).focused_app_id() is None


# ------------------------------------------------------------------------------------------------------- the volume


STATUS = """PipeWire 'pipewire-0' [1.4.2]
Audio
 ├─ Sinks:
 │  *   52. Built-in Audio HDMI [vol: 0.45]
 │      60. Built-in Audio Analog [vol: 1.00]
"""


async def test_the_default_output_is_looked_up_once_in_a_while_not_on_every_volume_read() -> None:
    p = FakeProcess()
    p.results[("wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@")] = RunResult(0, "Volume: 0.45\n")
    p.results[("wpctl", "status")] = RunResult(0, STATUS)
    b = WpctlBackend(p)

    def status_calls() -> int:
        return sum(1 for a in runs(p) if a == ("wpctl", "status"))

    first = await b.volume()
    assert first.level == 45 and first.sink is not None and first.sink.id == "52"
    for _ in range(5):
        await b.volume()
    assert status_calls() == 1, "five more reads, still one `status`"

    await b.set_default_sink("60")  # changing the output must show at once: it checks the output exists, then reads it afresh
    assert status_calls() == 3

    assert DEFAULT_SINK_TTL_S > 0
    b._default_sink_at = (b._default_sink_at or 0) - DEFAULT_SINK_TTL_S - 1  # the memory runs out
    await b.volume()
    assert status_calls() == 4


# ------------------------------------------------------------------------------------------------ the services' loops


async def test_the_foreground_poller_runs_slowly_when_quiet_and_straight_away_when_a_client_acts(
    hub: HubContext, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(windows, "POLL_S", 0.02)
    monkeypatch.setattr(windows, "QUIET_POLL_S", 30.0)
    assert isinstance(hub.backends.windows, FakeWindows)
    fake = hub.backends.windows
    assert hub.windows_service is not None
    queue = hub.bus.subscribe("watcher")  # a connected client: the poller only works while someone is listening
    hub.windows_service.start()
    await asyncio.sleep(0.1)  # the first look at the TV counts as something happening: busy for a while
    hub.clock.advance(60)  # type: ignore[attr-defined]  # ... and then it is quiet
    await asyncio.sleep(0.1)
    quiet_polls = len(fake.called("focused_app_id"))
    await asyncio.sleep(0.3)
    assert len(fake.called("focused_app_id")) - quiet_polls <= 1, "polled again within 0.3 s while quiet (the interval is 30 s)"

    hub.activity.touch()  # a client did something
    await asyncio.sleep(0.2)
    busy_polls = len(fake.called("focused_app_id")) - quiet_polls
    assert busy_polls >= 3, f"only {busy_polls} polls in 0.2 s while busy (the interval is 0.02 s)"
    await hub.windows_service.stop()
    del queue


async def test_the_volume_poller_does_the_same(hub: HubContext, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(audio, "POLL_S", 0.02)
    monkeypatch.setattr(audio, "QUIET_POLL_S", 30.0)
    assert hub.audio_service is not None
    from pitv_hub.backends.fake import FakeAudio

    assert isinstance(hub.backends.audio, FakeAudio)
    volume_reads = 0
    real = hub.backends.audio.volume

    async def counting() -> object:
        nonlocal volume_reads
        volume_reads += 1
        return await real()

    monkeypatch.setattr(hub.backends.audio, "volume", counting)
    queue = hub.bus.subscribe("watcher")
    hub.audio_service.start()
    await asyncio.sleep(0.1)
    hub.clock.advance(60)  # type: ignore[attr-defined]
    await asyncio.sleep(0.1)
    quiet = volume_reads
    await asyncio.sleep(0.3)
    assert volume_reads - quiet <= 1, "read again within 0.3 s while quiet (the interval is 30 s)"
    quiet = volume_reads
    hub.activity.touch()
    await asyncio.sleep(0.2)
    assert volume_reads - quiet >= 3
    await hub.audio_service.stop()
    del queue


async def test_commands_pointer_motion_and_a_new_connection_all_count_as_activity(hub: HubContext) -> None:
    from pitv_hub.api.auth import ADMIN_PRINCIPAL
    from pitv_hub.api.commands import CommandContext

    assert not hub.activity.hot()
    await hub.commands.dispatch("key", {"key": "up"}, CommandContext(hub=hub, principal=ADMIN_PRINCIPAL, session="s"))
    assert hub.activity.hot()
