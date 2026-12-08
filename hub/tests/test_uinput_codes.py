from __future__ import annotations

from pitv_hub.backends.uinput import keyboard_codes


def test_count_constants_and_out_of_range_aliases_are_excluded() -> None:
    codes = {"KEY_UP": 103, "KEY_ENTER": 28, "KEY_MAX": 0x2FF, "KEY_CNT": 0x300, "KEY_RESERVED": 0, "BTN_LEFT": 0x110, "KEY_ALIAS": 0x400}
    assert keyboard_codes(codes, 0x2FF) == [28, 103, 0x2FF]
