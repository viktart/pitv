from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
import yaml

from pitv_hub import paths
from pitv_hub.config import APPS_FILE, CONFIG_FILE, ConfigError, ConfigManager


def make(tmp_path: Path, fake: bool = False) -> ConfigManager:
    return ConfigManager(config_dir=tmp_path / "cfg", state_dir=tmp_path / "state", fake=fake)


def test_missing_files_fall_back_to_defaults(tmp_path: Path) -> None:
    cm = make(tmp_path)
    bundle = cm.load()
    assert bundle.config.playback.max_height == 1080
    assert bundle.config.playback.codec_preference == ["avc1", "vp9", "av01"]
    assert [a.id for a in bundle.apps][:2] == ["youtube", "browser"]
    assert {a.id for a in bundle.actions} >= {"update-ytdlp", "terminal"}


def test_first_run_writes_config_with_generated_hub_id(tmp_path: Path) -> None:
    cm = make(tmp_path)
    cm.load()
    written = yaml.safe_load((tmp_path / "cfg" / CONFIG_FILE).read_text())
    assert len(written["hub"]["id"]) == 36
    assert cm.hub_id == written["hub"]["id"]
    # a second load keeps the same id
    cm2 = make(tmp_path)
    cm2.load()
    assert cm2.hub_id == cm.hub_id


def test_seeded_config_keeps_installer_id(tmp_path: Path) -> None:
    (tmp_path / "cfg").mkdir()
    (tmp_path / "cfg" / CONFIG_FILE).write_text('hub:\n  id: "seeded-id"\n  name: "Living room"\n  port: 9000\n')
    cm = make(tmp_path)
    cm.load()
    assert cm.hub_id == "seeded-id"
    assert cm.bundle.config.hub.port == 9000


def test_hub_id_falls_back_to_state_file_when_config_has_none(tmp_path: Path) -> None:
    (tmp_path / "cfg").mkdir()
    (tmp_path / "cfg" / CONFIG_FILE).write_text("hub:\n  name: X\n")
    cm = make(tmp_path)
    cm.load()
    first = cm.hub_id
    assert first
    assert cm.hub_id == first
    assert (tmp_path / "state" / "hub.id").read_text().strip() == first


def test_env_var_overrides_config_dir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("PITV_CONFIG_DIR", str(tmp_path / "custom"))
    assert paths.config_dir() == tmp_path / "custom"


def test_validation_error_names_file_and_field_path(tmp_path: Path) -> None:
    (tmp_path / "cfg").mkdir()
    (tmp_path / "cfg" / APPS_FILE).write_text(
        "apps:\n  - {id: ok, title: Ok, kind: command, command: [echo]}\n  - {id: broken, title: B, kind: command}\n"
    )
    with pytest.raises(ConfigError) as exc:
        make(tmp_path).load()
    assert "apps.yaml" in str(exc.value)
    assert "apps.1" in str(exc.value)
    assert exc.value.file == "apps.yaml"


def test_unknown_key_and_bad_type_are_reported(tmp_path: Path) -> None:
    (tmp_path / "cfg").mkdir()
    (tmp_path / "cfg" / CONFIG_FILE).write_text("playback:\n  max_height: tall\n  bogus: 1\n")
    with pytest.raises(ConfigError) as exc:
        make(tmp_path).load()
    msg = str(exc.value)
    assert "config.yaml: playback.max_height" in msg
    assert "config.yaml: playback.bogus" in msg


def test_invalid_yaml_and_unknown_browser_reference(tmp_path: Path) -> None:
    (tmp_path / "cfg").mkdir()
    (tmp_path / "cfg" / CONFIG_FILE).write_text("hub: [unclosed\n")
    with pytest.raises(ConfigError, match="invalid YAML"):
        make(tmp_path).load()
    (tmp_path / "cfg" / CONFIG_FILE).write_text("hub: {}\n")
    (tmp_path / "cfg" / APPS_FILE).write_text("apps:\n  - {id: n, title: N, kind: web, url: 'https://x', browser: nope}\n")
    with pytest.raises(ConfigError, match=r"apps\.0\.browser"):
        make(tmp_path).load()


def test_action_needs_exactly_one_runner(tmp_path: Path) -> None:
    (tmp_path / "cfg").mkdir()
    (tmp_path / "cfg" / "actions.yaml").write_text("actions:\n  - {id: a, title: A, command: [echo], shell: 'echo hi'}\n")
    with pytest.raises(ConfigError, match=r"exactly one"):
        make(tmp_path).load()


def test_reload_rejects_invalid_file_and_keeps_old_config(tmp_path: Path) -> None:
    cm = make(tmp_path)
    cm.load()
    before = cm.bundle
    (tmp_path / "cfg" / APPS_FILE).write_text("apps: [oops]\n")
    with pytest.raises(ConfigError):
        cm.reload()
    assert cm.bundle is before
    assert cm.apps_version == 1


def test_reload_bumps_versions_and_calls_back(tmp_path: Path) -> None:
    cm = make(tmp_path)
    seen = []
    cm.on_reload = seen.append
    cm.load()
    (tmp_path / "cfg" / APPS_FILE).write_text("apps:\n  - {id: only, title: Only, kind: browser}\n")
    result = cm.reload()
    assert result.apps_changed and not result.actions_changed and not result.config_changed
    assert cm.apps_version == 2
    assert cm.actions_version == 1
    assert seen == [result]
    assert cm.reload().any is False  # no change -> no version bump
    assert cm.apps_version == 2


def test_fake_mode_defaults_have_three_apps_and_two_actions(tmp_path: Path) -> None:
    bundle = make(tmp_path, fake=True).load()
    assert len(bundle.apps) == 3
    assert len(bundle.actions) == 2


async def test_file_watch_debounces_and_reloads(tmp_path: Path) -> None:
    cm = make(tmp_path)
    cm.load()
    task = asyncio.create_task(cm.watch(interval=0.02, debounce=0.15))
    try:
        apps = tmp_path / "cfg" / APPS_FILE
        # three quick writes -> a single reload after the debounce
        for n in range(3):
            apps.write_text(f"apps:\n  - {{id: a{n}, title: A{n}, kind: browser}}\n")
            await asyncio.sleep(0.03)
        await asyncio.sleep(0.5)
        assert cm.apps_version == 2
        assert [a.id for a in cm.bundle.apps] == ["a2"]
        # an invalid write is rejected, the last good config stays
        apps.write_text("apps: 5\n")
        await asyncio.sleep(0.5)
        assert [a.id for a in cm.bundle.apps] == ["a2"]
        assert cm.apps_version == 2
    finally:
        task.cancel()
