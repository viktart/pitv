"""Shared helpers for the E14-S03 performance scripts (run them ON the Pi with `hub/.venv/bin/python`).

- `Hub`: a WebSocket session on the hub's local admin socket (like pitvctl; no paired device needed), or over the LAN with
  `Hub.open(host=..., token=...)`. `cmd()` returns the ack and the round trip, events are queued with their arrival time.
- `EvTap`: reads the hub's uinput devices ("Pi TV Keyboard", "Pi TV Pointer") with the kernel's event timestamps, so "the hub emitted
  the key" is measured at the kernel, not in the hub's own log. Needs the `input` group (the hub's own user has it).
- `pct()`, `wlr_focused()`, `journal_summaries()`: small helpers.
"""
from __future__ import annotations

import asyncio
import json
import math
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any

STORE = Path(__file__).resolve().parent.parent.parent / "tmp" / "wsclient.json"


def pct(values: list[float], p: float) -> float:
    if not values:
        return float("nan")
    ordered = sorted(values)
    return ordered[max(0, min(len(ordered) - 1, math.ceil(p / 100 * len(ordered)) - 1))]


def summary_line(label: str, values_ms: list[float]) -> str:
    if not values_ms:
        return f"{label}: no samples"
    return (
        f"{label}: n={len(values_ms)} p50 {pct(values_ms, 50):.1f} ms, p95 {pct(values_ms, 95):.1f} ms, "
        f"p99 {pct(values_ms, 99):.1f} ms, max {max(values_ms):.1f} ms"
    )


class Hub:
    """One WebSocket session. Use `async with await Hub.open() as hub`."""

    def __init__(self, ws: Any) -> None:
        self.ws = ws
        self.hello: dict[str, Any] = {}
        self.events: asyncio.Queue[tuple[float, str, dict[str, Any]]] = asyncio.Queue()
        self._pending: dict[int, asyncio.Future[tuple[dict[str, Any], float]]] = {}
        self._next_id = 0
        self._tasks: list[asyncio.Task[None]] = []

    @classmethod
    async def open(cls, host: str | None = None, token: str | None = None) -> Hub:
        compression = None if os.environ.get("PITV_PERF_NO_DEFLATE") else "deflate"
        from websockets.asyncio.client import connect, unix_connect

        if host:
            token = token or json.loads(STORE.read_text()).get(host, {}).get("token")
            if not token:
                raise SystemExit(f"no token for {host}: pair with tools/wsclient.py first or pass --token")
            conn = connect(f"ws://{host}/api/v1/ws", additional_headers={"Authorization": f"Bearer {token}"}, ping_interval=None, compression=compression)
        else:
            from pitv_hub import paths

            token = paths.admin_token_file().read_text(encoding="utf-8").strip()
            conn = unix_connect(str(paths.admin_socket()), "ws://pitv-hub/api/v1/ws", additional_headers={"Authorization": f"Bearer {token}"}, ping_interval=None, compression=compression)
        hub = cls(await conn.__aenter__())
        hub._conn = conn  # type: ignore[attr-defined]
        hub.hello = json.loads(await hub.ws.recv())
        hub._tasks = [asyncio.create_task(hub._read()), asyncio.create_task(hub._keepalive())]
        return hub

    async def __aenter__(self) -> Hub:
        return self

    async def __aexit__(self, *exc: object) -> None:
        for t in self._tasks:
            t.cancel()
        await self._conn.__aexit__(None, None, None)  # type: ignore[attr-defined]

    async def _read(self) -> None:
        async for raw in self.ws:
            now = time.time()
            msg = json.loads(raw)
            if msg.get("t") == "ack" and msg.get("id") in self._pending:
                fut = self._pending.pop(msg["id"])
                if not fut.done():
                    fut.set_result((msg, now))
            elif msg.get("t") == "evt":
                self.events.put_nowait((now, msg["evt"], msg.get("data", {})))

    async def _keepalive(self) -> None:
        while True:
            await asyncio.sleep(5)
            await self.ws.send(json.dumps({"t": "ping", "ts": int(time.time() * 1000)}))

    async def send_cmd(self, cmd: str, **args: Any) -> tuple[asyncio.Future[tuple[dict[str, Any], float]], float]:
        self._next_id += 1
        fut: asyncio.Future[tuple[dict[str, Any], float]] = asyncio.get_running_loop().create_future()
        self._pending[self._next_id] = fut
        t0 = time.time()
        await self.ws.send(json.dumps({"t": "cmd", "id": self._next_id, "cmd": cmd, "args": args}))
        return fut, t0

    async def cmd(self, cmd: str, timeout: float = 30, **args: Any) -> tuple[dict[str, Any], float, float]:
        """(ack, time sent, time the ack arrived), as time.time() values."""
        fut, t0 = await self.send_cmd(cmd, **args)
        ack, t1 = await asyncio.wait_for(fut, timeout)
        return ack, t0, t1

    async def wait_event(self, evt: str, predicate: Any = None, timeout: float = 30, since: float = 0.0) -> tuple[float, dict[str, Any]]:
        """The next event called `evt` (arrival time, data) whose data satisfies `predicate`, arriving after `since`."""
        deadline = time.monotonic() + timeout
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                raise TimeoutError(f"no {evt} event within {timeout} s")
            when, name, data = await asyncio.wait_for(self.events.get(), left)
            if name == evt and when >= since and (predicate is None or predicate(data)):
                return when, data


class EvTap:
    """Timestamps of the events one of the hub's virtual input devices emits."""

    def __init__(self, name: str) -> None:
        import evdev

        for path in evdev.list_devices():
            dev = evdev.InputDevice(path)
            if dev.name == name:
                self.dev = dev
                return
        raise SystemExit(f"no input device called {name!r}: is the hub running with uinput (pitvctl doctor)? and are you in the input group?")

    async def run(self, on_event: Any) -> None:
        async for ev in self.dev.async_read_loop():
            on_event(ev)


async def wlr_focused(app_id: str) -> bool:
    env = {**os.environ, "XDG_RUNTIME_DIR": f"/run/user/{os.getuid()}", "WAYLAND_DISPLAY": os.environ.get("WAYLAND_DISPLAY", "wayland-0")}
    proc = await asyncio.create_subprocess_exec(
        "wlrctl", "toplevel", "find", f"app_id:{app_id}", "state:focused", env=env, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL
    )
    return await proc.wait() == 0


def journal_summaries(since_epoch: float) -> list[tuple[int, float, float]]:
    """The hub's once-a-minute `summary` log lines since a time: (commands, p50 ms, p95 ms) each."""
    out = subprocess.run(
        ["journalctl", "_SYSTEMD_USER_UNIT=pitv-hub.service", "--since", f"@{int(since_epoch)}", "-o", "cat", "--no-pager"],
        capture_output=True, text=True, check=False, timeout=20,
    ).stdout
    rows = []
    for line in out.splitlines():
        if "summary" not in line:
            continue
        n, p50, p95 = (re.search(rf"{k}=([\d.]+)", line) for k in ("cmd_count", "cmd_p50_ms", "cmd_p95_ms"))
        if n and p50 and p95:
            rows.append((int(float(n.group(1))), float(p50.group(1)), float(p95.group(1))))
    return rows
