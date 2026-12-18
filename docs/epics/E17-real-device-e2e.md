# E17 — Real-device end-to-end tests (phones ↔ Pi ↔ TV)

**Milestone:** M2 (supports the sign-off of E09–E11) · **Depends on:** E02, E04–E08, E09–E11 · **Status:** Awaiting verification (built; the phone runs need the owner at the phones)
**Requirements:** testing.md §1, NFR-REL-02, NFR-PERF-01…03; every FR the mobile apps implement

## Goal

Test the native apps the way they are used: the **real app on the owner's real iPhone and Android phone**, talking over the
**real Wi-Fi** to the **real hub on the Pi**, driving **real mpv, uinput, wtype and PipeWire**, with the effect checked
**on the TV itself**, not only in the hub's bookkeeping. One command runs it and leaves a report.

The fake-hub tests (`tools/test-ui.sh`, `FeaturesUiTest`, Playwright) prove the apps speak the protocol. This suite proves
that a tap on the phone does the right thing on the TV. That is what the many open `[phone]` criteria in E09–E11 ask for.

## How it works

```
 Mac (tools/test-e2e.sh)                                   Pi (ssh pitv)
 ┌───────────────────────────────┐   ssh stdin/stdout   ┌──────────────────────────────────┐
 │ run.py: preflight, snapshot,  │ ───────────────────▶ │ pi_probe.py (only during a run)  │
 │ test devices, teardown, report│ ◀─────────────────── │  · reads "Pi TV Keyboard/Pointer"│
 │                               │   JSON events        │    uinput devices (raw evdev)    │
 │ witness HTTP (LAN, run token) │                      │  · probe window (GTK4) on the TV:│
 │  /v1/tv/wait  /v1/hub/wait    │                      │    focused text field, records   │
 │  /v1/pi/...   /v1/step        │ ── WebSocket ──────▶ │    keys, text, clicks, scroll    │
 └──────────────▲────────────────┘    (own token)       │ pitv-hub (real backends)         │
                │ HTTP: "did the TV see it?"            └───────────────▲──────────────────┘
 ┌──────────────┴────────────────┐                                      │ WebSocket / HTTP
 │ iPhone: XCUITest RealPiE2E    │ ─────────────────────────────────────┤ (the app itself)
 │ Android: am instrument        │ ─────────────────────────────────────┘
 │   RealPiE2ETest               │
 └───────────────────────────────┘
```

- **The witness** (`tools/e2e/run.py`, on the Mac) is the test oracle. Tests on the phone tap a control, then ask the
  witness to wait for the effect: a `KEY_RIGHT` on the hub's virtual keyboard, the exact text in the probe window,
  `playback.status == playing`, the real PipeWire volume, a running `uxplay` process. Waits are long-polls, so the
  assertion fails at the step that broke, with the events the TV did see.
- **The probe** (`tools/e2e/pi_probe.py`, on the Pi, system Python with GTK 4) runs only while a run is going. It is a
  test tool, never installed as a service, and it opens no network port: it talks to the Mac over the SSH session.
- **Evidence:** every step is recorded with its result; failures and key steps save a TV screenshot. The run folder
  `tmp/e2e/<run-id>/` holds `report.md`, `events.jsonl`, the hub log of the run, screenshots and the raw test output.

## Safety rules (the phones and the Pi are the owner's daily devices)

1. **The owner's pairing and preferences on the phones are never touched.** Test launches use an isolated store:
   iOS keeps the token in memory and moves the app's own preferences aside, putting them back on the next normal
   launch. Android does the same with its `pitv` preferences (S01). The runner launches each app normally at the end,
   which restores them, and checks it.
2. **Android tests are installed with `installDebug` + `am instrument`, never `connectedAndroidTest`**, which
   uninstalls the app (and its pairing) after the run. A release-signed install on the phone stops the run with a
   clear message instead of being replaced.
3. **Test devices are the run's own.** The runner creates `E2E witness/iPhone/Android <run>` with
   `pitvctl devices add` and revokes exactly those at the end, plus any device the pairing test created (found by
   diffing the device list). The owner's devices are never revoked.
4. **The Pi is put back:** volume, mute and AirPlay receiver as they were; playback stopped only if the run started it;
   the probe window closed; Home. The run refuses to start while something is playing (`--force` overrides).
5. **No destructive actions:** no reboot, shutdown, update or audio output switch. `restart_hub` is used once, by the
   reconnect test, and it is the documented way to restart the service.
6. **Nothing private is committed:** run folders live in `tmp/`; device ids, the Pi's address and tokens stay there.

## What is tested

`auto` = fully automatic on the phone + Pi. `guided` = the runner tells the owner what to do on the phone (and on the
TV), then checks the Pi side by itself and asks only for what it can't see (`tools/test-e2e.sh --guided`).

| # | Area | Check | iOS | Android |
|---|---|---|---|---|
| 1 | Connection | App connects to the real hub; Settings shows its real name, version and this test device | auto | auto |
| 2 | Discovery + pairing | Fresh (isolated) app finds Pi TV by mDNS; a wrong code is refused; the code from the TV pairs; the device appears on the hub | auto (`--pairing`) | auto (`--pairing`) |
| 3 | D-pad | Up/Down/Left/Right/OK/Back reach the TV as `KEY_UP…KEY_ESC` key down+up | auto | auto |
| 4 | Touch surface | Swipes become arrow keys, tap becomes OK | auto | auto |
| 5 | Navigation | Home and Desktop change the real foreground; screenshot | auto | auto |
| 6 | Volume | +, −, mute change the real PipeWire sink (`wpctl`), not just the hub's number | auto | auto |
| 7 | Hardware volume keys | Phone volume keys step the TV volume (Android E10-S08) | — | auto |
| 8 | Playback handoff | Paste link → real yt-dlp + mpv plays a YouTube video within 20 s; mini player shows the title | auto | auto |
| 9 | Now playing | Pause/resume, ±10 s, speed, stop act on real mpv | auto | auto |
| 10 | Queue | A queued link shows in Up next and can be removed | auto | auto |
| 11 | Trackpad | Drag moves the TV pointer in the same direction; tap clicks; two-finger tap right-clicks; two-finger drag scrolls (checked in the probe window, through labwc) | auto | auto |
| 12 | Keyboard Live | "zażółć gęślą jaźń" arrives exactly in a focused text field on the TV; Backspace deletes; Enter | auto | auto |
| 13 | Keyboard Compose | Same text sent at once; emoji; known bugs KB-1/KB-2 run as expected failures | auto | auto |
| 14 | Apps | Launch Desktop and a real app; Running indicator; long-press Close closes it on the Pi | auto | auto |
| 15 | Actions | A confirm action asks first; Cancel runs nothing; Run runs it and the result toast appears | auto | auto |
| 16 | TV & audio | AirPlay switch starts/stops the real `uxplay`; audio output list shows the real sinks | auto | auto |
| 17 | Reconnect | Hub restarted on the Pi → app shows offline, then Connected again; measured | auto | auto |
| 18 | Revoked | Test device revoked on the Pi → app leaves the remote and says so | auto | auto |
| 19 | Share sheet | Share from YouTube / Safari / Chrome / Brave → plays; "Add to queue" while playing | guided | auto (intent) + guided (apps) |
| 20 | Media notification / lock screen | Notification buttons pause/seek mpv; iOS Live Activity shows the title | guided | auto (`PendingIntent`) + guided |
| 21 | Siri / Shortcuts / quick actions | "Play/pause on Pi TV", Home Screen quick actions | guided | guided (launcher shortcuts) |
| 22 | Network loss | Airplane mode on/off → Connected within 2 s | guided | guided |
| 23 | Haptics, TalkBack/VoiceOver, large text | Felt and heard by the owner | guided | guided |
| 24 | Mirroring | AirPlay from Control Center; Android guided scrcpy | guided | guided |

## Stories

### E17-S01 — Safe test launches on real phones (iOS, Android)

Platform status: iOS ☐ · Android ☐

- [x] Test launches (`-uitest-host/-uitest-token`, new `-uitest-fresh`; Android `uitest_*` extras, new `uitest_fresh`) move the app's own preferences aside instead of deleting them, and the next normal launch (app, share target) puts them back exactly. `[fake]` unit tests on both platforms.
- [x] `-uitest-fresh` / `uitest_fresh` start unpaired with an in-memory token store, so the real pairing flow can be tested without touching the Keychain / Keystore pairing. `[fake]`
- [ ] After a run, the owner's app opens paired to their Pi with their layout. `[phone]`

### E17-S02 — Pi probe

- [x] `pi_probe.py` streams key, button and relative-motion events from the hub's virtual devices, re-finding them after a hub restart. `[device]`
- [x] On request it opens a full-screen probe window that takes focus and reports text, keys, clicks, scroll and pointer motion, and closes it again. `[device]`

### E17-S03 — Witness and runner

- [x] `tools/test-e2e.sh` preflights (SSH, hub, phones, nothing playing), snapshots the Pi, creates the run's test devices, starts the probe and the witness, runs the suites, and always tears down (rules 1–4). `[device]`
- [x] Writes `tmp/e2e/<run>/report.md` with a pass/fail table per platform, durations, screenshots and the hub log. `[device]`

### E17-S04 — iOS suite on the iPhone (`PiTVUITests/RealPiE2ETests`)

- [ ] Rows 1–6 and 8–18 run on the iPhone against the real Pi. `[phone]` `[device]`

### E17-S05 — Android suite on the phone (`androidTest/.../e2e/RealPiE2ETest`)

- [ ] Rows 1–20 that are `auto` for Android run on the phone against the real Pi. `[phone]` `[device]`

### E17-S06 — Guided checks (`--guided`)

- [ ] Walks the owner through rows 19–24 one at a time, checks the Pi side automatically, records pass/fail/notes. `[manual]`

### E17-S07 — Docs

- [x] `testing.md` and `CLAUDE.md` list the suite; the results log records each run.

## Implementation notes

- **2026-12-15 · E17-S01…S07 built.**
  - **What:** `tools/test-e2e.sh` → `tools/e2e/run.py` (runner + witness HTTP server on the Mac, hub WebSocket listener,
    teardown, report), `tools/e2e/pi_probe.py` (Pi), `tools/e2e/guided.py` (15 guided steps), iOS
    `PiTVUITests/RealPiE2ETests.swift` (+ `RealPiE2EBase`, `E2EWitness`; 16 tests), Android
    `androidTest/.../e2e/RealPiE2ETest.kt` (+ `Witness.kt`; 19 tests). Safe test launches: `TestIsolation` in PiTVKit and
    in the Android app (`PiTvApplication` restores on every process start), `-uitest-fresh` / `uitest_fresh`.
  - **Verified:** the probe on the Pi (uinput keys, exact Polish text and a pasted emoji in the GTK field, Backspace,
    focus); the witness endpoints; the full Android suite on the managed emulator `atd36` against the real Pi and TV:
    17 passed, KB-2 reproduced, the pairing test skipped (opt-in; mDNS does not cross the emulator's NAT). After the run
    the Pi was exactly as before (volume, mute, AirPlay, idle on the launcher, Brave closed, only the owner's devices).
    iOS: the suite builds and signs for the iPhone with no warnings; the first device run stopped at "Unlock <phone> to Continue", so no iOS test has run on the phone yet.
  - **Found by the suite:** KB-2 confirmed on the TV (deleting 👍🏽 on Android leaves "a" instead of "ab"; known-bugs.md
    updated). The hub reports `foreground.app = "brave"` (the browser's name from config) for the `browser` app, while
    api-protocol.md says the apps id; both apps already treat "brave" as a browser, so the tests accept either.
    Follow-up: decide which is right and align the doc or the hub.
  - **Surprises:** the hub venv's `python3` shadows system Python on the Pi, which has GTK (the probe runs
    `/usr/bin/python3`); `pgrep -f name` over SSH matches its own shell, so only a bracketed regex may appear in the
    command; a GTK window that went behind the launcher cannot take focus back on Wayland without an activation
    token, so every probe "open" makes a new window; grim screenshots of mpv's full-screen video are black (direct
    scanout), so playback is checked through mpv's state, not pixels; Xiaomi phones ask on screen before every adb
    install (`INSTALL_FAILED_USER_RESTRICTED` if nobody taps); uv is not installed on this Mac, so the runner uses the
    hub venv. XCUITest has no two-finger drag, so iOS two-finger scroll is a guided step.
  - **Awaiting verification (owner):**
    1. iPhone: unlock it, set Auto-Lock to Never for the run, then `tools/test-e2e.sh --ios`. The first run asks
       "PiTVUITests-Runner would like to find devices on your local network": the test taps Allow by itself; if it
       can't, tap Allow. Afterwards open Pi TV once and check it is still paired with your layout (S01 `[phone]`).
    2. Android: unlock, then `tools/test-e2e.sh --android` and tap Install on both "Install via USB" prompts. Then open
       Pi TV and check it is still paired.
    3. Optional: `tools/test-e2e.sh --pairing --ios` / `--android` (real discovery + pairing; the extra device is
       revoked at the end), and `tools/test-e2e.sh --guided` for the share sheets, lock screen, Siri, airplane mode,
       haptics, VoiceOver/TalkBack and mirroring.


- **2026-12-18 · Regression tests for two Android keyboard bugs; the phone no longer locks mid-run.**
  - `t12b_textArrivesInABraveInputInBothModes` (`RealPiE2ETest`): types into a real input in Brave on the TV, one character per call in Live mode and a whole string in Compose, and reads the text back. The witness serves a page (`/e2e/page`, its own token because the URL lands in Brave's history) that reports the input's value; new witness calls `/v1/pi/browser-input/{open,clear,close}` and `GET /v1/pi/browser-input`. The probe window cannot catch this class of bug, because it is not Chromium. With the `wtype` fix removed on the Pi the input held `w1` instead of the text, so the test fails without the fix; with it, it passes in 14 s. Teardown closes the page. Not ported to iOS yet: the bug is in the hub, so one platform proves it, but an iOS twin is cheap now that the witness exists.
  - `LayoutsUiTest.keyboardSheetScrollsAboveTheImeAndHoldsStill`: the Keyboard sheet content has a scroll action (new tag `keyboard-sheet-content`) and its position holds still for 1.6 s with the IME up. It fails without `verticalScroll` ("ScrollBy is defined"). The bounce itself only appears with a tall IME, so the stillness check can only fail on such a phone; the scroll check is deterministic.
  - Why the phone locked mid-run: `stay_on_while_plugged_in` does nothing when the phone reports no power, which is the case over this USB link (`mIsPowered=false`), and the Compose tests click inside the app, which is not user activity, so the phone's 10 minute screen timeout locked it. The run now sets `screen_off_timeout` to 30 minutes and puts the owner's value back in teardown. Manual UI-test steps in CLAUDE.md say the same.
  - MIUI: one run hung at the first test with the background-start permission back on `ignore` seconds after the script set it. It did not repeat. The run now re-allows it every 2 s while the tests run and says so in the report if it had to.
