#!/usr/bin/env python3
"""E13-S10 (ADR-022): what playing a YouTube link in the YouTube TV app (VacuumTube) costs on the Pi, and how fast it starts.

  hub/.venv/bin/python tools/perf/app_playback.py --dry-run          # ON the Pi: print the plan, start nothing
  hub/.venv/bin/python tools/perf/app_playback.py                    # start, quality (60 s) and exit checks
  hub/.venv/bin/python tools/perf/app_playback.py --start-runs 5     # also cold and warm start times, 5 runs each
  hub/.venv/bin/python tools/perf/app_playback.py --long 600         # also 10 minutes of playback: CPU, temperature, throttling, swap

It starts VacuumTube itself with the same flags as the hub's default `youtube` entry plus `--remote-debugging-port` (Chromium binds it
to 127.0.0.1 only) and reads the page's <video> element through the DevTools protocol (`_cdp.py`): current time, size, and the frames
the page decoded and dropped. The app plays on the TV, so run it when nobody is watching. It always closes the app when it ends (also on
Ctrl-C or an error) and checks that the debugging port is closed afterwards. Without the debugging port (if VacuumTube refuses it),
read the same numbers from YouTube's "Stats for nerds" and a TV screenshot.

Cases and proposed targets (the owner may accept a deviation, as with NFR-PERF-04):
  cold start     app closed -> `--deeplink` -> the video's currentTime > 0         <= 10 s p50 (p90 recorded)
  warm handoff   app open on another video -> a second `--deeplink` -> new video    <= 4 s p50
  quality        60 s after 10 s of warm-up: dropped / total frames, size, CPU, memory  <= 1 % dropped at 1080p30; 1080p60 recorded
  long           CPU, temperature, throttling (`get_throttled`), swap over the run    throttled=0x0, swap growth 0
  exit           Home, close the app -> no process left, port closed                   nothing left
The same clip as frames.py and share_to_frame.py, so mpv and the app can be compared in one session.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from _cdp import Page, page_target
from _perf import pct

CLIP_ID = "aqz-KE-bpKQ"  # Big Buck Bunny (CC BY), 60 fps, as in frames.py / share_to_frame.py
OTHER_ID = "jNQXAC9IVRw"  # a short second video for the warm handoff ("Me at the zoo")
APP = "vacuumtube"
APP_ID = "rocks.shy.VacuumTube"
APP_FLAGS = ["--ozone-platform=wayland", "--fullscreen"]  # = the default `command` of the youtube entry in hub/src/pitv_hub/config.py
PORT = 9229
CLK_TCK = os.sysconf("SC_CLK_TCK")


def env() -> dict[str, str]:
    return {
        **os.environ,
        "XDG_RUNTIME_DIR": f"/run/user/{os.getuid()}",
        "WAYLAND_DISPLAY": os.environ.get("WAYLAND_DISPLAY", "wayland-0"),
        "XDG_SESSION_TYPE": "wayland",
    }


def watch_url(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"


# ------------------------------------------------------------------------------------------------------- the app


def app_pids() -> list[int]:
    out = subprocess.run(["pgrep", "-f", "^/opt/VacuumTube/"], capture_output=True, text=True, check=False).stdout
    return [int(p) for p in out.split()]


def start_app(video_id: str, *, debug_port: int = PORT) -> subprocess.Popen[bytes]:
    return subprocess.Popen(
        [APP, *APP_FLAGS, f"--remote-debugging-port={debug_port}", "--deeplink", watch_url(video_id)],
        env=env(), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
    )  # fmt: skip


def hand_link(video_id: str) -> None:
    """What the hub does for a running app: a second short-lived process that gives the link to the first and exits."""
    subprocess.run([APP, *APP_FLAGS, "--deeplink", watch_url(video_id)], env=env(), capture_output=True, timeout=20, check=False)


def close_app() -> None:
    subprocess.run(["wlrctl", "toplevel", "close", f"app_id:{APP_ID}"], env=env(), capture_output=True, check=False)
    deadline = time.monotonic() + 8
    while app_pids() and time.monotonic() < deadline:
        time.sleep(0.25)
    for pid in app_pids():  # still there: ask the processes this tool is responsible for
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    time.sleep(1)


async def wait_playing(video_id: str | None, *, after: float | None = None, timeout: float = 40) -> float:
    """Seconds until the page plays `video_id` (currentTime > 0.3 and not paused). `after` = the start time of the clock."""
    t0 = after if after is not None else time.monotonic()
    while time.monotonic() - t0 < timeout:
        try:
            if page_target(PORT) is not None:
                async with await Page.open(PORT) as page:
                    v = await page.video()
                    if v and not v["paused"] and v["t"] > 0.3 and (video_id is None or video_id in v["href"]):
                        return time.monotonic() - t0
        except Exception:
            pass
        await asyncio.sleep(0.1)
    raise TimeoutError(f"{video_id or 'video'} did not play within {timeout:.0f} s")


# -------------------------------------------------------------------------------------------- resource sampling


def proc_ticks(pid: int) -> int:
    try:
        parts = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        return int(parts[11]) + int(parts[12])  # utime + stime
    except (OSError, IndexError):
        return 0


def pss_mb(pids: list[int]) -> float:
    total_kb = 0
    for pid in pids:
        try:
            for line in Path(f"/proc/{pid}/smaps_rollup").read_text().splitlines():
                if line.startswith("Pss:"):
                    total_kb += int(line.split()[1])
        except OSError:
            pass
    return total_kb / 1024


def system_cpu() -> tuple[float, float]:
    """(busy jiffies, total jiffies) of the whole machine."""
    f = [int(x) for x in Path("/proc/stat").read_text().splitlines()[0].split()[1:]]
    idle = f[3] + f[4]
    return sum(f) - idle, sum(f)


def swap_used_mb() -> float:
    m = {k: int(v.split()[0]) for k, v in (ln.split(":", 1) for ln in Path("/proc/meminfo").read_text().splitlines())}
    return (m["SwapTotal"] - m["SwapFree"]) / 1024


def vcgencmd(*args: str) -> str:
    out = subprocess.run(["vcgencmd", *args], capture_output=True, text=True, check=False).stdout.strip()
    return out.split("=", 1)[-1]


async def sample(seconds: float, page: Page) -> dict[str, Any]:
    """CPU of the app's processes and of the machine, memory, and the page's frame counters over `seconds`."""
    pids = app_pids()
    ticks0 = {p: proc_ticks(p) for p in pids}
    sys0, v0, t0 = system_cpu(), await page.video(), time.monotonic()
    await asyncio.sleep(seconds)
    sys1, v1, t1 = system_cpu(), await page.video(), time.monotonic()
    app_cpu = sum(proc_ticks(p) - ticks0.get(p, 0) for p in pids) / CLK_TCK / (t1 - t0) * 100  # % of ONE core
    machine = (sys1[0] - sys0[0]) / max(1, sys1[1] - sys0[1]) * 100  # % of ALL cores
    assert v0 and v1, "no <video> on the page"
    total, dropped = v1["total"] - v0["total"], v1["dropped"] - v0["dropped"]
    return {
        "app_cpu_pct_of_one_core": app_cpu,
        "machine_cpu_pct": machine,
        "pss_mb": pss_mb(app_pids()),
        "swap_mb": swap_used_mb(),
        "temp": vcgencmd("measure_temp"),
        "throttled": vcgencmd("get_throttled"),
        "size": f"{v1['w']}x{v1['h']}",
        "frames": total,
        "dropped": dropped,
        "drop_pct": 100 * dropped / total if total else float("nan"),
        "playing": not v1["paused"] and v1["t"] > v0["t"],
    }


def show(label: str, s: dict[str, Any]) -> None:
    print(
        f"{label}: {s['size']}, {s['frames']} frames, {s['dropped']} dropped ({s['drop_pct']:.2f} %), app CPU {s['app_cpu_pct_of_one_core']:.0f} % of one core, "
        f"machine {s['machine_cpu_pct']:.0f} %, PSS {s['pss_mb']:.0f} MB, swap {s['swap_mb']:.0f} MB, {s['temp']}, throttled={s['throttled']}, "
        f"{'playing' if s['playing'] else 'NOT PLAYING'}"
    )  # fmt: skip


# ------------------------------------------------------------------------------------------------------- the cases


async def start_times(runs: int) -> bool:
    cold: list[float] = []
    warm: list[float] = []
    for i in range(1, runs + 1):
        close_app()
        t0 = time.monotonic()
        start_app(CLIP_ID)
        try:
            cold.append(await wait_playing(CLIP_ID, after=t0))
            print(f"cold start {i}: {cold[-1]:.2f} s")
        except TimeoutError as exc:
            print(f"cold start {i}: {exc}")
        await asyncio.sleep(3)
        target = OTHER_ID if i % 2 else CLIP_ID  # alternate, so each handoff changes the video
        t0 = time.monotonic()
        hand_link(target)
        try:
            warm.append(await wait_playing(target, after=t0))
            print(f"warm handoff {i}: {warm[-1]:.2f} s")
        except TimeoutError as exc:
            print(f"warm handoff {i}: {exc}")
        await asyncio.sleep(2)
    ok = True
    for label, values, p50_target in (("cold start", cold, 10.0), ("warm handoff", warm, 4.0)):
        if not values:
            print(f"{label}: no run reached playing")
            ok = False
            continue
        p50, p90 = pct(values, 50), pct(values, 90)
        print(
            f"{label}: {len(values)}/{runs} runs, p50 {p50:.2f} s (target <= {p50_target:g}), p90 {p90:.2f} s, min {min(values):.2f}, max {max(values):.2f}"
        )
        ok = ok and len(values) == runs and p50 <= p50_target
    return ok


async def quality() -> bool:
    close_app()
    start_app(CLIP_ID)
    await wait_playing(CLIP_ID)
    print("warming up for 10 s ...")
    await asyncio.sleep(10)
    async with await Page.open(PORT) as page:
        s = await sample(60, page)
    show("quality over 60 s", s)
    return bool(s["playing"])  # the drop rate is judged by the reader: it depends on what size and rate YouTube picked


async def long_run(seconds: int) -> bool:
    ok = True
    async with await Page.open(PORT) as page:
        swap0 = swap_used_mb()
        end = time.monotonic() + seconds
        worst_temp, throttled = 0.0, "0x0"
        while time.monotonic() < end:
            s = await sample(60, page)
            show("minute", s)
            try:
                worst_temp = max(worst_temp, float(s["temp"].rstrip("'C")))
            except ValueError:
                pass
            if s["throttled"] != "0x0":
                throttled = s["throttled"]
            if not s["playing"]:
                print("not playing: the video ended or stalled; reloading the clip")
                hand_link(CLIP_ID)
                await asyncio.sleep(10)
        growth = swap_used_mb() - swap0
        print(f"long run: worst temperature {worst_temp:.1f} C, get_throttled {throttled} (want 0x0), swap growth {growth:.0f} MB (want 0)")
        ok = throttled == "0x0" and growth <= 1
    return ok


def exit_check() -> bool:
    subprocess.run([str(Path.home() / ".local/bin/pitvctl"), "nav", "home"], capture_output=True, check=False, timeout=20)
    time.sleep(1)
    close_app()
    left = app_pids()
    port_open = page_target(PORT) is not None
    print(f"exit: {len(left)} process(es) left, debugging port {'STILL OPEN' if port_open else 'closed'}")
    return not left and not port_open


async def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="print the plan and start nothing")
    ap.add_argument("--start-runs", type=int, default=0, help="cold and warm start times, this many runs each (0 = skip)")
    ap.add_argument(
        "--long",
        type=int,
        default=0,
        metavar="SECONDS",
        help="also play this many seconds and report CPU, temperature, throttling and swap",
    )
    args = ap.parse_args()

    plan = [f"close {APP} if it runs", f"start: {APP} {' '.join(APP_FLAGS)} --remote-debugging-port={PORT} --deeplink {watch_url(CLIP_ID)}"]
    if args.start_runs:
        plan.append(
            f"{args.start_runs} cold starts and {args.start_runs} warm handoffs (second --deeplink process), time to currentTime > 0"
        )
    plan.append("quality: 10 s warm-up, then 60 s of frame counters, CPU, PSS, temperature, throttling, swap")
    if args.long:
        plan.append(f"long: {args.long} s of playback, one line per minute")
    plan.append("exit: nav home, close the app, check that no process is left and the debugging port is closed")
    print("plan:\n  - " + "\n  - ".join(plan))
    if args.dry_run:
        return 0

    results: dict[str, bool] = {}
    try:
        if args.start_runs:
            results["start times"] = await start_times(args.start_runs)
        results["quality"] = await quality()
        if args.long:
            results["long run"] = await long_run(args.long)
    except BaseException as exc:  # Ctrl-C and errors still close the app below
        print(f"stopped: {exc!r}")
        results["run"] = False
    finally:
        results["exit"] = exit_check()
    print(", ".join(f"{k}: {'ok' if v else 'FAIL'}" for k, v in results.items()))
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
