from __future__ import annotations

import struct
import time
import zlib
from pathlib import Path

from pitv_hub.config import AppEntry
from pitv_hub.icons import GLYPHS, render_icon
from pitv_hub.services.launcher import write_icons


def _decode(png: bytes) -> tuple[int, int, bytes]:
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    i, idat, size = 8, b"", (0, 0)
    while i < len(png):
        (length,) = struct.unpack(">I", png[i : i + 4])
        kind, data = png[i + 4 : i + 8], png[i + 8 : i + 8 + length]
        assert zlib.crc32(kind + data) & 0xFFFFFFFF == struct.unpack(">I", png[i + 8 + length : i + 12 + length])[0]
        if kind == b"IHDR":
            size = struct.unpack(">II", data[:8])
        elif kind == b"IDAT":
            idat += data
        i += 12 + length
    return size[0], size[1], zlib.decompress(idat)


def test_every_glyph_is_a_valid_distinct_png_with_visible_ink() -> None:
    seen: set[bytes] = set()
    for name in GLYPHS:
        png = render_icon(name, 64)
        w, h, raw = _decode(png)
        assert (w, h) == (64, 64) and len(raw) == 64 * (1 + 64 * 2)
        alphas = [raw[r * 129 + 1 + c * 2 + 1] for r in range(64) for c in range(64)]
        assert 0.05 < sum(a > 128 for a in alphas) / len(alphas) < 0.6, name  # something drawn, not a filled square
        assert render_icon(name, 64) == png  # deterministic
        seen.add(png)
    assert len(seen) == len(GLYPHS)


def test_unknown_icon_names_fall_back_to_the_apps_glyph() -> None:
    assert render_icon("no_such_icon", 32) == render_icon("apps", 32)


def test_render_speed_is_acceptable_for_a_launcher_refresh() -> None:
    t0 = time.perf_counter()
    render_icon("public", 256)
    assert time.perf_counter() - t0 < 5.0


def test_write_icons_writes_once_and_custom_files_win(tmp_path: Path) -> None:
    apps = [
        AppEntry(id="yt", title="YouTube", icon="smart_display", kind="command", command=["true"]),
        AppEntry(id="hid", title="Hidden", icon="movie", kind="command", command=["true"], hidden=True),
    ]
    icons, custom = tmp_path / "icons", tmp_path / "custom"
    assert write_icons(apps, icons, custom) is True
    assert (icons / "yt.png").is_file() and not (icons / "hid.png").exists()
    assert write_icons(apps, icons, custom) is False  # unchanged -> no launcher restart
    custom.mkdir()
    (custom / "yt.png").write_bytes(b"custom-bytes")
    assert write_icons(apps, icons, custom) is True
    assert (icons / "yt.png").read_bytes() == b"custom-bytes"
