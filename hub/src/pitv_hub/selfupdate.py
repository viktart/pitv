"""`pitvctl self-update` (E14-S05): pull, reinstall, restart, run doctor; roll back to the previous commit on failure."""

from __future__ import annotations

import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

Runner = Callable[[Sequence[str], Path], tuple[int, str]]


def default_runner(argv: Sequence[str], cwd: Path) -> tuple[int, str]:
    r = subprocess.run(list(argv), cwd=cwd, capture_output=True, text=True, timeout=900, check=False)  # noqa: S603
    return r.returncode, (r.stdout + r.stderr).strip()


@dataclass
class UpdateResult:
    ok: bool
    message: str
    steps: list[str] = field(default_factory=list)


def self_update(root: Path, run: Runner = default_runner) -> UpdateResult:
    steps: list[str] = []

    def do(label: str, *argv: str) -> tuple[int, str]:
        steps.append(label)
        return run(argv, root)

    if not (root / ".git").exists():
        return UpdateResult(False, f"{root} is not a git checkout; use tools/deploy.sh from the Mac instead", steps)
    code, previous = do("rev-parse", "git", "rev-parse", "HEAD")
    if code != 0:
        return UpdateResult(False, f"git rev-parse failed: {previous}", steps)
    code, out = do("pull", "git", "pull", "--ff-only")
    if code != 0:
        return UpdateResult(False, f"git pull failed (local changes?): {out[-200:]}", steps)
    code, now = do("rev-parse", "git", "rev-parse", "HEAD")
    if code == 0 and now == previous:
        return UpdateResult(True, "already up to date", steps)

    def reinstall() -> tuple[int, str]:
        c, o = do("install", "bash", str(root / "pi" / "install.sh"))
        if c != 0:
            return c, o
        c, o = do("restart", "systemctl", "--user", "restart", "pitv-hub.service")
        if c != 0:
            return c, o
        return do("doctor", "pitvctl", "doctor")

    code, out = reinstall()
    if code == 0:
        return UpdateResult(True, f"updated {previous[:8]} -> {now[:8]}", steps)
    do("rollback-checkout", "git", "checkout", "--detach", previous)
    rcode, _ = reinstall()
    tail = out[-200:]
    if rcode == 0:
        return UpdateResult(False, f"update failed ({tail}); rolled back to {previous[:8]}", steps)
    return UpdateResult(False, f"update failed ({tail}) and the rollback also failed; run pitvctl doctor", steps)
