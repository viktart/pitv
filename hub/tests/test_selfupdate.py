from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from pitv_hub.selfupdate import self_update


class Script:
    """Scripted runner: maps the first matching argv prefix to a list of (code, output) replies."""

    def __init__(self, replies: dict[str, list[tuple[int, str]]]) -> None:
        self.replies = replies
        self.calls: list[list[str]] = []

    def __call__(self, argv: Sequence[str], cwd: Path) -> tuple[int, str]:
        self.calls.append(list(argv))
        key = " ".join(argv[:2]) if argv[0] in {"git", "systemctl"} else Path(argv[0]).name if argv[0] != "bash" else Path(argv[1]).name
        q = self.replies.get(key)
        return q.pop(0) if q else (0, "")


def repo(tmp_path: Path) -> Path:
    (tmp_path / ".git").mkdir()
    return tmp_path


def test_not_a_checkout(tmp_path: Path) -> None:
    r = self_update(tmp_path, Script({}))
    assert not r.ok and "not a git checkout" in r.message


def test_already_up_to_date_does_not_reinstall(tmp_path: Path) -> None:
    s = Script({"git rev-parse": [(0, "abc12345"), (0, "abc12345")]})
    r = self_update(repo(tmp_path), s)
    assert r.ok and r.message == "already up to date" and "install" not in r.steps


def test_success_runs_install_restart_doctor(tmp_path: Path) -> None:
    s = Script({"git rev-parse": [(0, "aaaaaaaa1"), (0, "bbbbbbbb2")]})
    r = self_update(repo(tmp_path), s)
    assert r.ok and r.steps[-3:] == ["install", "restart", "doctor"] and "aaaaaaaa" in r.message


def test_failed_doctor_rolls_back_to_the_previous_commit(tmp_path: Path) -> None:
    s = Script({"git rev-parse": [(0, "aaaaaaaa1"), (0, "bbbbbbbb2")], "pitvctl": [(1, "FAIL mpv"), (0, "ok")]})
    r = self_update(repo(tmp_path), s)
    assert not r.ok and "rolled back to aaaaaaaa" in r.message
    assert ["git", "checkout", "--detach", "aaaaaaaa1"] in s.calls
    assert r.steps.count("install") == 2


def test_pull_failure_stops(tmp_path: Path) -> None:
    s = Script({"git pull": [(1, "local changes would be overwritten")]})
    s.replies["git rev-parse"] = [(0, "aaaa")]
    r = self_update(repo(tmp_path), s)
    assert not r.ok and "git pull failed" in r.message and "install" not in r.steps
