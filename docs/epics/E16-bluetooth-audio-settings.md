# E16 — Bluetooth pairing and audio settings from the app

**Milestone:** M3 · **Depends on:** E07-S01 (audio backend), E09, E10 (the apps' TV & audio screens), E15 (web client); S01 is a spike and goes first · **Status:** Todo (added 2026-12-13 at the owner's request)
**Requirements:** FR-CTRL-11, FR-CTRL-12 (new), FR-CTRL-03

## Goal

Today the apps list the audio outputs the Pi already knows and switch between them (E07-S01, FR-CTRL-03). A Bluetooth speaker or headphones still has to be paired once in the Pi's desktop Bluetooth settings, which means a keyboard and mouse on the TV. This epic lets a phone do it: scan for nearby audio devices, pair and connect one, forget it, and tune how the sound behaves (the delay that Bluetooth adds, a start-up volume, a volume ceiling). Native iOS and Android first, then the web client, with the same features on every client (parity rule).

## Stories

### E16-S01 — Spike: control BlueZ from the hub on the Pi

Browser status and phone status do not apply (hub and Pi only).

Acceptance criteria:

- [ ] How the hub talks to BlueZ is decided and recorded in `docs/decisions.md`: the `bluetoothctl` command line (one process per step, parsed output) or BlueZ's D-Bus API through a small library. The choice weighs the Pi-light rule (no new heavy dependency, no always-on poller), testability behind a backend interface (ADR-011) and what needs `sudo` or group membership (the hub runs as a normal user). `[device]`
- [ ] On the real Pi, with the owner's speaker or headphones put in pairing mode, these steps work from a non-root shell and the timings are written down: scan (and how long until the device appears), pair, trust, connect, PipeWire shows the new output (`wpctl status`), disconnect, remove. `[device]`, `[manual]` (the owner puts the device in pairing mode)
- [ ] What kinds of device pair without a screen: "Just Works" speakers and headphones are expected; devices that ask for a PIN or a passkey are listed with what happens, and the proposed handling (try `0000`, or show the passkey on the TV overlay) is recorded. `[device]`
- [ ] Reconnect behaviour is recorded: a paired and trusted speaker after switching it off and on, after the Pi reboots, and when two paired devices are in range. Whether the default output follows the newly connected device is noted (the hub, not PipeWire, may need to decide). `[device]`
- [ ] Audio delay: how late the picture is against the sound on the owner's Bluetooth device, measured or judged by ear with mpv's `audio-delay`, and the range of the setting needed for S03. `[manual]`

### E16-S02 — Hub: Bluetooth backend and API

Acceptance criteria:

- [ ] `BluetoothBackend` interface with a fake (ADR-011): scan start/stop, list devices (address, name, audio-capable, paired, connected, trusted), pair, connect, disconnect, forget. The real backend follows the S01 decision. `[fake]`
- [ ] Only audio devices are offered (A2DP sink in the device's UUIDs or an audio class of device), so the list does not fill with every phone and TV nearby. `[fake]`
- [ ] Commands `bluetooth` (`scan`, `stop_scan`, `pair`, `connect`, `disconnect`, `forget`, each with the device address) and a read `GET /api/v1/bluetooth`, with `evt bluetooth` carrying the list and whether a scan is running. Documented in `docs/api-protocol.md` with fixtures, pydantic models, Swift and Kotlin models and the web parsers in the same commit. `[fake]`
- [ ] Safety:
  - a scan runs for at most 60 s and stops when the last client disconnects
  - one pairing at a time, with a timeout
  - commands take a device address that must come from the last scan or the paired list (no free-form argument reaches a process; argv lists only)
  - the pairing and connect results never log PINs
  - the same auth as every other command (FR-SEC-01)
  `[fake]`
- [ ] The hub is idle when nobody scans: no polling, no extra CPU (NFR-PERF-05, measured with `tools/perf/idle.py`). `[device]`
- [ ] After a successful connect the new output appears in the audio output list within 3 s, and a failed pairing says why (device not in pairing mode, PIN needed, out of range). `[device]`
- [ ] `pitvctl bluetooth scan|list|pair|connect|disconnect|forget` and a `doctor` line (adapter present and powered, service running). `[fake]`, `[device]`

### E16-S03 — Hub: audio settings

Acceptance criteria:

- [ ] Settings stored in `config.yaml` under `audio:` and changeable through a command `audio_settings`, with `evt` and the state snapshot carrying them: `start_volume` (set at boot, off by default), `max_volume` (the ceiling for set and step, 100 by default, never above 150), and `delay_ms` per output (the audio delay applied to mpv, −500 to +1000 ms, default 0), plus a remembered volume per output so switching from HDMI to a speaker does not blast it. `[fake]`
- [ ] The delay reaches mpv as `audio-delay` for the current output when playback starts and when the output changes mid-playback. `[fake]`, `[device]`
- [ ] The values survive a hub restart and a reconnecting speaker. Models, fixtures and docs are updated together as in S02. `[fake]`

### E16-S04 — iOS: TV & audio screen with Bluetooth and audio settings

Acceptance criteria:

- [ ] A Bluetooth section in the TV & audio screen: scan, the list of audio devices with their state, tap to pair and connect, connect and disconnect for paired ones, and forget with a confirmation. Failures are shown in plain words. `[phone]`
- [ ] Audio settings: start volume, volume ceiling, and the delay slider with a "test" shortcut that plays a short sound through the current output. `[phone]`
- [ ] Unit tests for the models and the view state in `PiTVKit`; UI tests against the fake hub. `[fake]`

### E16-S05 — Android: the same screen

Acceptance criteria:

- [ ] Same behaviour as E16-S04 in Compose, with Compose UI tests against the fake hub. `[fake]`, `[phone]`

### E16-S06 — Web client: the same in the TV & audio sheet

Browser status: iOS Safari ☐ · Android Chrome ☐

Acceptance criteria:

- [ ] Same features in `web/app/ui/tv.js` (parsers in `web/app/core/`, Deno tests, Playwright tests on WebKit and Chromium against the fake hub). `[fake]`, `[phone]`

### E16-S07 — Docs and checks

Acceptance criteria:

- [ ] `user-guide.md`: pairing a speaker or headphones from the phone, the audio delay setting and what to do when a device will not pair; `testing.md` gets a checklist (§5.6) for pairing, reconnecting after reboot and the delay. `[fake]`
- [ ] Hub idle footprint re-measured with Bluetooth enabled and a scan running (NFR-PERF-05). `[device]`

## Implementation notes

- **2026-12-13 · Added at the owner's request** (when OQ-06 was answered: the apps already list and switch audio outputs, which stays as is; pairing new Bluetooth devices and the audio settings are new). On the owner's Pi, Bluetooth is running, `bluetoothctl` is installed and a Xiaomi speaker is already paired and shows up as an output, so S01 can use real hardware.
