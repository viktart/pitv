"""Render the Flex Launcher config from apps.yaml (E06-S03).

Entry syntax (docs/configuration.md of Flex Launcher): ``EntryN=title;icon_path;command``. ``;`` cannot appear in
a title or command, so titles are sanitized. Every tile runs ``pitvctl launch <id>``. ``~`` is not expanded by
Flex Launcher, so absolute paths are written.
"""

from __future__ import annotations

import os
from pathlib import Path

from ..config import AppEntry

TEMPLATE = Path(__file__).resolve().parents[4] / "pi" / "flex-launcher" / "config.ini.tmpl"


def _clean(text: str) -> str:
    return text.replace(";", ",").replace("\n", " ").strip()


def render(
    apps: list[AppEntry], *, icon_dir: Path, pitvctl: str = "pitvctl", backgrounds_dir: Path | None = None, template: Path = TEMPLATE
) -> str:
    entries = [
        f"Entry{i}={_clean(a.title)};{icon_dir / (a.id + '.png')};{pitvctl} launch {a.id}"
        for i, a in enumerate((a for a in apps if not a.hidden), start=1)
    ]
    if backgrounds_dir is not None and backgrounds_dir.is_dir() and any(backgrounds_dir.iterdir()):
        mode, extra = "Slideshow", f"SlideshowDirectory={backgrounds_dir}"
    else:
        mode, extra = "Color", ""
    return (
        template.read_text()
        .replace("@@BACKGROUND_MODE@@", mode)
        .replace("@@BACKGROUND_EXTRA@@", extra)
        .replace("@@ENTRIES@@", "\n".join(entries))
    )


def write(text: str, dest: Path) -> bool:
    """Atomic write; returns True when the content changed (the launcher then needs a restart)."""
    if dest.exists() and dest.read_text() == text:
        return False
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".tmp")
    tmp.write_text(text)
    os.replace(tmp, dest)
    return True
