#!/usr/bin/env python3
"""E14-S03 soak: hold an admin session on the hub for hours, send read-only commands on a schedule, sample the hub's CPU and
memory, and record every remote address the hub (and its children) connected to (the E14-S01 network review).

  ~/pitv/hub/.venv/bin/python tools/perf/soak.py --hours 24 --out ~/soak-2026-12-18
  tools/perf/soak.py --help

Run it ON the Pi. It never presses a key, changes the volume or plays anything: only `system status`, `audio_output list`,
`tv status`, `bluetooth list` and pings, so it is safe to leave running while the TV is in use. Writes `samples.csv` (every 5
minutes), `remote-addresses.txt`, `events.log` (hub restarts) and `summary.txt` into --out. PASS means the longest uninterrupted run
lasted about as long as asked and its RSS grew less than 20 % between the first hour's median and the end.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

COMMANDS = [("system", {"op": "status"}), ("audio_output", {"op": "list"}), ("tv", {"op": "status"}), ("bluetooth", {"op": "list"})]


def hub_pid() -> int | None:
    out = subprocess.run(["systemctl", "--user", "show", "pitv-hub", "-p", "MainPID", "--value"], capture_output=True, text=True, check=False)
    pid = int(out.stdout.strip() or 0)
    return pid or None


def rss_mb_and_cpu(pid: int) -> tuple[float, float]:
    fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
    ticks = os.sysconf("SC_CLK_TCK")
    rss = int(Path(f"/proc/{pid}/statm").read_text().split()[1]) * os.sysconf("SC_PAGE_SIZE") / 1048576
    return rss, (int(fields[11]) + int(fields[12])) / ticks


def remote_addresses(pids: set[int]) -> set[str]:
    out = subprocess.run(["ss", "-tnpH"], capture_output=True, text=True, check=False).stdout
    found = set()
    for line in out.splitlines():
        if not any(f"pid={p}," in line for p in pids):
            continue
        cols = line.split()
        if len(cols) >= 5:
            peer = cols[4]
            host = peer.rsplit(":", 1)[0].strip("[]")
            if host.startswith(("127.", "::1", "::ffff:127.")):
                continue
            found.add(peer)
    return found


def descendants(pid: int) -> set[int]:
    out = subprocess.run(["ps", "-eo", "pid=,ppid="], capture_output=True, text=True, check=False).stdout
    tree: dict[int, list[int]] = {}
    for line in out.splitlines():
        a, b = line.split()
        tree.setdefault(int(b), []).append(int(a))
    seen, todo = {pid}, [pid]
    while todo:
        for child in tree.get(todo.pop(), []):
            if child not in seen:
                seen.add(child)
                todo.append(child)
    return seen


async def session(stop: asyncio.Event, log: Path) -> None:
    from websockets.asyncio.client import unix_connect

    from pitv_hub import paths

    token = (paths.state_dir() / "admin.token").read_text().strip()
    n = 0
    while not stop.is_set():
        try:
            async with unix_connect(
                str(paths.admin_socket()), "ws://pitv-hub/api/v1/ws", additional_headers={"Authorization": f"Bearer {token}"}, ping_interval=None
            ) as ws:
                await ws.recv()
                next_cmd = 0.0
                while not stop.is_set():
                    if time.monotonic() >= next_cmd:  # a read-only command every 30 s
                        cmd, args = COMMANDS[n % len(COMMANDS)]
                        n += 1
                        await ws.send(json.dumps({"t": "cmd", "id": n, "cmd": cmd, "args": args}))
                        next_cmd = time.monotonic() + 30
                    await ws.send(json.dumps({"t": "ping", "ts": int(time.time() * 1000)}))  # a page pings every 5 s; the hub closes idle sessions
                    deadline = time.monotonic() + 5
                    while time.monotonic() < deadline and not stop.is_set():
                        try:
                            await asyncio.wait_for(ws.recv(), 1)
                        except TimeoutError:
                            pass
        except Exception as exc:  # the hub restarting is a finding, not a reason to stop recording
            with log.open("a") as fh:
                fh.write(f"{time.strftime('%F %T')} session lost: {exc!r}\n")
            await asyncio.sleep(10)


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", type=float, default=24)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--interval", type=int, default=300, help="seconds between samples")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    pid0 = hub_pid()
    if pid0 is None:
        sys.exit("the hub is not running")
    events = args.out / "events.log"
    stop = asyncio.Event()
    task = asyncio.create_task(session(stop, events))
    csv = args.out / "samples.csv"
    csv.write_text("time,pid,rss_mb,cpu_s\n")
    remotes: set[str] = set()
    rss_samples: list[tuple[float, float, int]] = []  # (seconds since start, RSS MB, pid)
    restarts = 0
    end = time.monotonic() + args.hours * 3600
    t0 = time.monotonic()
    next_sample = 0.0
    while time.monotonic() < end:
        now = time.monotonic() - t0
        pid = hub_pid()
        if pid is None or pid != pid0:
            restarts += 1  # a deploy restarts the hub on purpose; the verdict looks at memory growth within the longest run
            with events.open("a") as fh:
                fh.write(f"{time.strftime('%F %T')} hub pid changed {pid0} -> {pid}\n")
            pid0 = pid or pid0
        if pid:
            remotes |= remote_addresses(descendants(pid))
            if now >= next_sample:
                next_sample = now + args.interval
                rss, cpu = rss_mb_and_cpu(pid)
                rss_samples.append((now, rss, pid))
                with csv.open("a") as fh:
                    fh.write(f"{time.strftime('%F %T')},{pid},{rss:.1f},{cpu:.1f}\n")
                (args.out / "remote-addresses.txt").write_text("\n".join(sorted(remotes)) + "\n")
        await asyncio.sleep(10)
    stop.set()
    task.cancel()
    runs: dict[int, list[tuple[float, float]]] = {}
    for t, r, p in rss_samples:
        runs.setdefault(p, []).append((t, r))
    longest = max(runs.values(), key=len) if runs else [(0.0, 0.0)]
    start = longest[0][0]
    first = [r for t, r in longest if t - start <= 3600] or [longest[0][1]]
    growth = (longest[-1][1] / statistics.median(first) - 1) * 100 if longest[0][1] else 0.0
    hours = (longest[-1][0] - start) / 3600
    verdict = "PASS" if growth < 20 and hours >= min(args.hours, 24) * 0.9 else "CHECK"
    (args.out / "summary.txt").write_text(
        f"{verdict}: {args.hours} h asked, hub restarts during it: {restarts}; longest run {hours:.1f} h: RSS first-hour median "
        f"{statistics.median(first):.1f} MB -> last {longest[-1][1]:.1f} MB ({growth:+.1f} %); {len(remotes)} distinct remote addresses (see remote-addresses.txt)\n"
    )
    print((args.out / "summary.txt").read_text(), end="")
    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
