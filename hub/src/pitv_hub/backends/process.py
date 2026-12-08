"""Real ProcessBackend: asyncio subprocesses with argv lists and explicit timeouts (no shell, except user ``shell:`` actions)."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import time
from collections.abc import Callable, Mapping, Sequence

from .base import ProcessExited, RunResult

log = logging.getLogger("pitv.process")


class AsyncioProcessBackend:
    def __init__(self) -> None:
        self._procs: dict[str, asyncio.subprocess.Process] = {}
        self._listeners: list[Callable[[ProcessExited], None]] = []
        self._watchers: set[asyncio.Task[None]] = set()

    def subscribe(self, listener: Callable[[ProcessExited], None]) -> None:
        self._listeners.append(listener)

    async def spawn(self, argv: Sequence[str], env: Mapping[str, str] | None, name: str) -> int | None:
        if self.is_running(name):
            return self._procs[name].pid
        proc = await asyncio.create_subprocess_exec(
            *argv, env={**os.environ, **(env or {})}, stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
            start_new_session=True,
        )  # fmt: skip
        self._procs[name] = proc
        self._watchers.add(task := asyncio.create_task(self._watch(name, proc), name=f"proc-{name}"))
        task.add_done_callback(self._watchers.discard)
        return proc.pid

    async def _watch(self, name: str, proc: asyncio.subprocess.Process) -> None:
        code = await proc.wait()
        if self._procs.get(name) is proc:
            del self._procs[name]
        for fn in list(self._listeners):
            fn(ProcessExited(name, code))

    def is_running(self, name: str) -> bool:
        p = self._procs.get(name)
        return p is not None and p.returncode is None

    async def terminate(self, name: str, timeout: float = 3.0) -> None:
        p = self._procs.get(name)
        if p is None or p.returncode is not None:
            return
        p.terminate()
        try:
            await asyncio.wait_for(p.wait(), timeout)
        except TimeoutError:
            p.kill()
            await p.wait()

    async def run(self, argv: Sequence[str], *, timeout: float, env: Mapping[str, str] | None = None, max_output: int = 4096) -> RunResult:
        t0 = time.monotonic()
        try:
            proc = await asyncio.create_subprocess_exec(
                *argv, env={**os.environ, **(env or {})}, stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT
            )  # fmt: skip
        except OSError as exc:
            return RunResult(127, f"cannot start {argv[0]}: {exc.strerror}", False, 0)
        return await self._collect(proc, timeout, max_output, t0)

    async def run_shell(self, command: str, *, timeout: float, max_output: int = 4096) -> RunResult:
        t0 = time.monotonic()
        proc = await asyncio.create_subprocess_shell(
            command, stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT
        )
        return await self._collect(proc, timeout, max_output, t0)

    @staticmethod
    async def _collect(proc: asyncio.subprocess.Process, timeout: float, max_output: int, t0: float) -> RunResult:
        try:
            out, _ = await asyncio.wait_for(proc.communicate(), timeout)
            timed_out = False
        except TimeoutError:
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
            out = b""
            await proc.wait()
            timed_out = True
        text = out.decode("utf-8", "replace")[-max_output:]
        return RunResult(proc.returncode if proc.returncode is not None else -1, text, timed_out, int((time.monotonic() - t0) * 1000))
