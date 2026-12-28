"""Guided checks (E17-S06): the owner does something on the phone, the runner checks the Pi side by itself.

`tools/test-e2e.sh --guided [--only <step id>]`. For what XCUITest and Compose tests can't drive: other apps' share
sheets, the lock screen, Siri, airplane mode, haptics, screen readers, mirroring. Each step prints what to do, waits for
the effect on the hub or the TV where one exists, then asks for a verdict (Enter = pass, n = fail, s = skip) and a note.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Callable

Check = Callable[[Any], tuple[bool, str]]  # run -> (seen, detail)


def hub_until(path: str, pred: Callable[[Any], bool], timeout: float) -> Check:
    def check(run: Any) -> tuple[bool, str]:
        from run import dotted  # noqa: PLC0415

        deadline, value = time.monotonic() + timeout, None
        while time.monotonic() < deadline:
            value = dotted(run.hub.state(), path)
            if pred(value):
                return True, f"{path} = {value}"
            time.sleep(0.5)
        return False, f"{path} stayed {value}"

    return check


def tv_event(filters: dict[str, str], timeout: float, open_probe: str | None = None) -> Check:
    def check(run: Any) -> tuple[bool, str]:
        from run import match  # noqa: PLC0415

        if open_probe:
            run.probe.open(open_probe)
        since = run.events.cursor
        hit = run.events.wait(lambda e: match(e, dict(filters)), since, timeout)
        if open_probe:
            run.probe.send({"op": "close"})
        return (True, f"TV saw {hit['kind']}") if hit else (False, f"no {filters} on the TV within {int(timeout)} s")

    return check


def stop_playback(run: Any) -> None:
    run.started_playback = True
    run.hub.cmd("playback", {"op": "stop"})


def ensure_playing(run: Any) -> None:
    if dotted_state(run, "playback.status") != "playing":
        run.started_playback = True
        run.hub.cmd("play", {"url": run.args.url, "mode": "now", "source": "e2e"})
        hub_until("playback.status", lambda v: v == "playing", 60)(run)


def dotted_state(run: Any, path: str) -> Any:
    from run import dotted  # noqa: PLC0415

    return dotted(run.hub.state(), path)


@dataclass
class GuidedStep:
    id: str
    platform: str  # "iOS", "Android" or "both"
    title: str
    todo: str
    check: Check | None = None
    before: Callable[[Any], None] | None = None


def playing(timeout: float = 90) -> Check:
    return hub_until("playback.status", lambda v: v == "playing", timeout)


STEPS = [
    GuidedStep("share-youtube", "both", "Share sheet from the YouTube app",
               "Open the YouTube app, pick any video, Share → Pi TV (iOS: 'Send to Pi TV'; Android: Pi TV, then Play now).",
               playing(), stop_playback),
    GuidedStep("share-youtube-app", "both", "'Open in YouTube' comes first and opens the YouTube app (E13-S10)",
               "Open the YouTube app on the phone, pick any video, Share → Pi TV. Check that 'Open in YouTube' is the FIRST button, "
               "then tap it. The video should open in the YouTube app on the TV, and the YouTube app on the phone stays in front.",
               hub_until("foreground.app", lambda v: v == "youtube", 90), stop_playback),
    GuidedStep("youtube-app-controls", "both", "Controls for a video in the YouTube app (E13-S12)",
               "With a video playing in the YouTube app on the TV, look at the app on the phone: title, seek bar, −10/+10, next, "
               "subtitles and slower/faster next to the D-pad. Press each and watch the TV. Open the full player ('In YouTube'), "
               "then lock the phone: the card shows the video with progress.",
               hub_until("playback.player", lambda v: v == "app", 120), None),
    GuidedStep("share-browser", "both", "Share sheet from the browser",
               "In Safari (iOS) or Chrome (Android) open a YouTube video page, Share → Pi TV → play.", playing(), stop_playback),
    GuidedStep("share-queue", "both", "Add to queue while playing",
               "While the test video plays, share another video and choose 'Add to queue'.",
               hub_until("playback.queue", lambda v: isinstance(v, list) and len(v) >= 1, 90), ensure_playing),
    GuidedStep("share-order-other", "both", "A link that is not YouTube keeps the three buttons (E13-S10)",
               "Share any non-YouTube video link (e.g. a vimeo.com page) and look at the buttons, then Cancel / close the sheet: "
               "'Open in YouTube' must NOT be there, and the order is Play now, Add to queue, Open in browser.", None, None),
    GuidedStep("share-page", "both", "A non-video page opens in the browser on the TV",
               "Share an ordinary web page (e.g. a news article) to Pi TV with the default mode.",
               hub_until("foreground.app", lambda v: v == "browser", 90), stop_playback),
    GuidedStep("page-video-menus", "both", "Menus for a video in a web page (E13-S11)",
               "On the TV open a film page in Brave and start its video (trackpad). In the app open Now Playing: 'In browser', the "
               "Subtitles, Audio and Quality menus and Fill screen. Switch each and watch the TV; F11 for a full-screen picture.",
               hub_until("playback.player", lambda v: v == "page", 180), None),
    GuidedStep("lock-screen", "both", "Lock-screen / notification controls",
               "With the test video playing: lock the phone, press Pause on the lock-screen player (Android: the notification).",
               hub_until("playback.paused", lambda v: v is True, 60), ensure_playing),
    GuidedStep("siri", "iOS", "Siri / Shortcuts", "Say \"Play pause on Pi TV\" (or run the Pi TV shortcut 'Play/Pause').",
               hub_until("playback.paused", lambda v: v is not None, 60), ensure_playing),
    GuidedStep("quick-actions", "both", "Home Screen quick actions / launcher shortcuts",
               "Long-press the Pi TV icon and pick another layout ('Control center'). It should open in that layout.", None, None),
    GuidedStep("scroll", "iOS", "Two-finger scroll on the trackpad",
               "In the app: Trackpad, then drag two fingers up and down on it.",
               tv_event({"kind": "win.scroll"}, 60, open_probe="Guided: two-finger scroll on the trackpad"), None),
    GuidedStep("airplane", "both", "Reconnect after airplane mode",
               "Open the app (Connected). Turn on airplane mode for 10 s, then off (Wi-Fi back). 'Connected' should return within 2 s.",
               None, None),
    GuidedStep("haptics", "both", "Haptics and hold-to-repeat",
               "Press D-pad arrows: each press is felt. Hold an arrow: it repeats and stops the moment you lift.",
               tv_event({"kind": "key", "value": "2"}, 60), None),
    GuidedStep("screen-reader", "both", "VoiceOver / TalkBack",
               "Turn on VoiceOver (TalkBack), reach and operate D-pad OK, Home and Volume up. Turn it off again.", None, None),
    GuidedStep("brave-emoji", "both", "Keyboard into Brave's address bar (ZWJ emoji risk)",
               "Apps → Browser; Keyboard → type 'zażółć 👨‍💻' into the address bar. Does it show one 👨‍💻, not 👨 💻?", None, None),
    GuidedStep("airplay", "iOS", "AirPlay screen mirroring",
               "Turn the AirPlay receiver on (TV & audio), then Control Center → Screen Mirroring → Pi TV. Then stop mirroring.",
               hub_until("mirroring.airplay.active", lambda v: v is True, 120), None),
    GuidedStep("android-mirror", "Android", "Android mirroring (scrcpy)",
               "Settings → TV, audio & mirroring → Mirror this phone; follow the guided pairing. Then stop.",
               hub_until("mirroring.android.active", lambda v: v is True, 180), None),
    GuidedStep("ir", "Android", "TV power by infrared (only if the phone has an IR blaster)",
               "TV & audio → TV power: the TV turns off/on by IR. Skip if the phone has no IR.", None, None),
]


def guided(run: Any) -> list[dict[str, Any]]:
    only = set(run.args.only or [])
    platform = input("Which phone are you testing? [i]Phone / [a]ndroid: ").strip().lower()[:1]
    name = {"i": "iOS", "a": "Android"}.get(platform, "iOS")
    results: list[dict[str, Any]] = []
    steps = [s for s in STEPS if s.platform in ("both", name) and (not only or s.id in only)]
    for i, step in enumerate(steps, 1):
        print(f"\n[{i}/{len(steps)}] {step.title} ({name})\n    {step.todo}")
        t0 = time.monotonic()
        try:
            if step.before:
                step.before(run)
            seen, detail = step.check(run) if step.check else (None, "")
        except Exception as e:  # noqa: BLE001 - a broken check must not end the walk-through
            seen, detail = False, f"check failed: {e}"
        if step.check:
            print(f"    Pi side: {'SEEN' if seen else 'NOT SEEN'} ({detail})")
        verdict = input("    Result? [Enter = pass, n = fail, s = skip] ").strip().lower()
        note = input("    Note (optional): ").strip() if verdict != "s" else ""
        status = "skipped" if verdict == "s" else "failed" if verdict == "n" or seen is False else "passed"
        shot = run.shot(f"guided-{step.id}")
        results.append({"name": f"{step.id}: {step.title}", "status": status, "seconds": round(time.monotonic() - t0),
                        "detail": "; ".join(x for x in (detail, note, f"screenshot {shot}" if shot else "") if x)})
    return results
