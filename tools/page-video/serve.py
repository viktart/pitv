#!/usr/bin/env python3
"""Serve the page-video test page (E13-S11) on 127.0.0.1 only: the top page on one port, the player's frame on another
origin (localhost, second port). Answers Range requests, which a browser needs to seek in the clip."""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SITE = Path(__file__).resolve().parent / "site"
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript", ".vtt": "text/vtt; charset=utf-8", ".webm": "video/webm"}
CLIP_SECONDS = 60


def make_clip(path: Path) -> None:
    """A test pattern with a tone, generated once and never committed."""
    if path.exists():
        return
    if not shutil.which("ffmpeg"):
        raise SystemExit("ffmpeg is needed to make the test clip")
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name("part-" + path.name)
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30", "-f", "lavfi", "-i", "sine=frequency=330",
         "-t", str(CLIP_SECONDS), "-c:v", "libvpx", "-deadline", "realtime", "-cpu-used", "5", "-b:v", "800k", "-c:a", "libopus", str(part)],
        check=True, timeout=300,
    )
    part.rename(path)


def handler(clip: Path) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            name = self.path.split("?")[0].lstrip("/") or "index.html"
            path = clip if name == "clip.webm" else SITE / name
            if "/" in name or path.suffix not in TYPES or not path.is_file():
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            data = path.read_bytes()
            start, end = 0, len(data) - 1
            wanted = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
            if wanted and (wanted[1] or wanted[2]):
                if wanted[1]:
                    start, end = int(wanted[1]), min(int(wanted[2] or end), end)
                else:
                    start = max(0, len(data) - int(wanted[2]))
                self.send_response(HTTPStatus.PARTIAL_CONTENT)
                self.send_header("Content-Range", f"bytes {start}-{end}/{len(data)}")
            else:
                self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", TYPES[path.suffix])
            self.send_header("Content-Length", str(end - start + 1))
            self.send_header("Accept-Ranges", "bytes")
            self.end_headers()
            try:
                self.wfile.write(data[start : end + 1])
            except (BrokenPipeError, ConnectionResetError):
                pass

        def log_message(self, format: str, *args: object) -> None:
            pass

    return Handler


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--clip", type=Path, default=Path(__file__).resolve().parents[2] / "tmp" / "page-video" / "clip.webm")
    args = p.parse_args()
    make_clip(args.clip)
    servers = [ThreadingHTTPServer(("127.0.0.1", port), handler(args.clip)) for port in (8781, 8782)]
    for server in servers:
        threading.Thread(target=server.serve_forever, daemon=True).start()
    print("test page: http://127.0.0.1:8781/ (Ctrl-C stops)", flush=True)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
    for server in servers:
        server.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
