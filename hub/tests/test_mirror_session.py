from __future__ import annotations

import pytest

from pitv_hub.app import HubContext
from pitv_hub.services.mirror import MirrorSessionWatcher, parse_uxplay_line


@pytest.mark.parametrize(
    ("line", "want"),
    [
        ("Accepted IPv4 client on socket 12", ("connect", None)),
        ("connection closed", ("disconnect", None)),
        ("Client name: Kuba's iPhone", ("name", "Kuba's iPhone")),
        ("some unrelated log", None),
    ],
)
def test_parse(line: str, want: tuple[str, str | None] | None) -> None:
    assert parse_uxplay_line(line) == want


async def test_connect_sets_state_and_toasts_disconnect_clears(hub: HubContext) -> None:
    w = MirrorSessionWatcher(hub)
    await w.on_line("Client name: Kuba's iPhone")
    await w.on_line("Accepted IPv4 client on socket 9")
    st = hub.state.snapshot().mirroring.airplay
    assert st.active and st.client == "Kuba's iPhone"
    assert any(c[0] == "toast" and "Mirroring from Kuba's iPhone" in c[1][0] for c in hub.backends.overlay.calls)  # type: ignore[attr-defined]
    await w.on_line("connection closed")
    st = hub.state.snapshot().mirroring.airplay
    assert not st.active and st.client is None
