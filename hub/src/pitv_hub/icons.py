"""Tiny dependency-free icon renderer for the TV launcher (E06-S03).

Flex Launcher wants a PNG per tile. Pulling in an imaging library (or a browser) for a handful of glyphs would go against
keeping the hub light, so the glyphs are drawn with signed distance functions and written with ``zlib``. Output is white on
transparent, anti-aliased, 256x256 by default, and deterministic (the same input gives the same bytes).
"""

from __future__ import annotations

import math
import struct
import zlib
from collections.abc import Callable

Shape = Callable[[float, float], float]  # signed distance in unit-square coordinates; < 0 is inside


def _union(*ds: float) -> float:
    return min(ds)


def _box(x: float, y: float, cx: float, cy: float, hw: float, hh: float, r: float = 0.0) -> float:  # noqa: PLR0917
    qx, qy = abs(x - cx) - hw + r, abs(y - cy) - hh + r
    return math.hypot(max(qx, 0.0), max(qy, 0.0)) + min(max(qx, qy), 0.0) - r


def _ring(d: float, thick: float) -> float:
    return abs(d) - thick / 2


def _circle(x: float, y: float, cx: float, cy: float, r: float) -> float:
    return math.hypot(x - cx, y - cy) - r


def _triangle(x: float, y: float, a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]) -> float:
    """Distance to a triangle (negative inside); points in either winding."""

    def edge(p: tuple[float, float], q: tuple[float, float]) -> tuple[float, float]:
        ex, ey = q[0] - p[0], q[1] - p[1]
        t = max(0.0, min(1.0, ((x - p[0]) * ex + (y - p[1]) * ey) / (ex * ex + ey * ey)))
        dist = math.hypot(x - (p[0] + ex * t), y - (p[1] + ey * t))
        side = ex * (y - p[1]) - ey * (x - p[0])
        return dist, side

    ds, sides = zip(*(edge(p, q) for p, q in ((a, b), (b, c), (c, a))), strict=True)
    inside = all(s >= 0 for s in sides) or all(s <= 0 for s in sides)
    d: float = min(ds)
    return -d if inside else d


def _play(x: float, y: float, cx: float, cy: float, h: float) -> float:
    return _triangle(x, y, (cx - h * 0.8, cy - h), (cx - h * 0.8, cy + h), (cx + h * 1.0, cy))


def smart_display(x: float, y: float) -> float:
    screen = _ring(_box(x, y, 0.5, 0.45, 0.38, 0.27, 0.06), 0.07)
    return _union(screen, _play(x, y, 0.52, 0.45, 0.12), _box(x, y, 0.5, 0.84, 0.16, 0.035, 0.03))


def public(x: float, y: float) -> float:
    c = (0.5, 0.5)
    outer = _ring(_circle(x, y, *c, 0.38), 0.06)
    meridian = _ring((math.hypot((x - 0.5) / 0.17, (y - 0.5) / 0.38) - 1) * 0.17, 0.045)
    return _union(outer, meridian, _box(x, y, 0.5, 0.5, 0.38, 0.022), _box(x, y, 0.5, 0.5, 0.022, 0.38))


def movie(x: float, y: float) -> float:
    frame = _ring(_box(x, y, 0.5, 0.5, 0.4, 0.31, 0.05), 0.065)
    holes = min(_box(x, y, cx, 0.2 + i * 0.15, 0.03, 0.035, 0.01) for i in range(5) for cx in (0.2, 0.8))
    return _union(frame, holes, _play(x, y, 0.5, 0.5, 0.1))


def video_library(x: float, y: float) -> float:
    back = _ring(_box(x, y, 0.58, 0.4, 0.3, 0.22, 0.04), 0.05)
    front = _box(x, y, 0.42, 0.58, 0.3, 0.22, 0.04)
    front_ring = _ring(front, 0.07)
    # the back panel is hidden behind the front one
    back = max(back, -(front - 0.03))
    return _union(back, front_ring, _play(x, y, 0.43, 0.58, 0.09))


def sports_esports(x: float, y: float) -> float:
    body = _union(_box(x, y, 0.5, 0.52, 0.4, 0.2, 0.17), _circle(x, y, 0.24, 0.62, 0.17), _circle(x, y, 0.76, 0.62, 0.17))
    cut = _union(
        _box(x, y, 0.28, 0.5, 0.075, 0.02), _box(x, y, 0.28, 0.5, 0.02, 0.075),
        _circle(x, y, 0.68, 0.46, 0.035), _circle(x, y, 0.76, 0.54, 0.035),
    )  # fmt: skip
    return max(body, -cut)


def cast(x: float, y: float) -> float:
    screen = _ring(_box(x, y, 0.5, 0.5, 0.4, 0.3, 0.05), 0.065)
    gap = _box(x, y, 0.22, 0.72, 0.17, 0.17)  # open the lower-left corner for the waves
    outline = max(screen, -gap)
    waves = _union(*(max(_ring(_circle(x, y, 0.2, 0.72, r), 0.055), y - 0.74) for r in (0.1, 0.2, 0.3)))
    return _union(outline, waves, _circle(x, y, 0.2, 0.72, 0.035))


def desktop_windows(x: float, y: float) -> float:
    monitor = _ring(_box(x, y, 0.5, 0.42, 0.4, 0.26, 0.05), 0.07)
    return _union(monitor, _box(x, y, 0.5, 0.75, 0.03, 0.06), _box(x, y, 0.5, 0.82, 0.18, 0.035, 0.03))


def sync(x: float, y: float) -> float:
    ring = _ring(_circle(x, y, 0.5, 0.5, 0.3), 0.07)
    angle = math.atan2(y - 0.5, x - 0.5)
    gaps = [(-0.5, 0.35), (math.pi - 0.5, math.pi + 0.35)]
    for lo, hi in gaps:
        a = (angle - lo) % (2 * math.pi)
        if a < hi - lo:
            ring = max(ring, 0.1)
    heads = _union(
        _triangle(x, y, (0.74, 0.6), (0.9, 0.42), (0.58, 0.42)),
        _triangle(x, y, (0.26, 0.4), (0.1, 0.58), (0.42, 0.58)),
    )
    return _union(ring, heads)


def apps(x: float, y: float) -> float:
    return _union(*(_box(x, y, cx, cy, 0.14, 0.14, 0.04) for cx in (0.31, 0.69) for cy in (0.31, 0.69)))


def qr_code_2(x: float, y: float) -> float:
    finders = (_ring(_box(x, y, cx, cy, 0.15, 0.15, 0.02), 0.07) for cx, cy in ((0.3, 0.3), (0.7, 0.3), (0.3, 0.7)))
    cores = (_box(x, y, cx, cy, 0.04, 0.04) for cx, cy in ((0.3, 0.3), (0.7, 0.3), (0.3, 0.7)))
    dots = (_box(x, y, cx, cy, 0.04, 0.04) for cx, cy in ((0.6, 0.6), (0.78, 0.6), (0.6, 0.78), (0.78, 0.78), (0.69, 0.69)))
    return _union(*finders, *cores, *dots)


GLYPHS: dict[str, Shape] = {
    "smart_display": smart_display,
    "public": public,
    "movie": movie,
    "video_library": video_library,
    "sports_esports": sports_esports,
    "cast": cast,
    "desktop_windows": desktop_windows,
    "sync": sync,
    "apps": apps,
    "qr_code_2": qr_code_2,
}


def _png(width: int, height: int, alpha: bytes) -> bytes:
    """8-bit grey+alpha PNG: white pixels, the coverage is the alpha channel."""
    raw = bytearray()
    for row in range(height):
        raw.append(0)
        line = alpha[row * width : (row + 1) * width]
        for a in line:
            raw += bytes((255, a))

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    header = struct.pack(">IIBBBBB", width, height, 8, 4, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b"")


def render_icon(name: str, size: int = 256) -> bytes:
    shape = GLYPHS.get(name, apps)
    alpha = bytearray(size * size)
    for j in range(size):
        y = (j + 0.5) / size
        for i in range(size):
            d = shape((i + 0.5) / size, y) * size
            alpha[j * size + i] = max(0, min(255, round((0.5 - d) * 255))) if d < 1.0 else 0
    return _png(size, size, bytes(alpha))
