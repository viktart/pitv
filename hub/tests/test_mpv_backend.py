"""MpvBackend against a mock mpv IPC server (E04-S03)."""

from __future__ import annotations

import asyncio
import contextlib
import json
import shutil
import tempfile
from collections.abc import AsyncIterator, Sequence
from pathlib import Path
from typing import Any

import pytest

from pitv_hub.backends.base import PlayerEnded, PlayerEvent, PlayerLog, PlayerOptions, PropertyChanged
from pitv_hub.backends.mpv import CURL_MAX_REQUEST_SIZE, MpvBackend, exit_reason


class FakeProc:
    def __init__(self) -> None:
        self.pid = 4242
        self.returncode: int | None = None
        self._done = asyncio.Event()
        self.terminated = False

    async def wait(self) -> int:
        await self._done.wait()
        assert self.returncode is not None
        return self.returncode

    def exit(self, code: int) -> None:
        self.returncode = code
        self._done.set()

    def terminate(self) -> None:
        self.terminated = True
        self.exit(-15)

    def kill(self) -> None:
        self.exit(-9)


class MockMpv:
    """Listens on the IPC socket like mpv: replies to commands, can push events."""

    def __init__(self, path: Path, proc: FakeProc) -> None:
        self.path = path
        self.proc = proc
        self.received: list[list[Any]] = []
        self.writers: list[asyncio.StreamWriter] = []
        self.props = {"time-pos": 12.5, "duration": 200.0}
        self.fail_commands: set[str] = set()
        self.server: asyncio.Server | None = None

    async def start(self) -> None:
        self.server = await asyncio.start_unix_server(self._client, str(self.path))

    async def _client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.writers.append(writer)
        while line := await reader.readline():
            msg = json.loads(line)
            cmd = msg["command"]
            self.received.append(cmd)
            if cmd[0] == "quit":
                self.proc.exit(0)
                continue
            reply: dict[str, Any] = {"request_id": msg["request_id"], "error": "success"}
            if cmd[0] in self.fail_commands:
                reply["error"] = "property unavailable"
            elif cmd[0] == "get_property":
                reply["data"] = self.props.get(cmd[1])
            writer.write(json.dumps(reply).encode() + b"\n")
            await writer.drain()

    def push(self, event: dict[str, Any]) -> None:
        for w in self.writers:
            w.write(json.dumps(event).encode() + b"\n")

    async def close(self) -> None:
        for w in self.writers:
            w.close()
        if self.server:
            self.server.close()
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self.server.wait_closed(), 1.0)


@pytest.fixture
async def rig() -> AsyncIterator[tuple[MpvBackend, MockMpv, FakeProc, list[PlayerEvent], list[Sequence[str]]]]:
    run_dir = Path(tempfile.mkdtemp(prefix="pitv-mpv-", dir="/tmp"))
    sock = run_dir / "mpv.sock"
    proc = FakeProc()
    mock = MockMpv(sock, proc)
    argvs: list[Sequence[str]] = []

    async def spawner(argv: Sequence[str]) -> FakeProc:
        argvs.append(argv)
        await asyncio.sleep(0.15)  # socket appears a bit after the process starts
        await mock.start()
        return proc

    backend = MpvBackend(sock, spawner=spawner, connect_timeout=3, command_timeout=1, option_probe=None)
    events: list[PlayerEvent] = []
    backend.subscribe(events.append)
    try:
        yield backend, mock, proc, events, argvs
    finally:
        if proc.returncode is None:
            proc.exit(0)
        await asyncio.sleep(0.05)
        await backend.stop()
        await mock.close()
        shutil.rmtree(run_dir, ignore_errors=True)


async def test_spawns_with_ipc_socket_format_and_ytdlp_path_then_observes_properties(rig: Any) -> None:
    backend, mock, _proc, _events, argvs = rig
    await backend.start(
        "https://www.youtube.com/watch?v=x",
        PlayerOptions(ytdl_format="best", ytdl_path="/home/pi/.local/bin/yt-dlp", start=30, script_opts={"a-b": "c"}),
    )
    argv = argvs[0]
    assert argv[0] == "mpv"
    assert f"--input-ipc-server={backend.socket_path}" in argv
    assert "--ytdl-format=best" in argv
    assert "--script-opts=a-b=c,ytdl_hook-ytdl_path=/home/pi/.local/bin/yt-dlp,ytdl_hook-all_formats=no" in argv
    assert "--start=30" in argv
    assert argv[-2:] == ["--", "https://www.youtube.com/watch?v=x"]  # URL never parsed as an option
    await asyncio.sleep(0.1)
    observed = [c[2] for c in mock.received if c[0] == "observe_property"]
    assert set(observed) >= {
        "time-pos",
        "duration",
        "pause",
        "speed",
        "media-title",
        "playlist",
        "playlist-pos",
        "eof-reached",
        "demuxer-via-network",
        "idle-active",
    }
    assert ["request_log_messages", "warn"] in mock.received
    assert backend.running


async def test_options_are_probed_once_and_the_new_curl_option_is_used(rig: Any) -> None:
    backend, _mock, proc, _events, argvs = rig
    probed: list[str] = []

    async def probe(mpv_bin: str) -> frozenset[str]:
        probed.append(mpv_bin)
        return frozenset({"--curl-max-request-size"})

    backend._probe, backend._known_options = probe, None
    await backend.start("https://example.com/a", PlayerOptions())
    proc2 = FakeProc()
    mock2 = MockMpv(backend.socket_path, proc2)

    async def spawner(argv: Sequence[str]) -> FakeProc:
        argvs.append(argv)
        await mock2.start()
        return proc2

    backend._spawn = spawner
    await backend.start("https://example.com/b", PlayerOptions())
    assert probed == ["mpv"]  # once per hub process, not per video
    assert len(argvs) == 2 and all(f"--curl-max-request-size={CURL_MAX_REQUEST_SIZE}" in a for a in argvs)
    proc2.exit(0)
    await asyncio.sleep(0.1)
    await mock2.close()
    _ = proc


async def test_commands_await_replies_and_errors_raise(rig: Any) -> None:
    backend, mock, *_ = rig
    await backend.start("u", PlayerOptions())
    assert await backend.get("duration") == 200.0
    await backend.command("cycle", "pause")
    assert ["cycle", "pause"] in mock.received
    mock.fail_commands.add("bogus")
    with pytest.raises(RuntimeError, match="property unavailable"):
        await backend.command("bogus")
    await backend.enqueue("http://x/y.mp4")
    assert ["loadfile", "http://x/y.mp4", "append"] in mock.received


async def test_property_changes_and_warn_logs_become_events(rig: Any) -> None:
    backend, mock, _proc, events, _ = rig
    await backend.start("u", PlayerOptions())
    await asyncio.sleep(0.1)  # let the mock server register the client
    mock.push({"event": "property-change", "id": 1, "name": "time-pos", "data": 3.0})
    mock.push({"event": "log-message", "level": "error", "prefix": "ytdl_hook", "text": "ERROR: Unable to extract\n"})
    await asyncio.sleep(0.1)
    assert PropertyChanged("time-pos", 3.0) in events
    assert PlayerLog("error", "ytdl_hook", "ERROR: Unable to extract") in events


async def test_normal_exit_is_eof_and_user_stop_is_stopped(rig: Any) -> None:
    backend, _mock, proc, events, _ = rig
    await backend.start("u", PlayerOptions())
    proc.exit(0)
    await asyncio.sleep(0.1)
    assert [e for e in events if isinstance(e, PlayerEnded)] == [PlayerEnded("eof")]
    assert not backend.running
    events.clear()
    proc2 = FakeProc()
    backend._spawn = _respawn(backend, rig_mock := MockMpv(backend.socket_path, proc2), proc2)
    await backend.start("u2", PlayerOptions())
    await backend.stop()
    assert [e for e in events if isinstance(e, PlayerEnded)] == [PlayerEnded("stopped")]
    await rig_mock.close()


def _respawn(backend: MpvBackend, mock: MockMpv, proc: FakeProc) -> Any:
    async def spawner(_argv: Sequence[str]) -> FakeProc:
        await mock.start()
        return proc

    return spawner


@pytest.mark.parametrize(
    ("code", "stopping", "expected"),
    [
        (0, False, PlayerEnded("eof")),
        (0, True, PlayerEnded("stopped")),
        (1, False, PlayerEnded("error", "mpv exited with status 1")),
        (2, False, PlayerEnded("error", "mpv exited with status 2")),
        (-11, False, PlayerEnded("crashed", "killed by signal 11")),
        (-9, True, PlayerEnded("stopped")),
    ],
)
def test_exit_status_mapping(code: int, stopping: bool, expected: PlayerEnded) -> None:
    assert exit_reason(code, stopping) == expected


async def test_crash_is_reported_without_raising(rig: Any) -> None:
    backend, _mock, proc, events, _ = rig
    await backend.start("u", PlayerOptions())
    proc.exit(-11)
    await asyncio.sleep(0.1)
    assert PlayerEnded("crashed", "killed by signal 11") in events
    with pytest.raises(RuntimeError, match="not running"):
        await backend.command("cycle", "pause")


async def test_start_fails_cleanly_when_mpv_dies_before_the_socket_exists(tmp_path: Path) -> None:
    proc = FakeProc()

    async def spawner(_argv: Sequence[str]) -> FakeProc:
        proc.exit(1)
        return proc

    backend = MpvBackend(Path(tempfile.mkdtemp(dir="/tmp")) / "mpv.sock", spawner=spawner, connect_timeout=1, option_probe=None)
    events: list[PlayerEvent] = []
    backend.subscribe(events.append)
    with pytest.raises(ConnectionError):
        await backend.start("u", PlayerOptions())
    assert not backend.running
    with contextlib.suppress(Exception):
        await backend.stop()


async def test_start_replaces_a_running_session_without_reporting_the_old_one_ended(rig: Any) -> None:
    backend, mock, proc, events, argvs = rig
    await backend.start("first", PlayerOptions())
    proc2 = FakeProc()
    mock2 = MockMpv(backend.socket_path, proc2)

    async def spawner(argv: Sequence[str]) -> FakeProc:
        argvs.append(argv)
        await mock2.start()
        return proc2

    backend._spawn = spawner
    await backend.start("second", PlayerOptions())
    assert argvs[-1][-1] == "second"
    assert not [e for e in events if isinstance(e, PlayerEnded)]  # replacement is silent
    assert proc.returncode == 0
    proc2.exit(0)
    await asyncio.sleep(0.1)
    await mock2.close()
    await mock.close()


async def test_the_end_is_reported_when_the_socket_is_reset_as_mpv_quits(rig: Any) -> None:
    """Found on the Pi (E13-S11): a command still unread when mpv quits resets the socket (Linux). The reader's error stopped the
    exit watcher, so the hub said "playing" for ever with no mpv process."""
    backend, _mock, proc, events, _ = rig
    readers: list[asyncio.StreamReader] = []
    connect = backend._connect

    async def keeping() -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        reader, writer = await connect()
        readers.append(reader)
        return reader, writer

    backend._connect = keeping
    await backend.start("u", PlayerOptions())
    await asyncio.sleep(0.1)
    readers[0].set_exception(ConnectionResetError(104, "Connection reset by peer"))
    await asyncio.sleep(0.05)
    proc.exit(0)
    await asyncio.sleep(0.1)
    assert [e for e in events if isinstance(e, PlayerEnded)] == [PlayerEnded("eof")]
    assert not backend.running


async def test_a_long_track_list_does_not_stop_the_events(rig: Any) -> None:
    """Every subtitle of a YouTube video is a track with a long URL: the line passes asyncio's default 64 KiB limit."""
    backend, mock, _proc, events, _ = rig
    await backend.start("u", PlayerOptions())
    await asyncio.sleep(0.1)
    tracks = [{"type": "sub", "id": i, "external-filename": "https://example.com/" + "x" * 2000} for i in range(100)]
    mock.push({"event": "property-change", "id": 1, "name": "track-list", "data": tracks})
    mock.push({"event": "property-change", "id": 2, "name": "time-pos", "data": 4.0})
    await asyncio.sleep(0.2)
    assert PropertyChanged("track-list", tracks) in events
    assert PropertyChanged("time-pos", 4.0) in events
