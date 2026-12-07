"""Run the real ``pitv-hub`` process (fake backends): startup, admin socket, SIGHUP, SIGTERM, bad config."""

from __future__ import annotations

import os
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class Proc:
    def __init__(self, popen: subprocess.Popen[str], port: int, run_dir: Path, cfg: Path, state: Path) -> None:
        self.popen, self.port, self.run_dir, self.cfg, self.state = popen, port, run_dir, cfg, state

    def wait_ready(self, timeout: float = 15) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.popen.poll() is not None:
                raise AssertionError(f"hub exited early: {self.popen.stdout.read() if self.popen.stdout else ''}")
            try:
                if httpx.get(f"http://127.0.0.1:{self.port}/api/v1/info", timeout=1).status_code == 200:
                    return
            except httpx.HTTPError:
                time.sleep(0.1)
        raise AssertionError("hub did not become ready")


@pytest.fixture
def hub_proc(tmp_path: Path) -> Iterator[Proc]:
    run_dir = Path(tempfile.mkdtemp(prefix="pitv-main-", dir="/tmp"))
    cfg, state = tmp_path / "cfg", tmp_path / "state"
    port = free_port()
    env = {**os.environ, "PITV_RUNTIME_DIR": str(run_dir), "PITV_STATE_DIR": str(state), "PITV_CONFIG_DIR": str(cfg)}
    p = subprocess.Popen(
        [sys.executable, "-m", "pitv_hub", "--fake", "--no-advertise", "--port", str(port)],
        env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )  # fmt: skip
    proc = Proc(p, port, run_dir, cfg, state)
    try:
        proc.wait_ready()
        yield proc
    finally:
        if p.poll() is None:
            p.kill()
        p.wait(timeout=5)
        if p.stdout:
            p.stdout.close()


def test_startup_creates_config_admin_socket_and_private_files(hub_proc: Proc) -> None:
    assert (hub_proc.cfg / "config.yaml").exists()
    sock = hub_proc.run_dir / "hub.sock"
    assert stat.S_IMODE(os.stat(sock).st_mode) == 0o600
    assert stat.S_IMODE(os.stat(hub_proc.state / "admin.token").st_mode) == 0o600
    # pitvctl works against the running process
    env = {**os.environ, "PITV_RUNTIME_DIR": str(hub_proc.run_dir), "PITV_STATE_DIR": str(hub_proc.state)}
    out = subprocess.run(
        [sys.executable, "-m", "pitv_hub.cli", "status", "--json"], env=env, capture_output=True, text=True, timeout=20, check=False
    )
    assert out.returncode == 0, out.stderr
    assert '"name": "Pi TV"' in out.stdout


def test_sighup_reloads_config(hub_proc: Proc) -> None:
    (hub_proc.cfg / "apps.yaml").write_text("apps:\n  - {id: only, title: Only, kind: browser}\n")
    hub_proc.popen.send_signal(signal.SIGHUP)
    env = {**os.environ, "PITV_RUNTIME_DIR": str(hub_proc.run_dir), "PITV_STATE_DIR": str(hub_proc.state)}
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        r = subprocess.run(
            [sys.executable, "-m", "pitv_hub.cli", "status", "--json"], env=env, capture_output=True, text=True, timeout=20, check=False
        )
        if '"apps_version": 2' in r.stdout:
            return
        time.sleep(0.2)
    raise AssertionError("SIGHUP did not reload the config")


def test_sigterm_shuts_down_cleanly_and_removes_the_socket(hub_proc: Proc) -> None:
    hub_proc.popen.send_signal(signal.SIGTERM)
    assert hub_proc.popen.wait(timeout=10) == 0
    assert not (hub_proc.run_dir / "hub.sock").exists()


def test_invalid_config_exits_nonzero_naming_file_and_field(tmp_path: Path) -> None:
    cfg = tmp_path / "cfg"
    cfg.mkdir()
    (cfg / "config.yaml").write_text("playback:\n  max_height: tall\n")
    env = {**os.environ, "PITV_CONFIG_DIR": str(cfg), "PITV_STATE_DIR": str(tmp_path / "s"), "PITV_RUNTIME_DIR": str(tmp_path / "r")}
    r = subprocess.run(
        [sys.executable, "-m", "pitv_hub", "--fake", "--no-advertise"], env=env, capture_output=True, text=True, timeout=20, check=False
    )
    assert r.returncode == 1
    assert "config.yaml: playback.max_height" in r.stderr


def test_fake_mode_prints_the_pairing_code_in_the_terminal_not_the_log(hub_proc: Proc) -> None:
    r = httpx.post(f"http://127.0.0.1:{hub_proc.port}/api/v1/pair/start", json={"device_name": "Phone", "platform": "ios"}, timeout=5)
    assert r.status_code == 200
    time.sleep(0.3)
    hub_proc.popen.send_signal(signal.SIGTERM)
    out, _ = hub_proc.popen.communicate(timeout=10)
    assert "PAIRING CODE:" in out  # the fake hub's stand-in for the TV
    banner = next(line for line in out.splitlines() if "PAIRING CODE" in line)
    code = banner.split("PAIRING CODE:")[1].split()[0]
    log_lines = [line for line in out.splitlines() if line.startswith("ts=")]
    assert log_lines and all(code not in line for line in log_lines)
