from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from pitv_hub.app import HubContext
from pitv_hub.tlscert import CERT, KEY, ensure_cert, fingerprint

pytestmark = pytest.mark.skipif(shutil.which("openssl") is None, reason="needs openssl")


def test_cert_is_created_once_with_a_private_key_and_stable_fingerprint(tmp_path: Path) -> None:
    cert, key = ensure_cert(tmp_path)
    assert cert.name == CERT and key.name == KEY
    assert key.stat().st_mode & 0o777 == 0o600
    first = fingerprint(cert.read_text())
    assert len(first.split(":")) == 32
    ensure_cert(tmp_path)  # second call must not regenerate
    assert fingerprint(cert.read_text()) == first


def test_info_reports_tls_and_fingerprint_only_when_enabled_and_cert_exists(hub: HubContext) -> None:
    assert hub.info().tls is False and hub.info().tls_fingerprint is None
    hub.config.bundle.config.hub.tls = True
    assert hub.info().tls is False  # enabled but no certificate yet
    ensure_cert(hub.config.state_dir)
    info = hub.info()
    assert info.tls is True and info.tls_fingerprint and info.tls_fingerprint.count(":") == 31
