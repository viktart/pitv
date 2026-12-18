# E16 — Bluetooth pairing and audio settings from the app

**Milestone:** M3 · **Depends on:** E07-S01 (audio backend), E09, E10 (the apps' TV & audio screens), E15 (web client); S01 is a spike and goes first · **Status:** Awaiting verification (built 2026-12-18; needs a Bluetooth device in pairing mode and the phones, see `owner-todo.md`)
**Requirements:** FR-CTRL-11, FR-CTRL-12 (new), FR-CTRL-03

## Goal

Today the apps list the audio outputs the Pi already knows and switch between them (E07-S01, FR-CTRL-03). A Bluetooth speaker or headphones still has to be paired once in the Pi's desktop Bluetooth settings, which means a keyboard and mouse on the TV. This epic lets a phone do it: scan for nearby audio devices, pair and connect one, forget it, and tune how the sound behaves (the delay that Bluetooth adds, a start-up volume, a volume ceiling). Native iOS and Android first, then the web client, with the same features on every client (parity rule).

## Stories

### E16-S01 — Spike: control BlueZ from the hub on the Pi

Browser status and phone status do not apply (hub and Pi only).

Acceptance criteria:

- [x] How the hub talks to BlueZ is decided and recorded in `docs/decisions.md`: the `bluetoothctl` command line (one process per step, parsed output) or BlueZ's D-Bus API through a small library. The choice weighs the Pi-light rule (no new heavy dependency, no always-on poller), testability behind a backend interface (ADR-011) and what needs `sudo` or group membership (the hub runs as a normal user). `[device]`
- [ ] On the real Pi, with the owner's speaker or headphones put in pairing mode, these steps work from a non-root shell and the timings are written down: scan (and how long until the device appears), pair, trust, connect, PipeWire shows the new output (`wpctl status`), disconnect, remove. `[device]`, `[manual]` (the owner puts the device in pairing mode)
- [ ] What kinds of device pair without a screen: "Just Works" speakers and headphones are expected; devices that ask for a PIN or a passkey are listed with what happens, and the proposed handling (try `0000`, or show the passkey on the TV overlay) is recorded. `[device]`
- [ ] Reconnect behaviour is recorded: a paired and trusted speaker after switching it off and on, after the Pi reboots, and when two paired devices are in range. Whether the default output follows the newly connected device is noted (the hub, not PipeWire, may need to decide). `[device]`
- [ ] Audio delay: how late the picture is against the sound on the owner's Bluetooth device, measured or judged by ear with mpv's `audio-delay`, and the range of the setting needed for S03. `[manual]`

### E16-S02 — Hub: Bluetooth backend and API

Acceptance criteria:

- [x] `BluetoothBackend` interface with a fake (ADR-011): scan start/stop, list devices (address, name, audio-capable, paired, connected, trusted), pair, connect, disconnect, forget. The real backend follows the S01 decision. `[fake]`
- [x] Only audio devices are offered (A2DP sink in the device's UUIDs or an audio class of device), so the list does not fill with every phone and TV nearby. `[fake]`
- [x] Commands `bluetooth` (`scan`, `stop_scan`, `pair`, `connect`, `disconnect`, `forget`, each with the device address) and a read `GET /api/v1/bluetooth`, with `evt bluetooth` carrying the list and whether a scan is running. Documented in `docs/api-protocol.md` with fixtures, pydantic models, Swift and Kotlin models and the web parsers in the same commit. `[fake]`
- [x] Safety:
  - a scan runs for at most 60 s and stops when the last client disconnects
  - one pairing at a time, with a timeout
  - commands take a device address that must come from the last scan or the paired list (no free-form argument reaches a process; argv lists only)
  - the pairing and connect results never log PINs
  - the same auth as every other command (FR-SEC-01)
  `[fake]`
- [x] The hub is idle when nobody scans: no polling, no extra CPU (NFR-PERF-05, measured with `tools/perf/idle.py`). `[device]`
- [ ] After a successful connect the new output appears in the audio output list within 3 s, and a failed pairing says why (device not in pairing mode, PIN needed, out of range). `[device]`
- [x] `pitvctl bluetooth scan|list|pair|connect|disconnect|forget` and a `doctor` line (adapter present and powered, service running). `[fake]`, `[device]`

### E16-S03 — Hub: audio settings

Acceptance criteria:

- [x] Settings stored in `config.yaml` under `audio:` and changeable through a command `audio_settings`, with `evt` and the state snapshot carrying them: `start_volume` (set at boot, off by default), `max_volume` (the ceiling for set and step, 100 by default, never above 150), and `delay_ms` per output (the audio delay applied to mpv, −500 to +1000 ms, default 0), plus a remembered volume per output so switching from HDMI to a speaker does not blast it. `[fake]`
- [ ] The delay reaches mpv as `audio-delay` for the current output when playback starts and when the output changes mid-playback. `[fake]`, `[device]`
- [x] The values survive a hub restart and a reconnecting speaker. Models, fixtures and docs are updated together as in S02. `[fake]`

### E16-S04 — iOS: TV & audio screen with Bluetooth and audio settings

Acceptance criteria:

- [ ] A Bluetooth section in the TV & audio screen: scan, the list of audio devices with their state, tap to pair and connect, connect and disconnect for paired ones, and forget with a confirmation. Failures are shown in plain words. `[phone]`
- [ ] Audio settings: start volume, volume ceiling, and the delay slider with a "test" shortcut that plays a short sound through the current output. `[phone]`
- [x] Unit tests for the models and the view state in `PiTVKit`; UI tests against the fake hub. `[fake]`

### E16-S05 — Android: the same screen

Acceptance criteria:

- [x] Same behaviour as E16-S04 in Compose, with Compose UI tests against the fake hub. `[fake]`, `[phone]`

### E16-S06 — Web client: the same in the TV & audio sheet

Browser status: iOS Safari ☐ · Android Chrome ☐

Acceptance criteria:

- [x] Same features in `web/app/ui/tv.js` (parsers in `web/app/core/`, Deno tests, Playwright tests on WebKit and Chromium against the fake hub). `[fake]`, `[phone]`

### E16-S07 — Docs and checks

Acceptance criteria:

- [x] `user-guide.md`: pairing a speaker or headphones from the phone, the audio delay setting and what to do when a device will not pair; `testing.md` gets a checklist (§5.6) for pairing, reconnecting after reboot and the delay. `[fake]`
- [ ] Hub idle footprint re-measured with Bluetooth enabled and a scan running (NFR-PERF-05). `[device]`

## Implementation notes

- **2026-12-13 · Added at the owner's request** (when OQ-06 was answered: the apps already list and switch audio outputs, which stays as is; pairing new Bluetooth devices and the audio settings are new). On the owner's Pi, Bluetooth is running, `bluetoothctl` is installed and a Xiaomi speaker is already paired and shows up as an output, so S01 can use real hardware.

- **2026-12-18 · E16 built (hub, iOS, Android, web). See ADR-019.**
  - **Hub:** `BluetoothBackend` (`bluetoothctl`, one process per step, pure parsers tested on output captured from the owner's Pi), `FakeBluetooth`, `services/bluetooth.py` (audio devices only, scan at most 60 s and stopped when the last client leaves, addresses only from the last list, one pairing at a time with a 45 s timeout, nothing polls when nobody scans), `bluetooth` and `audio_settings` commands, `GET /api/v1/bluetooth`, events, `pitvctl bluetooth …`, `pitvctl audio-settings`, a `bluetooth.adapter` doctor line. Error `bluetooth_failed` (502) with `details.reason`.
  - **Deviation from the story text:** the sound settings live in the state directory (`audio.json`, like the infrared choice in ADR-018), not in `config.yaml`: phones change them, and the hub must not rewrite a hand-edited YAML. They are sent with the `audio_settings` command and event, but not in the `hello` state snapshot (clients ask when the screen opens), which avoids changing every client's hello parsing. The audio delay is keyed by the output's name. A "test sound" (`audio_settings op test`, one fixed mpv command) was added for judging the delay by ear.
  - **Bug found and fixed on the way:** a failed pairing left every phone showing "Pairing…" (the cleared state was never published). Test: `test_a_failed_pair_says_why_and_never_leaves_pairing_set`. Also found: `volume set` accepted at most 100; the ceiling can now go to 150 (wpctl is called with `-l 1.5`).
  - **Clients:** iOS `BluetoothSection`/`SoundSection`, Android `BluetoothGroup`/`SoundGroup`, web TV & audio sheet. Pairing waits up to 60 s for the answer (new optional per-command timeout in the three clients; the default stays 3/10 s). Android `BluetoothUiTest` passes on the emulator against the fake hub (which has a "Fake Speaker" nearby); web: Playwright tests on WebKit and Chromium.
  - **On the real Pi:** list and a scan work as the normal user, `doctor` shows the adapter, idle hub 0.87 % CPU and 62 MB with one client for 2 minutes (NFR-PERF-05: pass). Not done (owner): pairing a new device, failure texts, PIN devices, reconnect after reboot, the delay by ear, the phone checks. Checklist: `testing.md` §5.6.
  - **Real TV observation:** the owner's TV reports EDID manufacturer `UPP`, name `MT25` (not the Philips the owner-todo guessed), and `/dev/cec1` exists but the TV does not answer CEC. The first version of the `state.tv` refresh would have shown dead CEC tiles on this TV (cec_available true because the device exists); `cec_available` now means "the TV has answered", with a test.

