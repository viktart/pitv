#!/usr/bin/env python3
"""NFR-PERF-03: share -> first video frame (E14-S03).

  hub/.venv/bin/python tools/perf/share_to_frame.py                      # ON the Pi: 10 runs of the default test video
  hub/.venv/bin/python tools/perf/share_to_frame.py --url <video url> --runs 5

Each run sends the same `play` command the phone's share sheet sends, waits until the hub reports the item as `playing` (mpv has
loaded the file and shows its first frame) and records the time from "command sent" to that event. Between runs it stops playback and
waits for idle. The video plays on the TV (muted by the hub's start volume; the volume is not touched here). Targets: p50 <= 5 s,
p90 <= 8 s on a >= 50 Mbps connection. Includes yt-dlp's extraction, which is most of it.
"""
from __future__ import annotations

import argparse
import asyncio
import sys

from _perf import Hub, pct

DEFAULT_URL = "https://www.youtube.com/watch?v=aqz-KE-bpKQ"  # Big Buck Bunny (CC BY), the clip used for the other E04/E14 measurements


async def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", default=DEFAULT_URL)
    ap.add_argument("--runs", type=int, default=10)
    args = ap.parse_args()

    times: list[float] = []
    async with await Hub.open() as hub:
        for run in range(1, args.runs + 1):
            ack, _, _ = await hub.cmd("playback", op="stop")
            await asyncio.sleep(3)
            while not hub.events.empty():
                hub.events.get_nowait()
            ack, t0, t1 = await hub.cmd("play", url=args.url, mode="now")
            if not ack.get("ok"):
                print(f"run {run}: play failed: {ack.get('error')}")
                continue
            try:
                when, data = await hub.wait_event("playback", lambda d: d["status"] in ("playing", "error"), timeout=40, since=t0)
            except TimeoutError:
                print(f"run {run}: no first frame within 40 s")
                continue
            if data["status"] == "error":
                print(f"run {run}: error {data.get('error')}")
                continue
            times.append(when - t0)
            print(f"run {run}: accepted after {(t1 - t0) * 1000:.0f} ms, first frame after {when - t0:.2f} s")
        await hub.cmd("playback", op="stop")
    if not times:
        print("FAIL: no run reached playing")
        return 1
    p50, p90 = pct(times, 50), pct(times, 90)
    print(f"{len(times)}/{args.runs} runs: p50 {p50:.2f} s (target <= 5), p90 {p90:.2f} s (target <= 8), min {min(times):.2f}, max {max(times):.2f}")
    ok = len(times) == args.runs and p50 <= 5 and p90 <= 8
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
