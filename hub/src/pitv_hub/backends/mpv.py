"""mpv backend over JSON IPC (E04-S03, https://mpv.io/manual/stable/#json-ipc).

mpv is spawned per playback session with ``--input-ipc-server``. The spawner is injectable so tests can
run against a mock IPC server. A crash or non-zero exit never takes the hub down (NFR-REL-01): it is
reported as ``PlayerEnded``.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from collections.abc import Awaitable, Callable, Sequence
from pathlib import Path
from typing import Any, Protocol

from .base import PlayerEnded, PlayerEvent, PlayerLog, PlayerOptions, PropertyChanged

log = logging.getLogger("pitv.mpv")

OBSERVED = [
    "time-pos", "duration", "pause", "speed", "media-title", "playlist", "playlist-pos",
    "eof-reached", "demuxer-via-network", "idle-active", "paused-for-cache", "track-list", "sid", "aid",
]  # fmt: skip
# One reply or event is one line. The track list carries a long URL for every subtitle, far past asyncio's default 64 KiB.
IPC_LINE_MAX = 4 * 1024 * 1024


class ProcHandle(Protocol):
    pid: int | None
    returncode: int | None

    async def wait(self) -> int: ...
    def terminate(self) -> None: ...
    def kill(self) -> None: ...


Spawner = Callable[[Sequence[str]], Awaitable[ProcHandle]]
OptionProbe = Callable[[str], Awaitable[frozenset[str]]]

# yt-dlp's http_chunk_size for YouTube. googlevideo throttles one open-ended request to about twice the video's bitrate; mpv 0.42's
# libcurl backend can split a stream into Range requests of this size (ADR-020, ADR-021). mpv 0.40 has no such option. mpv turns
# that backend on only with FFmpeg 8, so with the Pi's FFmpeg 7.1 the option is accepted and does nothing (measured, ADR-021).
CURL_MAX_REQUEST_SIZE = 10 * 1024 * 1024


async def default_option_probe(mpv_bin: str) -> frozenset[str]:
    """The options this mpv knows (``--list-options``), so newer ones are passed only to an mpv that has them. Empty on failure."""
    try:
        proc = await asyncio.create_subprocess_exec(
            mpv_bin, "--no-config", "--list-options",
            stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
        )  # fmt: skip
    except OSError:
        return frozenset()
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), 10)
    except TimeoutError:
        proc.kill()
        await proc.wait()
        return frozenset()
    return frozenset(w for line in out.decode(errors="replace").splitlines() if (w := line.strip().split(" ", 1)[0]).startswith("--"))


async def default_spawner(argv: Sequence[str]) -> ProcHandle:
    """mpv runs with --no-terminal, so its messages go to ``<state>/mpv.log`` (rewritten per session) for diagnosing failed starts."""
    from .. import paths

    log_path = paths.state_dir() / "mpv.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    args = list(argv)
    sep = args.index("--") if "--" in args else len(args)
    args.insert(sep, f"--log-file={log_path}")
    proc = await asyncio.create_subprocess_exec(
        *args, stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL
    )  # fmt: skip
    return proc  # type: ignore[return-value]


def _quote(value: str) -> str:
    """mpv key-value lists split on commas; a value containing one uses the ``%<bytes>%value`` length prefix."""
    return f"%{len(value.encode())}%{value}" if "," in value else value


def exit_reason(code: int, stopping: bool) -> PlayerEnded:
    """Map mpv's exit status: 0 quit/eof, 1 init error, 2 file could not be played, <0 signal."""
    if stopping:
        return PlayerEnded("stopped")
    if code == 0:
        return PlayerEnded("eof")
    if code < 0:
        return PlayerEnded("crashed", f"killed by signal {-code}")
    return PlayerEnded("error", f"mpv exited with status {code}")


class MpvBackend:
    def __init__(
        self,
        socket_path: Path,
        mpv_bin: str = "mpv",
        spawner: Spawner = default_spawner,
        connect_timeout: float = 8.0,
        command_timeout: float = 3.0,
        *,
        option_probe: OptionProbe | None = default_option_probe,
    ) -> None:
        self.socket_path = socket_path
        self._bin = mpv_bin
        self._spawn = spawner
        self._probe = option_probe
        self._known_options: frozenset[str] | None = None if option_probe else frozenset()
        self._connect_timeout = connect_timeout
        self._command_timeout = command_timeout
        self._listeners: list[Callable[[PlayerEvent], None]] = []
        self._proc: ProcHandle | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._reader_task: asyncio.Task[None] | None = None
        self._wait_task: asyncio.Task[None] | None = None
        self._pending: dict[int, asyncio.Future[Any]] = {}
        self._req = 0
        self._stopping = False
        self._ended_sent = True

    # ---- protocol
    @property
    def running(self) -> bool:
        return self._proc is not None and self._proc.returncode is None

    def subscribe(self, listener: Callable[[PlayerEvent], None]) -> None:
        self._listeners.append(listener)

    def _emit(self, ev: PlayerEvent) -> None:
        for fn in list(self._listeners):
            try:
                fn(ev)
            except Exception:
                log.exception("player listener failed")

    def build_argv(self, url: str, opts: PlayerOptions) -> list[str]:
        argv = [self._bin, f"--input-ipc-server={self.socket_path}", "--no-terminal", "--force-window=immediate", "--idle=no"]
        if "--curl-max-request-size" in (self._known_options or ()):
            argv.append(f"--curl-max-request-size={CURL_MAX_REQUEST_SIZE}")
        if opts.ytdl_format:
            argv.append(f"--ytdl-format={opts.ytdl_format}")
        script_opts = dict(opts.script_opts)
        if opts.ytdl_path:
            script_opts["ytdl_hook-ytdl_path"] = opts.ytdl_path
        # mpv 0.42 made every format a track by default; keep one video and one audio track, as with 0.40 (ADR-021)
        script_opts.setdefault("ytdl_hook-all_formats", "no")
        if script_opts:
            argv.append("--script-opts=" + ",".join(f"{k}={_quote(v)}" for k, v in script_opts.items()))
        if opts.start:
            argv.append(f"--start={opts.start:g}")
        argv += list(opts.extra_args)
        argv += ["--", url]
        return argv

    async def start(self, url: str, opts: PlayerOptions) -> None:
        await self._shutdown(quiet=True)
        if self._known_options is None and self._probe is not None:
            self._known_options = await self._probe(self._bin)  # once per hub process
        self.socket_path.parent.mkdir(parents=True, exist_ok=True)
        with contextlib.suppress(FileNotFoundError):
            self.socket_path.unlink()
        self._stopping = False
        self._ended_sent = False
        self._proc = await self._spawn(self.build_argv(url, opts))
        self._wait_task = asyncio.create_task(self._watch_exit(self._proc), name="mpv-wait")
        try:
            reader, self._writer = await self._connect()
        except Exception:
            await self._shutdown(quiet=False)
            raise
        self._reader_task = asyncio.create_task(self._read_loop(reader), name="mpv-read")
        for i, prop in enumerate(OBSERVED, start=1):
            await self._send(["observe_property", i, prop], wait=False)
        await self._send(["request_log_messages", "warn"], wait=False)

    async def _connect(self) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        deadline = asyncio.get_running_loop().time() + self._connect_timeout
        while True:
            if self._proc is None or self._proc.returncode is not None:
                raise ConnectionError("mpv exited before its IPC socket was ready")
            try:
                return await asyncio.open_unix_connection(str(self.socket_path), limit=IPC_LINE_MAX)
            except (FileNotFoundError, ConnectionRefusedError):
                if asyncio.get_running_loop().time() > deadline:
                    raise TimeoutError("mpv IPC socket did not appear") from None
                await asyncio.sleep(0.05)

    async def _watch_exit(self, proc: ProcHandle) -> None:
        code = await proc.wait()
        if proc is not self._proc:
            return
        stopping = self._stopping
        await self._close_ipc()
        self._proc = None
        if not self._ended_sent:
            self._ended_sent = True
            self._emit(exit_reason(code, stopping))

    async def _close_ipc(self) -> None:
        if self._reader_task:
            self._reader_task.cancel()
            try:
                await self._reader_task
            except asyncio.CancelledError:
                pass
            except Exception as exc:  # it must not stop the caller: that one reports the end of playback
                log.warning("mpv IPC reader failed: %s", exc)
            self._reader_task = None
        if self._writer:
            self._writer.close()
            with contextlib.suppress(Exception):
                await self._writer.wait_closed()
            self._writer = None
        for fut in self._pending.values():
            if not fut.done():
                fut.set_exception(ConnectionError("mpv closed"))
        self._pending.clear()

    async def _read_loop(self, reader: asyncio.StreamReader) -> None:
        while True:
            try:
                line = await reader.readline()
            except OSError:  # mpv quit with a command of ours still unread: Linux resets the socket
                return
            if not line:
                return
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue
            if "request_id" in msg:
                fut = self._pending.pop(msg["request_id"], None)
                if fut and not fut.done():
                    if msg.get("error") == "success":
                        fut.set_result(msg.get("data"))
                    else:
                        fut.set_exception(RuntimeError(f"mpv: {msg.get('error')}"))
                continue
            ev = msg.get("event")
            if ev == "property-change":
                self._emit(PropertyChanged(msg["name"], msg.get("data")))
            elif ev == "log-message":
                self._emit(PlayerLog(msg.get("level", ""), msg.get("prefix", ""), str(msg.get("text", "")).rstrip()))

    async def _send(self, command: list[Any], wait: bool = True) -> Any:
        if self._writer is None:
            raise RuntimeError("player not running")
        self._req += 1
        rid = self._req
        fut: asyncio.Future[Any] | None = None
        if wait:
            fut = asyncio.get_running_loop().create_future()
            self._pending[rid] = fut
        self._writer.write(json.dumps({"command": command, "request_id": rid}).encode() + b"\n")
        await self._writer.drain()
        if fut is None:
            return None
        try:
            return await asyncio.wait_for(fut, self._command_timeout)
        finally:
            self._pending.pop(rid, None)

    async def enqueue(self, url: str) -> None:
        await self._send(["loadfile", url, "append"])

    async def command(self, name: str, *args: Any) -> Any:
        return await self._send([name, *args])

    async def get(self, prop: str) -> Any:
        return await self._send(["get_property", prop])

    async def stop(self) -> None:
        await self._shutdown(quiet=False)

    async def _shutdown(self, quiet: bool) -> None:
        proc = self._proc
        if proc is None or proc.returncode is not None:
            return
        self._stopping = True
        if quiet:
            self._ended_sent = True
        with contextlib.suppress(Exception):
            if self._writer is not None:
                await self._send(["quit"], wait=False)
        try:
            await asyncio.wait_for(proc.wait(), 2.0)
        except TimeoutError:
            proc.terminate()
            try:
                await asyncio.wait_for(proc.wait(), 2.0)
            except TimeoutError:
                proc.kill()
        if self._wait_task:
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await asyncio.wait_for(self._wait_task, 2.0)
