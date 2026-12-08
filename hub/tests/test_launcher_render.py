from __future__ import annotations

from pathlib import Path

from pitv_hub.config import AppEntry, fake_apps
from pitv_hub.services import launcher


def test_entries_use_pitvctl_launch_and_flex_syntax(tmp_path: Path) -> None:
    text = launcher.render(fake_apps(), icon_dir=tmp_path / "icons")
    assert f"Entry1=YouTube;{tmp_path}/icons/youtube.png;pitvctl launch youtube" in text
    assert "Entry3=Desktop;" in text and text.rstrip().endswith("pitvctl launch desktop")
    assert "DefaultMenu=Main" in text and "\n[Main]\n" in text
    assert "@@" not in text


def test_semicolons_in_titles_cannot_break_entries(tmp_path: Path) -> None:
    apps = [AppEntry(id="x", title="A;B\nC", kind="command", command=["true"])]
    line = next(ln for ln in launcher.render(apps, icon_dir=tmp_path).splitlines() if ln.startswith("Entry1="))
    assert line.count(";") == 2


def test_hidden_apps_are_skipped_and_slideshow_when_backgrounds_exist(tmp_path: Path) -> None:
    apps = [
        AppEntry(id="a", title="A", kind="command", command=["true"], hidden=True),
        AppEntry(id="b", title="B", kind="command", command=["true"]),
    ]
    bg = tmp_path / "bg"
    bg.mkdir()
    (bg / "1.jpg").write_bytes(b"x")
    text = launcher.render(apps, icon_dir=tmp_path, backgrounds_dir=bg)
    assert "launch a" not in text and "launch b" in text
    assert "Mode=Slideshow" in text and f"SlideshowDirectory={bg}" in text


def test_write_reports_change_only_when_content_differs(tmp_path: Path) -> None:
    dest = tmp_path / "d" / "config.ini"
    assert launcher.write("x", dest) is True
    assert launcher.write("x", dest) is False
    assert launcher.write("y", dest) is True
