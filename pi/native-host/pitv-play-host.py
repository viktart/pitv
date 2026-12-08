#!/usr/bin/env python3
"""Native messaging host for the "Play on TV" browser extension (E13-S07, FR-PLAY-16).

Chrome/Brave protocol: each message is a 4-byte native-endian length followed by UTF-8 JSON. The extension sends
{"url": "https://..."}; this host validates it and runs `pitvctl play <url>` (argv list, no shell), replying
{"ok": true} or {"ok": false, "error": "..."}. Only http(s) URLs are accepted.
"""

from __future__ import annotations

import json
import shutil
import struct
import subprocess
import sys
from typing import Any, BinaryIO
from urllib.parse import urlparse

MAX_MESSAGE = 64 * 1024


def read_message(stream: BinaryIO) -> dict[str, Any] | None:
    raw = stream.read(4)
    if len(raw) < 4:
        return None
    (length,) = struct.unpack("=I", raw)
    if length > MAX_MESSAGE:
        raise ValueError("message too large")
    data = json.loads(stream.read(length).decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("message must be an object")
    return data


def write_message(stream: BinaryIO, obj: dict[str, Any]) -> None:
    data = json.dumps(obj, separators=(",", ":")).encode("utf-8")
    stream.write(struct.pack("=I", len(data)) + data)
    stream.flush()


def handle(msg: dict[str, Any], pitvctl: str | None = None) -> dict[str, Any]:
    url = msg.get("url")
    if not isinstance(url, str) or urlparse(url).scheme not in ("http", "https") or not urlparse(url).netloc:
        return {"ok": False, "error": "not an http(s) URL"}
    exe = pitvctl or shutil.which("pitvctl")
    if not exe:
        return {"ok": False, "error": "pitvctl not found"}
    try:
        r = subprocess.run([exe, "play", url], capture_output=True, text=True, timeout=15, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "error": str(exc)[:200]}
    return {"ok": True} if r.returncode == 0 else {"ok": False, "error": (r.stderr or r.stdout).strip()[:200]}


def main() -> int:
    stdin, stdout = sys.stdin.buffer, sys.stdout.buffer
    while True:
        try:
            msg = read_message(stdin)
        except (ValueError, UnicodeDecodeError) as exc:
            write_message(stdout, {"ok": False, "error": str(exc)})
            return 1
        if msg is None:
            return 0
        write_message(stdout, handle(msg))


if __name__ == "__main__":
    raise SystemExit(main())
