#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["websockets>=13"]
# ///
"""NFR-PERF-05: the hub's idle footprint, optionally with web clients connected (E15-S11).

  idle.py                      # 10 minutes, hub found by name, nothing connected
  idle.py --clients 1          # also hold one browser-like session open the whole time (pings every 5 s, like the page does)
  idle.py --seconds 60 --pid 1234 --host 127.0.0.1:8765

Run it ON the Pi (it reads the hub process's CPU time and memory). Sessions need a paired device's token: pair once with
`tools/wsclient.py pair` (the token is kept in tmp/wsclient.json) or pass --token. Prints average CPU % of one core and peak
RSS, and exits 1 when the hub is over the targets (<1 % CPU, <100 MB RSS).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

STORE = Path(__file__).resolve().parent.parent.parent / "tmp" / "wsclient.json"
CPU_TARGET_PCT = 1.0
RSS_TARGET_MB = 100.0


def find_pid(name: str) -> int:
    out = subprocess.run(["pgrep", "-f", name], capture_output=True, text=True, check=False).stdout.split()
    pids = [int(p) for p in out if int(p) != os.getpid()]
    if not pids:
        sys.exit(f"no process matching {name!r}: is the hub running? (or pass --pid)")
    return pids[0]


def sample(pid: int) -> tuple[float, float]:
    """(CPU seconds used so far, RSS in MB) of a process."""
    out = subprocess.run(["ps", "-o", "cputime=,rss=", "-p", str(pid)], capture_output=True, text=True, check=False).stdout.split()
    if len(out) != 2:
        sys.exit(f"process {pid} is gone")
    days, _, clock = out[0].rpartition("-")
    parts = [float(x) for x in re.split(r"[:]", clock)]
    seconds = sum(v * 60**i for i, v in enumerate(reversed(parts))) + (float(days) * 86400 if days else 0)
    return seconds, int(out[1]) / 1024


async def hold_session(host: str, token: str, stop: asyncio.Event, ready: asyncio.Event) -> None:
    """A page that is open and idle: connected, answering the hub, pinging every 5 s."""
    from websockets.asyncio.client import connect  # only needed with --clients, so the plain idle run works with bare python3

    async with connect(f"ws://{host}/api/v1/ws", additional_headers={"Authorization": f"Bearer {token}"}, ping_interval=None) as ws:
        await ws.recv()  # hello
        ready.set()

        async def drain() -> None:
            async for _ in ws:
                pass

        reader = asyncio.create_task(drain())
        while not stop.is_set():
            await ws.send(json.dumps({"t": "ping", "ts": int(time.time() * 1000)}))
            try:
                await asyncio.wait_for(stop.wait(), 5)
            except TimeoutError:
                pass
        reader.cancel()


async def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seconds", type=int, default=600)
    ap.add_argument("--clients", type=int, default=0, help="idle sessions to hold open while measuring")
    ap.add_argument("--host", default="127.0.0.1:8765")
    ap.add_argument("--token", default=None)
    ap.add_argument("--pid", type=int, default=None)
    ap.add_argument("--name", default="bin/pitv-hub|-m pitv_hub", help="pgrep -f pattern for the hub when --pid is not given")
    args = ap.parse_args()

    pid = args.pid or find_pid(args.name)
    token = args.token or (json.loads(STORE.read_text()).get(args.host, {}).get("token") if STORE.exists() else None)
    if args.clients and not token:
        sys.exit("--clients needs a token: run tools/wsclient.py pair first, or pass --token")

    stop = asyncio.Event()
    readies = [asyncio.Event() for _ in range(args.clients)]
    sessions = [asyncio.create_task(hold_session(args.host, token, stop, ready)) for ready in readies] if args.clients else []
    for task, ready in zip(sessions, readies, strict=True):  # a session that cannot connect must not pass for a measurement with one
        waiter = asyncio.create_task(ready.wait())
        await asyncio.wait({task, waiter}, timeout=15, return_when=asyncio.FIRST_COMPLETED)
        if not ready.is_set():
            waiter.cancel()
            why = repr(task.exception()) if task.done() and not task.cancelled() else "no hello from the hub within 15 s"
            sys.exit(f"could not hold a session: {why}")
    await asyncio.sleep(2 if sessions else 0)  # let the sessions settle before measuring
    cpu0, rss = sample(pid)
    t0 = time.monotonic()
    peak = rss
    while time.monotonic() - t0 < args.seconds:
        await asyncio.sleep(min(5, max(0.1, args.seconds - (time.monotonic() - t0))))
        peak = max(peak, sample(pid)[1])
        dropped = [t for t in sessions if t.done()]
        if dropped:
            sys.exit(f"a session ended during the measurement: {dropped[0].exception()!r}")
    cpu1, _ = sample(pid)
    wall = time.monotonic() - t0
    stop.set()
    for s in sessions:
        s.cancel()
    cpu_pct = (cpu1 - cpu0) / wall * 100
    print(f"hub pid {pid}, {args.clients} session(s), {wall:.0f} s: average CPU {cpu_pct:.2f} % of one core (target < {CPU_TARGET_PCT}), peak RSS {peak:.1f} MB (target < {RSS_TARGET_MB:.0f})")
    ok = cpu_pct < CPU_TARGET_PCT and peak < RSS_TARGET_MB
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
