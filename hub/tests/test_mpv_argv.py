from __future__ import annotations

import os
from pathlib import Path

import pytest

from pitv_hub import paths
from pitv_hub.backends.base import PlayerOptions
from pitv_hub.backends.mpv import CURL_MAX_REQUEST_SIZE, MpvBackend, default_option_probe


def test_script_opts_values_with_commas_use_mpv_length_prefix_quoting() -> None:
    """Found on the Pi: unquoted commas made mpv exit with 'Expected = and a value' (status 1)."""
    opts = PlayerOptions(
        script_opts={"sponsorblock_minimal-enabled": "yes", "sponsorblock_minimal-categories": "sponsor,selfpromo,interaction"}
    )
    argv = MpvBackend(Path("/tmp/x.sock"), option_probe=None).build_argv("https://example.com/v", opts)
    so = next(a for a in argv if a.startswith("--script-opts="))
    assert so == (
        "--script-opts=sponsorblock_minimal-enabled=yes,sponsorblock_minimal-categories=%29%sponsor,selfpromo,interaction,"
        "ytdl_hook-all_formats=no"
    )
    assert argv[-2:] == ["--", "https://example.com/v"]


def test_ytdl_hook_keeps_one_track_per_kind_on_every_mpv() -> None:
    """mpv 0.42 made every YouTube format a track (all_formats=yes); the hub keeps 0.40's one video and one audio track."""
    argv = MpvBackend(Path("/tmp/x.sock"), option_probe=None).build_argv("https://example.com/v", PlayerOptions())
    assert "--script-opts=ytdl_hook-all_formats=no" in argv


def test_curl_request_size_is_passed_only_to_an_mpv_that_knows_it() -> None:
    """mpv 0.40 exits on an unknown option, so --curl-max-request-size (mpv 0.42, libcurl) is passed only after the probe saw it."""
    old = MpvBackend(Path("/tmp/x.sock"), option_probe=None)
    assert not [a for a in old.build_argv("https://example.com/v", PlayerOptions()) if a.startswith("--curl")]
    new = MpvBackend(Path("/tmp/x.sock"), option_probe=None)
    new._known_options = frozenset({"--curl-max-request-size", "--vo"})
    assert f"--curl-max-request-size={CURL_MAX_REQUEST_SIZE}" in new.build_argv("https://example.com/v", PlayerOptions())


async def test_option_probe_reads_list_options_and_survives_a_missing_binary(tmp_path: Path) -> None:
    fake = tmp_path / "mpv"
    fake.write_text(
        "#!/bin/sh\n"
        "echo 'Options:'\n"
        "echo ' --curl-max-request-size           Integer64 (0 to 9223372036854775807) (default: 0)'\n"
        "echo ' --vo                              Object settings list'\n"
    )
    fake.chmod(0o755)
    assert await default_option_probe(str(fake)) == frozenset({"--curl-max-request-size", "--vo"})
    assert await default_option_probe(str(tmp_path / "missing")) == frozenset()


def test_the_hub_uses_pi_tvs_own_mpv_when_it_is_installed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    mp = monkeypatch
    mp.delenv("PITV_MPV", raising=False)
    mp.setenv("HOME", str(tmp_path))
    assert paths.mpv_binary() == "mpv"
    own = tmp_path / ".local" / "opt" / "mpv" / "bin" / "mpv"
    own.parent.mkdir(parents=True)
    own.write_text("#!/bin/sh\n")
    own.chmod(0o755)
    assert paths.mpv_binary() == str(own)
    mp.setenv("PITV_MPV", "mpv")
    assert paths.mpv_binary() == "mpv"
    assert os.access(own, os.X_OK)
