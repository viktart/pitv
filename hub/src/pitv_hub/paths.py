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


def mpv_binary() -> str:
    """Pi TV's own mpv (E04-S13, ADR-021: `pi/install.sh --only mpv-deps,mpv-build`) when it is installed, else the system mpv.

    ``PITV_MPV`` overrides (``PITV_MPV=mpv`` forces the system one). Read when the hub starts.
    """
    env = os.environ.get("PITV_MPV")
    if env:
        return env
    own = Path.home() / ".local" / "opt" / "mpv" / "bin" / "mpv"
    return str(own) if os.access(own, os.X_OK) else "mpv"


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


def repo_root() -> Path:
    """The checkout this code runs from: ``$PITV_ROOT``, else the source tree's repo root, else ``~/pitv``.

    The source tree is the repo root for an editable install (Mac dev, and ``uv sync`` on the Pi); an installed
    wheel has no ``pi/`` folder next to it, so it falls back to the deployed checkout.
    """
    env = os.environ.get("PITV_ROOT")
    if env:
        return Path(env).expanduser()
    here = Path(__file__).resolve().parents[3]
    return here if (here / "pi").is_dir() else pitv_root()


def pitv_root() -> Path:
    """Deployed checkout (``~/pitv``), or ``$PITV_ROOT``."""
    env = os.environ.get("PITV_ROOT")
    return Path(env).expanduser() if env else Path.home() / "pitv"
