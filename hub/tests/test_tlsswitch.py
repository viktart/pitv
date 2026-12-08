from __future__ import annotations

from pathlib import Path

import yaml

from pitv_hub.tlsswitch import set_tls


def test_adds_and_flips_keeping_comments(tmp_path: Path) -> None:
    c = tmp_path / "config.yaml"
    c.write_text("# mine\nhub:\n  name: Den  # tv\n  port: 8765\nplayer:\n  quality: 1080\n")
    assert set_tls(c, True)
    assert "# mine" in c.read_text() and "# tv" in c.read_text()
    assert yaml.safe_load(c.read_text())["hub"] == {"name": "Den", "port": 8765, "tls": True}
    assert not set_tls(c, True)
    assert set_tls(c, False)
    assert yaml.safe_load(c.read_text())["hub"]["tls"] is False
    assert yaml.safe_load(c.read_text())["player"] == {"quality": 1080}


def test_creates_hub_section_or_file(tmp_path: Path) -> None:
    c = tmp_path / "sub" / "config.yaml"
    assert set_tls(c, True)
    assert yaml.safe_load(c.read_text()) == {"hub": {"tls": True}}
    d = tmp_path / "d.yaml"
    d.write_text("player:\n  quality: 720\n")
    set_tls(d, True)
    assert yaml.safe_load(d.read_text()) == {"player": {"quality": 720}, "hub": {"tls": True}}
