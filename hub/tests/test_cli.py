"""``pitvctl`` against a real hub on a Unix socket (E02-S07)."""

from __future__ import annotations

import asyncio
import contextlib
import json
import shutil
import tempfile
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
import uvicorn
from typer.testing import CliRunner

from pitv_hub.api.http import create_app
from pitv_hub.app import HubContext
from pitv_hub.cli import app as cli_app

from .conftest import Live

runner = CliRunner()


@pytest.fixture
async def admin(hub: HubContext, dirs: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[Path]:
    _, state = dirs
    run_dir = Path(tempfile.mkdtemp(prefix="pitv-test-", dir="/tmp"))  # short path: AF_UNIX limit
    monkeypatch.setenv("PITV_RUNTIME_DIR", str(run_dir))
    monkeypatch.setenv("PITV_STATE_DIR", str(state))
    sock = run_dir / "hub.sock"
    server = uvicorn.Server(
        uvicorn.Config(
            create_app(hub, "admin"), uds=str(sock), log_config=None, lifespan="off", ws_ping_interval=None, ws_ping_timeout=None
        )
    )
    server.capture_signals = contextlib.nullcontext  # type: ignore[method-assign,assignment]
    task = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.01)
    try:
        yield sock
    finally:
        server.should_exit = True
        await task
        shutil.rmtree(run_dir, ignore_errors=True)


async def pitvctl(*args: str) -> tuple[int, str, str]:
    result = await asyncio.to_thread(runner.invoke, cli_app, list(args))
    return result.exit_code, result.stdout, result.stderr


async def test_status_json_over_the_admin_socket(admin: Path) -> None:
    code, out, _ = await pitvctl("status", "--json")
    assert code == 0
    data = json.loads(out)
    assert data["info"]["name"] == "Pi TV"
    assert data["state"]["playback"]["status"] == "idle"
    assert data["system"]["hub_version"] == "0.1.0"


async def test_status_human_readable(admin: Path) -> None:
    code, out, _ = await pitvctl("status")
    assert code == 0 and "Pi TV" in out and "playback:" in out


async def test_admin_socket_is_private_to_the_user_by_token(admin: Path, hub: HubContext) -> None:
    import httpx

    transport = httpx.AsyncHTTPTransport(uds=str(admin))
    async with httpx.AsyncClient(transport=transport, base_url="http://x") as c:
        assert (await c.get("/api/v1/state")).status_code == 401  # needs admin.token
        assert (await c.get("/api/v1/info")).status_code == 200


async def test_devices_add_list_revoke(admin: Path, hub: HubContext) -> None:
    code, out, _ = await pitvctl("devices", "add", "--name", "iPhone Shortcut")
    assert code == 0
    token = out.strip().splitlines()[-1]
    dev = hub.devices.authenticate(token)
    assert dev is not None and dev.name == "iPhone Shortcut"
    code, out, _ = await pitvctl("devices", "list", "--json")
    listed = json.loads(out)["devices"]
    assert [d["name"] for d in listed] == ["iPhone Shortcut"]
    code, out, _ = await pitvctl("devices", "revoke", dev.id)
    assert code == 0 and hub.devices.authenticate(token) is None
    code, _, err = await pitvctl("devices", "revoke", dev.id)
    assert code == 1 and "not_found" in err


async def test_pair_prints_the_current_code(admin: Path, hub: HubContext) -> None:
    code, out, _ = await pitvctl("pair")
    assert code == 0 and "No pairing in progress" in out
    await hub.pairing.start("192.168.1.5", "Kuba's iPhone", "ios")
    code, out, _ = await pitvctl("pair")
    assert code == 0 and "Kuba's iPhone" in out and "code " in out


async def test_reload_applies_changed_apps(admin: Path, hub: HubContext, dirs: tuple[Path, Path]) -> None:
    cfg, _ = dirs
    (cfg / "apps.yaml").write_text("apps:\n  - {id: only, title: Only, kind: browser}\n")
    code, out, _ = await pitvctl("reload")
    assert code == 0 and "apps" in out
    assert [a.id for a in hub.config.bundle.apps] == ["only"]
    (cfg / "apps.yaml").write_text("apps: nope\n")
    code, _, err = await pitvctl("reload")
    assert code == 1 and "apps.yaml" in err


async def test_invalid_args_come_back_as_errors(admin: Path) -> None:
    code, _, err = await pitvctl("key")
    assert code == 1 and "invalid_args" in err


async def test_doctor_json_in_fake_mode(admin: Path, hub: HubContext, live: Live) -> None:
    hub.config.bundle.config.hub.port = live.port  # make the "port listening" check meaningful
    code, out, _ = await pitvctl("doctor", "--json")
    data = json.loads(out)
    assert code == 0 and data["ok"] is True
    assert {c["status"] for c in data["checks"]} <= {"ok", "skipped"}
    code, out, _ = await pitvctl("doctor")
    assert "[ok  ] hub.running" in out and "[skip]" in out


async def test_hub_not_running_message(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("PITV_RUNTIME_DIR", str(tmp_path / "nothing-here"))
    monkeypatch.setenv("PITV_STATE_DIR", str(tmp_path))
    code, _, err = await pitvctl("status")
    assert code == 1 and "hub not reachable" in err
    code, out, _ = await pitvctl("doctor")  # still useful without a hub
    assert code == 1 and "hub.running" in out and "FAIL" in out


def test_push_enable_validates_the_key_and_installs_it_with_mode_0600(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    state = tmp_path / "state"
    monkeypatch.setenv("PITV_STATE_DIR", str(state))
    key = tmp_path / "AuthKey_X.p8"
    key.write_bytes(
        ec.generate_private_key(ec.SECP256R1()).private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        )
    )
    runner = CliRunner()
    bad = tmp_path / "bad.p8"
    bad.write_text("nope")
    r = runner.invoke(cli_app, ["push", "enable", "--key", str(bad), "--key-id", "K", "--team-id", "T", "--bundle-id", "com.example.app"])
    assert r.exit_code != 0 and "cannot use that key" in r.output
    assert not (state / "push.json").exists()
    r = runner.invoke(
        cli_app, ["push", "enable", "--key", str(key), "--key-id", "K", "--team-id", "T", "--bundle-id", "com.example.app", "--no-titles"]
    )
    assert "Delete your own copy" in r.output
    assert (state / "apns" / "AuthKey.p8").stat().st_mode & 0o777 == 0o600
    assert (state / "push.json").stat().st_mode & 0o777 == 0o600
    saved = json.loads((state / "push.json").read_text())
    assert saved["enabled"] and saved["bundle_id"] == "com.example.app" and saved["no_titles"] and "AuthKey" not in json.dumps(saved)
