from __future__ import annotations

import io
import logging
import re

import pytest

from pitv_hub.logsetup import LogfmtFormatter, configure_logging, redact, request_id

from .conftest import Live


def test_redact_scrubs_bearer_tokens_query_tokens_and_auth_headers() -> None:
    assert "abc123" not in redact("Authorization: Bearer abc123")
    assert "abc123" not in redact("GET /ws?token=abc123 HTTP/1.1")
    assert "abc123" not in redact("headers={'authorization': 'Bearer abc123'}")
    assert "482913" not in redact("pairing code=482913")


def test_logfmt_line_shape(caplog: pytest.LogCaptureFixture) -> None:
    buf = io.StringIO()
    handler = logging.StreamHandler(buf)
    handler.setFormatter(LogfmtFormatter())
    logger = logging.getLogger("pitv.test_shape")
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    tok = request_id.set("r_ab12")
    try:
        logger.info("hello world", extra={"device": "d_1", "dur_ms": 3})
    finally:
        request_id.reset(tok)
        logger.removeHandler(handler)
    line = buf.getvalue().strip()
    assert re.match(
        r"^ts=\d{4}-\d\d-\d\dT[\d:.]+Z level=info component=pitv\.test_shape req=r_ab12 msg=\"hello world\" device=d_1 dur_ms=3$", line
    ), line


async def test_no_tokens_codes_or_auth_headers_in_logs(live: Live) -> None:
    """Full pair → authenticated HTTP → WebSocket flow with debug logging on; grep the output."""
    import json

    buf = io.StringIO()
    handler = configure_logging("DEBUG", stream=buf)
    try:
        device_id, token = await live.pair("Log Test Phone", "ios")
        code = live.overlay.calls[0][1][0]  # pairing_code(code, seconds)
        async with live.client(token) as c:
            await c.get("/api/v1/state")
            await c.get("/api/v1/devices")
        from websockets.asyncio.client import connect

        async with connect(f"{live.ws_url}?token={token}") as ws:  # also exercises the ?token= warning
            await ws.recv()
            await ws.send(json.dumps({"t": "cmd", "id": 1, "cmd": "system", "args": {"op": "status"}}))
            await ws.recv()
        async with live.client("wrong-token-value") as c:
            await c.get("/api/v1/state")
        live.hub.devices.revoke(device_id)
    finally:
        logging.getLogger().removeHandler(handler)
    out = buf.getvalue()
    assert out, "expected log output"
    assert "pairing started" in out and "device paired" in out
    assert token not in out
    assert "wrong-token-value" not in out
    assert code not in out.replace("0000000", "")  # a 6-digit code must never be logged
    assert "Bearer" not in out
    assert not re.search(r"authorization['\"]?\s*[:=]", out.lower())  # no header dumps (the word alone may appear in messages)
    assert "?token=[redacted]" in out  # uvicorn's own websocket log line is scrubbed by the redaction filter
