from __future__ import annotations

import importlib.util
import io
import json
import stat
import struct
import sys
from pathlib import Path

HOST = Path(__file__).resolve().parents[2] / "pi" / "native-host" / "pitv-play-host.py"
spec = importlib.util.spec_from_file_location("pitv_play_host", HOST)
assert spec and spec.loader
host = importlib.util.module_from_spec(spec)
sys.modules["pitv_play_host"] = host
spec.loader.exec_module(host)


def frame(obj: object) -> bytes:
    data = json.dumps(obj).encode()
    return struct.pack("=I", len(data)) + data


def test_framing_roundtrip() -> None:
    assert host.read_message(io.BytesIO(frame({"url": "https://x.org"}))) == {"url": "https://x.org"}
    assert host.read_message(io.BytesIO(b"")) is None
    out = io.BytesIO()
    host.write_message(out, {"ok": True})
    assert out.getvalue() == struct.pack("=I", 11) + b'{"ok":true}'


def test_rejects_non_http_urls_and_missing_pitvctl() -> None:
    for bad in ("file:///etc/passwd", "javascript:alert(1)", "ftp://x.org/a", "", None, 5):
        assert host.handle({"url": bad}, pitvctl="/bin/true")["ok"] is False
    assert host.handle({"url": "https://x.org"}, pitvctl="/nonexistent/pitvctl")["ok"] is False


def test_runs_pitvctl_play_with_argv(tmp_path: Path) -> None:
    fake = tmp_path / "pitvctl"
    log = tmp_path / "args"
    fake.write_text(f'#!/bin/sh\nprintf "%s|" "$@" > {log}\n')
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    assert host.handle({"url": "https://youtu.be/x?a=1&b=2; rm -rf /"}, pitvctl=str(fake)) == {"ok": True}
    assert log.read_text() == "play|https://youtu.be/x?a=1&b=2; rm -rf /|"
