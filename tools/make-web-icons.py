#!/usr/bin/env python3
"""Render the web client's PNG icons from the same shapes as web/app/icons/icon.svg (E15-S05).

    hub/.venv/bin/python tools/make-web-icons.py

Writes web/app/icons/{apple-touch-icon,icon-192,icon-512}.png: opaque dark square (iOS and Android apply their own
mask), blue screen outline with a play triangle and a stand. No imaging library: signed distance functions and zlib,
like the TV launcher's icons (pitv_hub/icons.py), so the output is deterministic.
"""

from __future__ import annotations

import struct
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "hub" / "src"))
from pitv_hub.icons import _box, _ring, _triangle  # noqa: E402

BG = (16, 18, 22)
FG = (77, 163, 255)
SS = 3  # samples per axis for anti-aliasing


def shape(x: float, y: float) -> float:
    """Signed distance (unit square) of the glyph: screen outline, play triangle, stand."""
    screen = _ring(_box(x, y, 0.5, 0.46875, 0.3125, 0.21875, 0.0625), 28 / 512)
    play = _triangle(x, y, (232 / 512, 190 / 512), (308 / 512, 236 / 512), (232 / 512, 282 / 512))
    stand = _box(x, y, 0.5, 398 / 512, 80 / 512, 14 / 512, 14 / 512)
    return min(screen, play, stand)


def render(size: int) -> bytes:
    raw = bytearray()
    for j in range(size):
        raw.append(0)
        for i in range(size):
            hit = 0.0
            for sj in range(SS):
                for si in range(SS):
                    d = shape((i + (si + 0.5) / SS) / size, (j + (sj + 0.5) / SS) / size)
                    hit += 1.0 if d < 0 else 0.0
            a = hit / (SS * SS)
            raw += bytes(round(b + (f - b) * a) for b, f in zip(BG, FG, strict=True))

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    head = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head) + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b"")


def main() -> None:
    out = ROOT / "web" / "app" / "icons"
    for name, size in (("apple-touch-icon.png", 180), ("icon-192.png", 192), ("icon-512.png", 512)):
        (out / name).write_bytes(render(size))
        print(f"wrote {out / name} ({size}x{size})")


if __name__ == "__main__":
    main()
