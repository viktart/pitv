#!/usr/bin/env python3
"""NFR-PERF-01: remote key press -> key event emitted on the Pi (E14-S03).

  hub/.venv/bin/python tools/perf/latency.py                       # ON the Pi: 500 key taps over the admin socket
  hub/.venv/bin/python tools/perf/latency.py --samples 200 --rate 20
  python tools/perf/latency.py --host pitv.local:8765              # from the Mac over Wi-Fi: round trip only (no evdev)

Sends `key` taps (alternating down / up, so the launcher selection ends where it started) and records, per tap:
  - the round trip: command sent -> ack received (what the phone sees);
  - the emit time: command sent -> the kernel timestamp of the key press on the hub's "Pi TV Keyboard" uinput device (ON the Pi only).
The hub's own processing time comes from its once-a-minute `summary` log lines (cmd_p95_ms). Targets: end to end <= 100 ms p95 on 5 GHz
Wi-Fi, hub processing <= 5 ms p95. Run on the Pi the network part is missing: add the Mac's round trip minus the Pi's for it.
Put the launcher in front first: the keys go to the focused window on the TV.
"""
from __future__ import annotations

import argparse
import asyncio
import sys
import time

from _perf import EvTap, Hub, journal_summaries, summary_line


async def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--samples", type=int, default=500)
    ap.add_argument("--rate", type=float, default=10, help="taps per second (the hub allows 50)")
    ap.add_argument("--host", help="HOST:PORT: go over the LAN with a paired device's token (tmp/wsclient.json) instead of the admin socket")
    ap.add_argument("--token")
    args = ap.parse_args()

    emits: list[float] = []
    tap = None
    task = None
    if not args.host:
        tap = EvTap("Pi TV Keyboard")
        task = asyncio.create_task(tap.run(lambda ev: emits.append(ev.timestamp()) if ev.type == 1 and ev.value == 1 else None))
    start = time.time()
    sends: list[float] = []
    rtts: list[float] = []
    async with await Hub.open(args.host, args.token) as hub:
        for i in range(args.samples):
            ack, t0, t1 = await hub.cmd("key", key="down" if i % 2 == 0 else "up", action="tap")
            if not ack.get("ok"):
                sys.exit(f"key failed: {ack}")
            sends.append(t0)
            rtts.append((t1 - t0) * 1000)
            await asyncio.sleep(1 / args.rate)
        await asyncio.sleep(0.5)
    if task:
        task.cancel()

    print(summary_line("round trip (command -> ack)", rtts))
    ok = True
    if tap:
        lat = [(e - s) * 1000 for s, e in zip(sends, emits, strict=False)]
        if len(emits) != len(sends):
            print(f"WARNING: {len(sends)} taps sent but {len(emits)} key presses seen on the virtual keyboard")
            ok = False
        print(summary_line("emit (command -> key event in the kernel)", lat))
        ok = ok and bool(lat) and max(lat) < 1000
        from _perf import pct

        ok = ok and pct(lat, 95) <= 100
        wait_until = time.time() + 70
        rows: list[tuple[int, float, float]] = []
        while time.time() < wait_until:  # the hub logs its summary once a minute: wait for one that covers the run
            rows = [r for r in journal_summaries(start) if r[0] >= args.samples // 4]
            if rows:
                break
            await asyncio.sleep(5)
        if rows:
            worst = max(r[2] for r in rows)
            print(f"hub processing (summary lines with >= {args.samples // 4} commands): " + ", ".join(f"{n} cmds p50 {a} ms p95 {b} ms" for n, a, b in rows))
            ok = ok and worst <= 5
        else:
            print("hub processing: no summary line in the journal yet (look for 'summary' in tools/pi-logs.sh)")
    print("PASS" if ok else "FAIL (or not measurable here, see above)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
