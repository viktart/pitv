#!/usr/bin/env python3
# Run with the hub venv (tools/test-e2e.sh does), or with `uv run --script` where uv is installed.
# /// script
# requires-python = ">=3.11"
# dependencies = ["websockets>=13", "httpx>=0.27"]
# ///
"""Real-device end-to-end suite (E17): the real apps on real phones against the real Pi, checked on the TV.

Usually started through tools/test-e2e.sh. See docs/epics/E17-real-device-e2e.md for the design and the safety rules.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import secrets
import shlex
import socket
import subprocess
import sys
import threading
import time
import traceback
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, urlparse

import httpx
from websockets.sync.client import connect as ws_connect

ROOT = Path(__file__).resolve().parents[2]
ADB = os.environ.get("ADB") or str(Path.home() / "Library/Android/sdk/platform-tools/adb")
DEFAULT_URL = "https://www.youtube.com/watch?v=aqz-KE-bpKQ"  # Big Buck Bunny, Blender Foundation
DEFAULT_QUEUE_URL = "https://www.youtube.com/watch?v=eRsGyueVLvQ"  # Sintel, Blender Foundation
PROC_ALLOW = {"uxplay", "brave", "brave-browser", "lxterminal", "vacuumtube", "mpv", "scrcpy"}
MEDIA_ALLOW = {"vacuumtube"}  # programs whose MPRIS session (Playing / Paused) a test may read (E13-S10)
PCTL = "PATH=$HOME/pitv/hub/.venv/bin:$PATH pitvctl"


def log(msg: str) -> None:
    print(f"[e2e {time.strftime('%H:%M:%S')}] {msg}", flush=True)


# ------------------------------------------------------------------ Pi over SSH


class Pi:
    def __init__(self, host: str) -> None:
        self.host = host

    def sh(self, cmd: str, timeout: float = 30, check: bool = True) -> str:
        r = subprocess.run(["ssh", "-o", "BatchMode=yes", self.host, cmd], capture_output=True, text=True, timeout=timeout)
        if check and r.returncode != 0:
            raise RuntimeError(f"ssh {self.host} {cmd!r} failed ({r.returncode}): {r.stderr.strip()[-400:]}")
        return r.stdout

    def pctl(self, args: str, timeout: float = 30, check: bool = True) -> str:
        return self.sh(f"{PCTL} {args}", timeout=timeout, check=check)

    def add_device(self, name: str) -> tuple[str, str]:
        out = self.pctl(f"devices add --name {shlex.quote(name)}")
        m = re.search(r"device (\S+) created", out)
        token = out.strip().splitlines()[-1].strip()
        if not m or not token:
            raise RuntimeError("could not parse `pitvctl devices add` output")
        return m.group(1), token

    def devices(self) -> list[dict[str, Any]]:
        data = json.loads(self.pctl("devices list --json"))
        return data["devices"] if isinstance(data, dict) else data

    def revoke(self, device_id: str) -> None:
        self.pctl(f"devices revoke {shlex.quote(device_id)}", check=False)

    def volume(self) -> dict[str, Any]:
        out = self.sh("wpctl get-volume @DEFAULT_AUDIO_SINK@", check=False).strip()  # "Volume: 0.17 [MUTED]"
        m = re.search(r"Volume:\s*([0-9.]+)", out)
        return {"percent": round(float(m.group(1)) * 100) if m else None, "muted": "MUTED" in out, "raw": out}

    def pairing_code(self) -> str | None:
        m = re.search(r"code (\d{6})", self.pctl("pair", check=False))
        return m.group(1) if m else None

    def proc(self, name: str) -> bool:
        # Only the bracketed regex ("[u]xplay") may appear in this command: the plain name would make pgrep -f match the
        # shell running it.
        pattern = shlex.quote(f"[{name[0]}]{name[1:]}")
        return self.sh(f"(pgrep -x {pattern} || pgrep -f {pattern}) >/dev/null && echo yes", check=False).strip() == "yes"

    def media_status(self, name: str) -> str:
        """The MPRIS PlaybackStatus of a program's media session on the Pi ("Playing", "Paused", "Stopped"), or "none" when it has none."""
        prog = shlex.quote(name)
        out = self.sh(
            "for n in $(busctl --user --no-legend list | awk -v p=" + prog + " '$1 ~ /^org.mpris.MediaPlayer2./ && $3 == p {print $1}'); do "
            "busctl --user get-property $n /org/mpris/MediaPlayer2 org.mpris.MediaPlayer2.Player PlaybackStatus; done",
            check=False,
        )
        return next((w.strip('"') for line in out.splitlines() for w in line.split()[1:2]), "none")

    def screenshot(self, out: Path) -> Path | None:
        cmd = (
            'export XDG_RUNTIME_DIR=/run/user/$(id -u); sock=$(ls "$XDG_RUNTIME_DIR"/wayland-* 2>/dev/null | grep -v lock | head -1);'
            ' WAYLAND_DISPLAY=$(basename "$sock") grim -'
        )
        r = subprocess.run(["ssh", "-o", "BatchMode=yes", self.host, cmd], capture_output=True, timeout=30)
        if r.returncode != 0 or not r.stdout:
            return None
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(r.stdout)
        return out


# ------------------------------------------------------------------ event store


class Events:
    """Everything the TV and the hub reported during the run, with a sequence number for "since" queries."""

    def __init__(self, path: Path) -> None:
        self.items: list[dict[str, Any]] = []
        self.cond = threading.Condition()
        self.file = path.open("a", encoding="utf-8")

    def add(self, ev: dict[str, Any]) -> None:
        with self.cond:
            ev = {**ev, "seq": len(self.items) + 1, "mac_t": round(time.time(), 3)}
            self.items.append(ev)
            self.file.write(json.dumps(ev, ensure_ascii=False) + "\n")
            self.file.flush()
            self.cond.notify_all()

    @property
    def cursor(self) -> int:
        with self.cond:
            return len(self.items)

    def since(self, seq: int, kind: str | None = None) -> list[dict[str, Any]]:
        with self.cond:
            return [e for e in self.items[seq:] if kind is None or e["kind"] == kind or e["kind"].startswith(kind + ".")]

    def wait(self, pred: Callable[[dict[str, Any]], bool], since: int, timeout: float) -> dict[str, Any] | None:
        deadline = time.monotonic() + timeout
        with self.cond:
            idx = since
            while True:
                while idx < len(self.items):
                    if pred(self.items[idx]):
                        return self.items[idx]
                    idx += 1
                left = deadline - time.monotonic()
                if left <= 0:
                    return None
                self.cond.wait(left)


def match(ev: dict[str, Any], filters: dict[str, str]) -> bool:
    for k, v in filters.items():
        if k == "kind":
            if ev["kind"] != v:
                return False
        elif k == "contains":
            if v not in str(ev.get("text", "")):
                return False
        elif k == "endswith":
            if not str(ev.get("text", "")).endswith(v):
                return False
        elif str(dotted(ev, k) if "." in k else ev.get(k)).lower() != v.lower():
            return False
    return True


# ------------------------------------------------------------------ probe + hub listeners


class Probe:
    def __init__(self, pi: Pi, events: Events, stderr_path: Path) -> None:
        self.pi, self.events = pi, events
        subprocess.run(["scp", "-q", str(ROOT / "tools/e2e/pi_probe.py"), f"{pi.host}:pitv/tools/e2e/pi_probe.py"], check=False)
        pi.sh("mkdir -p ~/pitv/tools/e2e && test -f ~/pitv/tools/e2e/pi_probe.py")
        self.stderr = stderr_path.open("w")
        self.proc = subprocess.Popen(
            ["ssh", "-o", "BatchMode=yes", pi.host, "/usr/bin/python3 -u ~/pitv/tools/e2e/pi_probe.py"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.stderr, text=True, bufsize=1,
        )
        self.lock = threading.Lock()
        threading.Thread(target=self._read, daemon=True).start()
        if not events.wait(lambda e: e["kind"] == "probe.ready", 0, 20):
            raise RuntimeError("the Pi probe did not start (see probe-stderr.log)")

    def _read(self) -> None:
        assert self.proc.stdout
        for line in self.proc.stdout:
            with contextlib.suppress(json.JSONDecodeError):
                self.events.add(json.loads(line))

    def send(self, cmd: dict[str, Any]) -> None:
        with self.lock:
            assert self.proc.stdin
            self.proc.stdin.write(json.dumps(cmd, ensure_ascii=False) + "\n")
            self.proc.stdin.flush()

    def open(self, caption: str) -> bool:
        seq = self.events.cursor
        self.send({"op": "open", "caption": caption})
        return self.events.wait(lambda e: e["kind"] in ("win.focus", "win.open") and e.get("active", True), seq, 8) is not None

    def stop(self) -> None:
        with contextlib.suppress(Exception):
            self.send({"op": "close"})
            self.send({"op": "quit"})
        with contextlib.suppress(Exception):
            self.proc.wait(5)
        if self.proc.poll() is None:
            self.proc.terminate()


class Hub:
    """The witness's own connection to the hub: state, commands, and events into the store."""

    def __init__(self, base: str, token: str, events: Events) -> None:
        self.base, self.token, self.events = base, token, events
        self.http = httpx.Client(base_url=base, headers={"Authorization": f"Bearer {token}"}, timeout=10)
        self.stop_flag = threading.Event()
        threading.Thread(target=self._listen, daemon=True).start()

    def state(self) -> dict[str, Any]:
        r = self.http.get("/api/v1/state")
        r.raise_for_status()
        return r.json()

    def cmd(self, cmd: str, args: dict[str, Any] | None = None, timeout: float = 30) -> dict[str, Any]:
        url = self.base.replace("http", "ws", 1) + "/api/v1/ws"
        with ws_connect(url, additional_headers={"Authorization": f"Bearer {self.token}"}, open_timeout=10) as ws:
            ws.recv(timeout=10)  # hello
            ws.send(json.dumps({"t": "cmd", "id": 1, "cmd": cmd, "args": args or {}}))
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                msg = json.loads(ws.recv(timeout=max(0.1, deadline - time.monotonic())))
                if msg.get("t") == "ack" and msg.get("id") == 1:
                    return msg
        raise TimeoutError(f"no ack for {cmd}")

    def alive(self) -> bool:
        try:
            return httpx.get(self.base + "/api/v1/info", timeout=2).status_code == 200
        except httpx.HTTPError:
            return False

    def _listen(self) -> None:
        url = self.base.replace("http", "ws", 1) + "/api/v1/ws"
        while not self.stop_flag.is_set():
            try:
                with ws_connect(url, additional_headers={"Authorization": f"Bearer {self.token}"}, open_timeout=5) as ws:
                    self.events.add({"kind": "hub.connected"})
                    last_ping = time.monotonic()
                    while not self.stop_flag.is_set():
                        if time.monotonic() - last_ping > 10:
                            ws.send(json.dumps({"t": "ping", "ts": int(time.time() * 1000)}))
                            last_ping = time.monotonic()
                        try:
                            msg = json.loads(ws.recv(timeout=1))
                        except TimeoutError:
                            continue
                        if msg.get("t") == "evt":
                            self.events.add({"kind": f"hub.{msg.get('evt')}", "data": msg.get("data")})
            except Exception as e:  # noqa: BLE001 - the hub restarts during the reconnect test
                self.events.add({"kind": "hub.disconnected", "error": type(e).__name__})
                self.stop_flag.wait(1)


def dotted(data: Any, path: str) -> Any:
    for part in path.split("."):
        if isinstance(data, dict):
            data = data.get(part)
        elif isinstance(data, list) and part.isdigit():
            data = data[int(part)] if int(part) < len(data) else None
        else:
            return None
    return data


def compare(value: Any, q: dict[str, str]) -> bool:
    if "equals" in q:
        return str(value).lower() == q["equals"].lower()
    if "ne" in q:
        return str(value).lower() != q["ne"].lower()
    if "gt" in q:
        return isinstance(value, (int, float)) and value > float(q["gt"])
    if "lt" in q:
        return isinstance(value, (int, float)) and value < float(q["lt"])
    if "contains" in q:
        return q["contains"].lower() in json.dumps(value, ensure_ascii=False).lower()
    if "in" in q:
        return str(value).lower() in q["in"].lower().split(",")
    if "len" in q:
        return isinstance(value, list) and len(value) == int(q["len"])
    return value is not None


# ------------------------------------------------------------------ the run


@dataclass
class Step:
    platform: str
    name: str
    status: str
    detail: str = ""
    t: float = field(default_factory=time.time)
    screenshot: str | None = None


@dataclass
class Run:
    args: argparse.Namespace
    pi: Pi
    dir: Path
    token: str = field(default_factory=lambda: secrets.token_urlsafe(24))
    devices: dict[str, tuple[str, str]] = field(default_factory=dict)  # role -> (device id, token)
    known_device_ids: set[str] = field(default_factory=set)
    steps: list[Step] = field(default_factory=list)
    results: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    snapshot: dict[str, Any] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    pi_addr: str = ""
    mac_addr: str = ""
    witness_url: str = ""
    events: Events | None = None
    probe: Probe | None = None
    hub: Hub | None = None
    started_playback: bool = False
    started: float = field(default_factory=time.time)
    # The input page Brave shows on the TV (/e2e/page): what its input holds, and its own token (not the bearer token,
    # because the URL lands in Brave's history).
    page_token: str = field(default_factory=lambda: secrets.token_urlsafe(12))
    page_value: str = ""
    page_video_pid: int | None = None  # the page-video test page's server on the Pi, while a test uses it
    confirm_action_added: bool = False  # this run wrote actions.yaml and removes it
    page_ready: bool = False
    page_seen: float = 0.0  # last time the page polled us
    page_clear: int = 0
    page_close: bool = False

    def shot(self, name: str) -> str | None:
        """TV screenshot into the run folder; returns its path relative to the report."""
        safe = re.sub(r"[^A-Za-z0-9_.-]+", "-", name)[:80]
        n = len(list((self.dir / "screens").glob("*.png"))) + 1
        path = self.pi.screenshot(self.dir / "screens" / f"{n:03d}-{safe}.png")
        return str(path.relative_to(self.dir)) if path else None


# A page with one focused input that reports its value back. Brave on the TV shows it, so a test can read what really
# arrived in a Chromium text field: the probe window is not Chromium, and Brave once swallowed the first key wtype sent.
INPUT_PAGE = """<!doctype html><meta charset=utf-8><title>Pi TV E2E input</title>
<input id=a autofocus autocomplete=off style="font-size:48px;width:90%">
<script>
const t = encodeURIComponent(new URLSearchParams(location.search).get('t'));
const a = document.getElementById('a');
let clear = 0;
const post = (path, body) => fetch(path + '?t=' + t, {method: 'POST', body: JSON.stringify(body)});
a.addEventListener('input', () => post('/e2e/value', {value: a.value}));
setInterval(async () => {
  const j = await (await fetch('/e2e/poll?t=' + t)).json();
  if (j.clear !== clear) { clear = j.clear; a.value = ''; post('/e2e/value', {value: ''}); }
  if (j.close) { window.close(); location.href = 'about:blank'; }
}, 400);
a.focus();
post('/e2e/value', {value: '', ready: true});
</script>"""


class Witness(BaseHTTPRequestHandler):
    run: Run  # set on the class before serving

    def log_message(self, *_a: Any) -> None:
        pass

    def _send(self, code: int, body: Any) -> None:
        data = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("content-type", "application/json; charset=utf-8")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _auth(self) -> bool:
        if self.headers.get("Authorization") == f"Bearer {self.run.token}":
            return True
        self._send(401, {"error": "unauthorized"})
        return False

    def _body(self) -> dict[str, Any]:
        n = int(self.headers.get("content-length") or 0)
        return json.loads(self.rfile.read(n) or b"{}") if n else {}

    def _page(self, method: str) -> bool:
        """The input page and its calls. They carry the page token, not the bearer token. True when handled."""
        u = urlparse(self.path)
        if not u.path.startswith("/e2e/"):
            return False
        r, q = self.run, {k: v[-1] for k, v in parse_qs(u.query).items()}
        if q.get("t") != r.page_token:
            self._send(401, {"error": "unauthorized"})
            return True
        if method == "GET" and u.path == "/e2e/page":
            data = INPUT_PAGE.encode()
            self.send_response(200)
            self.send_header("content-type", "text/html; charset=utf-8")
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        elif method == "GET" and u.path == "/e2e/poll":
            r.page_seen = time.monotonic()
            self._send(200, {"clear": r.page_clear, "close": r.page_close})
        elif method == "POST" and u.path == "/e2e/value":
            b = self._body()
            r.page_value = str(b.get("value", ""))
            r.page_ready = r.page_ready or bool(b.get("ready"))
            r.page_seen = time.monotonic()
            self._send(200, {"ok": True})
        else:
            self._send(404, {"error": "not found"})
        return True

    def do_GET(self) -> None:  # noqa: N802
        if self._page("GET"):
            return
        if not self._auth():
            return
        u = urlparse(self.path)
        q = {k: v[-1] for k, v in parse_qs(u.query).items()}
        try:
            self._get(u.path, q)
        except Exception as e:  # noqa: BLE001
            self._send(500, {"error": f"{type(e).__name__}: {e}"})

    def do_POST(self) -> None:  # noqa: N802
        if self._page("POST"):
            return
        if not self._auth():
            return
        try:
            self._post(urlparse(self.path).path, self._body())
        except Exception as e:  # noqa: BLE001
            self._send(500, {"error": f"{type(e).__name__}: {e}"})

    def _get(self, path: str, q: dict[str, str]) -> None:
        r, ev = self.run, self.run.events
        assert ev and r.hub
        if path == "/v1/hello":
            self._send(200, {"run": r.dir.name, "pi": r.pi_addr, "url": r.args.url, "queue_url": r.args.queue_url})
        elif path == "/v1/cursor":
            self._send(200, {"seq": ev.cursor})
        elif path == "/v1/events":
            self._send(200, {"events": ev.since(int(q.get("since", 0)), q.get("kind")), "seq": ev.cursor})
        elif path == "/v1/wait":
            since, timeout = int(q.pop("since", 0)), float(q.pop("timeout", 10))
            hit = ev.wait(lambda e: match(e, q), since, timeout)
            if hit:
                self._send(200, {"event": hit, "seq": ev.cursor})
            else:
                kind = q.get("kind", "").split(".")[0] or None
                self._send(408, {"error": "timeout", "wanted": q, "seen": ev.since(since, kind)[-25:]})
        elif path == "/v1/hub/state":
            self._send(200, r.hub.state())
        elif path == "/v1/hub/wait":
            p, timeout = q.pop("path"), float(q.pop("timeout", 15))
            deadline, value = time.monotonic() + timeout, None
            while time.monotonic() < deadline:
                value = dotted(r.hub.state(), p)
                if compare(value, q):
                    self._send(200, {"value": value})
                    return
                time.sleep(0.25)
            self._send(408, {"error": "timeout", "path": p, "wanted": q, "last": value})
        elif path == "/v1/pi/volume":
            self._send(200, r.pi.volume())
        elif path == "/v1/pi/pairing-code":
            deadline, code = time.monotonic() + float(q.get("timeout", 10)), None
            while time.monotonic() < deadline and not (code := r.pi.pairing_code()):
                time.sleep(0.5)
            self._send(200 if code else 408, {"code": code})
        elif path == "/v1/pi/devices":
            self._send(200, {"devices": r.pi.devices()})
        elif path == "/v1/pi/browser-input":
            want, timeout = q.get("expect"), float(q.get("timeout", 10))
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline and want is not None and r.page_value != want:
                time.sleep(0.1)
            self._send(200 if want is None or r.page_value == want else 408, {"value": r.page_value, "expected": want})
        elif path == "/v1/pi/page-video":
            self._send(200, page_video_status(r))
        elif path == "/v1/pi/media":
            name = q.get("name", "")
            if name not in MEDIA_ALLOW:
                self._send(400, {"error": "not allowed"})
            else:
                self._send(200, {"status": r.pi.media_status(name)})
        elif path == "/v1/pi/proc":
            name = q.get("name", "")
            if name not in PROC_ALLOW:
                self._send(400, {"error": "not allowed"})
            else:
                self._send(200, {"running": r.pi.proc(name)})
        else:
            self._send(404, {"error": "not found"})

    def _post(self, path: str, b: dict[str, Any]) -> None:
        r = self.run
        assert r.hub and r.probe and r.events
        if path == "/v1/step":
            step = Step(str(b.get("platform", "?")), str(b.get("name", "?")), str(b.get("status", "info")), str(b.get("detail", "")))
            if b.get("screenshot") or step.status == "fail":
                step.screenshot = r.shot(f"{step.platform}-{step.name}")
            r.steps.append(step)
            if step.status in ("start", "fail") and r.probe:
                r.probe.send({"op": "caption", "text": f"{step.platform}: {step.name}"})
            log(f"  {step.platform:7} {step.status:5} {step.name} {step.detail}".rstrip())
            self._send(200, {"ok": True, "screenshot": step.screenshot})
        elif path == "/v1/probe":
            op = b.get("op")
            if op == "open":
                self._send(200, {"focused": r.probe.open(str(b.get("caption", "")))})
            else:
                r.probe.send(b)
                self._send(200, {"ok": True})
        elif path == "/v1/screenshot":
            self._send(200, {"path": r.shot(str(b.get("name", "shot")))})
        elif path == "/v1/hub/cmd":
            ack = r.hub.cmd(str(b["cmd"]), b.get("args") or {})
            if b["cmd"] == "play":
                r.started_playback = True
            self._send(200, ack)
        elif path == "/v1/pi/restart-hub":
            t0 = time.monotonic()
            r.pi.sh("systemctl --user restart pitv-hub", timeout=60)
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline and not r.hub.alive():
                time.sleep(0.25)
            self._send(200, {"up": r.hub.alive(), "seconds": round(time.monotonic() - t0, 2)})
        elif path == "/v1/pi/revoke":
            role = str(b.get("role"))
            if role not in r.devices:
                self._send(400, {"error": "only the run's own test devices can be revoked"})
            else:
                r.pi.revoke(r.devices[role][0])
                self._send(200, {"ok": True})
        elif path == "/v1/pi/browser-input/open":
            self._send(200, {"ready": open_input_page(r)})
        elif path == "/v1/pi/browser-input/clear":
            r.page_clear += 1
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline and r.page_value:
                time.sleep(0.1)
            self._send(200, {"cleared": not r.page_value})
        elif path == "/v1/pi/browser-input/close":
            self._send(200, {"closed": close_input_page(r)})
        elif path == "/v1/pi/page-video/open":
            self._send(200, {"ready": open_page_video(r)})
        elif path == "/v1/pi/page-video/close":
            close_page_video(r)
            self._send(200, {"closed": True})
        elif path == "/v1/played":  # a test started playback through the app: teardown must stop it
            r.started_playback = True
            self._send(200, {"ok": True})
        else:
            self._send(404, {"error": "not found"})


def open_input_page(run: Run) -> bool:
    """Show the input page in Brave on the TV, in front, with the input focused; True once the page has reported in."""
    assert run.hub
    run.page_ready, run.page_value, run.page_close = False, "", False
    run.hub.cmd("launch", {"app": "browser"})
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline and not run.pi.proc("brave"):
        time.sleep(0.5)
    url = f"{run.witness_url}/e2e/page?t={run.page_token}"
    run.pi.sh(
        'export XDG_RUNTIME_DIR=/run/user/$(id -u); sock=$(ls "$XDG_RUNTIME_DIR"/wayland-* | grep -v lock | head -1);'
        f' WAYLAND_DISPLAY=$(basename "$sock") setsid nohup brave-browser --ozone-platform=wayland --password-store=basic {shlex.quote(url)}'
        " >/dev/null 2>&1 </dev/null &",
        check=False,
    )
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline and not run.page_ready:
        time.sleep(0.25)
    if run.page_ready:
        run.hub.cmd("launch", {"app": "browser"})  # focus it again: the new tab may have opened behind
        time.sleep(1)
    return run.page_ready


def close_input_page(run: Run) -> bool:
    """Ask the page to close its own tab (a tab opened from the command line may); True once it stopped polling."""
    if not run.page_ready:
        return True
    run.page_close = True
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if time.monotonic() - run.page_seen > 2:
            run.page_ready = False
            return True
        time.sleep(0.25)
    return False


def page_video_status(run: Run) -> dict[str, Any]:
    return json.loads(run.pi.pctl("page status --json"))


def open_page_video(run: Run) -> bool:
    """Serve the test page on the Pi and open it in Brave on the TV; True once its video plays (muted) and the hub sees it."""
    assert run.hub
    if run.page_video_pid is None:
        out = run.pi.sh(
            "cd pitv && mkdir -p tmp/page-video && "
            "{ setsid nohup tools/page-video/serve.sh >tmp/page-video/serve.log 2>&1 </dev/null & echo $!; }"
        )
        run.page_video_pid = int(out.strip())
    # the first run makes the clip with ffmpeg
    run.pi.sh("for i in $(seq 1 90); do curl -fsS -o /dev/null http://127.0.0.1:8781/ && exit 0; sleep 1; done; exit 1", timeout=100)
    run.hub.cmd("play", {"url": "http://127.0.0.1:8781/?autoplay", "mode": "browser", "source": "e2e"})
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        video = page_video_status(run).get("video") or {}
        if video.get("adapter") == "pitv-test" and video.get("status") == "playing":
            return True
        time.sleep(0.5)
    return False


def test_tab_in_front(run: Run) -> bool:
    """Whether the tab in front is the test page, by what its frames hold: it counts also when its video never played."""
    try:
        frames = json.loads(run.pi.pctl("page dump")).get("frames") or []
    except (RuntimeError, ValueError):  # Brave or the extension is gone
        return False
    return any(f.get("adapter") == "pitv-test" for f in frames)


def close_page_video(run: Run) -> None:
    """Close the test tab and the browser the test opened, and stop the server it started."""
    if run.page_video_pid is None:
        return
    assert run.hub
    if test_tab_in_front(run):
        run.hub.cmd("key", {"combo": "ctrl+w"})  # or Brave would restore the tab next time
        time.sleep(1)
    if not run.snapshot.get("brave") and run.pi.proc("brave"):
        run.hub.cmd("close_app", {"app": "browser"})
    run.pi.sh(f"kill {run.page_video_pid}", check=False)
    run.page_video_pid = None


# ------------------------------------------------------------------ setup / teardown


def lan_addresses(pi_ips: list[str]) -> tuple[str, str]:
    """(Pi address the phones use, Mac address the phones reach the witness on): the pair on the same subnet."""
    for ip in pi_ips:
        if ":" in ip:
            continue
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect((ip, 9))
            mine = s.getsockname()[0]
        finally:
            s.close()
        if mine.rsplit(".", 1)[0] == ip.rsplit(".", 1)[0]:
            return ip, mine
    raise RuntimeError(f"the Mac is not on the same subnet as the Pi ({pi_ips})")


def preflight(run: Run) -> dict[str, Any]:
    pi = run.pi
    log("preflight: SSH, hub, phones")
    pi.sh("true", timeout=15)
    if pi.sh("systemctl --user is-active pitv-hub", check=False).strip() != "active":
        raise RuntimeError("pitv-hub is not active on the Pi")
    status = json.loads(pi.pctl("status --json"))
    pb = status["state"]["playback"]["status"]
    if pb in ("playing", "loading", "paused") and not run.args.force:
        raise RuntimeError(f"the TV is busy (playback {pb}); finish watching or pass --force")
    run.pi_addr, run.mac_addr = lan_addresses(run.args.pi_addr and [run.args.pi_addr] or status["system"]["ips"])
    return status


def snapshot(run: Run, status: dict[str, Any]) -> None:
    st = status["state"]
    run.snapshot = {
        "volume": st["volume"]["level"],
        "muted": st["volume"]["muted"],
        "airplay": st["mirroring"]["airplay"]["enabled"],
        "foreground": st["foreground"]["app"],
        "brave": run.pi.proc("brave"),
    }
    run.known_device_ids = {d["id"] for d in run.pi.devices()}
    log(f"snapshot: {run.snapshot}")


CONFIRM_ACTIONS = """# written by tools/test-e2e.sh for one run, and removed after it
actions:
  - {id: update-ytdlp, title: Update yt-dlp, icon: sync, command: [pitvctl, ytdlp-update], output: toast, timeout_s: 120}
  - {id: terminal, title: Terminal on TV, icon: terminal, command: [lxterminal]}
  - {id: e2e-confirm, title: E2E confirm, icon: bolt, command: ["true"], confirm: true}
"""


def add_confirm_action(run: Run) -> None:
    """A harmless action that asks first, for the confirm test. An actions.yaml of the owner's own is left alone (the test skips)."""
    if run.pi.sh("test -e ~/.config/pitv/actions.yaml && echo yes || echo no").strip() == "yes":
        run.notes.append("the Pi has its own actions.yaml: the confirm-action test is skipped")
        return
    run.pi.sh(f"printf %s {shlex.quote(CONFIRM_ACTIONS)} > ~/.config/pitv/actions.yaml")
    run.confirm_action_added = True
    run.pi.pctl("reload")


def remove_confirm_action(run: Run) -> None:
    if run.confirm_action_added:
        run.pi.sh("rm ~/.config/pitv/actions.yaml")
        run.pi.pctl("reload")
        run.confirm_action_added = False


def teardown(run: Run) -> None:
    log("teardown: putting the Pi and the phones back")
    hub = run.hub
    if run.probe:
        run.probe.stop()
    try:
        remove_confirm_action(run)
    except Exception as e:  # noqa: BLE001
        run.notes.append(f"teardown remove the confirm action failed: {e}")
    if hub:
        for what, fn in (
            ("close the input page", lambda: run.page_ready and close_input_page(run)),
            ("stop playback", lambda: run.started_playback and hub.cmd("playback", {"op": "stop"})),
            ("clear queue", lambda: run.started_playback and hub.cmd("queue", {"op": "clear"})),
            ("volume", lambda: hub.cmd("volume", {"op": "set", "value": run.snapshot["volume"]})),
            ("mute", lambda: hub.cmd("volume", {"op": "mute" if run.snapshot["muted"] else "unmute"})),
            ("close the page-video test page", lambda: close_page_video(run)),
            ("close browser", lambda: not run.snapshot.get("brave") and run.pi.proc("brave") and hub.cmd("close_app", {"app": "browser"})),
            ("airplay", lambda: hub.cmd("mirror", {"op": "airplay_enable" if run.snapshot["airplay"] else "airplay_disable"})),
            ("home", lambda: hub.cmd("nav", {"to": "home"})),
        ):
            try:
                fn()
            except Exception as e:  # noqa: BLE001
                run.notes.append(f"teardown {what} failed: {e}")
        hub.stop_flag.set()
    for role, (device_id, _tok) in run.devices.items():
        try:
            run.pi.revoke(device_id)
        except Exception as e:  # noqa: BLE001
            run.notes.append(f"revoke {role} failed: {e}")
    try:
        for d in run.pi.devices():
            if d["id"] not in run.known_device_ids and d["id"] not in {v[0] for v in run.devices.values()}:
                if d.get("platform") in ("ios", "android"):
                    run.pi.revoke(d["id"])
                    run.notes.append(f"revoked device {d['name']!r} created by the pairing test")
    except Exception as e:  # noqa: BLE001
        run.notes.append(f"pairing cleanup failed: {e}")
    if run.args.ios_ran:
        restore_ios(run)
    if run.args.android_ran or getattr(run.args, "stay_on", None) is not None or getattr(run.args, "screen_timeout", None):
        restore_android(run)


# ------------------------------------------------------------------ iOS


def ios_device(want: str | None) -> tuple[str, str]:
    """(xcodebuild UDID, CoreDevice identifier) of the iPhone, from `devicectl list devices`."""
    out = ROOT / "tmp" / "devicectl.json"
    subprocess.run(["xcrun", "devicectl", "list", "devices", "-j", str(out)], capture_output=True, timeout=60, check=True)
    devices = json.loads(out.read_text())["result"]["devices"]
    out.unlink()
    for d in devices:
        hw, name = d.get("hardwareProperties", {}), d.get("deviceProperties", {}).get("name", "")
        ids = (name, hw.get("udid"), d.get("identifier"))
        if (want and want in ids) or (not want and hw.get("deviceType") == "iPhone"):
            return hw["udid"], d["identifier"]
    raise RuntimeError("no iPhone found (xcrun devicectl list devices); pass --ios-device")


def ios_bundle_id() -> str:
    out = subprocess.run(
        ["xcodebuild", "-project", "ios/PiTV.xcodeproj", "-scheme", "PiTV", "-showBuildSettings", "-destination", "generic/platform=iOS"],
        cwd=ROOT, capture_output=True, text=True, timeout=120,
    ).stdout
    m = re.search(r"^\s*PRODUCT_BUNDLE_IDENTIFIER = (\S+)$", out, re.M)
    return m.group(1) if m else ""


def ios_locked(core: str) -> bool:
    out = subprocess.run(["xcrun", "devicectl", "device", "info", "lockState", "--device", core],
                         capture_output=True, text=True, timeout=60).stdout
    return "passcodeRequired: true" in out


def wait_until(what: str, ready: Callable[[], bool], seconds: int = 180) -> bool:
    """Waits for the owner to do something on a phone, nagging every 15 s."""
    deadline, last = time.monotonic() + seconds, 0.0
    while time.monotonic() < deadline:
        if ready():
            return True
        if time.monotonic() - last > 15:
            log(f"waiting: {what}")
            last = time.monotonic()
        time.sleep(2)
    return ready()


def run_ios(run: Run) -> None:
    udid, core = ios_device(run.args.ios_device)
    run.args.ios_core = core
    unlock = "unlock the iPhone and keep it unlocked (Settings → Display & Brightness → Auto-Lock → Never during the run)"
    if not wait_until(unlock, lambda: not ios_locked(core)):
        run.results["iOS"] = [{"name": "(device)", "status": "failed", "detail": "the iPhone stayed locked: " + unlock}]
        return
    log(f"iOS: building and testing on the iPhone ({udid[:8]}…)")
    subprocess.run(["xcodegen", "generate"], cwd=ROOT / "ios", check=True, capture_output=True)
    dev_id, token = run.pi.add_device(f"E2E iPhone {run.dir.name}")
    run.devices["ios"] = (dev_id, token)
    only = [f"-only-testing:PiTVUITests/RealPiE2ETests{('/' + t) if t else ''}" for t in (run.args.only or [""])]
    env = {
        **os.environ,
        "TEST_RUNNER_PITV_E2E_WITNESS": run.witness_url,
        "TEST_RUNNER_PITV_E2E_TOKEN": run.token,
        "TEST_RUNNER_PITV_E2E_PAIRING": "1" if run.args.pairing else "",
        "TEST_RUNNER_PITV_UI_HOST": f"{run.pi_addr}:8765",
        "TEST_RUNNER_PITV_UI_TOKEN": token,
    }
    result = run.dir / "ios.xcresult"
    cmd = [
        "xcodebuild", "test", "-project", "PiTV.xcodeproj", "-scheme", "PiTV", "-destination", f"id={udid}",
        "-derivedDataPath", str(ROOT / "tmp/ios-dd-device"), "-allowProvisioningUpdates", "-resultBundlePath", str(result), *only,
    ]
    run.args.ios_ran = True
    with (run.dir / "ios-xcodebuild.log").open("w") as f:
        p = subprocess.Popen(cmd, cwd=ROOT / "ios", env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        assert p.stdout
        cases: list[dict[str, Any]] = []
        for line in p.stdout:
            f.write(line)
            m = re.search(r"Test [Cc]ase '-\[\S+ (\S+)\]' (passed|failed|skipped) \(([\d.]+) seconds\)", line)
            if m:
                cases.append({"name": m.group(1), "status": m.group(2), "seconds": float(m.group(3))})
                log(f"iOS {m.group(2):7} {m.group(1)} ({m.group(3)} s)")
            elif "error:" in line and "RealPiE2ETests" in line:
                cases.append({"name": "(assertion)", "status": "detail", "detail": line.strip()[-300:]})
            elif "** TEST" in line or "xcodebuild: error" in line or "Testing failed" in line:
                log("iOS " + line.strip())
        p.wait()
    if not any(c["status"] in ("passed", "failed") for c in cases):
        cases.append({"name": "(build or launch)", "status": "failed", "detail": "no test ran; see ios-xcodebuild.log"})
    run.results["iOS"] = classify(cases)


def restore_ios(run: Run) -> None:
    core = getattr(run.args, "ios_core", "")
    bundle = ios_bundle_id()
    if not core or not bundle:
        run.notes.append("iOS: could not relaunch the app to restore its preferences; they come back on the next normal launch")
        return
    r = subprocess.run(
        ["xcrun", "devicectl", "device", "process", "launch", "--device", core, "--terminate-existing", bundle],
        capture_output=True, text=True, timeout=60,
    )
    run.notes.append("iOS: app relaunched normally, its own preferences restored" if r.returncode == 0
                     else "iOS: relaunch failed (phone locked?); preferences come back on the next normal launch")


# ------------------------------------------------------------------ Android


def adb(serial: str, *args: str, timeout: float = 120) -> subprocess.CompletedProcess[str]:
    return subprocess.run([ADB, "-s", serial, *args], capture_output=True, text=True, timeout=timeout)


def android_serial(want: str | None) -> str:
    out = subprocess.run([ADB, "devices"], capture_output=True, text=True, timeout=30).stdout
    serials = [ln.split()[0] for ln in out.splitlines()[1:] if ln.strip().endswith("device")]
    phones = [s for s in serials if not s.startswith("emulator-")]
    if want:
        if want not in serials:
            raise RuntimeError(f"Android device {want} not attached")
        return want
    if len(phones) != 1:
        raise RuntimeError(f"pass --android-serial (phones attached: {phones})")
    return phones[0]


SCREEN_TIMEOUT_MS = 30 * 60 * 1000  # screen-off timeout while the Android suite runs
MIUI_BACKGROUND_START_OP = "10021"  # MIUI's "start in background" appop: its default stops instrumentation opening the app


def miui_appop(serial: str, pkg: str) -> str | None:
    """The MIUI background-start setting for pkg (allow / ignore / ...), or None when this phone has no such op."""
    out = adb(serial, "shell", "appops", "get", pkg, MIUI_BACKGROUND_START_OP).stdout
    m = re.search(rf"MIUIOP\({MIUI_BACKGROUND_START_OP}\):\s*(\w+)", out)
    return m.group(1) if m else None


def watch_miui_appop(run: Run, serial: str, stop: threading.Event) -> None:
    """Keep MIUI's background-start permission on allow while the tests run, and say so when it had flipped back.

    Found 2026-12-18: the setting read "allow" when the run started and "ignore" seconds later, and the first test then hung
    for good (logcat: "MIUILOG- Permission Denied Activity") with the app never coming to the front.
    """
    pkg = run.args.android_pkg
    while not stop.wait(2):
        try:
            if miui_appop(serial, pkg) not in (None, "allow"):
                adb(serial, "shell", "appops", "set", pkg, MIUI_BACKGROUND_START_OP, "allow")
                run.notes.append(f"Android: MIUI reset the background-start permission at {time.strftime('%H:%M:%S')}; allowed it again")
                log("Android: MIUI reset the background-start permission; allowed it again")
        except Exception:  # noqa: BLE001, S110
            pass


def android_env() -> dict[str, str]:
    env = dict(os.environ)
    jbr = Path("/Applications/Android Studio.app/Contents/jbr/Contents/Home")
    if "JAVA_HOME" not in env and jbr.exists():
        env["JAVA_HOME"] = str(jbr)
    env.setdefault("ANDROID_HOME", str(Path.home() / "Library/Android/sdk"))
    return env


def run_android(run: Run) -> None:
    serial = android_serial(run.args.android_serial)
    run.args.serial = serial
    def unlocked() -> bool:
        awake = "mWakefulness=Awake" in adb(serial, "shell", "dumpsys", "power").stdout
        return awake and "isKeyguardShowing=false" in adb(serial, "shell", "dumpsys", "window").stdout

    if not wait_until("wake and unlock the Android phone", unlocked):
        run.results["Android"] = [{"name": "(device)", "status": "failed", "detail": "the Android phone stayed locked"}]
        return
    # Keep the screen on while it is plugged in, for the length of the run; teardown puts the setting back.
    run.args.stay_on = adb(serial, "shell", "settings", "get", "global", "stay_on_while_plugged_in").stdout.strip() or "0"
    adb(serial, "shell", "svc", "power", "stayon", "true")  # any power source: some phones report USB as AC
    # "Stay on" only works while the phone reports being powered, and over some USB links it does not. The Compose tests
    # click inside the app, which is not user activity, so the screen then went off after the phone's own timeout (10 min)
    # and the phone locked mid-run. A long timeout for the run covers that; teardown puts the owner's value back.
    run.args.screen_timeout = adb(serial, "shell", "settings", "get", "system", "screen_off_timeout").stdout.strip() or None
    adb(serial, "shell", "settings", "put", "system", "screen_off_timeout", str(SCREEN_TIMEOUT_MS))
    if adb(serial, "shell", "getprop", "ro.miui.ui.version.name").stdout.strip():
        log("Xiaomi phone: tap Install on each 'Install via USB' prompt on the phone (two APKs)")
    log(f"Android: installing debug + test APKs on {serial} (installDebug keeps the app's data)")
    env = {**android_env(), "ANDROID_SERIAL": serial}
    gradle = ["./gradlew", "-q", ":app:installDebug", ":app:installDebugAndroidTest"]
    b = subprocess.run(gradle, cwd=ROOT / "android", env=env, capture_output=True, text=True, timeout=900)
    (run.dir / "android-gradle.log").write_text(b.stdout + b.stderr)
    if b.returncode != 0:
        out = b.stdout + b.stderr
        hint = ""
        if "INCOMPATIBLE" in out:
            hint = " (the phone has a differently signed Pi TV: install it from this Mac first)"
        elif "USER_RESTRICTED" in out:
            hint = " (the phone refused the USB install: on Xiaomi tap Install on the prompt, or Developer options → Install via USB)"
        run.results["Android"] = [{"name": "(install)", "status": "failed", "detail": "gradle install failed" + hint}]
        return
    inst = adb(serial, "shell", "pm", "list", "instrumentation").stdout
    m = re.search(r"instrumentation:(\S+)/androidx\.test\.runner\.AndroidJUnitRunner \(target=(\S+)\)", inst)
    if not m:
        run.results["Android"] = [{"name": "(install)", "status": "failed", "detail": "test APK not found on the phone"}]
        return
    test_pkg, run.args.android_pkg = m.group(1), m.group(2)
    # Xiaomi (MIUI) refuses to let instrumentation open the app (logcat: "MIUILOG- Permission Denied Activity") and the first
    # test then hangs forever. Allow it; installing resets it, so this has to come after the install. It stays allowed
    # afterwards (dev phone).
    if adb(serial, "shell", "getprop", "ro.miui.ui.version.name").stdout.strip():
        original = miui_appop(serial, run.args.android_pkg)
        if original is None:
            run.notes.append("Android: Xiaomi phone without MIUI appop 10021; if the first test hangs, allow background starts for Pi TV")
        else:
            run.args.miui_appop = original
            run.args.miui_appop_seen = True
            if original != "allow":
                adb(serial, "shell", "appops", "set", run.args.android_pkg, MIUI_BACKGROUND_START_OP, "allow")
            if miui_appop(serial, run.args.android_pkg) != "allow":
                run.results["Android"] = [{"name": "(device)", "status": "failed",
                                           "detail": "could not allow background starts for Pi TV on this Xiaomi phone (Developer options → Disable permission monitoring?)"}]
                return
            log(f"Android: Xiaomi background-start permission allowed (was {original!r}; it is left allowed on this dev phone)")
    dev_id, token = run.pi.add_device(f"E2E Android {run.dir.name}")
    run.devices["android"] = (dev_id, token)
    run.args.android_ran = True
    cls = "tv.pitv.app.e2e.RealPiE2ETest"
    targets = ",".join(f"{cls}#{t}" for t in run.args.only) if run.args.only else cls
    extra = {
        "pitvHost": f"{run.pi_addr}:8765", "pitvToken": token, "pitvWitness": run.witness_url,
        "pitvWitnessToken": run.token, "pitvPairing": "1" if run.args.pairing else "0",
    }
    cmd = ["shell", "am", "instrument", "-w", "-r", "-e", "class", targets]
    for k, v in extra.items():
        cmd += ["-e", k, v]
    cmd.append(f"{test_pkg}/androidx.test.runner.AndroidJUnitRunner")
    log("Android: running RealPiE2ETest on the phone (keep it unlocked)")
    cases: list[dict[str, Any]] = []
    cur: dict[str, str] = {}
    key = ""
    stop_watch = threading.Event()
    if run.args.miui_appop_seen:
        threading.Thread(target=watch_miui_appop, args=(run, serial, stop_watch), daemon=True).start()
    with (run.dir / "android-instrument.log").open("w") as f:
        p = subprocess.Popen([ADB, "-s", serial, *cmd], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        assert p.stdout
        t0 = time.monotonic()
        for line in p.stdout:
            f.write(line)
            if line.startswith("INSTRUMENTATION_STATUS: "):
                key, _, v = line[len("INSTRUMENTATION_STATUS: "):].partition("=")
                cur[key] = v
            elif line.startswith("INSTRUMENTATION_STATUS_CODE: "):
                code = int(line.split(":")[1])
                name = cur.get("test", "?").strip()
                if code == 1:
                    t0 = time.monotonic()
                else:
                    status = {0: "passed", -1: "failed", -2: "failed", -3: "skipped", -4: "skipped"}.get(code, str(code))
                    stack = cur.get("stack", "").strip()
                    detail = stack.splitlines()[0][:300] if stack and code != 0 else ""
                    secs = round(time.monotonic() - t0, 1)
                    cases.append({"name": name, "status": status, "seconds": secs, "detail": detail})
                    log(f"Android {status:7} {name} ({secs} s) {detail}")
                cur, key = {}, ""
            elif key and not line.startswith("INSTRUMENTATION_"):
                cur[key] = cur.get(key, "") + line  # multi-line values (stack traces)
        p.wait()
    stop_watch.set()
    if not cases:
        cases.append({"name": "(instrumentation)", "status": "failed", "detail": "no test ran; see android-instrument.log"})
    run.results["Android"] = classify(cases)


def run_android_emulator(run: Run) -> None:
    """The same suite on the headless Gradle-managed emulator (atd36): for working on the tests without a phone."""
    import xml.etree.ElementTree as ET  # noqa: PLC0415

    dev_id, token = run.pi.add_device(f"E2E Android emulator {run.dir.name}")
    run.devices["android"] = (dev_id, token)
    cls = "tv.pitv.app.e2e.RealPiE2ETest"
    extra = {
        "class": ",".join(f"{cls}#{t}" for t in run.args.only) if run.args.only else cls,
        "pitvHost": f"{run.pi_addr}:8765", "pitvToken": token, "pitvWitness": run.witness_url,
        "pitvWitnessToken": run.token, "pitvPairing": "1" if run.args.pairing else "0",
    }
    props = [f"-Pandroid.testInstrumentationRunnerArguments.{k}={v}" for k, v in extra.items()]
    results = ROOT / "android/app/build/outputs/androidTest-results/managedDevice/debug/atd36"
    for old in results.glob("TEST-*.xml"):
        old.unlink()
    log("Android emulator: booting atd36 and running RealPiE2ETest (a few minutes)")
    b = subprocess.run(["./gradlew", ":app:atd36DebugAndroidTest", *props], cwd=ROOT / "android", env=android_env(),
                       capture_output=True, text=True, timeout=3600)
    (run.dir / "android-emulator-gradle.log").write_text(b.stdout + b.stderr)
    cases: list[dict[str, Any]] = []
    for xml in results.glob("TEST-*.xml"):
        for tc in ET.parse(xml).getroot().iter("testcase"):
            failure = tc.find("failure")
            status = "failed" if failure is not None else "skipped" if tc.find("skipped") is not None else "passed"
            detail = (failure.text or "").strip().splitlines()[0][:300] if failure is not None else ""
            cases.append({"name": tc.get("name", "?"), "status": status, "seconds": tc.get("time"), "detail": detail})
            log(f"Android emulator {status:7} {tc.get('name')} {detail}")
    if not cases:
        cases.append({"name": "(gradle)", "status": "failed", "detail": "no results; see android-emulator-gradle.log"})
    run.results["Android emulator"] = classify(cases)


def restore_android(run: Run) -> None:
    serial, pkg = getattr(run.args, "serial", ""), getattr(run.args, "android_pkg", "")
    # Every check below reads adb output, and a lost phone gives empty output, which would look like success.
    if serial and adb(serial, "get-state", timeout=15).stdout.strip() != "device":
        run.notes.append(
            "Android: WARNING the phone dropped off adb, so nothing on it was put back. The test process may still run there "
            "with the app's preferences set aside. Reboot the phone, then open Pi TV once (that restores its pairing)"
        )
        return
    if serial and getattr(run.args, "stay_on", None) is not None:
        adb(serial, "shell", "settings", "put", "global", "stay_on_while_plugged_in", run.args.stay_on)
    if serial and getattr(run.args, "screen_timeout", None):
        adb(serial, "shell", "settings", "put", "system", "screen_off_timeout", run.args.screen_timeout)
    if not serial or not pkg:
        return
    # The Xiaomi background-start permission stays "allow": this is the owner's dev phone for running tests.
    adb(serial, "shell", "am", "start", "-W", "-n", f"{pkg}/tv.pitv.app.MainActivity")
    time.sleep(2)
    left = adb(serial, "shell", "run-as", pkg, "ls", "shared_prefs").stdout
    prefs = adb(serial, "shell", "run-as", pkg, "cat", "shared_prefs/pitv.xml").stdout
    backup = adb(serial, "shell", "run-as", pkg, "cat", "shared_prefs/pitv.uitest-backup.xml").stdout
    backup_left = "pitv.uitest-backup.xml" in left and "uitest.saved" in backup
    if backup_left or "uitest-hub" in prefs:
        run.notes.append("Android: WARNING the app's preferences were not restored; open the app once and check it is paired")
    else:
        run.notes.append("Android: app relaunched normally, its pairing and preferences are back")
    adb(serial, "shell", "input", "keyevent", "KEYCODE_HOME")


# ------------------------------------------------------------------ report


def classify(cases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Tests named after a known bug (docs/known-bugs.md) are expected to fail; one that passes means the bug is gone."""
    for c in cases:
        if "knownbug" in c["name"].lower():
            if c["status"] == "failed":
                c["status"], c["detail"] = "known bug", "expected until fixed (docs/known-bugs.md): " + str(c.get("detail", ""))
            elif c["status"] == "passed":
                c["detail"] = "the known bug no longer shows: delete its entry and rename the test"
    return cases


def git_head() -> str:
    return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def write_report(run: Run) -> Path:
    lines = [f"# Pi TV end-to-end run {run.dir.name}", "",
             f"- Date: {time.strftime('%Y-%m-%d %H:%M', time.localtime(run.started))}, {round(time.time() - run.started)} s",
             f"- Commit: {git_head()}",
             f"- Video: {run.args.url}", ""]
    total = {"passed": 0, "failed": 0, "skipped": 0, "known bug": 0}
    for platform, cases in run.results.items():
        lines += [f"## {platform}", "", "| Test | Result | Time | Detail |", "|---|---|---|---|"]
        for c in cases:
            if c["status"] in total:
                total[c["status"]] += 1
            detail = str(c.get("detail", "")).replace("|", "\\|")
            lines.append(f"| {c['name']} | {c['status']} | {c.get('seconds', '')} | {detail} |")
        lines.append("")
    if run.steps:
        lines += ["## Steps reported by the tests", "", "| Time | Platform | Step | Result | Detail | Screenshot |"]
        lines.append("|---|---|---|---|---|---|")
        for s in run.steps:
            if s.status == "start":
                continue
            shot = f"[png]({s.screenshot})" if s.screenshot else ""
            when = time.strftime("%H:%M:%S", time.localtime(s.t))
            lines.append(f"| {when} | {s.platform} | {s.name} | {s.status} | {s.detail.replace('|', '/')} | {shot} |")
        lines.append("")
    if run.notes:
        lines += ["## Notes", "", *[f"- {n}" for n in run.notes], ""]
    lines.insert(5, f"- **Result: {'PASS' if total['failed'] == 0 and sum(total.values()) else 'FAIL'}** "
                    f"({total['passed']} passed, {total['failed']} failed, {total['skipped']} skipped, {total['known bug']} known bugs)")
    path = run.dir / "report.md"
    path.write_text("\n".join(lines) + "\n")
    with contextlib.suppress(Exception):
        since = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(run.started - 5))
        journal = f"journalctl --user -u pitv-hub --since {shlex.quote(since)} --no-pager -o cat"
        (run.dir / "hub.log").write_text(run.pi.sh(journal, timeout=60))
    return path


# ------------------------------------------------------------------ main


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pi", default=os.environ.get("PITV_HOST", "pitv"), help="SSH host of the Pi (default pitv)")
    ap.add_argument("--pi-addr", help="Pi address the phones use (default: the hub's address on the Mac's subnet)")
    ap.add_argument("--ios", action="store_true", help="run the iPhone suite")
    ap.add_argument("--android", action="store_true", help="run the Android suite")
    ap.add_argument("--android-emulator", action="store_true", help="run the Android suite on the managed emulator atd36 (no phone)")
    ap.add_argument("--ios-device", help="iPhone name or UDID (default: the only iPhone)")
    ap.add_argument("--android-serial", help="adb serial (default: the only phone attached)")
    ap.add_argument("--only", action="append", help="run one test method (repeatable), e.g. test03_DPad / t03_dpad")
    ap.add_argument("--pairing", action="store_true", help="also run the real discovery + pairing test (creates and then revokes a device)")
    ap.add_argument("--force", action="store_true", help="run even if the TV is playing something")
    ap.add_argument("--url", default=os.environ.get("PITV_E2E_URL", DEFAULT_URL), help="video to hand off")
    ap.add_argument("--queue-url", default=os.environ.get("PITV_E2E_QUEUE_URL", DEFAULT_QUEUE_URL))
    ap.add_argument("--witness-only", action="store_true", help="start the witness and wait (for writing tests); Ctrl-C ends")
    ap.add_argument("--guided", action="store_true", help="walk through the manual checks (share sheet, lock screen, ...)")
    args = ap.parse_args()
    if not (args.ios or args.android or args.android_emulator or args.witness_only or args.guided):
        args.ios = args.android = True
    args.ios_ran = args.android_ran = False
    args.miui_appop_seen = False

    run_id = time.strftime("%Y%m%d-%H%M%S")
    run_dir = ROOT / "tmp" / "e2e" / run_id
    (run_dir / "screens").mkdir(parents=True, exist_ok=True)
    run = Run(args=args, pi=Pi(args.pi), dir=run_dir)
    server: ThreadingHTTPServer | None = None
    code = 1
    try:
        status = preflight(run)
        snapshot(run, status)
        run.events = Events(run_dir / "events.jsonl")
        wid, wtok = run.pi.add_device(f"E2E witness {run_id}")
        run.devices["witness"] = (wid, wtok)
        run.hub = Hub(f"http://{run.pi_addr}:8765", wtok, run.events)
        run.probe = Probe(run.pi, run.events, run_dir / "probe-stderr.log")
        Witness.run = run
        server = ThreadingHTTPServer((run.mac_addr, 0), Witness)
        run.witness_url = f"http://{run.mac_addr}:{server.server_address[1]}"
        threading.Thread(target=server.serve_forever, daemon=True).start()
        log(f"witness on {run.witness_url}; Pi at {run.pi_addr}; run folder tmp/e2e/{run_id}")
        if args.witness_only:
            (run_dir / "witness.json").write_text(json.dumps({"url": run.witness_url, "token": run.token, "pi": run.pi_addr,
                                                              "devices": {k: v[1] for k, v in run.devices.items()}}))
            log(f"witness details in tmp/e2e/{run_id}/witness.json; Ctrl-C to stop")
            while True:
                time.sleep(3600)
        if args.guided:
            from guided import guided  # noqa: PLC0415

            run.results["Guided"] = guided(run)
        if args.ios:
            run_ios(run)
        if args.android:
            run_android(run)
        if args.android_emulator:
            run_android_emulator(run)
        code = 0 if all(c["status"] != "failed" for cases in run.results.values() for c in cases) else 1
    except KeyboardInterrupt:
        run.notes.append("interrupted")
    except Exception as e:  # noqa: BLE001
        log(f"ERROR: {e}")
        run.notes.append(f"run stopped: {e}")
        (run_dir / "error.txt").write_text(traceback.format_exc())
    finally:
        with contextlib.suppress(Exception):
            teardown(run)
        if server:
            server.shutdown()
        report = write_report(run)
        log(f"report: {report.relative_to(ROOT)}")
        print(report.read_text())
    return code


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).parent))
    sys.exit(main())
