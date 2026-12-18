from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import pytest

from pitv_hub.api.models import ApiError
from pitv_hub.backends.base import RunResult, WindowInfo
from pitv_hub.backends.fake import FakeInput, FakeProcess, FakeWindows
from pitv_hub.backends.process import AsyncioProcessBackend
from pitv_hub.backends.wtype import WtypeBackend, split_runs


def make() -> tuple[WtypeBackend, FakeProcess, FakeInput]:
    p, k = FakeProcess(), FakeInput()
    return WtypeBackend(p, k), p, k


async def test_wtype_gets_argv_with_double_dash_and_exact_text() -> None:
    b, p, _ = make()
    await b.type_text("zażółć gęślą jaźń 😀")
    assert p.calls[0][0] == "run"
    assert list(p.calls[0][1][0]) == ["wtype", "-k", "Shift_L", "--", "zażółć gęślą jaźń 😀"]


async def test_empty_text_is_noop_and_option_like_text_is_safe() -> None:
    b, p, _ = make()
    await b.type_text("")
    assert p.calls == []
    await b.type_text("--help")
    assert list(p.calls[0][1][0]) == ["wtype", "-k", "Shift_L", "--", "--help"]


async def test_oversize_text_rejected() -> None:
    b, _, _ = make()
    with pytest.raises(ApiError) as e:
        await b.type_text("a" * 4097)
    assert e.value.code == "invalid_args"


async def test_fallback_to_clipboard_paste_when_wtype_fails(caplog: pytest.LogCaptureFixture) -> None:
    b, p, k = make()
    p.results[("wtype", "-k", "Shift_L", "--", "hi")] = RunResult(1, "no virtual keyboard protocol")
    with caplog.at_level("WARNING"):
        await b.type_text("hi")
    assert [c[1][0][0] for c in p.calls] == ["wtype", "wl-copy"]
    assert k.events == [("combo", (("KEY_LEFTCTRL", "KEY_V"),))]
    assert any("falling back" in r.message for r in caplog.records)


async def test_both_failing_raises() -> None:
    b, p, _ = make()
    p.default_result = RunResult(1, "boom")
    with pytest.raises(ApiError):
        await b.type_text("x")


async def test_real_process_run_captures_output_and_exit_code() -> None:
    pb = AsyncioProcessBackend()
    r = await pb.run([sys.executable, "-c", "print('hello'); raise SystemExit(3)"], timeout=10)
    assert r.exit_code == 3
    assert "hello" in r.output
    assert not r.timed_out


async def test_real_process_timeout_kills() -> None:
    pb = AsyncioProcessBackend()
    r = await pb.run([sys.executable, "-c", "import time; time.sleep(30)"], timeout=0.3)
    assert r.timed_out


async def test_real_process_missing_binary_is_reported_not_raised() -> None:
    r = await AsyncioProcessBackend().run(["/nonexistent/binary-xyz"], timeout=2)
    assert r.exit_code == 127


async def test_spawn_and_exit_notification_and_terminate() -> None:
    import asyncio

    pb = AsyncioProcessBackend()
    exited: list[tuple[str, int]] = []
    pb.subscribe(lambda e: exited.append((e.name, e.code)))
    await pb.spawn([sys.executable, "-c", "import time; time.sleep(30)"], None, "sleeper")
    assert pb.is_running("sleeper")
    await pb.terminate("sleeper")
    await asyncio.sleep(0.1)
    assert not pb.is_running("sleeper")
    assert exited and exited[0][0] == "sleeper"


async def test_cancel_kills_the_whole_process_group() -> None:
    import asyncio
    import os
    import tempfile

    pb = AsyncioProcessBackend()
    pidfile = tempfile.mktemp(dir="/tmp")
    script = f"sleep 30 & echo $! > {pidfile}; wait"
    task = asyncio.create_task(pb.run(["bash", "-c", script], timeout=30))
    for _ in range(100):
        await asyncio.sleep(0.05)
        if os.path.exists(pidfile) and open(pidfile).read().strip():  # noqa: SIM115
            break
    child = int(open(pidfile).read())  # noqa: SIM115
    task.cancel()
    with __import__("contextlib").suppress(asyncio.CancelledError):
        await task
    await asyncio.sleep(0.2)
    with __import__("pytest").raises(ProcessLookupError):
        os.kill(child, 0)
    os.unlink(pidfile)


def test_split_runs_separates_characters_above_the_basic_plane() -> None:
    assert split_runs("ja😀😀ń") == [(False, "ja"), (True, "😀😀"), (False, "ń")]
    assert split_runs("zażółć") == [(False, "zażółć")]


async def test_emoji_are_pasted_in_a_browser_but_typed_in_a_terminal() -> None:
    """Found on the Pi: Brave turned wtype'd emoji into U+FFFD; terminals were fine."""
    for app_id, pasted in (("brave-browser", True), ("x-terminal-emulator", False)):
        p, k = FakeProcess(), FakeInput()
        b = WtypeBackend(p, k, windows=FakeWindows([WindowInfo(app_id, "", focused=True)]))
        await b.type_text("ja😀ń")
        names = [c[1][0][0] for c in p.calls]
        if pasted:
            assert names == ["wtype", "wl-copy", "wtype"], app_id
            assert list(p.calls[1][1][0]) == ["wl-copy", "--", "😀"]
            assert k.events == [("combo", (("KEY_LEFTCTRL", "KEY_V"),))]
        else:
            assert names == ["wtype"] and list(p.calls[0][1][0]) == ["wtype", "-k", "Shift_L", "--", "ja😀ń"] and k.events == []


async def test_a_daemonizing_program_returns_fast_and_its_child_survives(tmp_path: Path) -> None:
    """Found on the Pi: wl-copy forks a clipboard server; the plain runner waited out the timeout and killed it."""
    marker = tmp_path / "child-ran"
    script = f"import os,sys,time\nif os.fork()==0:\n    time.sleep(0.6); open({str(marker)!r},'w').write('x'); sys.exit(0)\nsys.exit(0)\n"
    r = await AsyncioProcessBackend().run([sys.executable, "-c", script], timeout=5, daemonizes=True)
    assert r.exit_code == 0 and not r.timed_out and r.duration_ms < 2000
    await asyncio.sleep(1.2)
    assert marker.exists()  # the forked child was not killed with the parent
