from __future__ import annotations

from pathlib import Path

from pitv_hub.backends.base import PlayerOptions
from pitv_hub.backends.mpv import MpvBackend


def test_script_opts_values_with_commas_use_mpv_length_prefix_quoting() -> None:
    """Found on the Pi: unquoted commas made mpv exit with 'Expected = and a value' (status 1)."""
    opts = PlayerOptions(
        script_opts={"sponsorblock_minimal-enabled": "yes", "sponsorblock_minimal-categories": "sponsor,selfpromo,interaction"}
    )
    argv = MpvBackend(Path("/tmp/x.sock")).build_argv("https://example.com/v", opts)
    so = next(a for a in argv if a.startswith("--script-opts="))
    assert so == "--script-opts=sponsorblock_minimal-enabled=yes,sponsorblock_minimal-categories=%29%sponsor,selfpromo,interaction"
    assert argv[-2:] == ["--", "https://example.com/v"]
