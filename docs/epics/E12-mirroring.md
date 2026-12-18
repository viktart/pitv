# E12 — Screen mirroring (AirPlay, Android)

**Milestone:** M3 · **Depends on:** E02, E06 · **Status:** In progress (hub command side; all device/phone parts pending)
**Requirements:** FR-MIRROR-01…06

## Goal

iPhones mirror to "Pi TV" from Control Center. Android phones mirror through a guided scrcpy flow. Both play nicely with video playback and Home.

## Stories

### E12-S01 — Spike: UxPlay on Pi 5 under labwc

Acceptance criteria:

- [x] `uxplay -n "Pi TV" -nh` works from an iPhone: video and audio, latency noted, portrait and landscape letterboxing checked. `[phone]`, `[manual]`
- [ ] Full-screen on labwc works (`-fs` with the Wayland video sink, or a labwc window rule). The working flags and the window's app_id are recorded. `[device]`
- [ ] The YouTube app AirPlay video mode (`-hls`) is tried and the result recorded (FR-MIRROR-06). `[phone]`
- [x] Findings recorded in this epic's notes.

### E12-S02 — AirPlay receiver service

Acceptance criteria:

- [ ] `pi/systemd/pitv-uxplay.service` runs UxPlay with the flags from S01 and the name from `mirroring.airplay_name`, `Restart=on-failure`. The installer adds it to `pitv-session.target` when `airplay_enabled`. `[device]`
- [x] WS `mirror airplay_enable|airplay_disable|status` starts/stops the unit, persists the choice to config and updates `state.mirroring` (FR-MIRROR-02). `[fake]`, `[device]`

### E12-S03 — Mirror session awareness

Acceptance criteria:

- [ ] The hub follows UxPlay's output (journal) and detects client connect/disconnect, including the client name if logged. `state.mirroring.airplay.active` and `client` stay current. `[device]`
- [ ] On connect: pause mpv if playing, set foreground `mirroring`, and show the toast "Mirroring from <name>". On disconnect: restore the previous focus (FR-MIRROR-05). `[device]`
- [ ] `nav home` during mirroring brings the launcher to the front. Mirroring continues in the background unless the user stops it on the phone. This behavior is documented. `[manual]`

### E12-S04 — Android pairing and connection via the hub

Acceptance criteria:

- [ ] `mirror android_pair {host, port, code}` runs `adb pair host:port code` and returns success or a clear error. The phone's IP defaults to the WebSocket peer address. `[device]`
- [ ] Finds the connect port via `adb mdns services` (or user input) and runs `adb connect`. The paired device is stored for next time. `[device]`
- [x] Requires Android 11+. Older versions get an explanatory error. `[fake]`

### E12-S05 — scrcpy session

Acceptance criteria:

- [ ] `mirror android_start` launches scrcpy full-screen for the connected device:
  - audio on (Android 11+)
  - keeps the phone interactive
  - window app_id recorded
  - `[phone]`
- [ ] `android_stop`, a phone disconnect and scrcpy exit all update `state.mirroring.android` and restore the previous focus. `[device]`

### E12-S06 — App UI for mirroring

Acceptance criteria:

- [ ] Settings → Mirroring in both apps: AirPlay receiver toggle. **[iOS]** It also shows a one-line how-to ("Control Center → Screen Mirroring → Pi TV"). `[fake]`
- [ ] **[Android]** "Mirror this phone" opens a guided flow:
  - enable Developer options
  - Wireless debugging → Pair with code
  - enter port + code
  - connect
  - start
  - each step explains what to tap
  - `[phone]`
- [x] Documents that DRM apps show black when mirrored. `[fake]`

## Implementation notes

_(append here)_

- **2026-12-08 · E12-S02/S04/S05 (hub side).** `services/mirror.py` (`mirror` command: airplay_enable/disable/status, android_pair/start/stop; AirPlay choice and the paired Android host persist in `state_dir/mirroring.json` instead of rewriting the user's config.yaml; scrcpy exit republishes state) and `backends/mirror.py` (`systemctl --user` for `pitv-uxplay.service`, `adb pair/connect/mdns`, scrcpy via the process backend). 5 tests with the fake backend.
  - Not done: the spike (S01), `pitv-uxplay.service` unit and installer wiring, journal-following session awareness (S03), the "Requires Android 11+" line is ticked only as an error path to be shown by the app (the hub cannot see the phone OS), S06 UI. With this epic, every catalog command has a real handler, so `register_stubs` is now a safety net only.

- **2026-12-08 · E12-S03 (parser and state logic only).** `MirrorSessionWatcher` + `parse_uxplay_line`: connect/disconnect/client-name lines update `state.mirroring.airplay`, pause mpv if playing and toast "Mirroring from <name>". Patterns are loose guesses at UxPlay's log wording and must be checked against real output in spike E12-S01. Not done: the journal follower (`journalctl --user -u pitv-uxplay -f` streaming into `on_line`; the process backend has no streaming-output API yet), resuming playback on disconnect, foreground restore. No S03 box ticked.

- **2026-12-08 · installer + unit.** `pi/systemd/pitv-uxplay.service` (provisional flags `-n "Pi TV" -nh -fs`; the AirPlay name is hardcoded until S01 settles flags, then render it from `mirroring.airplay_name`) and an optional-package `mirroring` installer step (uxplay, scrcpy, adb; missing ones only warn). Dry run and shellcheck clean.

- **2026-12-08 · E12-S03 follower.** `MirrorSessionWatcher.run()` polls `journalctl --user -u pitv-uxplay.service -o cat --cursor-file=<state_dir>/uxplay.cursor` every 2 s (one short process, no streaming API needed), started by the hub when not in fake mode; disconnect now resumes mpv only if the watcher paused it. Unverified against real UxPlay output; foreground restore still missing. No box ticked.

- **2026-12-08 · E12-S03 focus restore.** On disconnect the watcher refocuses the app that was in front when mirroring began (if its window still exists); otherwise the window service's no-dead-end rule returns to the launcher. Fake-tested only. The `[device]` boxes of S03 stay open.

- **2026-12-08 · E12-S06 UI.** iOS Settings → Mirroring: AirPlay receiver toggle (sends `mirror airplay_enable/disable`, follows `state.mirroring`), "Mirroring from <client>" line, how-to and the DRM-black note in the footer. Android Settings tab: AirPlay switch, DRM note, and a guided "Mirror this phone" flow (Developer options -> Wireless debugging -> pairing port and code -> Pair -> Start/Stop via `mirror android_pair/android_start/android_stop`). Both build; the DRM documentation box is ticked (text is in both apps and the user guide). The toggle `[fake]` box is not ticked: it was not driven against the fake hub, and the Android flow is `[phone]`.

- **2026-12-08 · E12-S06 iOS toggle verified against the fake hub.** `RemoteFlowUITests.testAirPlayToggleRoundTripsThroughTheHub` (`tools/test-ui.sh`): the Settings switch flips through `mirror airplay_enable/disable`, the hub's `mirroring` event and back to the switch value. 4 UI tests pass. Tick limited to the iOS half; the criterion is per-platform and Android has no UI test yet, so the box is left open.

- **2026-12-08 · Android Compose UI test (compiled, not run).** `MirroringContent` is now a stateless composable; `app/src/androidTest/.../MirroringUiTest.kt` checks the AirPlay switch label, the DRM note and the pairing step. `:app:assembleDebugAndroidTest` builds the test APK; run it with `./gradlew :app:connectedDebugAndroidTest` on a device or emulator (the emulator crashes on this Mac). The first test's assertion is weak (it only checks the note and the switch exist and that no Android op was sent); strengthen it once it can run.

- **2026-12-08 · E12-S01 (real Pi + owner's iPhone, UxPlay 1.71, labwc 0.20.2).**
  - **Works:** the iPhone found "Pi TV" in Screen Mirroring and mirrored. Portrait mirroring and video playback in portrait looked fine, and the video's **sound plays on the Pi** (HDMI). **Landscape:** switching to landscape while a video plays **lags hard** for a while (not measured; a 500x1080 portrait stream became landscape). Ticked the first and last boxes (owner-verified).
  - **Window:** `app_id` is **`uxplay`**, title "OpenGL Renderer" (GStreamer `glimagesink`). `-fs` has no effect on Wayland: without a rule the window floats, centred, over the launcher. Added a labwc window rule (`<windowRule identifier="uxplay"><action name="ToggleFullscreen"/>` in the installer's `rc.xml` marker block, `pi/labwc/rc-pitv.xml.block`). The owner reported the mirror looked fine with it, but I did not take a screenshot to confirm full-screen, so the full-screen box stays open.
  - **Log lines for `parse_uxplay_line`:** connect = `Accepted IPv6 client on socket 30`; disconnect = `Connection closed for socket 30` and `TEARDOWN request, ...`; stream start = `raop_rtp_mirror starting mirroring` and `begin video stream wxh = 500x1080`. The client name is not logged as a line: it is in the SETUP plist as `<key>name</key><string>...</string>` directly before `sessionCorrelationUUID`. The parser already matched connect/close; the new `ClientNameTracker` reads the name. Captured lines are now in `hub/tests/test_mirror_session.py` (phone name replaced).
  - **Bug found:** run by hand with `nohup`, UxPlay exited silently after a disconnect, and "Pi TV" vanished from the iPhone list until restarted. As the systemd service it survived several connect/disconnect cycles with 0 restarts, so I set `Restart=always` anyway so discovery always comes back.
  - **Not done:** `-hls` for the YouTube app (FR-MIRROR-06), a latency measurement, and a screenshot confirming full-screen.

- **2026-12-18 · E12-S02 on the real Pi.** `mirror airplay_enable` over the admin socket started `pitv-uxplay` (active within 6 s), `state.mirroring.airplay.enabled` became true, the choice was persisted (`~/.local/state/pitv/mirroring.json`), and the Mac's `dns-sd -B _airplay._tcp` listed "Pi TV" (an iPhone's Screen Mirroring list would show it). `airplay_disable` stopped the unit, set the state and the file back, and the advertisement disappeared. Left as it was (disabled). Not done: an actual iPhone mirroring session (connect/disconnect detection, pausing mpv, the toast, restoring focus: S03) and the full-screen flags (S01), which need the iPhone and the TV.

