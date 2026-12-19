#!/usr/bin/env python3
"""NFR-PERF-07: Home -> launcher in front within 1 s (E14-S03).

  hub/.venv/bin/python tools/perf/home.py                 # ON the Pi: 5 runs from each of mpv, Brave and the desktop
  hub/.venv/bin/python tools/perf/home.py --runs 3 --only mpv

For each starting point it sends `nav home` and measures the time until `wlrctl` (asked every ~15 ms, from outside the hub) says the
launcher window has the focus: the compositor's truth, not the hub's own report. It also records when the ack came back. Starts
mpv with the same test video as share_to_frame.py, Brave with `launch browser`, the desktop with `nav desktop`, and cleans up after
each scenario. It uses the TV: run it when nobody is watching.
"""
from __future__ import annotations

import argparse
import asyncio
import sys
import time

from _perf import Hub, pct, wlr_focused
from share_to_frame import DEFAULT_URL

LAUNCHER = "pitv-launcher"


async def settle(hub: Hub, secs: float = 2) -> None:
    await asyncio.sleep(secs)
    while not hub.events.empty():
        hub.events.get_nowait()


async def prepare(hub: Hub, scenario: str, url: str) -> bool:
    if scenario == "mpv":
        ack, t0, _ = await hub.cmd("play", url=url, mode="now")
        if not ack.get("ok"):
            return False
        try:
            await hub.wait_event("playback", lambda d: d["status"] == "playing", timeout=40, since=t0)
        except TimeoutError:
            return False
    elif scenario == "brave":
        ack, _, _ = await hub.cmd("launch", app="browser")
        if not ack.get("ok"):
            return False
        await asyncio.sleep(10)  # Brave takes about 8 s to show a window (E13-S01)
    else:
        ack, _, _ = await hub.cmd("nav", to="desktop")
        if not ack.get("ok"):
            return False
    await settle(hub)
    return not await wlr_focused(LAUNCHER)


async def cleanup(hub: Hub, scenario: str) -> None:
    if scenario == "mpv":
        await hub.cmd("playback", op="stop")
    elif scenario == "brave":
        await hub.cmd("close_app", app="browser")
    await hub.cmd("nav", to="home")
    await settle(hub, 3)


async def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--only", choices=["mpv", "brave", "desktop"])
    ap.add_argument("--url", default=DEFAULT_URL)
    args = ap.parse_args()

    ok = True
    async with await Hub.open() as hub:
        for scenario in [args.only] if args.only else ["mpv", "brave", "desktop"]:
            times: list[float] = []
            acks: list[float] = []
            for run in range(1, args.runs + 1):
                if not await prepare(hub, scenario, args.url):
                    print(f"{scenario} run {run}: could not set up (or the launcher already has the focus)")
                    await cleanup(hub, scenario)
                    continue
                fut, t0 = await hub.send_cmd("nav", to="home")
                deadline = t0 + 10
                seen = None
                while time.time() < deadline:
                    if await wlr_focused(LAUNCHER):
                        seen = time.time()
                        break
                    await asyncio.sleep(0.015)
                _, t_ack = await asyncio.wait_for(fut, 10)
                if seen is None:
                    print(f"{scenario} run {run}: the launcher never got the focus within 10 s")
                else:
                    times.append((seen - t0) * 1000)
                    acks.append((t_ack - t0) * 1000)
                    print(f"{scenario} run {run}: launcher focused after {(seen - t0) * 1000:.0f} ms (ack at {(t_ack - t0) * 1000:.0f} ms)")
                await cleanup(hub, scenario)
            if times:
                print(f"== from {scenario}: n={len(times)} p50 {pct(times, 50):.0f} ms, max {max(times):.0f} ms (target <= 1000); ack p50 {pct(acks, 50):.0f} ms")
            ok = ok and len(times) == args.runs and max(times, default=1e9) <= 1000
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
