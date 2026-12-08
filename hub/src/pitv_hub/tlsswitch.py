"""Line-based edit of `hub.tls` in config.yaml that keeps comments and the rest of the file untouched."""

from __future__ import annotations

import re
from pathlib import Path


def set_tls(config: Path, enabled: bool) -> bool:
    """Set `tls:` under the top-level `hub:` mapping. Returns True if the file changed."""
    text = config.read_text() if config.exists() else ""
    lines = text.splitlines()
    value = "true" if enabled else "false"
    start = next((i for i, ln in enumerate(lines) if re.match(r"hub:\s*(#.*)?$", ln)), None)
    if start is None:
        new = [*lines, "hub:", f"  tls: {value}"]
    else:
        end = start + 1
        while end < len(lines) and (not lines[end].strip() or lines[end][0] in " \t#"):
            end += 1
        idx = next((i for i in range(start + 1, end) if re.match(r"\s+tls:", lines[i])), None)
        new = list(lines)
        if idx is not None:
            indent = re.match(r"\s+", lines[idx])
            new[idx] = f"{indent.group(0) if indent else '  '}tls: {value}"
        else:
            new.insert(start + 1, f"  tls: {value}")
    out = "\n".join(new) + "\n"
    if out == text:
        return False
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text(out)
    return True
