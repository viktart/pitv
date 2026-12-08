from __future__ import annotations

import pytest

from pitv_hub.app import HubContext
from pitv_hub.backends.base import PlayerOptions
from pitv_hub.services.mirror import MirrorSessionWatcher, parse_uxplay_line


@pytest.mark.parametrize(
    ("line", "want"),
    [
        ("Accepted IPv4 client on socket 12", ("connect", None)),
        ("connection closed", ("disconnect", None)),
        ("Client name: Kuba's iPhone", ("name", "Kuba's iPhone")),
        ("some unrelated log", None),
    ],
)
def test_parse(line: str, want: tuple[str, str | None] | None) -> None:
    assert parse_uxplay_line(line) == want


async def test_connect_sets_state_and_toasts_disconnect_clears(hub: HubContext) -> None:
    w = MirrorSessionWatcher(hub)
    await w.on_line("Client name: Kuba's iPhone")
    await w.on_line("Accepted IPv4 client on socket 9")
    st = hub.state.snapshot().mirroring.airplay
    assert st.active and st.client == "Kuba's iPhone"
    assert any(c[0] == "toast" and "Mirroring from Kuba's iPhone" in c[1][0] for c in hub.backends.overlay.calls)  # type: ignore[attr-defined]
    await w.on_line("connection closed")
    st = hub.state.snapshot().mirroring.airplay
    assert not st.active and st.client is None


async def test_poll_runs_journalctl_with_cursor_and_feeds_lines(hub: HubContext) -> None:
    from pitv_hub.backends.base import RunResult
    from pitv_hub.backends.fake import FakeProcess

    proc = hub.backends.process
    assert isinstance(proc, FakeProcess)
    w = MirrorSessionWatcher(hub)
    proc.results[tuple(w.journal_argv("/tmp/c"))] = RunResult(0, "Client name: Pixel\nAccepted IPv4 client on socket 3\n")
    await w.poll_once("/tmp/c")
    assert hub.state.snapshot().mirroring.airplay.client == "Pixel"
    argv = next(c for c in proc.calls if c[0] == "run")[1][0]
    assert list(argv[:4]) == ["journalctl", "--user", "-u", "pitv-uxplay.service"] and "--cursor-file=/tmp/c" in argv


async def test_disconnect_resumes_playback_only_if_we_paused_it(hub: HubContext) -> None:
    from pitv_hub.api import models as m

    await hub.backends.player.start("https://x.org/a", PlayerOptions())
    hub.state.set_playback(m.PlaybackState(status="playing", paused=False))
    w = MirrorSessionWatcher(hub)
    await w.on_line("Accepted IPv4 client on socket 3")
    assert ("command", ("set_property", "pause", True)) in hub.backends.player.calls  # type: ignore[attr-defined]
    hub.state.set_playback(m.PlaybackState(status="playing", paused=True))
    await w.on_line("connection closed")
    assert ("command", ("set_property", "pause", False)) in hub.backends.player.calls  # type: ignore[attr-defined]


async def test_disconnect_refocuses_the_previous_app(hub: HubContext) -> None:
    from pitv_hub.api import models as m
    from pitv_hub.backends.fake import FakeWindows

    win = hub.backends.windows
    assert isinstance(win, FakeWindows)
    win.open("mpv", "video")
    hub.state.set_foreground(m.Foreground(app="mpv", app_id="mpv"))
    w = MirrorSessionWatcher(hub)
    await w.on_line("Accepted IPv4 client on socket 3")
    win.open("uxplay", "mirror")
    await w.on_line("connection closed")
    assert ("focus", ("mpv",)) in win.calls
