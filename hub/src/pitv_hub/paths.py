"""Filesystem locations (architecture.md §3.3). Env vars override for tests and the fake hub."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path


def config_dir() -> Path:
    env = os.environ.get("PITV_CONFIG_DIR")
    return Path(env).expanduser() if env else Path.home() / ".config" / "pitv"


def state_dir() -> Path:
    env = os.environ.get("PITV_STATE_DIR")
    return Path(env).expanduser() if env else Path.home() / ".local" / "state" / "pitv"


def runtime_dir() -> Path:
    """Directory for sockets (`hub.sock`, `mpv.sock`, `overlay.sock`)."""
    env = os.environ.get("PITV_RUNTIME_DIR")
    if env:
        return Path(env).expanduser()
    xdg = os.environ.get("XDG_RUNTIME_DIR")
    if xdg:
        return Path(xdg) / "pitv"
    return Path(tempfile.gettempdir()) / f"pitv-{os.getuid()}"


def admin_socket() -> Path:
    return runtime_dir() / "hub.sock"


def admin_token_file() -> Path:
    return state_dir() / "admin.token"


def devices_file() -> Path:
    return state_dir() / "devices.json"


def pitv_root() -> Path:
    """Deployed checkout (``~/pitv``), or ``$PITV_ROOT``."""
    env = os.environ.get("PITV_ROOT")
    return Path(env).expanduser() if env else Path.home() / "pitv"
