"""The QR encoder (E15-S12). Besides these checks, every version (1 to 9) and every mask was decoded with an independent
decoder (macOS CoreImage) while this was written: 165 codes, all read back to the exact text, including UTF-8. The golden
hashes below are of codes that decoder read correctly, so a change to the output has to be deliberate."""

from __future__ import annotations

import hashlib
import struct
import zlib

import pytest

from pitv_hub import qr

GOLDEN = {
    "http://pitv.local:8765/": "9fa92102d606f0ff",
    "http://192.168.1.128:8765/": "4c99ee315d782d72",
    "zażółć gęślą jaźń 😀": "9526e9525c734ad8",
    "a": "e8ab680854e4019c",
    "x" * 106: "536f804ac066bd50",
    "https://pitv.local:8765/" + "q" * 130: "ce27dd0b7afb8896",
}


@pytest.mark.parametrize(("text", "digest"), GOLDEN.items(), ids=lambda v: v[:12] if isinstance(v, str) else str(v))
def test_known_codes_do_not_change(text: str, digest: str) -> None:
    rows = qr.to_rows(qr.encode(text))
    assert hashlib.sha256("\n".join(rows).encode()).hexdigest()[:16] == digest


def test_size_follows_the_smallest_version_that_fits() -> None:
    for version in range(1, 10):
        cap = qr.capacity(version)
        assert len(qr.encode("a" * cap)) == 17 + 4 * version
        if version < 9:
            assert len(qr.encode("a" * (cap + 1))) == 17 + 4 * (version + 1)
    assert [qr.capacity(v) for v in range(1, 10)] == [14, 26, 42, 62, 84, 106, 122, 152, 180]


def test_too_long_is_refused() -> None:
    with pytest.raises(qr.QrTooLong):
        qr.encode("a" * 181)


def test_finder_timing_and_dark_module_are_where_the_standard_puts_them() -> None:
    m = qr.encode("http://pitv.local:8765/")
    size = len(m)
    assert size == 25
    for cx, cy in ((3, 3), (size - 4, 3), (3, size - 4)):  # the 7x7 finder: dark ring, light ring, dark 3x3 core
        for dy in range(-3, 4):
            for dx in range(-3, 4):
                assert m[cy + dy][cx + dx] == (max(abs(dx), abs(dy)) != 2)
        for d in range(-4, 5):  # the light separator around it, where it is inside the symbol
            for x, y in ((cx + d, cy - 4), (cx + d, cy + 4), (cx - 4, cy + d), (cx + 4, cy + d)):
                if 0 <= x < size and 0 <= y < size:
                    assert m[y][x] is False
    assert all(m[6][i] == (i % 2 == 0) for i in range(8, size - 8)), "horizontal timing"
    assert all(m[i][6] == (i % 2 == 0) for i in range(8, size - 8)), "vertical timing"
    assert m[size - 8][8] is True, "the always-dark module"
    centre = [[m[18 + dy][18 + dx] for dx in range(-2, 3)] for dy in range(-2, 3)]  # version 2's alignment pattern
    assert [[c for c in row] for row in centre] == [
        [True] * 5,
        [True, False, False, False, True],
        [True, False, True, False, True],
        [True, False, False, False, True],
        [True] * 5,
    ]


@pytest.mark.parametrize(
    ("mask", "format_bits"),
    [(0, 0x5412), (1, 0x5125), (2, 0x5E7C), (3, 0x5B4B), (4, 0x45F9), (5, 0x40CE), (6, 0x4F97), (7, 0x4AA0)],
)
def test_format_information_for_level_m_matches_the_standard_table(mask: int, format_bits: int) -> None:
    m = qr.encode("a", mask)
    size = len(m)
    first = [(8, i) for i in range(6)] + [(8, 7), (8, 8), (7, 8)] + [(14 - i, 8) for i in range(9, 15)]
    second = [(size - 1 - i, 8) for i in range(8)] + [(8, size - 15 + i) for i in range(8, 15)]
    for copy in (first, second):
        assert sum(int(m[y][x]) << i for i, (x, y) in enumerate(copy)) == format_bits


@pytest.mark.parametrize(("version", "bits"), [(7, 0x07C94), (8, 0x085BC), (9, 0x09A99)])
def test_version_information_matches_the_standard_table(version: int, bits: int) -> None:
    m = qr.encode("a" * qr.capacity(version))
    size = len(m)
    read = sum(int(m[i // 3][size - 11 + i % 3]) << i for i in range(18))
    assert read == bits
    assert read == sum(int(m[size - 11 + i % 3][i // 3]) << i for i in range(18)), "the two copies are mirror images"


def test_every_block_is_a_valid_reed_solomon_codeword() -> None:
    """The remainder makes the whole block, data followed by check bytes, evaluate to zero at alpha^0 .. alpha^(n-1)."""
    for version in range(1, 10):
        ec_len, _ = qr._BLOCKS[version]
        words = list(range(1, sum(n * d for n, d in qr._BLOCKS[version][1]) + 1))
        for block in qr._split_blocks(version, words):
            whole = block + qr._remainder(block, ec_len)
            for i in range(ec_len):
                acc = 0
                for w in whole:  # Horner at alpha^i
                    acc = qr._gf_mul(acc, qr._EXP[i]) ^ w
                assert acc == 0, (version, i)


def test_the_codeword_count_fills_the_symbol_exactly() -> None:
    totals = {1: 26, 2: 44, 3: 70, 4: 100, 5: 134, 6: 172, 7: 196, 8: 242, 9: 292}
    for version, total in totals.items():
        words = list(range(sum(n * d for n, d in qr._BLOCKS[version][1])))
        assert len(qr._interleave(version, words)) == total


def test_the_best_mask_is_chosen_and_all_masks_are_valid_codes() -> None:
    best = qr.encode("http://pitv.local:8765/")
    scores = {mask: qr._penalty(qr.encode("http://pitv.local:8765/", mask)) for mask in range(8)}
    assert qr._penalty(best) == min(scores.values())
    assert len({tuple(map(tuple, qr.encode("hello", m))) for m in range(8)}) == 8


def test_rows_are_plain_zero_one_strings() -> None:
    rows = qr.to_rows(qr.encode("a"))
    assert len(rows) == 21 and all(len(r) == 21 and set(r) <= {"0", "1"} for r in rows)
    assert rows[0].startswith("1111111")


def _decode_png(data: bytes) -> tuple[int, list[bytes]]:
    """Width and the pixel rows of an 8-bit grey PNG that uses filter 0 only (what to_png writes)."""
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    pos, idat, width = 8, b"", 0
    while pos < len(data):
        (length,) = struct.unpack(">I", data[pos : pos + 4])
        kind, payload = data[pos + 4 : pos + 8], data[pos + 8 : pos + 8 + length]
        assert struct.unpack(">I", data[pos + 8 + length : pos + 12 + length])[0] == zlib.crc32(kind + payload) & 0xFFFFFFFF
        if kind == b"IHDR":
            width, height, depth, colour = struct.unpack(">IIBB", payload[:10])
            assert (width, height, depth, colour) == (width, width, 8, 0)
        elif kind == b"IDAT":
            idat += payload
        pos += 12 + length
    raw = zlib.decompress(idat)
    stride = 1 + width
    assert len(raw) == stride * width and all(raw[y * stride] == 0 for y in range(width))
    return width, [raw[y * stride + 1 : (y + 1) * stride] for y in range(width)]


@pytest.mark.parametrize("text", ["a", "http://pitv.local:8765/", "x" * 106, "q" * 180])
def test_the_png_shows_every_module_in_whole_pixels_inside_a_white_quiet_zone(text: str) -> None:
    matrix = qr.encode(text)
    width, rows = _decode_png(qr.to_png(matrix))
    modules = len(matrix) + 8
    cell = width // modules
    assert width == modules * cell and cell >= 10 and width >= 560 - modules, "whole pixels per module, large enough to scan from a sofa"
    for my in range(modules):
        for mx in range(modules):
            inside = 4 <= my < modules - 4 and 4 <= mx < modules - 4
            expect = 0 if inside and matrix[my - 4][mx - 4] else 255
            block = {rows[my * cell + dy][mx * cell + dx] for dy in (0, cell - 1) for dx in (0, cell - 1)}
            assert block == {expect}, (my, mx)
