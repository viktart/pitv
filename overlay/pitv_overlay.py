#!/usr/bin/env python3
"""pitv-overlay: GTK4 + gtk4-layer-shell overlay for the TV (E06-S07).

Listens on $XDG_RUNTIME_DIR/pitv/overlay.sock for JSON lines (toast, volume, loading, pairing_code, clear) and
shows a rounded dark panel on the `overlay` layer without keyboard focus. Untested off the Pi: see ADR-012 and
spike E06-S07 for the layer-shell behavior on labwc.
"""

from __future__ import annotations

import json
import os
import socket
import threading
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gtk4LayerShell", "1.0")
from gi.repository import GLib, Gtk, Gtk4LayerShell  # noqa: E402

CSS = b"""
window { background: transparent; }
.panel { background: rgba(16,19,26,0.92); border-radius: 28px; padding: 28px 44px; }
.panel label { color: white; font-size: 44px; font-weight: 600; }
.code { font-size: 96px; font-family: monospace; letter-spacing: 12px; }
"""


class Overlay(Gtk.Application):
    def __init__(self) -> None:
        super().__init__(application_id="tv.pi.overlay")
        self.win: Gtk.Window | None = None
        self.label: Gtk.Label | None = None
        self.hide_id = 0
        self.countdown_id = 0

    def do_activate(self) -> None:
        win = Gtk.Window(application=self)
        Gtk4LayerShell.init_for_window(win)
        Gtk4LayerShell.set_layer(win, Gtk4LayerShell.Layer.OVERLAY)
        Gtk4LayerShell.set_keyboard_mode(win, Gtk4LayerShell.KeyboardMode.NONE)
        Gtk4LayerShell.set_anchor(win, Gtk4LayerShell.Edge.BOTTOM, True)
        Gtk4LayerShell.set_margin(win, Gtk4LayerShell.Edge.BOTTOM, 96)
        win.set_decorated(False)
        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_display(win.get_display(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.label = Gtk.Label()
        box = Gtk.Box()
        box.add_css_class("panel")
        box.append(self.label)
        win.set_child(box)
        self.win = win
        self.hold()
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self) -> None:
        path = Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp")) / "pitv" / "overlay.sock"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.unlink(missing_ok=True)
        srv = socket.socket(socket.AF_UNIX)
        srv.bind(str(path))
        srv.listen(4)
        while True:
            conn, _ = srv.accept()
            threading.Thread(target=self.client, args=(conn,), daemon=True).start()

    def client(self, conn: socket.socket) -> None:
        with conn, conn.makefile("r", encoding="utf-8") as f:
            for line in f:
                try:
                    GLib.idle_add(self.handle, json.loads(line))
                except ValueError:
                    continue

    def show(self, text: str, ms: int, css: str | None = None) -> None:
        assert self.win is not None and self.label is not None
        self.label.set_text(text)
        for c in ("code",):
            self.label.remove_css_class(c)
        if css:
            self.label.add_css_class(css)
        self.win.present()
        if self.hide_id:
            GLib.source_remove(self.hide_id)
        self.hide_id = GLib.timeout_add(ms, self.hide) if ms else 0

    def hide(self) -> bool:
        if self.win:
            self.win.set_visible(False)
        self.hide_id = 0
        return False

    def handle(self, m: dict[str, object]) -> bool:
        t = m.get("t")
        if t == "toast":
            self.show(str(m.get("text", "")), int(m.get("ms", 3000)))  # type: ignore[call-overload]
        elif t == "volume":
            pct, muted = int(m.get("pct", 0)), bool(m.get("muted"))  # type: ignore[call-overload]
            self.show("Muted" if muted else f"Volume {pct}%  " + "█" * (pct // 5), 1500)
        elif t == "loading":
            self.show(str(m.get("text", "Loading…")), 0)
        elif t == "pairing_code":
            remaining = int(m.get("seconds", 120))  # type: ignore[call-overload]
            code = str(m.get("code", ""))
            if self.countdown_id:
                GLib.source_remove(self.countdown_id)
            state = {"left": remaining}

            def tick() -> bool:
                self.show(f"{code}\nexpires in {state['left']} s", 0, "code")
                state["left"] -= 1
                if state["left"] < 0:
                    self.hide()
                    return False
                return True

            tick()
            self.countdown_id = GLib.timeout_add_seconds(1, tick)
        elif t == "clear":
            self.hide()
        return False


if __name__ == "__main__":
    Overlay().run()
