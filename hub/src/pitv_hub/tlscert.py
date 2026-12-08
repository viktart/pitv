"""Self-signed certificate for the optional TLS mode (E14-S02, hub side).

ECDSA P-256, 10 years, generated with the system ``openssl`` (argv list, no shell). The key is written 0600.
Clients pin the SHA-256 fingerprint of the DER certificate, which the hub reports in ``/info``.
"""

from __future__ import annotations

import hashlib
import os
import ssl
import subprocess
from pathlib import Path

CERT = "hub-cert.pem"
KEY = "hub-key.pem"


def fingerprint(cert_pem: str) -> str:
    """Lower-case hex SHA-256 of the DER certificate, grouped as aa:bb:cc."""
    h = hashlib.sha256(ssl.PEM_cert_to_DER_cert(cert_pem)).hexdigest()
    return ":".join(h[i : i + 2] for i in range(0, len(h), 2))


def ensure_cert(state_dir: Path, common_name: str = "pitv") -> tuple[Path, Path]:
    cert, key = state_dir / CERT, state_dir / KEY
    if cert.exists() and key.exists():
        return cert, key
    state_dir.mkdir(parents=True, exist_ok=True)
    argv = [
        "openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes",
        "-days", "3650", "-subj", f"/CN={common_name}", "-keyout", str(key), "-out", str(cert),
    ]  # fmt: skip
    r = subprocess.run(argv, capture_output=True, text=True, timeout=30, check=False)  # noqa: S603
    if r.returncode != 0:
        raise RuntimeError(f"openssl failed: {r.stderr.strip()[:200]}")
    os.chmod(key, 0o600)
    return cert, key
