"""logfmt logging to stdout (journald) with secret redaction (CLAUDE.md, NFR-SEC-01).

``ts=… level=info component=pitv.pairing req=r_ab12 msg="paired" device=d_1 dur_ms=3``

Never log tokens, pairing codes, Authorization headers or Cookie/Set-Cookie headers: callers must not pass them, and
:class:`RedactFilter` scrubs ``Bearer …``, ``token=…`` and ``Authorization:`` patterns as a safety net.
"""

from __future__ import annotations

import contextvars
import logging
import re
import sys
from datetime import UTC, datetime
from typing import Any, TextIO

request_id: contextvars.ContextVar[str | None] = contextvars.ContextVar("request_id", default=None)

_RESERVED = set(logging.LogRecord("", 0, "", 0, "", None, None).__dict__) | {"message", "asctime", "taskName"}
_BEARER = re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]+")
_TOKEN_KV = re.compile(r"(?i)\b(token|authorization|access_token)=\S+")
_AUTH_HDR = re.compile(r"(?i)(authorization['\"]?\s*[:=]\s*['\"]?)[^\s'\",}]+(\s+[^\s'\",}]+)?")
_CODE_KV = re.compile(r"(?i)\b(pairing[_ ]?code|code)=\S+")
_COOKIE_HDR = re.compile(r"(?i)((?:set-)?cookie['\"]?\s*[:=]\s*['\"]?)[^\r\n'\"]+")
_SESSION_KV = re.compile(r"(?i)\b(pitv_session)=[^\s;,'\"]+")


def redact(text: str) -> str:
    text = _BEARER.sub(r"\1[redacted]", text)
    text = _AUTH_HDR.sub(r"\1[redacted]", text)
    text = _TOKEN_KV.sub(r"\1=[redacted]", text)
    text = _COOKIE_HDR.sub(r"\1[redacted]", text)
    text = _SESSION_KV.sub(r"\1=[redacted]", text)
    return _CODE_KV.sub(r"\1=[redacted]", text)


class RedactFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact(record.getMessage())
        record.args = None
        return True


def _quote(value: Any) -> str:
    s = str(value)
    if s == "" or any(c in s for c in ' ="\\\n\t'):
        return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\t", " ") + '"'
    return s


class LogfmtFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        ts = datetime.fromtimestamp(record.created, UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
        parts = [f"ts={ts}", f"level={record.levelname.lower()}", f"component={record.name}"]
        rid = request_id.get()
        if rid:
            parts.append(f"req={rid}")
        parts.append(f"msg={_quote(redact(record.getMessage()))}")
        for key, val in record.__dict__.items():
            if key not in _RESERVED and not key.startswith("_"):
                parts.append(f"{key}={_quote(redact(str(val)))}")
        if record.exc_info:
            parts.append(f"exc={_quote(redact(self.formatException(record.exc_info)))}")
        return " ".join(parts)


def configure_logging(level: str = "INFO", stream: TextIO | None = None) -> logging.Handler:
    """Install the logfmt handler on the root logger (idempotent) and silence uvicorn's access log."""
    handler = logging.StreamHandler(stream or sys.stdout)
    handler.setFormatter(LogfmtFormatter())
    handler.addFilter(RedactFilter())
    handler.set_name("pitv-logfmt")
    root = logging.getLogger()
    for h in list(root.handlers):
        if h.get_name() == "pitv-logfmt":
            root.removeHandler(h)
    root.addHandler(handler)
    root.setLevel(level.upper())
    # uvicorn's access log would include query strings (?token=…); we log requests ourselves.
    logging.getLogger("uvicorn.access").disabled = True
    logging.getLogger("uvicorn.error").handlers.clear()
    logging.getLogger("uvicorn.error").propagate = True
    return handler
