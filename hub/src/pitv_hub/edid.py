"""EDID parsing for the TV's brand and model (E10-S12): the 3-letter manufacturer ID and the monitor name.

The phone maps the manufacturer ID (``PHL``, ``SAM``, ``GSM`` for LG, ``SNY``, ...) to a brand's infrared code sets; the hub only
reports what the TV says about itself.
"""

from __future__ import annotations

from dataclasses import dataclass

_HEADER = bytes([0x00, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0x00])


@dataclass(frozen=True)
class TvIdentity:
    manufacturer: str | None
    model: str | None


def parse_edid(data: bytes | None) -> TvIdentity | None:
    """``None`` when ``data`` is empty or not an EDID block (a disconnected port, an unreadable file)."""
    if not data or len(data) < 128 or data[:8] != _HEADER:
        return None
    word = (data[8] << 8) | data[9]
    letters = [(word >> 10) & 31, (word >> 5) & 31, word & 31]
    manufacturer = "".join(chr(ord("A") + n - 1) for n in letters) if all(1 <= n <= 26 for n in letters) else None
    model: str | None = None
    for start in (54, 72, 90, 108):  # four 18-byte descriptors
        block = data[start : start + 18]
        if block[:3] == b"\x00\x00\x00" and block[3] == 0xFC:  # monitor name
            text = block[5:18].split(b"\n", 1)[0].decode("ascii", errors="replace").strip()
            model = text or None
            break
    return TvIdentity(manufacturer, model)
