# E07 — System controls (volume, CEC, power, status)

**Milestone:** M1 · **Depends on:** E02, E06-S07 (overlay for volume HUD) · **Status:** In progress (hub side done; CEC spike and `[device]` pending)
**Requirements:** FR-CTRL-01, FR-CTRL-03…08, FR-PLAY-15, FR-INPUT-07

## Goal

Volume, audio output, TV power/input, Pi power and system status are controllable through the hub API.

## Stories

### E07-S01 — Audio backend (PipeWire via wpctl)

Acceptance criteria:

- [ ] `backends/wpctl.py`:
  - get/set/step volume (0–100 %, capped at 100) and mute on `@DEFAULT_AUDIO_SINK@`
  - list sinks with ids and names; set default sink
  - `[fake]` (parser tests on captured `wpctl` output), `[device]`
- [ ] WS `volume` and `audio_output` commands work. `evt volume` is emitted after commands and when an external change is detected (1 Hz poll while clients are connected). `[fake]`, `[device]`
- [ ] Each change shows the overlay volume bar for 1.5 s. `[manual]`

### E07-S02 — Spike: CEC on the owner's TV

Acceptance criteria:

- [ ] Which `/dev/cecN` matches the connected HDMI port is identified. The installer/hub auto-detects it (connected connector in `/sys/class/drm/*/status` ↔ cec device). `[device]`
- [ ] Tested and recorded for the owner's TV:
  - `--playback --osd-name "Pi TV"` registration
  - power status query
  - `--image-view-on` (wake)
  - `--active-source`
  - `--standby`
  - whether remote key presses arrive (`cec-ctl -M`)
  - `[device]`
- [ ] Results recorded in this epic's notes (answers OQ-02).

### E07-S03 — CEC backend and TV commands

Acceptance criteria:

- [ ] `backends/cec.py` registers as a playback device at hub start and implements `power_status`, `wake`, `standby` and `make_active_source`. Every call has a 3 s timeout. `[fake]`, `[device]`
- [x] WS `tv` command and `state.tv`. `cec_available=false` is reported gracefully when there is no device or the TV doesn't respond. `[fake]`
- [ ] `wake` followed by `make_active_source` switches the TV from another input to the Pi within 5 s (TV-dependent; record the result). `[device]`

### E07-S04 — Could: TV remote passthrough

Acceptance criteria:

- [ ] TV remote arrows/OK/Back/Play reach the Pi, either through kernel RC passthrough or by translating `cec-ctl -M` user-control events into uinput keys. They navigate the launcher and control mpv. `[device]`, `[manual]`
- [ ] Can be disabled in config. Off by default if it conflicts with the TV's own menus.

### E07-S05 — Power actions

Acceptance criteria:

- [x] `system` ops `reboot`, `shutdown` and `restart_hub` require `confirm: true`. Without it the hub returns `invalid_args`. `[fake]`
- [ ] Reboot/shutdown use `systemctl reboot|poweroff` as the logged-in user, without sudo; whether polkit allows it on Pi OS is verified and recorded. The hub notifies clients with a toast before acting. `[device]` (ask the user before testing)
- [ ] A "sleep" convenience action pauses playback and sends TV standby. `[device]`

### E07-S06 — System status

Acceptance criteria:

- [ ] `system status` returns the `SystemStatus` shape:
  - IPs, Wi-Fi SSID/signal (NetworkManager `nmcli` or `iw`)
  - CPU temperature, load, memory, disk free
  - `vcgencmd get_throttled`
  - versions (hub, mpv, yt-dlp, Deno), display mode
  - `[fake]` (parsers), `[device]`
- [ ] Collection takes ≤500 ms and is cached for 5 s. `[device]`

### E07-S07 — Could: display mode switch

Acceptance criteria:

- [ ] `wlr-randr` lists modes. A `display` command switches between 1920x1080@60 and 3840x2160@60, and reverts automatically after 15 s unless confirmed. `[device]`, `[manual]`

### E07-S08 — Could: CEC volume target

Acceptance criteria:

- [ ] With `tv.volume_target: cec`, volume step/mute are sent as CEC user-control presses to the TV/AVR. Behavior on the owner's TV is recorded. `[device]`

## Implementation notes

- **2026-12-08 · S01, S03, S05 (hub side).** `backends/wpctl.py` (parsers tested on sample `wpctl status` output; format assumptions to confirm on the Pi), `backends/cec.py` (`cec-ctl`, graceful when no `/dev/cec*`; power-state and active-source parsing are unverified, spike S02 decides), `services/audio.py` (`volume`, `audio_output`, `tv`, 1 Hz volume poll while clients connect, overlay volume bar). New error code `unavailable` (503) in `api-protocol.md` and `models.py`; Swift/Kotlin models do not exist yet, so add it when they land.
  - Not done: S02 spike (owner TV), S04 passthrough, S06 status caching, S07 display mode, S08 CEC volume, polkit check for reboot (S05); `tv` state is only refreshed on `tv` commands (no CEC event subscription yet).

- **2026-12-08 · real `system` backend (found on the Pi).** `pitvctl status` failed on the device with "system backend: not implemented yet": the hub's real system backend had only been a stub. Added `backends/system.py` (`SystemctlSystem`): status from /proc, /sys, `hostname -I`, `nmcli` (SSID), `/proc/net/wireless` (dBm), `vcgencmd get_throttled`, `wlr-randr` (display mode) and tool `--version`s; each field is optional so a missing tool never fails the call. Power: `systemctl reboot` / `systemctl poweroff`; hub restart via `systemd-run --user --on-active=1 systemctl --user restart pitv-hub.service` so the reply gets out first. Parsers tested on output captured from the Pi (network name and TV model replaced). **Verified on the Pi:** `pitvctl status` returns real values. **Not exercised:** reboot, shutdown and hub restart (reboot/shutdown need the owner's go-ahead).

- **2026-12-08 · E07 volume on the real Pi.** `volume set/step/toggle_mute` work through the hub against PipeWire (HDMI sink, 0.40 -> mute -> unmute -> 0.60; out-of-range rejected with `invalid_args`). Bug found: `state.volume` showed 0% after every hub restart until the volume changed, because volume was only polled while a client was subscribed; it is now read once at startup (test added). Only one sink exists (built-in HDMI), so sink switching is untested. CEC is N/A for this TV. Reboot/shutdown still untested (owner's go-ahead needed).

- **2026-12-22 · E07-S08 built, not tried on a device.** With `tv.volume_target: cec`, `volume` step and the mute ops send CEC user-control presses (codes 0x41 to 0x43, 0x65, 0x66) to the audio system (logical address 5), else to the TV (0). `cec-ctl` exits 0 when nobody takes a message, so its "Not Acknowledged" text decides. `set` still sets the Pi's level, because CEC can only step. A TV that does not answer gives `unavailable` with a message that names the setting. Fake and `cec-ctl` argv tests in `test_audio_tv.py`. **Open `[device]`:** the owner's TV has no CEC, so the `cec-ctl` arguments, the need for a claimed logical address and any TV's reaction are unverified.

