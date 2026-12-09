# E10 — Mobile remote, now playing, trackpad & keyboard

**Milestone:** M2 · **Depends on:** E09, E04, E05, E06, E07 · **Status:** In progress (iOS and Android both have the three-layout trial; awaiting verification on the owner's phones)
**Requirements:** FR-APP-05…10, FR-INPUT-01, FR-INPUT-03, FR-INPUT-04, FR-INPUT-06, FR-CTRL-01…06, FR-APPS-03, FR-ACT-02, FR-SEC-04, NFR-UX-01, NFR-PERF-01, NFR-PERF-02

## Goal

The everyday screens: an Apple TV-style remote with a now-playing card, a fluid trackpad with a Unicode keyboard, the Apps and Actions screens, and Settings. They are built natively in SwiftUI (iOS) and Jetpack Compose (Android) on top of each platform's core layer from E09.

Platform tracking works as in E09: unmarked criteria apply to both apps, **[iOS]**/**[Android]** criteria to one. Tick each platform in the story's status line.

## Stories

### E10-S01 — Remote screen

Platform status: iOS ☐ · Android ☐

Acceptance criteria:

- [ ] Layout, top to bottom:
  - Now Playing card (S02, collapsed when idle)
  - D-pad
  - row Back · Home · Desktop
  - transport row −10 s · Play/Pause · +10 s
  - speed chips 1.0 · 1.25 · 1.5 · 2.0
  - volume − · mute · +
  - `[fake]`
- [ ] D-pad offers two modes, chosen in Settings:
  - **buttons:** four arrows + center OK
  - **touch surface** (Siri Remote-like): swipe = arrow (repeats while held past an edge), tap = OK
  - `[phone]`
- [ ] Every press sends the matching `key`/`nav`/`playback`/`volume` command and gives haptic feedback (toggleable). The D-pad is ≥1/3 of screen width (NFR-UX-01). `[fake]`, `[phone]`
- [ ] Button → key emitted ≤100 ms p95 on 5 GHz Wi-Fi (NFR-PERF-01, measured with `tools/perf/latency.py` plus in-app timestamps). `[device]`

### E10-S02 — Now Playing card

Platform status: iOS ☐ · Android ☐

Acceptance criteria:

- [ ] Shows thumbnail, title, a progress scrubber (seeks on release via `seek_to`), elapsed/remaining time, a live badge, a Stop button, and the queue count. `[fake]`
- [ ] Expands to a queue sheet with remove and clear (and reorder, if `move` is implemented). `[fake]`
- [ ] Updates smoothly between 1 Hz events by interpolating position while playing. `[fake]`

### E10-S03 — Trackpad surface

Platform status: iOS ☐ · Android ☐

Acceptance criteria:

- [ ] Gestures (FR-INPUT-03):
  - one-finger move
  - tap = left click
  - two-finger tap = right click
  - two-finger pan = scroll, with optional inertia
  - long-press then move = drag
  - `[phone]`
- [ ] Client-side acceleration curve adjustable by sensitivity. Natural scrolling toggle. Scroll speed slider (FR-INPUT-06). `[fake]`
- [ ] Sends coalesced `m`/`s` messages at 60–120 Hz. A 2-minute pointer session shows no visible stutter on the TV (NFR-PERF-02). `[phone]`, `[manual]`
- [ ] Optional keep-screen-awake while on this tab (FR-APP-08). `[phone]`

### E10-S04 — Keyboard

Platform status: iOS ☐ · Android ☐

Acceptance criteria:

- [ ] Keyboard button opens the native keyboard. Two modes:
  - **Live:** each insertion is sent as `text`, each deletion as `key backspace`
  - **Compose:** type, then Send
  - `[fake]`
- [ ] Special keys row: Esc, Tab, ←, →, ↑, ↓, Enter, Backspace, Ctrl+L, Ctrl+T, Ctrl+W, Alt+←, F11. `[fake]`
- [ ] "zażółć gęślą jaźń" and an emoji typed on the phone appear exactly in Brave on the TV. `[device]`, `[phone]`

### E10-S05 — Apps screen

Platform status: iOS ☐ · Android ☐

Acceptance criteria:

- [ ] Grid of apps from `/apps`, with icons (**[Android]** Material Symbols; **[iOS]** mapped to SF Symbols, see `architecture.md` §9) and running indicators. Tap launches; long-press shows Close (FR-APPS-03). `[fake]`
- [ ] Refreshes on `apps_changed`. `[fake]`

### E10-S06 — Actions screen

Platform status: iOS ☐ · Android ☐

Acceptance criteria:

- [ ] Grid of actions (grouped if `group` is set) with a confirmation dialog for `confirm: true`. Shows a spinner while running. `[fake]`
- [ ] When `action_finished` arrives: output `toast` → snackbar; output `sheet` → bottom sheet with a monospace output tail and the exit code (FR-ACT-02). `[fake]`

### E10-S07 — Settings

Platform status: iOS ☐ · Android ☐

Acceptance criteria:

- [ ] Hubs: rename locally, forget, re-pair, and paired devices list with revoke (FR-SEC-04). `[fake]`
- [ ] Input: D-pad mode, sensitivity, scroll speed, natural scroll, haptics, keep awake. `[fake]`
- [ ] Playback: default share mode (auto/now/queue/browser, stored in the shared prefs used by the extensions), SponsorBlock default. `[fake]`
- [ ] TV and audio: audio output picker (FR-CTRL-03), TV on/standby/switch input (FR-CTRL-04), AirPlay receiver toggle (from E12). `[fake]`
- [ ] System: status view from `system status` (FR-CTRL-06); Restart hub / Reboot / Shut down with confirmation (FR-CTRL-05); about (app + hub versions). `[fake]`

### E10-S08 — Android hardware volume buttons

Platform status: Android ☐

Acceptance criteria:

- [ ] **[Android]** While the app is in the foreground and connected, the phone's volume keys (intercepted in the activity's key handling) send `volume step ±5` instead of changing phone volume (FR-CTRL-02). This can be turned off in Settings. `[phone]`

### E10-S09 — Accessibility and polish

Platform status: iOS ☐ · Android ☐

Acceptance criteria:

- [ ] All controls have accessibility labels (**[iOS]** VoiceOver; **[Android]** TalkBack content descriptions). Large text works on all screens. Dark-first theme (FR-APP-07). `[fake]` (UI tests), `[phone]`
- [ ] UI tests (**[iOS]** XCUITest or ViewInspector-style view tests; **[Android]** Compose UI tests) cover Remote, Trackpad, Apps, Actions and Settings in the connected, reconnecting and offline states. `[fake]`

### E10-S10 — Could: Android media notification, iOS Shortcuts actions

Platform status: iOS ☐ · Android ☐

Acceptance criteria:

- [ ] **[Android]** While connected and something is playing, an ongoing media-style notification offers play/pause and ±10 s (FR-APP-09). `[phone]`
- [ ] **[iOS]** App Intents "Send URL to Pi TV", "Play/Pause Pi TV" and "Pi TV Home", usable from Shortcuts/Siri (FR-APP-10). `[phone]`

## Implementation notes

_(append here)_

- **2026-12-08 · E10 iOS first pass (S01, S02, S03, S04, S05, S06 partial).** `RemoteView` (D-pad, back/home/menu, volume, seek, play/pause, keyboard sheet with special keys and combos), `NowPlayingCard` (thumbnail, title, live badge, scrubber with `seek_to` on release, queue sheet with delete/clear), `TrackpadView` (drag move with a simple speed gain, tap/double tap, buttons, keep-awake while visible), `AppsView` (grid, running dot, context-menu Close, SF Symbol mapping), `ActionsView` (groups, confirm dialog, spinner, sheet output). `AppModel` now takes `hubState` from `hello` and applies events.
  - Not done / unverified: Settings (S07), two-finger scroll and two-finger tap gestures (scroll uses buttons for now), position interpolation between 1 Hz events, queue reorder, haptics toggle, accessibility audit and UI tests (S09), `apps_changed` refresh is wired but untested, nothing run against the fake hub through the UI yet. No acceptance box is ticked; all remaining checks need the owner or a UI test pass.

- **2026-12-08 · E10-S07 iOS Settings (first pass).** `SettingsView`: hub info, paired devices with revoke, forget hub, input prefs (D-pad mode, sensitivity, scroll speed, natural scroll, haptics toggle honored by the remote buttons), default share mode (shared prefs), audio output picker, TV on/standby/switch input, system status, restart/reboot/shut down with confirmation, app version. New `HubHTTP.devices/revoke/systemStatus` (tested). Not done: re-pair and rename hub, AirPlay toggle (E12 UI), SponsorBlock default, D-pad "swipe" mode implementation (the setting is stored only), UI tests (S09). Builds with zero warnings.

- **2026-12-08 · Android remote (first pass, builds only).** Tabs Remote / Apps / Actions / Settings in `MainActivity.kt`: D-pad, play/pause toggle, volume step/mute, "play a link" field (`/play`, source `app-android`), apps launch (`launch {app}`), actions with a confirm dialog (sends `confirm: true`), live playback from hello and events, lists refreshed on `apps_changed`/`actions_changed`. Missing vs iOS: trackpad, keyboard, now-playing card with seek, queue, settings content, haptics, tests. No box ticked; not run on a device.

- **2026-12-08 · Android trackpad and text.** New Trackpad tab: drag moves the pointer (coalesced in `HubClient`), tap = left click, long press = right click, scroll buttons, "type on the TV" via the `text` command. Builds; two-finger scroll, haptics and tests still missing, not run on a device.

- **2026-12-08 · Android queue and settings.** Remote tab lists "Up next" with per-item Remove and Clear (`queue {op, item_id}`); Settings tab shows hub status (version, uptime, CPU temp, memory, yt-dlp), paired devices with Revoke, and Forget hub. ktlint and the build are clean; still never run on a device. No box ticked.

- **2026-12-08 · E10-S09 UI tests (iOS, simulator).** New `PiTVUITests` target and `tools/test-ui.sh`: starts the fake hub, pairs a throwaway device over HTTP, launches the app with `-uitest-host/-uitest-token` (in-memory token store, no Keychain) and runs XCUITests: the status pill reaches "Connection: Connected" against a real hub, all four tabs exist, Apps and Actions lists load from the hub, Settings opens. 3 tests pass on iPhone 17 Pro (iOS 26.5). This is the first time the iOS UI has been driven against the fake hub. Still no `[phone]` box ticked; accessibility audit, Dynamic Type and one-handed-reach checks remain manual.

- **2026-12-08 · iOS swipe pad.** Settings → D-pad "Swipe pad" now works: a drag maps to the dominant-axis arrow key, a short touch is OK (`SwipeKey`, unit tested), with VoiceOver actions for the five keys. Not yet checked on a phone.

- **2026-12-08 · Android two-finger scroll.** Trackpad area: one finger moves the pointer, two fingers scroll (average delta / 8, natural direction) via `awaitEachGesture`; taps and long-press still click. Builds; the scale factor needs tuning on a phone. Not run on a device.

- **2026-12-08 · iOS position interpolation.** The now-playing scrubber advances between 1 Hz events using `Interpolation.position` (reported position + elapsed x speed while playing, clamped to duration; `TimelineView` at 4 Hz; the stamp is set whenever state changes). 2 unit tests. The E10 interpolation box stays open because the Android side does not interpolate yet.

- **2026-12-08 · Android scrubber.** Remote tab has a position slider that interpolates between events (`estimatePosition`, same rule as iOS), seeks on release with `playback seek_to`, and shows elapsed / total. 2 JVM tests; builds. Unverified on a device. The interpolation criterion is now implemented on both platforms but, being per-platform `[fake]`, still needs a device look before ticking.

- **2026-12-08 · Desktop button (found on the real Pi).** The owner could not leave the launcher from the phone: the iOS Remote had Home but no Desktop (FR-TV-05/UC-05), and Android's "Home" sent a keyboard Home key instead of the `nav` command. Added a Desktop button to both apps (`nav` -> `desktop`) and made Android Home use `nav home`. Verified `pitvctl nav desktop` / `nav home` on the Pi (launcher minimized / restored); both apps build; the buttons themselves not yet tapped on the phone.

- **2026-12-08 · iOS scroll buttons inverted (owner report from the real Pi).** `Scroll ↑`/`↓` flipped with the natural-scroll setting (default on), so ↑ moved the page up. Buttons now follow their labels (↑ = negative dy = show what is above), matching Android. The Natural scrolling toggle in Settings only matters for a two-finger drag, which iOS does not have yet (open item: two-finger scroll gesture on iOS). Rebuild to get the fix; not re-tested on the phone.

- **2026-12-09 · iOS layout trial (A One remote, B Adaptive, C Control center) + switching + Siri Shortcuts.** See ADR-013. New under `ios/PiTV/Layout/` and `ios/PiTV/Intents/`; the original tabs stay as `classic`.
  - **Switching:** Settings → Layout (cards with wireframes); home-screen quick actions (long-press the icon; checkmark on the current layout; verified on the simulator, cold and warm launch); `-uitest-layout a|b|c|classic`; App Intent `Set Pi TV layout`. The default is One remote.
  - **Shared pieces built for all three:** live keyboard (Live sends each insertion as `text` and each deletion as Backspace, Compose sends once; shortcut keys; verified against a hub that logs input: "zażółć" arrives intact), a multi-touch trackpad (one finger moves, tap clicks, two fingers scroll, two-finger tap right-clicks, hold then move drags; each verified against the fake hub's input log, which closes the open "two-finger scroll on iOS" item), mini player, full player panel, volume bar / pill / rocker, TV tiles (power, input, audio output, AirPlay), hold-to-confirm power buttons, a connection banner that pauses the controls while the hub is unreachable (found by a UI test: the notice timer lives in `AppModel` because the client flips connecting/reconnecting every few hundred ms), hub switcher in the connection chip, Desktop tile fallback (FR-TV-05).
  - **Siri Shortcuts (FR-APP-10):** `Play or pause Pi TV` (falls back to the media key when nothing is loaded), `Pi TV home`, `Send URL to Pi TV` (mode parameter), `Set Pi TV layout`; registered with phrases through `AppShortcutsProvider`. They use `PiTVKit.OneShot` (connect, hello, command, ack, close; 4 unit tests) and `ShareService`. Failures are spoken in plain words ("Can't reach the TV. Is it on the same Wi-Fi?").
  - **Settings reorganised:** TV, Layout, Remote, Trackpad (labelled sliders), sharing default; TV/audio/mirroring and System moved to their own screens; power needs press-and-hold.
  - **Tests:** 28 app unit tests, 10 UI tests (classic screens, each layout, the picker, the offline banner), 43 PiTVKit tests, all passing on iPhone 17 Pro (iOS 26.5). UI-test launches reset the app's saved preferences so they do not depend on earlier runs. SwiftLint is clean for the new files.
  - **Not verified (needs the owner's phone):** Siri voice invocation and the Shortcuts app (the simulator cannot drive Siri; the intents and phrases are present in the built app's `Metadata.appintents`), haptics, one-handed reach, Adaptive against a real hub's `foreground` events (the fake hub always reports the launcher, so the Player and Browser layouts were reached through the manual menu), D-pad captions in the player (`mpv` foreground), and everything on Android, which has none of this yet.
  - **Surprises:** `tools/test-ui.sh` needs `uv`; without it, run the same `xcodebuild` with `TEST_RUNNER_PITV_UI_HOST/TOKEN` against any hub. The design boards promised "hold to repeat" on the touch surface; that is not implemented and the hint text no longer claims it.

- **2026-12-09 · Android layout trial (A One remote, B Adaptive, C Control center) + switching + quick shortcuts.** Same behaviour as the iOS entry above (ADR-013); the original tabs stay as `Classic`. Code is in `android/app/src/main/kotlin/tv/pitv/app/` (flat package; pure logic in `layout/`, Compose in `OneRemoteShell.kt`, `AdaptiveShell.kt`, `ControlCenterShell.kt`, `ClassicShell.kt` and the shared pieces `Controls.kt`, `Status.kt`, `Media.kt`, `Home.kt`, `Keyboard.kt`, `Trackpad.kt`, `System.kt`, `SettingsScreen.kt`).
  - **Switching:** Settings → Layout (cards with icons); launcher long-press shortcuts (`ShortcutManagerCompat` dynamic shortcuts, "(current)" in the long label); `MainActivity` is `singleTask`, so a shortcut re-uses the running app; `uitest_layout` launch extra; headless `ActionActivity` action `SET_LAYOUT`. Default is One remote.
  - **Shared pieces:** live keyboard (each insertion is a `text` command, each deletion a Backspace, code-point safe; Compose mode sends once), a multi-touch trackpad (`TrackpadGestureMachine` is a pure state machine: one finger moves, tap = click, two fingers scroll, two-finger tap = right click, hold then move = drag), D-pad / touch / trackpad surface switch, mini player and player sheet with queue, app tiles with a Desktop fallback and long-press Close, TV/audio tiles, action tiles (dangerous ones ask), system sheet, hold-to-confirm power buttons, connection banner that appears after 1.2 s offline.
  - **Headless actions (Android counterpart of the Siri Shortcuts, FR-APP-10):** `ActionActivity` handles `tv.pitv.app.action.PLAY_PAUSE` (falls back to the `playpause` key when nothing is loaded), `HOME`, `SEND_URL` (extras `URL`, `MODE`) and `SET_LAYOUT`. It uses the new `:core` `oneShot()` (connect, hello, command, ack, close; typed `OneShotException` with the same messages as iOS) and shows the result as a toast. Exported so Tasker, Assistant routines and `adb` can start it; it only runs commands the paired token already allows.
  - **E10-S08 Android volume keys:** while the app is open and connected the phone's volume keys send `volume step ±5` and the system volume panel stays hidden; offline or with the new Settings switch off they behave normally. Verified on the emulator: Up +5, Down x2 -10, no change with the switch off.
  - **Bugs found while building (fixed):** `AppModel.key()` sent `{"name": ...}` but the hub wants `{"key": ...}` or `{"combo": ...}` (so the first-pass Android D-pad and key buttons could not have worked against a real hub; the fake hub's input log now shows the right keys); `HubClient` flushed pointer moves with a free-running 8 ms timer on the main thread, which kept the UI permanently "busy" for Compose tests and burned battery. It now wakes only when a move is queued (`pointerMovesAreCoalesced` still passes).
  - **Tests:** 34 app unit tests, 22 `:core` unit tests (5 new for `oneShot`), 12 instrumented tests on a Gradle Managed Device (`atd36`: Pixel 6, API 36, AOSP ATD image; `./gradlew atd36DebugAndroidTest`): 6 layout flows, 2 mirroring, 4 real multi-touch trackpad gestures. ktlint clean, Android Lint 0 errors. Screenshots of each layout are written to `android/app/build/outputs/managed_device_android_test_additional_output/`.
  - **End-to-end on the emulator against a fake hub that logs injected input:** D-pad taps arrive as `KEY_ENTER/UP/ESC`; trackpad tap = left click, swipe = pointer moves, hold-and-drag = button down, moves, button up; typing "hello" arrives character by character, Backspace and Enter as keys; the four `ActionActivity` actions change hub playback as expected (pause, resume, queue); both shortcut intents persist the layout and the running app switches; the system lists the three dynamic shortcuts.
  - **Not verified (needs the owner's phone):** haptics, TalkBack, how the launcher renders the shortcut menu on the owner's launcher, Assistant/Tasker routines, one-handed reach, Adaptive against a real hub's `foreground` events, hardware volume keys on the real device (different OEMs treat them differently). Not built: Quick Settings tiles and the E10-S10 media notification (both need a background service; left as a design question about battery and a persistent connection).
  - **Surprises:** `./gradlew` needs a JDK (use Android Studio's bundled JBR, see `docs/dev-workflow.md`). The `adb devices` list can contain the owner's real phone: tests must be pinned to an emulator (`ANDROID_SERIAL` or the managed device) or `connected*AndroidTest` would install onto the phone. The emulator image `Medium_Phone_API_37.0` stays `offline` on this Mac (see `docs/owner-todo.md`), which is why the tests use the managed ATD image. A headless emulator returns a black system screenshot, so tests capture Compose output with `captureToImage()`.
