#!/usr/bin/env python3
"""NFR-PERF-04: dropped frames for 1080p30 and 1080p60 H.264 at 1.0x and 1.25x (E14-S03).

  hub/.venv/bin/python tools/perf/frames.py                    # ON the Pi: 4 runs of 60 s each, about 6 minutes plus preparing the files
  hub/.venv/bin/python tools/perf/frames.py --seconds 20 --only 60@1.25

It prepares two test files in /tmp/pitv-perf (first 100 s of a real YouTube 1080p60 H.264 clip with yt-dlp, and a 30 fps copy made
with ffmpeg), then plays each one full screen on the TV with mpv (the installed ~/.config/mpv/mpv.conf, no audio) and reads mpv's
counters over its IPC socket: frames dropped by the output (`frame-drop-count`) plus by the decoder (`decoder-frame-drop-count`)
against the frames shown (`estimated-frame-number`) over the window, after a 3 s warm-up. Target: <= 1 % dropped. The hub is not
involved (it only sees a window called mpv). Run it when nobody is watching and the hub is not playing anything.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

try:  # the same mpv the hub uses: Pi TV's own 0.42 build when installed (E04-S13), else the system one
    from pitv_hub.paths import mpv_binary
except ImportError:  # not run with the hub's venv
    def mpv_binary() -> str:
        return os.environ.get("PITV_MPV") or "mpv"

CLIP = "https://www.youtube.com/watch?v=aqz-KE-bpKQ"
WORK = Path("/tmp/pitv-perf")
SOCK = WORK / "mpv.sock"
CASES = [("60", 1.0), ("60", 1.25), ("30", 1.0), ("30", 1.25)]


def run(argv: list[str]) -> None:
    env = {**os.environ, "PATH": f"{Path.home()}/.local/bin:{Path.home()}/.deno/bin:{os.environ['PATH']}"}
    subprocess.run(argv, check=True, env=env, timeout=900)


def prepare(need: set[str]) -> None:
    WORK.mkdir(exist_ok=True)
    f60, f30 = WORK / "clip-1080p60.mp4", WORK / "clip-1080p30.mp4"
    if not f60.exists():
        print("downloading the first 100 s of a 1080p60 H.264 clip ...", flush=True)
        run(["yt-dlp", "-f", "299/bestvideo[height=1080][fps>=50][vcodec^=avc1]", "--download-sections", "*0-100", "--force-keyframes-at-cuts",
             "-o", str(WORK / "raw.%(ext)s"), CLIP])
        next(WORK.glob("raw.*")).rename(f60)
    if "30" in need and not f30.exists():
        print("making the 30 fps copy with ffmpeg ...", flush=True)
        run(["ffmpeg", "-loglevel", "error", "-i", str(f60), "-vf", "fps=30", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
             "-profile:v", "high", "-level", "4.1", "-pix_fmt", "yuv420p", str(f30)])


class Ipc:
    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.r, self.w, self.n = reader, writer, 0

    async def get(self, prop: str) -> Any:
        self.n += 1
        self.w.write(json.dumps({"command": ["get_property", prop], "request_id": self.n}).encode() + b"\n")
        await self.w.drain()
        while True:
            msg = json.loads(await asyncio.wait_for(self.r.readline(), 5))
            if msg.get("request_id") == self.n:
                return msg.get("data") if msg.get("error") == "success" else None


def cpu_busy() -> tuple[float, float]:
    f = [float(x) for x in Path("/proc/stat").read_text().splitlines()[0].split()[1:]]
    return f[3] + f[4], sum(f)  # idle + iowait, total


def throttled() -> str:
    out = subprocess.run(["vcgencmd", "get_throttled"], capture_output=True, text=True, check=False).stdout.strip()
    return out or "n/a"


async def measure(fps: str, speed: float, seconds: int) -> tuple[bool, str]:
    SOCK.unlink(missing_ok=True)
    env = {**os.environ, "XDG_RUNTIME_DIR": f"/run/user/{os.getuid()}", "WAYLAND_DISPLAY": os.environ.get("WAYLAND_DISPLAY", "wayland-0")}
    proc = await asyncio.create_subprocess_exec(
        mpv_binary(), "--fs", "--no-audio", "--no-terminal", f"--speed={speed}", f"--input-ipc-server={SOCK}", "--osd-level=0", "--keep-open=no",
        str(WORK / f"clip-1080p{fps}.mp4"), env=env, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        for _ in range(100):
            if SOCK.exists():
                break
            await asyncio.sleep(0.1)
        ipc = Ipc(*await asyncio.open_unix_connection(str(SOCK)))
        await asyncio.sleep(3)  # warm-up: window mapped, first frames, caches filled
        keys = ("frame-drop-count", "decoder-frame-drop-count", "estimated-frame-number")
        a = {k: await ipc.get(k) for k in keys}
        i0, t0 = cpu_busy()
        await asyncio.sleep(seconds)
        if proc.returncode is not None:
            return False, "mpv ended before the window was over (clip too short?)"
        b = {k: await ipc.get(k) for k in keys}
        i1, t1 = cpu_busy()
        if None in a.values() or None in b.values():
            return False, f"mpv did not report its counters: {a} {b}"
        refresh = await ipc.get("display-fps") or 0.0
        out, hwdec = await ipc.get("current-vo"), await ipc.get("hwdec-current")
        vo = b["frame-drop-count"] - a["frame-drop-count"]
        dec = b["decoder-frame-drop-count"] - a["decoder-frame-drop-count"]
        shown = b["estimated-frame-number"] - a["estimated-frame-number"]
        # 60 fps content at 1.25x is 75 frames/s: a 60 Hz screen cannot show them, so mpv must drop 20 % however fast the decoder is.
        # Then only the decoder's drops say anything about performance (the output's are the screen's limit, reported but not judged).
        limited = float(fps) * speed > refresh + 1 > 1
        pct_dropped = ((dec if limited else vo + dec) / shown * 100) if shown else 100.0
        busy = (1 - (i1 - i0) / (t1 - t0)) * 100 if t1 > t0 else 0.0
        line = (f"1080p{fps} at {speed}x: {shown:.0f} frames in {seconds} s, dropped {vo:.0f} by the output + {dec:.0f} by the decoder = "
                f"{pct_dropped:.2f} % (target <= 1{f'; display-limited: the screen shows {refresh:.0f} frames/s, so only decoder drops count' if limited else ''}); all four cores {busy:.0f} % busy; vo={out} hwdec={hwdec}; {throttled()}")
        return pct_dropped <= 1.0, line
    finally:
        if proc.returncode is None:
            proc.terminate()
            await proc.wait()
        SOCK.unlink(missing_ok=True)


async def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seconds", type=int, default=60)
    ap.add_argument("--only", help="one case, like 60@1.25")
    ap.add_argument("--keep", action="store_true", help=f"keep the test files in {WORK}")
    args = ap.parse_args()

    if subprocess.run(["pgrep", "-x", "mpv"], capture_output=True, check=False).returncode == 0:
        sys.exit("an mpv is already running (the hub is playing something?): stop it first")
    print(f"mpv: {mpv_binary()}", flush=True)
    cases = [(f, sp) for f, sp in CASES if not args.only or args.only == f"{f}@{sp:g}"]
    prepare({f for f, _ in cases})
    ok = True
    for fps, speed in cases:
        good, line = await measure(fps, speed, args.seconds)
        print(("ok   " if good else "FAIL ") + line, flush=True)
        ok = ok and good
        await asyncio.sleep(3)
    if not args.keep:
        shutil.rmtree(WORK, ignore_errors=True)
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
