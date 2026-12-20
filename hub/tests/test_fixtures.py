"""Contract test: ``protocol/fixtures/*.json`` validate against the pydantic models (ADR-011, E02-S04).

The same files are decoded by the Swift (``PiTVKit``) and Kotlin (``:core``) test suites using
``protocol/fixtures/index.json`` to pick the type.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel, TypeAdapter

from pitv_hub.api import models as m

FIXTURES = Path(__file__).resolve().parents[2] / "protocol" / "fixtures"
INDEX: dict[str, dict[str, Any]] = json.loads((FIXTURES / "index.json").read_text())["fixtures"]

KIND_MODELS: dict[str, type[BaseModel]] = {
    "http.info": m.Info,
    "http.pair_start.request": m.PairStartRequest,
    "http.pair_start.response": m.PairStartResponse,
    "http.pair_confirm.request": m.PairConfirmRequest,
    "http.pair_confirm.response": m.PairConfirmResponse,
    "http.play.request": m.PlayRequest,
    "http.play.response": m.PlayResponse,
    "http.play_options": m.PlayOptions,
    "http.apps.response": m.AppsResponse,
    "http.actions.response": m.ActionsResponse,
    "http.devices.response": m.DevicesResponse,
    "http.bluetooth": m.BluetoothState,
    "http.system_status": m.SystemStatus,
    "http.error": m.ErrorResponse,
    "ws.hello": m.Hello,
    "ws.evt": m.Evt,
    "ws.ack": m.Ack,
    "ws.pong": m.Pong,
    "ws.client.ping": m.Ping,
    "ws.client.cmd": m.Cmd,
}
POINTER = TypeAdapter(m.PointerMove | m.PointerScroll | m.PointerButton)


def strip_none(value: Any) -> Any:
    """null and an absent key are equivalent on the wire."""
    if isinstance(value, dict):
        return {k: strip_none(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [strip_none(v) for v in value]
    return value


def test_every_fixture_file_is_indexed_and_vice_versa() -> None:
    on_disk = {p.name for p in FIXTURES.glob("*.json")} - {"index.json"}
    assert on_disk == set(INDEX)


def test_every_command_in_the_catalog_has_a_fixture() -> None:
    covered = {json.loads((FIXTURES / n).read_text())["cmd"] for n, e in INDEX.items() if e["kind"] == "ws.client.cmd"}
    # close_app and action_cancel share models with launch / are trivial; the rest must be covered
    assert covered >= set(m.COMMAND_ARGS) - {"close_app", "action_cancel"}


@pytest.mark.parametrize("name", sorted(INDEX))
def test_fixture_validates_and_round_trips(name: str) -> None:
    entry = INDEX[name]
    raw = json.loads((FIXTURES / name).read_text())
    kind = entry["kind"]
    lenient = bool(entry.get("lenient"))

    if kind == "ws.client.pointer":
        model: BaseModel = POINTER.validate_python(raw)
    else:
        model = KIND_MODELS[kind].model_validate(raw)

    if kind == "ws.evt":
        assert isinstance(model, m.Evt)
        payload = m.EVENT_MODELS[model.evt].model_validate(model.data)
        if not lenient:
            assert strip_none(payload.model_dump(mode="json")) == strip_none(raw["data"])
    if kind == "ws.client.cmd":
        assert isinstance(model, m.Cmd)
        args = m.COMMAND_ARGS[model.cmd].model_validate(model.args)
        dumped = args.model_dump(mode="json")
        for key, value in raw["args"].items():  # defaults may be added; given keys must survive
            assert dumped[key] == value
    if not lenient:
        assert strip_none(model.model_dump(mode="json")) == strip_none(raw)


def test_unknown_fields_are_ignored() -> None:
    raw = json.loads((FIXTURES / "hello_unknown_fields.json").read_text())
    hello = m.Hello.model_validate(raw)
    assert hello.state.apps_version == 3
