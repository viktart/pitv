"""A small QR code encoder (E15-S12): byte mode, error correction level M, versions 1 to 9.

That is up to 180 bytes, far more than a web address needs, and it keeps the tables short enough to check by eye. The
hub draws the QR code itself and hands the overlay a plain grid of modules, so the overlay needs no QR library and the
Pi needs no new package. Follows ISO/IEC 18004; the output was checked against an independent decoder (see
``tests/test_qr.py``).
"""

from __future__ import annotations

import itertools
import re
import struct
import zlib
from collections.abc import Callable

# version -> (error-correction codewords per block, ((blocks, data codewords per block), ...)) at level M
_BLOCKS: dict[int, tuple[int, tuple[tuple[int, int], ...]]] = {
    1: (10, ((1, 16),)),
    2: (16, ((1, 28),)),
    3: (26, ((1, 44),)),
    4: (18, ((2, 32),)),
    5: (24, ((2, 43),)),
    6: (16, ((4, 27),)),
    7: (18, ((4, 31),)),
    8: (22, ((2, 38), (2, 39))),
    9: (22, ((3, 36), (2, 37))),
}
_ALIGNMENT: dict[int, tuple[int, ...]] = {
    1: (),
    2: (6, 18),
    3: (6, 22),
    4: (6, 26),
    5: (6, 30),
    6: (6, 34),
    7: (6, 22, 38),
    8: (6, 24, 42),
    9: (6, 26, 46),
}
_FORMAT_M = 0b00  # the two bits that mean "level M" in the format information

Matrix = list[list[bool]]  # matrix[row][column], True = dark


class QrTooLong(ValueError):
    """The text does not fit in version 9 at level M (180 bytes)."""


def capacity(version: int) -> int:
    return sum(n * d for n, d in _BLOCKS[version][1]) - 2  # minus the mode and length bits, which take 12 of the bits


def encode(text: str, mask: int | None = None) -> Matrix:
    """The QR code for `text` (UTF-8). `mask` forces one of the eight mask patterns (tests); by default the best one."""
    data = text.encode("utf-8")
    version = next((v for v in _BLOCKS if len(data) <= capacity(v)), None)
    if version is None:
        raise QrTooLong(f"{len(data)} bytes do not fit in a version 9 QR code at level M")
    codewords = _interleave(version, _data_codewords(version, data))
    size = 17 + 4 * version
    modules: Matrix = [[False] * size for _ in range(size)]
    reserved: Matrix = [[False] * size for _ in range(size)]
    _draw_function_patterns(version, modules, reserved)
    _draw_codewords(codewords, modules, reserved)
    chosen = mask if mask is not None else min(range(8), key=lambda m: _penalty(_masked(modules, reserved, m, version)))
    return _masked(modules, reserved, chosen, version)


def to_png(matrix: Matrix, quiet: int = 4, min_side: int = 560) -> bytes:
    """The code as a black-on-white 8-bit grey PNG with a quiet zone of `quiet` modules, at least `min_side` pixels square.

    Whole pixels per module keep the edges crisp when the picture is shown at its own size, which is how the overlay shows it.
    """
    modules = len(matrix) + 2 * quiet
    cell = max(10, -(-min_side // modules))
    side = modules * cell
    blank = b"\x00" + b"\xff" * side
    rows: list[bytes] = []
    for y in range(-quiet, len(matrix) + quiet):
        if 0 <= y < len(matrix):
            line = (
                b"\xff" * (quiet * cell) + b"".join((b"\x00" if dark else b"\xff") * cell for dark in matrix[y]) + b"\xff" * (quiet * cell)
            )
            rows.extend([b"\x00" + line] * cell)  # filter type 0 (none) in front of every row
        else:
            rows.extend([blank] * cell)

    def chunk(kind: bytes, payload: bytes) -> bytes:
        return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF)

    header = struct.pack(">IIBBBBB", side, side, 8, 0, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) + chunk(b"IEND", b"")


def to_rows(matrix: Matrix) -> list[str]:
    """One string of 0 and 1 per row: what the overlay is sent."""
    return ["".join("1" if dark else "0" for dark in row) for row in matrix]


# ------------------------------------------------------------------------------------------------- data and error correction


def _data_codewords(version: int, data: bytes) -> list[int]:
    total = sum(n * d for n, d in _BLOCKS[version][1])
    bits: list[int] = []

    def put(value: int, width: int) -> None:
        bits.extend((value >> i) & 1 for i in range(width - 1, -1, -1))

    put(0b0100, 4)  # byte mode
    put(len(data), 8)
    for b in data:
        put(b, 8)
    put(0, min(4, total * 8 - len(bits)))  # terminator
    put(0, -len(bits) % 8)
    words = [int("".join(map(str, bits[i : i + 8])), 2) for i in range(0, len(bits), 8)]
    pad = (0xEC, 0x11)
    while len(words) < total:
        words.append(pad[(len(words) - len(bits) // 8) % 2])
    return words


def _gf_tables() -> tuple[list[int], list[int]]:
    exp, log = [0] * 512, [0] * 256
    x = 1
    for i in range(255):
        exp[i] = x
        log[x] = i
        x <<= 1
        if x & 0x100:
            x ^= 0x11D
    for i in range(255, 512):
        exp[i] = exp[i - 255]
    return exp, log


_EXP, _LOG = _gf_tables()


def _gf_mul(a: int, b: int) -> int:
    return 0 if a == 0 or b == 0 else _EXP[_LOG[a] + _LOG[b]]


def _generator(degree: int) -> list[int]:
    """The Reed-Solomon generator polynomial (x - a^0)(x - a^1)...; coefficients from the highest power down, leading 1 left out."""
    poly = [1]
    for i in range(degree):
        nxt = [0] * (len(poly) + 1)
        for j, c in enumerate(poly):
            nxt[j] ^= c
            nxt[j + 1] ^= _gf_mul(c, _EXP[i])
        poly = nxt
    return poly[1:]


def _remainder(block: list[int], degree: int) -> list[int]:
    gen = _generator(degree)
    rem = [0] * degree
    for b in block:
        factor = b ^ rem.pop(0)
        rem.append(0)
        for i, g in enumerate(gen):
            rem[i] ^= _gf_mul(g, factor)
    return rem


def _split_blocks(version: int, words: list[int]) -> list[list[int]]:
    blocks: list[list[int]] = []
    at = 0
    for count, size in _BLOCKS[version][1]:
        for _ in range(count):
            blocks.append(words[at : at + size])
            at += size
    return blocks


def _interleave(version: int, words: list[int]) -> list[int]:
    ec_len = _BLOCKS[version][0]
    data_blocks = _split_blocks(version, words)
    ec_blocks = [_remainder(b, ec_len) for b in data_blocks]
    out: list[int] = []
    for i in range(max(len(b) for b in data_blocks)):
        out.extend(b[i] for b in data_blocks if i < len(b))
    for i in range(ec_len):
        out.extend(b[i] for b in ec_blocks)
    return out


# ------------------------------------------------------------------------------------------------------------------ drawing


def _draw_function_patterns(version: int, m: Matrix, r: Matrix) -> None:
    size = len(m)

    def put(x: int, y: int, dark: bool) -> None:
        m[y][x] = dark
        r[y][x] = True

    for i in range(size):  # timing
        put(6, i, i % 2 == 0)
        put(i, 6, i % 2 == 0)
    for cx, cy in ((3, 3), (size - 4, 3), (3, size - 4)):  # finders with their separators
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                x, y = cx + dx, cy + dy
                if 0 <= x < size and 0 <= y < size:
                    put(x, y, max(abs(dx), abs(dy)) not in (2, 4))
    pos = _ALIGNMENT[version]
    for i, ax in enumerate(pos):
        for j, ay in enumerate(pos):
            if (i == 0 and j == 0) or (i == 0 and j == len(pos) - 1) or (i == len(pos) - 1 and j == 0):
                continue  # these three spots belong to the finders
            for dy in range(-2, 3):
                for dx in range(-2, 3):
                    put(ax + dx, ay + dy, max(abs(dx), abs(dy)) != 1)
    _draw_format(m, r, 0)  # reserves the format areas; the real bits are written once the mask is known
    if version >= 7:
        _draw_version(version, m, r)


def _draw_format(m: Matrix, r: Matrix, mask: int) -> None:
    size = len(m)
    data = _FORMAT_M << 3 | mask
    rem = data
    for _ in range(10):
        rem = (rem << 1) ^ ((rem >> 9) * 0x537)
    bits = (data << 10 | rem) ^ 0x5412

    def put(x: int, y: int, i: int) -> None:
        m[y][x] = bool((bits >> i) & 1)
        r[y][x] = True

    for i in range(6):
        put(8, i, i)
    put(8, 7, 6)
    put(8, 8, 7)
    put(7, 8, 8)
    for i in range(9, 15):
        put(14 - i, 8, i)
    for i in range(8):
        put(size - 1 - i, 8, i)
    for i in range(8, 15):
        put(8, size - 15 + i, i)
    m[size - 8][8] = True  # the always-dark module
    r[size - 8][8] = True


def _draw_version(version: int, m: Matrix, r: Matrix) -> None:
    size = len(m)
    rem = version
    for _ in range(12):
        rem = (rem << 1) ^ ((rem >> 11) * 0x1F25)
    bits = version << 12 | rem
    for i in range(18):
        dark = bool((bits >> i) & 1)
        a, b = size - 11 + i % 3, i // 3
        m[b][a] = m[a][b] = dark
        r[b][a] = r[a][b] = True


def _draw_codewords(words: list[int], m: Matrix, r: Matrix) -> None:
    size = len(m)
    i = 0
    total = len(words) * 8
    right = size - 1
    while right >= 1:
        if right == 6:
            right = 5
        for vert in range(size):
            for j in range(2):
                x = right - j
                upward = ((right + 1) & 2) == 0
                y = size - 1 - vert if upward else vert
                if not r[y][x] and i < total:
                    m[y][x] = bool((words[i >> 3] >> (7 - (i & 7))) & 1)
                    i += 1
        right -= 2


_MASKS: tuple[Callable[[int, int], bool], ...] = (
    lambda x, y: (x + y) % 2 == 0,
    lambda x, y: y % 2 == 0,
    lambda x, y: x % 3 == 0,
    lambda x, y: (x + y) % 3 == 0,
    lambda x, y: (x // 3 + y // 2) % 2 == 0,
    lambda x, y: x * y % 2 + x * y % 3 == 0,
    lambda x, y: (x * y % 2 + x * y % 3) % 2 == 0,
    lambda x, y: ((x + y) % 2 + x * y % 3) % 2 == 0,
)


def _masked(m: Matrix, reserved: Matrix, mask: int, version: int) -> Matrix:
    size = len(m)
    out = [row[:] for row in m]
    rule = _MASKS[mask]
    for y in range(size):
        for x in range(size):
            if not reserved[y][x] and rule(x, y):
                out[y][x] = not out[y][x]
    _draw_format(out, [row[:] for row in reserved], mask)
    return out


# --------------------------------------------------------------------------------------------------------------- penalty


_FINDER_LIKE = re.compile(r"(?=(?:10111010000|00001011101))")


def _penalty(m: Matrix) -> int:
    size = len(m)
    score = 0
    lines = ["".join("1" if d else "0" for d in row) for row in m]
    lines += ["".join("1" if m[y][x] else "0" for y in range(size)) for x in range(size)]
    for line in lines:
        run = 1
        for a, b in itertools.pairwise(line):
            run = run + 1 if a == b else 1
            if run == 5:
                score += 3
            elif run > 5:
                score += 1
        score += 40 * len(_FINDER_LIKE.findall(line))
    for y in range(size - 1):
        for x in range(size - 1):
            if m[y][x] == m[y][x + 1] == m[y + 1][x] == m[y + 1][x + 1]:
                score += 3
    dark = sum(row.count(True) for row in m)
    total = size * size
    score += 10 * (-(-abs(dark * 20 - total * 10) // total) - 1)
    return score
