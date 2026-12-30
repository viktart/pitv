# Pi TV — Test strategy

## 1. Levels

| Level | Where | Tools | Covers |
|---|---|---|---|
| Unit | Mac / CI | pytest, pytest-asyncio; `swift test` (PiTVKit); `./gradlew test` (`:core`) | URL router, format string builder, key maps, pairing rules, config validation; mobile models, hub client (fake transport), coalescer, URL extraction |
| Contract | Mac / CI | `protocol/fixtures/*.json` validated by pydantic, Swift and Kotlin; `tools/test-mobile-contract.sh` against the fake hub | Python ↔ Swift ↔ Kotlin protocol compatibility (ADR-011) |
| Web unit | Mac / Pi | `cd web && deno task check && deno task test` (Deno 2; on the Pi it is `~/.deno/bin/deno`); the hub-side serving, headers, traversal and size-budget tests are in `hub/tests/test_web_client.py` | Pure client modules (protocol parsing, gestures, …); static serving and its security properties |
| Web contract | Mac / Pi | `tools/test-web-contract.sh`: fake hub + `HubClient` over a real WebSocket with the session cookie and the page's Origin (needs Deno) | Cookie pairing → connect → `play` → `evt playback` → logout |
| Web UI | Mac | `hub/tests/web_ui/` (run by `tools/test-web.sh`, or `cd hub && PITV_WEB_UI=1 .venv/bin/python -m pytest tests/web_ui`): Playwright for Python with **WebKit as an iPhone 15 and Chromium as a Pixel 7**, phone-sized screens and touch input, against a real hub with fake backends on the real clock. Every test runs on both engines. Setup once: `cd hub && uv sync --group web-e2e && .venv/bin/playwright install webkit chromium` (about 1 GB in `~/Library/Caches/ms-playwright`; the tests skip with a note until then). The tests assert on what the fake TV received (keys, pointer motion, clicks, typed text, spawned apps, player calls), not on the page's own bookkeeping. `tests/web_ui/browser.py` wraps Playwright: taps are real taps; multi-finger gestures and holds use real touch input in Chromium (DevTools `Input.dispatchTouchEvent`) and pointer events in WebKit, which has no touch-input call | Pairing (wrong code, reload, revoked), the remote buttons and hold-to-repeat, touch surface, trackpad gestures (one finger, tap, two-finger scroll and tap, hold-then-drag), keyboard Live and Compose with Polish text and emoji, Apps, Actions with confirmation, Settings (remove a device, forget this TV), `/send` never playing without a tap, the offline banner and recovery, the cookie never visible to scripts, an accessible name on every control of every screen and sheet (from the browser's own accessibility tree, with a test that the check can fail), load time. **Not covered:** a real thumb on a real phone (WebKit here is Playwright's build on macOS, not iOS Safari), which is what §5.5 is for |
| UI | Mac | XCUITest (iOS simulator); Compose UI tests (emulator) | Main screens in connected / reconnecting / offline states; large text; each iOS layout (see below) |
| Integration (fake) | Mac / CI | Hub in fake mode + httpx + websockets client | Full API flows: pair → connect → play → events → revoke |
| Device smoke | Pi via SSH | `tools/smoke-test.sh` | Real mpv, uinput, wlrctl, CEC, overlay; screenshots |
| Real-device E2E | Owner's iPhone + Android phone + Pi + TV | `tools/test-e2e.sh` (E17, §7) | The real apps drive the real hub; a probe on the Pi checks what the TV received (keys, pointer, exact text, clicks, scroll), plus real mpv, PipeWire volume, processes and screenshots |
| Performance | Pi via SSH | `tools/perf/*.py` | NFR-PERF-01…07 |
| Manual | Human + TV + phones | Checklists below | UX, share flows, mirroring, readability |

**iOS UI-test launch arguments.** `-uitest-host host:port -uitest-token T` start the app paired with no Keychain; they also reset the app's saved preferences so a test never depends on an earlier run. `-uitest-layout a|b|c|d|classic` picks the layout for that launch without saving it. `tools/test-ui.sh` starts the fake hub and passes the host and token; without `uv` on the Mac, run `xcodebuild ... -only-testing:PiTVUITests test` with `TEST_RUNNER_PITV_UI_HOST` and `TEST_RUNNER_PITV_UI_TOKEN` set for any running fake hub. Siri and Home Screen quick actions cannot be driven by XCUITest reliably; the quick-action handler is unit tested and the Home Screen menu is a manual check.

**Android UI-test launch extras.** `MainActivity` honours `uitest_host`, `uitest_port`, `uitest_token` (start paired with a fake hub, preferences reset) and `uitest_layout` (`a|b|c|d|classic`, this launch only) **only in debuggable builds**. `LayoutsUiTest` (each layout, the picker, the offline banner) needs `-Pandroid.testInstrumentationRunnerArguments.pitvHost=10.0.2.2:<port>` and `...pitvToken=<token of a paired test device>` (10.0.2.2 is the emulator's alias for the Mac's localhost) and skips without them; `TrackpadUiTest` (real multi-touch against a recording sink) needs nothing. Run on the emulator only (`ANDROID_SERIAL=emulator-5554`), see dev-workflow.md. The gesture state machine itself (`TrackpadGestureMachine`) and the layout logic are plain JVM tests.

**Android feature tests against the fake hub.** `FeaturesUiTest` (now playing, queue, apps launch/close, actions, settings), `MediaNotificationTest` (the playback notification and its buttons, through the same `PendingIntent`s the system fires) and `HubFixture` (drives the hub from outside the app) run with the same `pitvHost` / `pitvToken` arguments as `LayoutsUiTest`; they are skipped without them. Use the managed device: `./gradlew atd36DebugAndroidTest -Pandroid.testInstrumentationRunnerArguments.pitvHost=10.0.2.2:<port> -Pandroid.testInstrumentationRunnerArguments.pitvToken=<token>`. Note that a fake hub does not move `foreground` on `launch`; the app list's `running` flag is what changes.

## 2. Verification tags used in stories

| Tag | Meaning |
|---|---|
| `[fake]` | Verified by automated tests in fake mode (no hardware) |
| `[device]` | Needs the real Pi (Claude Code runs it over SSH and checks logs and screenshots) |
| `[phone]` | Needs a real phone (user confirms, or Claude Code instructs and the user reports) |
| `[manual]` | Needs human eyes or ears on the TV |

A story is **Done** only when every acceptance criterion is checked with its tag satisfied. If `[device]`/`[phone]`/`[manual]` checks are still waiting on the user, mark the story **Awaiting verification** in the epic file and list exactly what the user should check.

## 3. Device smoke test (`tools/smoke-test.sh`)

1. `pitvctl doctor --json`: all required checks pass.
2. `pitvctl play $TEST_URL`: within 8 s `pitvctl status` shows `playing` and a TV screenshot shows video.
3. Sample `frame-drop-count` and `decoder-frame-drop-count` for 30 s: ≤1% of frames.
4. `pitvctl playback seek 10`: position advances ~10 s.
5. `pitvctl playback speed 1.25`: speed reported 1.25 and drops still ≤1%.
6. `pitvctl key back`: mpv exits, the foreground is the launcher, and a screenshot shows it.
7. `pitvctl nav desktop`, screenshot (desktop visible); `pitvctl nav home`, screenshot (launcher visible).
8. `pitvctl text "zażółć gęślą jaźń"` into a test text field (opened by the smoke test). Clipboard check confirms the exact string.

## 4. Performance tests (`tools/perf/`)

| Script | Measures | Target |
|---|---|---|
| `frames.py` | mpv drop counters over 60 s for 1080p30/60 at 1.0×/1.25× (downloads a 100 s test clip once; 60 fps at 1.25× is 75 frames/s, which a 60 Hz screen cannot show, so there only decoder drops are judged) | NFR-PERF-04 |
| `latency.py` | WS `key` command RTT, emit time at the kernel (evdev timestamp of the hub's virtual keyboard) and hub-side processing time (from the `summary` log lines) over 500 samples. ON the Pi it leaves out the network; `--host` from the Mac gives the round trip over Wi-Fi | NFR-PERF-01 |
| `pointer.py` | 2-minute pointer stream at 120 Hz; message sent→pointer event in the kernel (p50/p95), pixels lost, hub CPU. It pauses 25 ms at each direction change: a pending +1 px and the next −1 px cancel inside the hub's 8 ms accumulator, which would read as latency | NFR-PERF-02 |
| `share_to_frame.py` | `play` command → first `playing` event, 10 runs (default clip Big Buck Bunny) | NFR-PERF-03 |
| `app_playback.py` | Playing a YouTube link in the YouTube TV app (E13-S10, ADR-022): time to first frame cold and warm (`--start-runs N`), dropped frames, size, app CPU, PSS, temperature, throttling and swap over 60 s (and `--long SECONDS`), then a clean-exit check. It starts VacuumTube itself with a loopback-only debugging port (`_cdp.py`) and always closes it again. `--dry-run` prints the plan | Proposed: cold ≤10 s p50, warm ≤4 s p50, ≤1 % dropped at 1080p30, `throttled=0x0`; the owner may accept a deviation |
| `idle.py` | Hub CPU% and RSS over a window (10 minutes for the record), with `--clients N` idle sessions held open, over a paired device's token or `--admin` (the local admin socket, no device needed); run it ON the Pi with `hub/.venv/bin/python`. Last result: no client 0.71 %, one session 0.80 %, 61 MB (E15, 2026-12-13) | NFR-PERF-05 |
| `home.py` | `nav home` from mpv/Brave/desktop → `wlrctl` says the launcher is focused (polled every ~15 ms from outside the hub), 5 runs each | NFR-PERF-07 |
| boot timing | `systemd-analyze --user` + hub log "launcher visible" timestamp after reboot (ask the user before rebooting) | NFR-PERF-06 |

All scripts run ON the Pi with `hub/.venv/bin/python tools/perf/<script>.py` (copy with `rsync -a tools/perf/ pitv:pitv/tools/perf/` when the hub must not be restarted; `tools/deploy.sh` restarts it). They use the TV: run them when nobody is watching.

Record results in the table in §6 with the date and commit.

## 5. Manual checklists

### 5.1 TV experience

- [ ] Launcher readable from 3 m. Focus ring obvious. No flicker.
- [ ] Every tile launches. Home returns within 1 s from each.
- [ ] Desktop button shows the normal desktop. Home returns to TV mode.
- [ ] Overlays (volume, loading, error, pairing code) appear above the launcher, mpv and full-screen Brave.
- [ ] No screen blanking during a 30-minute video.

### 5.2 Phone app

- [ ] Discovers the Pi within 3 s on first launch (iOS Local Network prompt accepted).
- [ ] Pairing: wrong code → attempts left shown; 5 wrong → lockout; correct → paired.
- [ ] Remote buttons have haptics; D-pad navigates the launcher.
- [ ] Trackpad: move, tap, two-finger tap (right-click), two-finger scroll, drag a window.
- [ ] Keyboard: Polish diacritics and emoji typed into Brave's address bar.
- [ ] Airplane mode on/off → reconnects within 2 s after the network returns.
- [ ] A video in a web page (E13-S11): start it in Brave on the TV → the phone shows it as playing with "In browser"; pause, seek and speed work; Subtitles, Audio and Quality show when the player has them and switch what the TV shows; Fill screen plus F11 gives a full-screen picture; Home pauses it.

### 5.3 Share flows (each on iOS and Android)

- [ ] Brave → Share → Send to Pi TV → plays. Brave stays in front.
- [ ] YouTube app → Share → Send to Pi TV → plays.
- [ ] Safari / Chrome → Share → plays.
- [ ] YouTube app → Share → Send to Pi TV: "Open in YouTube" is the **first** button; tapping it opens the video in the YouTube app on the TV (full-screen, at that video), and the YouTube app on the phone stays in front (E13-S10).
- [ ] A video in the YouTube app (E13-S12), sent with "Open in YouTube": the phone shows title and position next to the D-pad; −10/+10, the seek bar, next, subtitles and slower/faster change what the TV shows; the lock screen shows the video. After *next* the seek bar and −10/+10 go away; sending a link brings them back.
- [ ] A link that is not YouTube (e.g. vimeo.com): no "Open in YouTube"; the buttons are Play now, Add to queue, Open in browser, in that order.
- [ ] Non-video page with mode auto → opens in Brave on the Pi.
- [ ] Share while playing → "Add to queue" → plays after the current item.
- [ ] Pi offline → clear error within 10 s.

### 5.4 Mirroring

- [ ] iPhone Control Center lists "Pi TV". Mirroring is full-screen with audio and pauses mpv.
- [ ] Stopping mirroring returns to the previous screen.
- [ ] Android guided pairing works. scrcpy is full-screen with audio (Android 11+).
- [ ] Netflix in the mirrored phone shows black: expected, and documented in the user guide.

### 5.5 Web client (browser remote, E15), on iPhone Safari, Android Chrome and Brave

Open `http://pitv.local:8765/` on the phone. The automated browser tests run on WebKit and Chromium engines with emulated touch; this list is what they cannot see (a real thumb, a real iOS Safari, a real Android Chrome, vibration, the phone's own keyboard). Do it once per browser.

- [ ] Pairing: the code on the TV is accepted; the page lands on the remote and stays paired after closing the tab and opening it again.
- [ ] Add to Home Screen: the "Pi TV" icon opens a bar-less app. Note whether it needs pairing again.
- [ ] Remote: D-pad, OK, Back, Home, volume and mute answer without a noticeable delay; holding an arrow repeats and stops the moment you lift.
- [ ] Vibration on press (Android Chrome only; Safari has none).
- [ ] Trackpad for two minutes: the pointer follows the finger smoothly, tap clicks, two fingers scroll, two-finger tap right-clicks, hold-then-move drags; the page never scrolls, zooms or goes back.
- [ ] Keyboard Live and Compose: "zażółć gęślą jaźń" and an emoji arrive in Brave's address bar on the TV.
- [ ] Lock the phone for a minute and unlock: "Connected" is back within 2 seconds. Same after airplane mode on and off.
- [ ] Apps, Actions (one that asks first), TV & audio, Settings: each does what it says; Forget this TV returns to the pairing screen.
- [ ] Send a link: paste a YouTube link and play it; the bookmark and the iPhone Shortcut open `/send` with the link ready and nothing plays until you tap (user guide, "Send a link from the browser").
- [ ] VoiceOver (Safari) or TalkBack (Chrome) can reach and operate every button of the Remote.
- [ ] With the Pi's hub restarted (`systemctl --user restart pitv-hub`) the open page reconnects by itself.

### 5.6 Bluetooth audio and sound settings (E16), on both apps and the web client

Needs a Bluetooth speaker or headphones that can be put in pairing mode, and a TV or video with a visible speaker (lips or claps).

- [ ] Settings → TV, audio & mirroring → Bluetooth → *Scan for speakers*: the device appears within about 15 seconds while it is in pairing mode, and nothing but audio devices (no phones, watches or TVs) is listed.
- [ ] *Pair*: the speaker connects, and "Output" now lists it (and plays sound) within a few seconds. A device that is not in pairing mode says so in plain words.
- [ ] A device that wants a PIN says that it cannot be paired from here. Note which devices these were.
- [ ] Switch the speaker off and on: it reconnects by itself. Reboot the Pi (ask first) and do it again.
- [ ] *Disconnect* and *Connect* from the app; *Forget* asks first, and the speaker no longer reconnects.
- [ ] Sound: set the volume ceiling to 60 and press volume up past it: the volume stops at 60. Set it back.
- [ ] Audio delay: with a video playing through the speaker, move the delay until the sound matches the picture, use *Play a test sound* to hear the change; start a new video and restart the hub: the delay is still applied.
- [ ] Each output remembers its volume: set HDMI to 30 and the speaker to 70, switch between them in the app and the volume follows.
- [ ] A scan ends when the app is closed or the screen is left (the Pi's Bluetooth stops discovering within a minute).

## 6. Results log

| Date | Commit | Test | Result | Notes |
|---|---|---|---|---|
| 2026-12-19 | 1704147 + perf scripts | `latency.py` (500 key taps, ON the Pi, admin socket) | pass | NFR-PERF-01: round trip p50 0.8 ms / p95 1.3 ms; key event in the kernel p95 0.7 ms; hub processing p95 0.16 ms (target 5 ms). Network not included: add the Wi-Fi round trip |
| 2026-12-19 | 1704147 + perf scripts | `pointer.py` (120 Hz, 120 s) | pass | NFR-PERF-02: sent→kernel event p50 6.4 ms, p95 8.4 ms, max 9.5 ms; 14034 of 14034 px emitted (94 events/s, the hub merges messages per 8 ms tick); hub 3.4 % CPU, 65 MB while streaming. The first version of the script showed 355 ms: it was the script (direction reversals), see its docstring |
| 2026-12-19 | 1704147 + perf scripts | `share_to_frame.py` (10 runs) | p50 5.16 s: **just over target** | NFR-PERF-03 (≤5 s p50, ≤8 s p90): p50 5.16 s, p90 5.41 s, min 5.04, max 6.56 (first, cold run); the command is accepted in 0.2 s. About 4.5 s is yt-dlp's extraction (E14 notes, 2026-12-08). Needs the owner's decision: accept, or resolve the URLs in the hub |
| 2026-12-19 | 919ddf1 | `share_to_frame.py` after ADR-020 (visionos client, retry on 403) | p50 2.38 s, p90 9.5 s | NFR-PERF-03: p50 met (was 5.16 s), p90 missed (9.5 s against 8 s): about 1 play in 5 needs a retry of 3 to 5 s. 16 of 16 test plays succeeded |
| 2026-12-19 | 1704147 + perf scripts | `home.py` (5 runs × mpv, Brave, desktop) | pass | NFR-PERF-07 (≤1 s): launcher focused after p50 20 ms from mpv (max 25), 64 ms from Brave (max 68), 19 ms from the desktop (max 21), by `wlrctl` outside the hub; one TV screenshot 0.4 s after Home from a playing video showed the launcher |
| 2026-12-19 | 1704147 + perf scripts | `frames.py` (60 s each, mpv.conf `hwdec=auto-safe`, real 1080p60 H.264 clip + its 30 fps copy) | pass (with a note) | NFR-PERF-04: 1080p60 at 1.0×: 0 drops, CPU 23 % busy; 1080p30 at 1.0×: 0, 14 %; 1080p30 at 1.25×: 0, 17 %; 1080p60 at 1.25×: 0 decoder drops, 25 % busy, but the output drops 20 % because 75 frames/s cannot be shown on a 60 Hz screen. The requirement should say so (decision for the owner). No throttling in any run |
| 2026-12-19 | a9be5ff + `hwdec-codecs=hevc` | `share_to_frame.py` with mpv 0.42 (E04-S13) and HLS first (ADR-020/021) | **pass**: p50 2.93 s, p90 3.13 s | NFR-PERF-03: 10 of 10, min 2.74, max 3.51, no retry; the p90 miss of the direct streams (9.5 s) is gone, the p50 is 0.5 s above theirs |
| 2026-12-19 | a9be5ff + `hwdec-codecs=hevc` | `frames.py` with mpv 0.42 (E04-S13; vo `gpu-next` on `waylandvk`) | pass | NFR-PERF-04: 1080p60 at 1.0×: 1 dropped of 3603 (0.03 %), CPU 19 % (0.40: 23 %); 1080p60 at 1.25×: 0 decoder drops, 23 % (output limited by the 60 Hz screen, as before); 1080p30 at 1.0×: 0, 13 %; 1080p30 at 1.25×: 0, 15 %; `throttled=0x0` |
| 2026-12-20 | E13-S10 build (hub 0.1.0), VacuumTube 2.1.1 | `app_playback.py --start-runs 5 --long 600` (the YouTube TV app, clip `aqz-KE-bpKQ`) | start times pass; **playback has frame drops** | E13-S10, ADR-022. Cold start (app closed → `--deeplink` → `currentTime` > 0): 5 of 5, p50 2.67 s, p90 2.78 s. Warm handoff (app open on another video): 5 of 5, p50 1.36 s, p90 1.54 s. Playback: YouTube's auto quality chose **1280x720 at 60 fps** (not 1080p), 3604 frames per minute, **2.3 to 3.7 % dropped** over 10 minutes (6.1 % in the first minute), app CPU about 100 % of one core (machine 28 to 33 %), PSS 490 → 557 MB, 41 to 44 C, `throttled=0x0`, swap 0. Quality was not forced to 1080p. mpv on the same Pi for comparison (2026-12-19, mpv 0.42): 1080p60 0.03 % dropped, CPU 19 %; `share_to_frame.py` in the same session: p50 3.02 s (5 runs). Hub idle with the app open and paused, 10 min: 0.98 % CPU, peak 69.9 MB (NFR-PERF-05 met). Exit: no process left, debugging port closed. The 1 % drop target is not met by the app at the quality YouTube picks: the user guide tells to use Play now for the smoothest picture. Needs the owner's acceptance |
| 2026-12-22 | E13-S11 build | `idle.py --clients 1 --admin`, 10 min, Brave open with a page video paused | pass | NFR-PERF-05: hub 0.80 % of one core, peak 68 MB. The extension's cost while the example film plays is not measured yet |
| 2026-12-30 | E13-S12 build, VacuumTube open | `idle.py --clients 1 --admin`, app paused in front, 600 s | **over target** | NFR-PERF-05: hub 1.23 % of one core (second run; first run 1.24 %), peak 66 MB. The build before E13-S12 in the same state: 1.17 %, so the story adds about 0.06 %. Freshly restarted hub, no app: 0.87 % (180 s). App open behind the launcher: 1.38 % (300 s). See known-bugs.md KB-P1 |

The browser extension (E13-S11) is tested on the Mac without a Pi: `cd pi/native-host/extension && deno task check && deno task test`, and `cd hub && PITV_PAGE_VIDEO=1 .venv/bin/python -m pytest tests/page_video` (the real extension and native host in Playwright's Chromium, with a fake hub and the test page `tools/page-video/`; needs `uv sync --group web-e2e`, `.venv/bin/playwright install chromium` and ffmpeg). `tools/page-video/serve.sh` serves the same test page by hand, and `tools/fake-page-video.py` stands in for the extension against a fake hub.

## 7. Real-device end-to-end suite (E17)

`tools/test-e2e.sh` runs the native apps on the owner's phones against the real Pi and checks each effect on the TV.
Design, safety rules and the full check list: `docs/epics/E17-real-device-e2e.md`.

| Command | What |
|---|---|
| `tools/test-e2e.sh` | iPhone (XCUITest `RealPiE2ETests` via `xcodebuild` on the device) then Android (`RealPiE2ETest` via `installDebug` + `am instrument`) |
| `tools/test-e2e.sh --ios` / `--android` | One phone |
| `tools/test-e2e.sh --android-emulator` | The Android suite on the managed emulator `atd36` against the real Pi (no phone; for working on the tests) |
| `tools/test-e2e.sh --only <test>` | One test, e.g. `test05_VolumeButtonsChangeTheRealSink` or `t05_volumeButtonsChangeTheRealSink` (repeatable) |
| `tools/test-e2e.sh --pairing` | Also real mDNS discovery and pairing with the code from the TV (creates a device, revoked at the end) |
| `tools/test-e2e.sh --guided` | Interactive: share sheets, lock screen, Siri, airplane mode, haptics, screen readers, mirroring; the Pi side is checked automatically |
| `tools/test-e2e.sh --witness-only` | Start only the witness (writes its URL and token to the run folder) while writing tests |

**Before a run:** the Pi is idle (nothing playing, or pass `--force`), the iPhone is unlocked with Auto-Lock set to
Never for the run, the Android phone is on USB debugging and unlocked (on Xiaomi, tap Install on the two "Install via USB"
prompts). The suite moves the apps' own preferences aside and puts them back, never touches their pairing, keeps the
Android screen on only for the run, creates and revokes its own hub devices and restores volume, mute and AirPlay.

**Output:** `tmp/e2e/<run>/report.md` (per-test table, steps, notes), `events.jsonl` (everything the TV and hub
reported), `screens/` (TV screenshots at key steps and every failure), `hub.log`, `ios.xcresult`, `android-instrument.log`.
Tests named `…knownBug…` reproduce an entry of `docs/known-bugs.md` and are reported as "known bug", not as failures.

**How it checks the TV:** `tools/e2e/pi_probe.py` runs on the Pi during the run (system Python, GTK 4, no network port).
It reads the hub's "Pi TV Keyboard/Pointer" uinput devices and opens a full-screen focused text field on the TV, so a
test can assert the exact text that arrived, or that a click landed in a window, after going through labwc.
