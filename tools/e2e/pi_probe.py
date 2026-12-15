#!/usr/bin/env python3
"""TV-side probe for the real-device end-to-end suite (E17-S02). Runs on the Pi, only during a test run.

Started by tools/e2e/run.py over SSH (`python3 -u ~/pitv/tools/e2e/pi_probe.py`) with system Python (GTK 4 via
PyGObject). It opens no network port: commands arrive as JSON lines on stdin, events leave as JSON lines on stdout, and
it exits when the SSH session closes.

Events:
  {"kind": "key", "dev": "keyboard"|"pointer", "code": "KEY_RIGHT", "value": 1}   value 1 down, 0 up, 2 repeat
  {"kind": "motion", "dx": 12, "dy": -3, "n": 4}        pointer REL_X/REL_Y summed over ~50 ms
  {"kind": "wheel", "code": "REL_WHEEL_HI_RES", "value": -120}
  {"kind": "win.open"} / {"kind": "win.close"} / {"kind": "win.focus", "active": true}
  {"kind": "win.text", "text": "..."}                    whole text of the probe's text field after each change
  {"kind": "win.key", "name": "Right"}                   GDK key name the focused window received
  {"kind": "win.click", "button": 1, "n": 1, "x": 10.0, "y": 20.0}
  {"kind": "win.scroll", "dx": 0.0, "dy": 1.0}
  {"kind": "win.motion", "x": 100.0, "y": 200.0}
  {"kind": "probe.ready", "devices": {...}, "gtk": true} / {"kind": "probe.error", "message": "..."}

Commands: {"op": "open", "caption": "..."} · {"op": "caption", "text": "..."} · {"op": "clear"} · {"op": "close"} ·
{"op": "ping"} · {"op": "quit"}
"""
from __future__ import annotations

import glob
import json
import os
import struct
import sys
import time

MAX_RUNTIME_S = 3 * 3600  # never outlive a forgotten run
DEVICE_NAMES = {"Pi TV Keyboard": "keyboard", "Pi TV Pointer": "pointer"}
EVENT = struct.Struct("qqHHi")  # struct input_event on 64-bit Linux
EV_SYN, EV_KEY, EV_REL = 0, 1, 2
REL_NAMES = {0: "REL_X", 1: "REL_Y", 6: "REL_HWHEEL", 8: "REL_WHEEL", 11: "REL_WHEEL_HI_RES", 12: "REL_HWHEEL_HI_RES"}
KEY_NAMES = {
    1: "KEY_ESC", 14: "KEY_BACKSPACE", 15: "KEY_TAB", 28: "KEY_ENTER", 29: "KEY_LEFTCTRL", 42: "KEY_LEFTSHIFT",
    56: "KEY_LEFTALT", 57: "KEY_SPACE", 102: "KEY_HOME", 103: "KEY_UP", 104: "KEY_PAGEUP", 105: "KEY_LEFT",
    106: "KEY_RIGHT", 107: "KEY_END", 108: "KEY_DOWN", 109: "KEY_PAGEDOWN", 111: "KEY_DELETE", 113: "KEY_MUTE",
    114: "KEY_VOLUMEDOWN", 115: "KEY_VOLUMEUP", 125: "KEY_LEFTMETA", 139: "KEY_MENU", 158: "KEY_BACK",
    164: "KEY_PLAYPAUSE", 172: "KEY_HOMEPAGE", 0x110: "BTN_LEFT", 0x111: "BTN_RIGHT", 0x112: "BTN_MIDDLE",
    **{59 + i: f"KEY_F{i + 1}" for i in range(10)}, 87: "KEY_F11", 88: "KEY_F12",
}
_LETTERS = "QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM"
for _start, _row in zip((16, 30, 44), _LETTERS, strict=True):
    KEY_NAMES.update({_start + i: f"KEY_{c}" for i, c in enumerate(_row)})
KEY_NAMES.update({2 + i: f"KEY_{(i + 1) % 10}" for i in range(10)})


def emit(kind: str, **fields: object) -> None:
    sys.stdout.write(json.dumps({"kind": kind, "t": round(time.time(), 3), **fields}, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def wayland_env() -> None:
    os.environ.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    if "WAYLAND_DISPLAY" not in os.environ:
        socks = sorted(p for p in glob.glob(os.path.join(os.environ["XDG_RUNTIME_DIR"], "wayland-*")) if not p.endswith(".lock"))
        if socks:
            os.environ["WAYLAND_DISPLAY"] = os.path.basename(socks[0])
    os.environ["GDK_BACKEND"] = "wayland"
    os.environ.setdefault("NO_AT_BRIDGE", "1")  # no accessibility bus in the session: skip the warning
    os.environ.setdefault("GSK_RENDERER", "gl")  # the Pi 5 has no Vulkan driver GTK can use


def find_devices() -> dict[str, str]:
    """Role ('keyboard' / 'pointer') -> /dev/input/eventN of the hub's uinput devices."""
    found: dict[str, str] = {}
    for sysdir in glob.glob("/sys/class/input/event*"):
        try:
            with open(os.path.join(sysdir, "device", "name")) as f:
                name = f.read().strip()
        except OSError:
            continue
        if name in DEVICE_NAMES:
            found[DEVICE_NAMES[name]] = "/dev/input/" + os.path.basename(sysdir)
    return found


class Probe:
    def __init__(self) -> None:
        from gi.repository import GLib  # noqa: PLC0415

        self.GLib = GLib
        self.fds: dict[str, tuple[int, int]] = {}  # role -> (fd, watch id)
        self.buf: dict[str, bytes] = {}
        self.motion = [0, 0, 0]
        self.stdin_buf = b""
        self.window = None
        self.textview = None
        self.caption = None
        self.last_motion = 0.0
        self.gtk_ok = False
        self.css_loaded = False
        self.loop = GLib.MainLoop()

    # ---- uinput devices

    def rescan(self) -> bool:
        devices = find_devices()
        for role, path in devices.items():
            if role in self.fds:
                continue
            try:
                fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
            except OSError as e:
                emit("probe.error", message=f"open {path}: {e}")
                continue
            watch = self.GLib.io_add_watch(fd, self.GLib.IO_IN | self.GLib.IO_HUP | self.GLib.IO_ERR, self.on_device, role)
            self.fds[role] = (fd, watch)
            self.buf[role] = b""
            emit("probe.device", role=role, path=path)
        return True  # keep the timer

    def drop(self, role: str) -> None:
        fd, watch = self.fds.pop(role)
        self.GLib.source_remove(watch)
        os.close(fd)
        emit("probe.device_lost", role=role)

    def on_device(self, fd: int, cond: int, role: str) -> bool:
        try:
            data = os.read(fd, EVENT.size * 64)
        except BlockingIOError:
            return True
        except OSError:
            data = b""
        if not data:
            self.drop(role)
            return False
        data = self.buf[role] + data
        n = len(data) - len(data) % EVENT.size
        self.buf[role] = data[n:]
        for off in range(0, n, EVENT.size):
            _s, _us, etype, code, value = EVENT.unpack_from(data, off)
            if etype == EV_KEY:
                emit("key", dev=role, code=KEY_NAMES.get(code, f"KEY_{code}"), value=value)
            elif etype == EV_REL and code in (0, 1):
                self.motion[code] += value
                self.motion[2] += 1
            elif etype == EV_REL:
                emit("wheel", code=REL_NAMES.get(code, f"REL_{code}"), value=value)
        return True

    def flush_motion(self) -> bool:
        if self.motion[2]:
            emit("motion", dx=self.motion[0], dy=self.motion[1], n=self.motion[2])
            self.motion = [0, 0, 0]
        return True

    # ---- commands from the Mac

    def on_stdin(self, fd: int, cond: int) -> bool:
        data = os.read(fd, 65536)
        if not data:
            self.loop.quit()
            return False
        self.stdin_buf += data
        while b"\n" in self.stdin_buf:
            line, self.stdin_buf = self.stdin_buf.split(b"\n", 1)
            if line.strip():
                try:
                    self.command(json.loads(line))
                except Exception as e:  # noqa: BLE001 - report, never die mid-run
                    emit("probe.error", message=f"{type(e).__name__}: {e}")
        return True

    def command(self, cmd: dict) -> None:
        op = cmd.get("op")
        if op == "ping":
            emit("pong", devices=sorted(self.fds))
        elif op == "open":
            self.open_window(str(cmd.get("caption", "")))
        elif op == "caption" and self.caption is not None:
            self.caption.set_text(str(cmd.get("text", "")))
        elif op == "clear" and self.textview is not None:
            self.textview.get_buffer().set_text("")
            self.textview.grab_focus()
        elif op == "close":
            self.close_window()
        elif op == "quit":
            self.loop.quit()

    # ---- the probe window

    def open_window(self, caption: str) -> None:
        if not self.gtk_ok:
            emit("probe.error", message="GTK 4 is not available on the Pi")
            return
        from gi.repository import Gdk, Gtk  # noqa: PLC0415

        # A window that went behind the launcher (Home) can't take focus back without an activation token on Wayland, so
        # every open is a new window: labwc focuses new toplevels.
        self.close_window()
        if not self.css_loaded:
            css = Gtk.CssProvider()
            css.load_from_data(
                b"window.pitv-probe { background: #101820; color: #e8eef4; }"
                b" .caption { font-size: 40px; font-weight: bold; color: #7fd3ff; }"
                b" .hint { font-size: 22px; color: #9aa8b4; }"
                b" textview, textview text { font-size: 44px; background: #1c2833; color: #ffffff; }"
            )
            Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            self.css_loaded = True
        win = Gtk.Window(title="Pi TV E2E probe")
        win.add_css_class("pitv-probe")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24)
        for side in ("top", "bottom", "start", "end"):
            getattr(box, f"set_margin_{side}")(48)
        self.caption = Gtk.Label(label=caption, wrap=True, xalign=0)
        self.caption.add_css_class("caption")
        hint = Gtk.Label(label="Pi TV end-to-end test is running. This window closes by itself.", xalign=0)
        hint.add_css_class("hint")
        self.textview = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, vexpand=True)
        self.textview.get_buffer().connect(
            "changed", lambda b: emit("win.text", text=b.get_text(b.get_start_iter(), b.get_end_iter(), True))
        )
        box.append(self.caption)
        box.append(hint)
        box.append(self.textview)
        win.set_child(box)

        keys = Gtk.EventControllerKey()
        keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", lambda _c, keyval, _code, _state: emit("win.key", name=Gdk.keyval_name(keyval)) or False)
        win.add_controller(keys)

        click = Gtk.GestureClick(button=0)
        click.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)

        def pressed(g: Gtk.GestureClick, n: int, x: float, y: float) -> None:
            button = g.get_current_button()
            emit("win.click", button=button, n=n, x=round(x, 1), y=round(y, 1))
            if button != 1:  # no context menu or middle-click paste: they would steal the next keys
                g.set_state(Gtk.EventSequenceState.CLAIMED)

        click.connect("pressed", pressed)
        win.add_controller(click)

        scroll = Gtk.EventControllerScroll(flags=Gtk.EventControllerScrollFlags.BOTH_AXES)
        scroll.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        scroll.connect("scroll", lambda _c, dx, dy: emit("win.scroll", dx=round(dx, 3), dy=round(dy, 3)) or True)
        win.add_controller(scroll)

        motion = Gtk.EventControllerMotion()

        def moved(_c: Gtk.EventControllerMotion, x: float, y: float) -> None:
            now = time.monotonic()
            if now - self.last_motion >= 0.05:
                self.last_motion = now
                emit("win.motion", x=round(x, 1), y=round(y, 1))

        motion.connect("motion", moved)
        win.add_controller(motion)
        win.connect("notify::is-active", lambda w, _p: emit("win.focus", active=w.is_active()))
        win.connect("close-request", lambda _w: (emit("win.close"), False)[1])
        self.window = win
        win.fullscreen()
        win.present()
        self.textview.grab_focus()
        emit("win.open")

    def close_window(self) -> None:
        if self.window is not None:
            win, self.window, self.textview, self.caption = self.window, None, None, None
            win.destroy()
            emit("win.close")

    def run(self) -> None:
        wayland_env()
        try:
            import gi  # noqa: PLC0415

            gi.require_version("Gtk", "4.0")
            gi.require_version("Gdk", "4.0")
            from gi.repository import Gtk  # noqa: PLC0415

            self.gtk_ok = Gtk.init_check() if hasattr(Gtk, "init_check") else True
        except (ImportError, ValueError) as e:
            emit("probe.error", message=f"no GTK 4: {e}")
        self.rescan()
        self.GLib.timeout_add(1000, self.rescan)
        self.GLib.timeout_add(50, self.flush_motion)
        self.GLib.timeout_add_seconds(MAX_RUNTIME_S, lambda: self.loop.quit())
        self.GLib.io_add_watch(sys.stdin.fileno(), self.GLib.IO_IN | self.GLib.IO_HUP, self.on_stdin)
        emit("probe.ready", devices=find_devices(), gtk=self.gtk_ok, wayland=os.environ.get("WAYLAND_DISPLAY"))
        try:
            self.loop.run()
        finally:
            self.close_window()


if __name__ == "__main__":
    Probe().run()
