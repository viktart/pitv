from __future__ import annotations

import asyncio
from typing import Any

import pytest

from pitv_hub.api import models as m
from pitv_hub.api.auth import ADMIN_PRINCIPAL
from pitv_hub.api.commands import CommandContext
from pitv_hub.app import HubContext
from pitv_hub.backends.base import RunResult
from pitv_hub.backends.fake import FakeOverlay, FakeProcess, FakeSystem
from pitv_hub.config import ActionEntry


async def cmd(hub: HubContext, name: str, **a: Any) -> dict[str, Any]:
    return await hub.commands.dispatch(name, a, CommandContext(hub=hub, principal=ADMIN_PRINCIPAL, session="s"))


def add(hub: HubContext, **kw: Any) -> ActionEntry:
    a = ActionEntry(**kw)
    hub.config.bundle.actions.append(a)
    return a


async def finished(hub: HubContext, q: Any, n: int = 1) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    while len(out) < n:
        item = await asyncio.wait_for(q.get(), 3)
        if item and item.get("evt") == "action_finished":
            out.append(item["data"])
    return out


@pytest.fixture
def procs(hub: HubContext) -> FakeProcess:
    assert isinstance(hub.backends.process, FakeProcess)
    return hub.backends.process


async def test_run_emits_finished_with_output_tail_and_toast(hub: HubContext, procs: FakeProcess) -> None:
    q = hub.bus.subscribe("t")
    procs.results[("echo", "hello from the fake hub")] = RunResult(0, "hello from the fake hub\n")
    r = await cmd(hub, "action", id="hello")
    ev = (await finished(hub, q))[0]
    assert ev["run_id"] == r["run_id"] and ev["id"] == "hello" and ev["exit_code"] == 0
    assert ev["output_tail"].startswith("hello")
    assert isinstance(hub.backends.overlay, FakeOverlay) and hub.backends.overlay.toasts[-1] == ("hello from the fake hub", "info")


async def test_failure_toast_and_exit_code(hub: HubContext, procs: FakeProcess) -> None:
    add(hub, id="bad", title="Bad", command=["false"], output="toast")
    procs.results[("false",)] = RunResult(3, "")
    q = hub.bus.subscribe("t")
    await cmd(hub, "action", id="bad")
    assert (await finished(hub, q))[0]["exit_code"] == 3
    assert hub.backends.overlay.toasts[-1] == ("Failed (3)", "error")  # type: ignore[attr-defined]


async def test_output_none_sends_no_tail(hub: HubContext, procs: FakeProcess) -> None:
    add(hub, id="quiet", title="Q", command=["quiet"], output="none")
    procs.results[("quiet",)] = RunResult(0, "secret output")
    q = hub.bus.subscribe("t")
    await cmd(hub, "action", id="quiet")
    assert (await finished(hub, q))[0]["output_tail"] is None


async def test_env_cwd_and_shell_go_through_bash_lc(hub: HubContext, procs: FakeProcess) -> None:
    add(hub, id="sh", title="S", shell="echo $X | tr a-z A-Z", env={"X": "1"}, cwd="/tmp", output="sheet")
    q = hub.bus.subscribe("t")
    await cmd(hub, "action", id="sh")
    await finished(hub, q)
    run = next(c for c in procs.calls if c[0] == "run")
    assert list(run[1][0]) == ["bash", "-lc", "echo $X | tr a-z A-Z"]
    assert procs.last_run_env == {"X": "1"} and procs.last_run_cwd == "/tmp"


async def test_confirm_required(hub: HubContext) -> None:
    with pytest.raises(m.ApiError) as e:
        await cmd(hub, "action", id="danger")
    assert e.value.code == "invalid_args"
    await cmd(hub, "action", id="danger", confirm=True)


async def test_unknown_action_and_unknown_run(hub: HubContext) -> None:
    for name, args in (("action", {"id": "nope"}), ("action_cancel", {"run_id": "r_zzz"})):
        with pytest.raises(m.ApiError) as e:
            await cmd(hub, name, **args)
        assert e.value.code == "not_found"


async def test_same_action_twice_is_busy_and_cancel_ends_it(hub: HubContext, procs: FakeProcess) -> None:
    add(hub, id="slow", title="Slow", command=["sleep", "9"], output="sheet")
    procs.run_delay_s = 5
    q = hub.bus.subscribe("t")
    r = await cmd(hub, "action", id="slow")
    with pytest.raises(m.ApiError) as e:
        await cmd(hub, "action", id="slow")
    assert e.value.code == "busy"
    await asyncio.sleep(0.05)
    await cmd(hub, "action_cancel", run_id=r["run_id"])
    ev = (await finished(hub, q))[0]
    assert ev["exit_code"] == -15
    await cmd(hub, "action", id="slow")  # free again


async def test_at_most_four_concurrent_runs(hub: HubContext, procs: FakeProcess) -> None:
    procs.run_delay_s = 5
    for i in range(5):
        add(hub, id=f"a{i}", title="A", command=["x"])
    for i in range(4):
        await cmd(hub, "action", id=f"a{i}")
    with pytest.raises(m.ApiError) as e:
        await cmd(hub, "action", id="a4")
    assert e.value.code == "busy"
    assert hub.actions_service is not None
    await hub.actions_service.stop()


async def test_timeout_reports_124(hub: HubContext, procs: FakeProcess) -> None:
    add(hub, id="to", title="T", command=["sleep", "9"], timeout_s=1, output="sheet")
    procs.run_delay_s = 5
    q = hub.bus.subscribe("t")
    await cmd(hub, "action", id="to")
    assert (await finished(hub, q))[0]["exit_code"] == 124


async def test_builtins_are_listed_hideable_and_work(hub: HubContext) -> None:
    assert hub.actions_service is not None
    ids = [a.id for a in hub.actions_service.list_actions()]
    assert {"sys.update-ytdlp", "sys.restart-hub", "sys.reboot", "sys.shutdown", "sys.airplay-toggle", "sys.tv-off"} <= set(ids)
    hub.config.bundle.config.actions.hide_builtins = ["sys.reboot"]
    assert "sys.reboot" not in [a.id for a in hub.actions_service.list_actions()]
    with pytest.raises(m.ApiError):
        await cmd(hub, "action", id="sys.reboot", confirm=True)
    with pytest.raises(m.ApiError):
        await cmd(hub, "action", id="sys.restart-hub")  # confirm needed
    q = hub.bus.subscribe("t")
    await cmd(hub, "action", id="sys.restart-hub", confirm=True)
    await finished(hub, q)
    assert isinstance(hub.backends.system, FakeSystem) and ("restart_hub", ()) in hub.backends.system.calls
