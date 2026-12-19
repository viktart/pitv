#!/usr/bin/env python3
"""NFR-PERF-02: pointer stream, hub receive -> pointer event emitted (E14-S03).

  hub/.venv/bin/python tools/perf/pointer.py                  # ON the Pi: 120 Hz for 2 minutes over the admin socket
  hub/.venv/bin/python tools/perf/pointer.py --hz 60 --seconds 20

Sends `m` messages of exactly 1 px (right for one second, then left for one second, so the pointer stays on the TV; a 25 ms pause at each reversal lets the hub's
8 ms tick flush first, otherwise a pending +1 px and the next -1 px cancel inside the hub and look like latency) and reads
the events the hub emits on its "Pi TV Pointer" uinput device. A moved pixel is matched to the message that sent it by the running
total of pixels (the hub may merge several messages into one event), so the latency of every emitted pixel is exact whichever
way the hub batches. Also reports the rate of emitted events and the hub's CPU. Targets: >= 60 updates/s, <= 50 ms p95 added
latency, nothing lost (sent px = emitted px). Over Wi-Fi the phone adds the network on top; this measures the hub.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time

from _perf import EvTap, Hub, pct, summary_line


async def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hz", type=int, default=120)
    ap.add_argument("--seconds", type=int, default=120)
    args = ap.parse_args()

    emitted: list[tuple[float, int]] = []  # (kernel time, |px| of this REL_X event)
    tap = EvTap("Pi TV Pointer")
    task = asyncio.create_task(tap.run(lambda ev: emitted.append((ev.timestamp(), abs(ev.value))) if ev.type == 2 and ev.code == 0 else None))
    from idle import find_pid, sample

    pid = find_pid("bin/pitv-hub|-m pitv_hub")
    sent_at: list[float] = []  # sent_at[i] = when message i+1 (the (i+1)-th pixel) was sent
    async with await Hub.open() as hub:
        cpu0, _ = sample(pid)
        t0 = time.monotonic()
        next_t = t0
        last_second = 0
        while time.monotonic() - t0 < args.seconds:
            second = int(time.monotonic() - t0)
            if second != last_second:  # a direction change: let the hub flush first, or a pending +1 px and the next -1 px cancel out
                last_second = second  # inside its accumulator and the emitted total falls behind by 1 px per reversal (looks like latency)
                await asyncio.sleep(0.025)
                next_t = time.monotonic()
            dx = 1 if second % 2 == 0 else -1
            sent_at.append(time.time())
            await hub.ws.send(json.dumps({"t": "m", "dx": dx, "dy": 0}))
            next_t += 1 / args.hz
            await asyncio.sleep(max(0, next_t - time.monotonic()))
        wall = time.monotonic() - t0
        cpu1, rss = sample(pid)
        await asyncio.sleep(1)
    task.cancel()

    total_sent = len(sent_at)
    total_emitted = sum(px for _, px in emitted)
    running = 0
    lat: list[float] = []
    over_time: dict[int, list[float]] = {}
    for when, px in emitted:
        running += px
        lat.append((when - sent_at[min(running, total_sent) - 1]) * 1000)
        over_time.setdefault(int((when - sent_at[0]) // 10), []).append(lat[-1])
    rate = len(emitted) / wall
    print(f"sent {total_sent} messages in {wall:.1f} s ({total_sent / wall:.0f}/s); hub emitted {len(emitted)} events ({rate:.0f}/s) carrying {total_emitted} px")
    print(summary_line("latency (message sent -> pointer event in the kernel)", lat))
    print("p50 latency per 10 s: " + " ".join(f"{pct(v, 50):.0f}" for _, v in sorted(over_time.items())) + " ms")
    print(f"hub CPU during the stream: {(cpu1 - cpu0) / wall * 100:.1f} % of one core, RSS {rss:.0f} MB")
    ok = total_emitted == total_sent and rate >= min(60, args.hz) * 0.95 and bool(lat) and sorted(lat)[int(len(lat) * 0.95)] <= 50
    if total_emitted != total_sent:
        print(f"WARNING: {total_sent - total_emitted} px sent but never emitted (dropped or still carried as a fraction)")
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
