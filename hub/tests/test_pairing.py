from __future__ import annotations

import json
import os
import stat
from pathlib import Path

import pytest

from pitv_hub.api.models import ApiError
from pitv_hub.backends.fake import FakeOverlay
from pitv_hub.clock import ManualClock
from pitv_hub.services.pairing import DeviceStore, PairingService, hash_token


@pytest.fixture
def overlay() -> FakeOverlay:
    return FakeOverlay()


@pytest.fixture
def store(tmp_path: Path, clock: ManualClock) -> DeviceStore:
    return DeviceStore(tmp_path / "devices.json", clock)


@pytest.fixture
def pairing(store: DeviceStore, overlay: FakeOverlay, clock: ManualClock) -> PairingService:
    return PairingService(store, overlay, clock)


async def test_code_is_six_digits_and_shown_on_tv_only(pairing: PairingService, overlay: FakeOverlay) -> None:
    pid, expires = await pairing.start("192.168.1.5", "Kuba's iPhone", "ios")
    assert pid.startswith("p_")
    assert expires == 120
    assert overlay.pairing is not None
    code, ttl = overlay.pairing
    assert len(code) == 6 and code.isdigit()
    assert ttl == 120


async def test_confirm_creates_device_and_hides_code(pairing: PairingService, overlay: FakeOverlay, store: DeviceStore) -> None:
    pid, _ = await pairing.start("192.168.1.5", "Pixel", "android")
    assert overlay.pairing is not None
    dev, token = await pairing.confirm(pid, overlay.pairing[0])
    assert dev.name == "Pixel"
    assert dev.id.startswith("d_")
    assert store.authenticate(token) is dev
    assert overlay.pairing is None  # cleared from the TV
    assert ("Paired: Pixel", "info") in overlay.toasts
    # the code cannot be used twice
    with pytest.raises(ApiError) as e:
        await pairing.confirm(pid, "000000")
    assert e.value.code == "expired"


async def test_wrong_code_reports_attempts_left_then_locks_for_60s(
    pairing: PairingService, overlay: FakeOverlay, clock: ManualClock
) -> None:
    pid, _ = await pairing.start("1.1.1.1".replace("1.1.1.1", "192.168.1.9"), "X", "ios")
    assert overlay.pairing is not None
    wrong = "000000" if overlay.pairing[0] != "000000" else "111111"
    for expected_left in (4, 3, 2, 1):
        with pytest.raises(ApiError) as e:
            await pairing.confirm(pid, wrong)
        assert e.value.code == "invalid_code"
        assert e.value.details == {"attempts_left": expected_left}
    with pytest.raises(ApiError) as e:
        await pairing.confirm(pid, wrong)
    assert e.value.code == "locked"
    assert e.value.status == 429
    assert overlay.called("pairing_locked") == [(60,)]
    # locked: new starts and confirms are refused ...
    with pytest.raises(ApiError) as e:
        await pairing.start("192.168.1.9", "X", "ios")
    assert e.value.code == "locked"
    # ... until 60 s have passed
    clock.advance(61)
    pid2, _ = await pairing.start("192.168.1.9", "X", "ios")
    assert pid2 != pid


async def test_code_expires_after_120s(pairing: PairingService, overlay: FakeOverlay, clock: ManualClock) -> None:
    pid, _ = await pairing.start("192.168.1.5", "X", "ios")
    assert overlay.pairing is not None
    code = overlay.pairing[0]
    clock.advance(119)
    assert pairing.pending()  # still valid
    clock.advance(2)
    with pytest.raises(ApiError) as e:
        await pairing.confirm(pid, code)
    assert e.value.code == "expired"
    assert e.value.status == 410


async def test_at_most_three_starts_per_minute_per_ip(pairing: PairingService, clock: ManualClock) -> None:
    for _ in range(3):
        await pairing.start("192.168.1.5", "X", "ios")
        clock.advance(1)
    with pytest.raises(ApiError) as e:
        await pairing.start("192.168.1.5", "X", "ios")
    assert e.value.code == "locked"
    # another IP is unaffected, and the window slides
    await pairing.start("192.168.1.6", "Y", "ios")
    clock.advance(60)
    await pairing.start("192.168.1.5", "X", "ios")


async def test_new_start_cancels_earlier_pending_from_same_ip(pairing: PairingService, overlay: FakeOverlay) -> None:
    first, _ = await pairing.start("192.168.1.5", "A", "ios")
    assert overlay.pairing is not None
    first_code = overlay.pairing[0]
    await pairing.start("192.168.1.5", "A", "ios")
    with pytest.raises(ApiError) as e:
        await pairing.confirm(first, first_code)
    assert e.value.code == "expired"


async def test_tokens_are_hashed_on_disk_with_mode_0600(pairing: PairingService, overlay: FakeOverlay, store: DeviceStore) -> None:
    pid, _ = await pairing.start("192.168.1.5", "Phone", "ios")
    assert overlay.pairing is not None
    dev, token = await pairing.confirm(pid, overlay.pairing[0])
    raw = store.path.read_text()
    assert token not in raw
    assert hash_token(token) in raw
    assert dev.token_hash == hash_token(token)
    assert stat.S_IMODE(os.stat(store.path).st_mode) == 0o600
    assert len(token) >= 43  # 32 bytes base64url


def test_tokens_are_at_least_128_bit_and_unique(store: DeviceStore) -> None:
    tokens = {store.add(f"d{i}", "other")[1] for i in range(50)}
    assert len(tokens) == 50
    assert all(len(t) >= 22 for t in tokens)


def test_devices_persist_across_restart(store: DeviceStore, clock: ManualClock, tmp_path: Path) -> None:
    dev, token = store.add("Phone", "ios")
    again = DeviceStore(store.path, clock)
    again.load()
    found = again.authenticate(token)
    assert found is not None and found.id == dev.id
    assert again.authenticate("not-the-token") is None


def test_revoke_invalidates_token_and_notifies(store: DeviceStore) -> None:
    seen: list[str] = []
    store.on_revoked = seen.append
    dev, token = store.add("Phone", "ios")
    assert store.revoke(dev.id) is True
    assert store.authenticate(token) is None
    assert seen == [dev.id]
    assert store.revoke(dev.id) is False
    assert json.loads(store.path.read_text())["devices"] == []


def test_last_seen_updates_at_most_once_a_minute(store: DeviceStore, clock: ManualClock) -> None:
    dev, _ = store.add("Phone", "ios")
    assert dev.last_seen is None
    store.touch(dev.id)
    first = dev.last_seen
    assert first is not None
    clock.advance(30)
    store.touch(dev.id)
    assert dev.last_seen == first
    clock.advance(31)
    store.touch(dev.id)
    assert dev.last_seen is not None and dev.last_seen > first
