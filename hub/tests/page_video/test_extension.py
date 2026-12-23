"""The real extension, native host and fake hub in Playwright's Chromium against tools/page-video (E13-S11).

Run with PITV_PAGE_VIDEO=1 (needs `uv sync --group web-e2e`, `playwright install chromium` and ffmpeg). Nothing touches a real browser
profile: Chromium gets a temporary home and user-data directory, and the native-messaging manifest goes only there.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from websockets.asyncio.client import unix_connect

pytestmark = pytest.mark.skipif(os.environ.get("PITV_PAGE_VIDEO") != "1", reason="browser tests: set PITV_PAGE_VIDEO=1")

ROOT = Path(__file__).resolve().parents[3]
EXTENSION = (ROOT / "pi" / "native-host" / "extension").resolve()
TOP = "http://127.0.0.1:8781/"
PLAYER = "http://localhost:8782/player.html"
# Where Chromium builds look for native-messaging manifests, below a home directory. The user-data dir is added at run time.
MANIFEST_DIRS = (
    "Library/Application Support/Chromium",
    "Library/Application Support/Google/Chrome for Testing",
    ".config/chromium",
    ".config/google-chrome-for-testing",
)


def extension_id(folder: Path) -> str:
    return "".join(chr(ord("a") + int(c, 16)) for c in hashlib.sha256(str(folder).encode()).hexdigest()[:32])


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


async def until(check: Any, timeout: float = 15.0, what: str = "") -> Any:
    last: Any = None
    deadline = asyncio.get_running_loop().time() + timeout
    while asyncio.get_running_loop().time() < deadline:
        try:
            last = await check()
        except (httpx.HTTPError, OSError) as exc:
            last = exc
        else:
            if last:
                return last
        await asyncio.sleep(0.1)
    raise AssertionError(f"timed out waiting for {what}: {last!r}")


class Hub:
    def __init__(self, work: Path) -> None:
        self.work = work
        self.env = {**os.environ, **{f"PITV_{n}_DIR": str(work / n.lower()) for n in ("CONFIG", "STATE", "RUNTIME")}}
        self.sock = work / "runtime" / "hub.sock"

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {(self.work / 'state' / 'admin.token').read_text().strip()}"}

    def client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.AsyncHTTPTransport(uds=str(self.sock)), base_url="http://pitv-hub", headers=self.headers)

    async def status(self) -> dict[str, Any]:
        async with self.client() as c:
            return dict((await c.get("/api/v1/admin/page")).json())

    async def video(self, what: str, condition: Any = lambda v: True) -> dict[str, Any]:
        async def check() -> Any:
            v = (await self.status()).get("video")
            return v if v and condition(v) else None

        return dict(await until(check, what=what))

    async def command(self, **args: Any) -> dict[str, Any]:
        async with unix_connect(str(self.sock), "ws://pitv-hub/api/v1/ws", additional_headers=self.headers) as ws:
            await ws.recv()
            await ws.send(json.dumps({"t": "cmd", "id": 1, "cmd": "playback", "args": args}))
            while True:
                msg = json.loads(await asyncio.wait_for(ws.recv(), 10))
                if msg.get("t") == "ack":
                    return dict(msg)


@pytest.fixture
async def rig() -> AsyncIterator[tuple[Hub, Any]]:
    """(hub, browser context) with the extension loaded and the test page being served."""
    playwright = pytest.importorskip("playwright.async_api")
    work = Path(tempfile.mkdtemp(prefix="pitv-pv-", dir="/tmp")).resolve()  # short: Unix socket paths have a small limit
    hub = Hub(work)
    for n in ("config", "state", "runtime"):
        (work / n).mkdir()
    procs: list[subprocess.Popen[bytes]] = []
    log = (work / "hub.log").open("wb")
    try:
        serve = [sys.executable, str(ROOT / "tools" / "page-video" / "serve.py")]
        procs.append(subprocess.Popen(serve, stdout=subprocess.DEVNULL))  # noqa: ASYNC220 - returns at once
        procs.append(
            subprocess.Popen(  # noqa: ASYNC220
                [sys.executable, "-m", "pitv_hub", "--fake", "--port", str(free_port()), "--no-advertise"],
                env=hub.env,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
        )

        async def ready() -> Any:
            async with httpx.AsyncClient() as c:
                return hub.sock.exists() and (await c.get(TOP)).status_code == 200

        await until(ready, 90, "the hub and the test page")  # the first run generates the clip

        home, profile = work / "home", work / "profile"
        wrapper = work / "page-host"
        exports = "".join(f'export PITV_{n}_DIR="{work / n.lower()}"\n' for n in ("CONFIG", "STATE", "RUNTIME"))
        wrapper.write_text(f'#!/bin/sh\n{exports}exec "{sys.executable}" "{ROOT}/pi/native-host/pitv-page-host.py" "$@"\n')
        wrapper.chmod(0o755)
        manifest = (ROOT / "pi" / "native-host" / "tv.pitv.page.json.in").read_text()
        manifest = manifest.replace("@HOST_PATH@", str(wrapper)).replace("@EXTENSION_ID@", extension_id(EXTENSION))
        for base in [home / d for d in MANIFEST_DIRS] + [profile]:
            (base / "NativeMessagingHosts").mkdir(parents=True)
            (base / "NativeMessagingHosts" / "tv.pitv.page.json").write_text(manifest)

        async with playwright.async_playwright() as pw:
            context = await pw.chromium.launch_persistent_context(
                str(profile),
                channel="chromium",  # the full build: the headless shell has no extensions
                viewport={"width": 1280, "height": 720},
                args=[
                    f"--disable-extensions-except={EXTENSION}",
                    f"--load-extension={EXTENSION}",
                    "--autoplay-policy=no-user-gesture-required",
                ],
                env={**os.environ, "HOME": str(home), "CFFIXED_USER_HOME": str(home), "XDG_CONFIG_HOME": str(home / ".config")},
            )
            try:
                async with hub.client() as c:
                    (await c.post("/api/v1/apps/browser/launch")).raise_for_status()  # the fake TV shows the browser
                yield hub, context
            finally:
                await context.close()
    finally:
        for p in reversed(procs):
            p.terminate()
            p.wait(10)
        log.close()
        shutil.rmtree(work, ignore_errors=True)


async def player_frame(page: Any) -> Any:
    async def check() -> Any:
        return next((f for f in page.frames if f.url == PLAYER), None)

    frame = await until(check, what="the player frame")
    await frame.wait_for_function("document.querySelector('video').readyState >= 2")
    return frame


async def video_js(frame: Any, expression: str) -> Any:
    return await frame.evaluate(f"(() => {{ const v = document.querySelector('video'); return {expression}; }})()")


def selected(video: dict[str, Any], kind: str) -> list[str]:
    return [t["label"] for t in video["tracks"][kind] or [] if t["selected"]]


async def test_the_phone_controls_a_video_in_a_cross_origin_frame(rig: tuple[Hub, Any]) -> None:
    hub, context = rig
    page = context.pages[0] if context.pages else await context.new_page()
    await page.goto(TOP)
    frame = await player_frame(page)
    await video_js(frame, "v.play()")

    async def connected() -> Any:
        return (await hub.status())["connected"]

    await until(connected, what="the extension to connect (did Chromium find the native-messaging manifest?)")
    v = await hub.video("the video with its menus", lambda v: v["tracks"]["quality"] and v["status"] == "playing")
    assert v["origin"] == "localhost" and v["adapter"] == "pitv-test" and v["duration"] == 60
    assert [t["label"] for t in v["tracks"]["subtitles"]] == ["English", "Polski"]
    assert [t["label"] for t in v["tracks"]["audio"]] == ["Studio One", "Original"]
    assert [t["label"] for t in v["tracks"]["quality"]] == ["360p", "720p", "1080p"] and selected(v, "quality") == ["720p"]
    assert await frame.evaluate("document.querySelectorAll('#menu li').length") == 0  # the menu was closed again

    assert (await hub.command(op="pause"))["ok"] and await video_js(frame, "v.paused")
    assert (await hub.command(op="seek_to", value=20))["ok"] and abs(await video_js(frame, "v.currentTime") - 20) < 0.5
    assert (await hub.command(op="seek", value=10))["ok"] and abs(await video_js(frame, "v.currentTime") - 30) < 0.5
    assert (await hub.command(op="speed", value=1.5))["ok"] and await video_js(frame, "[v.playbackRate, v.preservesPitch]") == [1.5, True]
    assert (await hub.command(op="play"))["ok"] and not await video_js(frame, "v.paused")

    ids = {t["label"]: t["id"] for t in v["tracks"]["subtitles"]}
    assert (await hub.command(op="select_track", value={"kind": "subtitles", "id": ids["Polski"]}))["ok"]
    assert await video_js(frame, "[...v.textTracks].map(t => t.mode)") == ["disabled", "showing"]
    await hub.video("Polski selected", lambda v: selected(v, "subtitles") == ["Polski"])
    assert (await hub.command(op="select_track", value={"kind": "subtitles", "id": None}))["ok"]
    assert await video_js(frame, "[...v.textTracks].map(t => t.mode)") == ["disabled", "disabled"]
    for kind, label in (("audio", "Original"), ("quality", "1080p")):
        assert (await hub.command(op="select_track", value={"kind": kind, "id": label}))["ok"]
        assert await video_js(frame, f"v.dataset.{kind}") == label
        await hub.video(f"{label} selected", lambda v, kind=kind, label=label: selected(v, kind) == [label])
        # this player closes its menu on a choice: clicking the button again would open it under the video
        assert await frame.evaluate("document.querySelectorAll('#menu li').length") == 0, f"the {kind} menu stayed open"

    box = "(() => { const r = document.querySelector('iframe').getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; })()"
    before = await page.evaluate(box)
    assert (await hub.command(op="fill", value=True))["ok"]
    assert await page.evaluate(box) == [0, 0, 1280, 720]
    assert await video_js(frame, "[v.getBoundingClientRect().width, v.getBoundingClientRect().height]") == [1280, 720]
    await hub.video("fill reported", lambda v: v["fill"] is True)
    assert (await hub.command(op="fill", value=False))["ok"]
    assert await page.evaluate(box) == before

    assert (await hub.command(op="stop"))["ok"] and await video_js(frame, "v.paused")

    refused = await hub.command(op="next")
    assert not refused["ok"] and refused["error"]["code"] == "not_implemented"


async def test_subtitle_settings_change_the_cues(rig: tuple[Hub, Any], tmp_path: Path) -> None:
    hub, context = rig
    page = context.pages[0] if context.pages else await context.new_page()
    await page.goto(TOP)
    frame = await player_frame(page)
    await video_js(frame, "v.play()")
    v = await hub.video("the video with its menus", lambda v: v["tracks"]["subtitles"] and v["status"] == "playing")
    english = v["tracks"]["subtitles"][0]["id"]
    assert (await hub.command(op="select_track", value={"kind": "subtitles", "id": english}))["ok"]
    await frame.wait_for_function("(document.querySelector('video').textTracks[0].cues?.length ?? 0) > 0")
    cue = "(c => [c.startTime, c.endTime, c.line, c.snapToLines])(v.textTracks[0].cues[1])"
    before = await video_js(frame, cue)
    await video_js(frame, "v.pause(), v.currentTime = v.textTracks[0].cues[1].startTime + 0.1")
    plain = await page.screenshot(path=str(tmp_path / "plain.png"))

    assert (await hub.command(op="subtitle_style", value={"size": 200, "lift": 3, "yellow": True}))["ok"]
    after = await video_js(frame, cue)
    assert after == [before[0], before[1], -4, True]
    assert await page.screenshot(path=str(tmp_path / "styled.png")) != plain
    assert "font-size:200%" in await frame.evaluate("document.getElementById('pitv-cue-style').textContent")

    assert (await hub.command(op="subtitle_style", value={"delay": 1.5}))["ok"]
    assert (await video_js(frame, cue))[:2] == [before[0] + 1.5, before[1] + 1.5]
    await hub.video("the delay reported", lambda v: (v.get("subtitle_style") or {}).get("delay") == 1.5)

    assert (await hub.command(op="subtitle_style", value={"reset": True}))["ok"]
    assert await video_js(frame, cue) == before
    assert await frame.evaluate("document.getElementById('pitv-cue-style').textContent") == ""


async def test_only_the_visible_tab_is_controlled(rig: tuple[Hub, Any]) -> None:
    hub, context = rig
    first = context.pages[0] if context.pages else await context.new_page()
    await first.goto(TOP)
    await video_js(await player_frame(first), "v.play()")
    playing = await hub.video("the first tab's video", lambda v: v["status"] == "playing")

    second = await context.new_page()
    await second.goto("about:blank")
    await second.bring_to_front()

    async def none() -> Any:
        return (await hub.status())["video"] is None

    await until(none, what="no video for a tab without one")
    await second.goto(PLAYER)
    frame = second.main_frame
    await frame.wait_for_function("document.querySelector('video').readyState >= 2")
    await video_js(frame, "v.play()")
    await hub.video("the second tab's video", lambda v: v["tab"] != playing["tab"])
    await first.bring_to_front()
    await hub.video("the first tab's video again", lambda v: v["tab"] == playing["tab"])


ADD_VIDEO = """([id, width, controls]) => new Promise((done) => {
  const v = Object.assign(document.createElement('video'), { id, muted: true, loop: true, controls, src: 'clip.webm' });
  v.style.cssText = `width:${width}px;height:${width * 9 / 16}px;display:block`;
  v.addEventListener('playing', done, { once: true });
  document.body.prepend(v);
  v.play();
})"""


async def test_ads_and_small_videos_are_not_taken_for_the_film(rig: tuple[Hub, Any]) -> None:
    hub, context = rig
    page = context.pages[0] if context.pages else await context.new_page()
    await page.goto(TOP)
    frame = await player_frame(page)
    await video_js(frame, "v.play()")
    await hub.video("the film", lambda v: v["status"] == "playing")
    await video_js(frame, "v.pause()")
    await hub.video("the film paused", lambda v: v["status"] == "paused")

    # a playing video would be picked over the paused film, so these two must not be reported at all
    await frame.evaluate(ADD_VIDEO, ["small", 280, True])  # under 320 x 180
    await frame.evaluate(ADD_VIDEO, ["ad", 400, False])  # muted, no controls, a small part of the screen
    await asyncio.sleep(2.5)  # several reports
    status = (await hub.status())["video"]
    assert status["status"] == "paused" and status["duration"] == 60 and status["muted"] is False

    await frame.evaluate(ADD_VIDEO, ["wanted", 400, True])  # the same size with controls is a video to control
    await hub.video("a muted video with controls", lambda v: v["status"] == "playing" and v["muted"] is True)
