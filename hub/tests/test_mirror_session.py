from __future__ import annotations

import pytest

from pitv_hub.app import HubContext
from pitv_hub.backends.base import PlayerOptions
from pitv_hub.services.mirror import ClientNameTracker, MirrorSessionWatcher, parse_uxplay_line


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


# Real UxPlay 1.71 lines captured on the Pi (spike E12-S01); the phone's name is replaced.
REAL_CONNECT = "Accepted IPv6 client on socket 30"
REAL_CLOSE_LINES = ["Connection closed for socket 30", "TEARDOWN request,  96=0, 110=0"]
REAL_SETUP_PLIST = [
    "\t<key>et</key>",
    "\t<integer>32</integer>",
    "\t<key>name</key>",
    "\t<string>Test iPhone</string>",
    "\t<key>sessionCorrelationUUID</key>",
    "\t<string>FC18D84F-5A6F-49BF-B58A-F22FDE98C998</string>",
]


def test_real_connect_and_close_lines_are_recognised() -> None:
    assert parse_uxplay_line(REAL_CONNECT) == ("connect", None)
    for line in REAL_CLOSE_LINES:
        assert parse_uxplay_line(line) == ("disconnect", None)
    for line in ("Open connections: 1", "begin video stream wxh = 500x1080; source 500x1080", "Destroying connection"):
        assert parse_uxplay_line(line) is None


def test_client_name_is_taken_only_from_the_setup_plist() -> None:
    tracker = ClientNameTracker()
    found = [tracker.feed(line) for line in REAL_SETUP_PLIST]
    assert found == [None, None, None, None, "Test iPhone", None]
    other = ClientNameTracker()
    ours = ["\t<key>name</key>", "\t<string>Pi TV</string>", "\t<key>pk</key>", "\t<data>abc</data>"]
    assert [other.feed(line) for line in ours] == [None, None, None, None]


async def test_name_arriving_after_connect_updates_the_client(hub: HubContext) -> None:
    watcher = MirrorSessionWatcher(hub)
    await watcher.on_line(REAL_CONNECT)
    for line in REAL_SETUP_PLIST:
        await watcher.on_line(line)
    assert watcher.active and watcher.client == "Test iPhone"
    await watcher.on_line(REAL_CLOSE_LINES[0])
    assert not watcher.active and watcher.client is None
