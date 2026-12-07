"""Apps registry views (E06 adds launch/focus/close supervision on top)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..api import models as m

if TYPE_CHECKING:
    from ..app import HubContext


def list_apps(hub: HubContext) -> list[m.App]:
    return [m.App(id=a.id, title=a.title, icon=a.icon, kind=a.kind, running=False) for a in hub.config.bundle.apps]


def list_actions(hub: HubContext) -> list[m.Action]:
    hidden = set(hub.config.bundle.config.actions.hide_builtins)
    return [
        m.Action(id=a.id, title=a.title, icon=a.icon, confirm=a.confirm, output=a.output, group=a.group)
        for a in hub.config.bundle.actions
        if a.id not in hidden
    ]
