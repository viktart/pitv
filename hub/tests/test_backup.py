from __future__ import annotations

import io
import tarfile
from pathlib import Path

import pytest
from typer.testing import CliRunner

from pitv_hub.cli import app

runner = CliRunner()


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    cfg, state = tmp_path / "cfg", tmp_path / "state"
    cfg.mkdir()
    state.mkdir()
    monkeypatch.setenv("PITV_CONFIG_DIR", str(cfg))
    monkeypatch.setenv("PITV_STATE_DIR", str(state))
    (cfg / "config.yaml").write_text("hub: {}\n")
    (cfg / "apps.yaml").write_text("apps: []\n")
    (cfg / "secret-notes.txt").write_text("not part of the backup")
    return cfg, state


def test_backup_and_restore_roundtrip(env: tuple[Path, Path], tmp_path: Path) -> None:
    cfg, state = env
    (state / "devices.json").write_text("{}")
    out = tmp_path / "b.tgz"
    assert runner.invoke(app, ["backup", str(out), "--with-devices"]).exit_code == 0
    with tarfile.open(out) as t:
        assert sorted(t.getnames()) == ["apps.yaml", "config.yaml", "devices.json"]
    (cfg / "config.yaml").write_text("changed\n")
    assert runner.invoke(app, ["restore", str(out)]).exit_code == 0
    assert (cfg / "config.yaml").read_text() == "hub: {}\n"
    assert (cfg / "config.yaml.bak").read_text() == "changed\n"
    assert (state / "devices.json").stat().st_mode & 0o777 == 0o600


def test_restore_rejects_path_traversal_and_foreign_archives(env: tuple[Path, Path], tmp_path: Path) -> None:
    cfg, _ = env
    bad = tmp_path / "bad.tgz"
    with tarfile.open(bad, "w:gz") as t:
        data = b"x"
        info = tarfile.TarInfo("../evil.yaml")
        info.size = 1
        t.addfile(info, io.BytesIO(data))
    r = runner.invoke(app, ["restore", str(bad)])
    assert r.exit_code != 0
    assert not (cfg.parent / "evil.yaml").exists()
    junk = tmp_path / "junk.tgz"
    junk.write_bytes(b"not a tarball")
    assert runner.invoke(app, ["restore", str(junk)]).exit_code != 0
