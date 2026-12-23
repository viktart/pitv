# E10 — Mobile remote, now playing, trackpad & keyboard

**Milestone:** M2 · **Depends on:** E09, E04, E05, E06, E07 · **Status:** Awaiting verification (iOS and Android both have the three-layout trial; Android's fake-hub criteria are checked on an emulator; phone checks and the open items under *Android: open items and owner steps* remain)
**Requirements:** FR-APP-05…10, FR-INPUT-01, FR-INPUT-03, FR-INPUT-04, FR-INPUT-06, FR-INPUT-09, FR-CTRL-01…06, FR-CTRL-09, FR-CTRL-10, FR-APP-12, FR-APP-13, FR-APPS-03, FR-ACT-02, FR-SEC-04, NFR-UX-01, NFR-PERF-01, NFR-PERF-02

## Goal

The everyday screens: an Apple TV-style remote with a now-playing card, a fluid trackpad with a Unicode keyboard, the Apps and Actions screens, and Settings. They are built natively in SwiftUI (iOS) and Jetpack Compose (Android) on top of each platform's core layer from E09.

Platform tracking works as in E09: unmarked criteria apply to both apps, **[iOS]**/**[Android]** criteria to one. Tick each platform in the story's status line.

## Stories

### E10-S01 — Remote screen

Platform status: iOS ☐ · Android ☐ _(Android: built, phone checks pending)_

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

Platform status: iOS ☐ · Android ☑ _(fake-hub checks on an emulator: title, scrubber seek, queue count, queue remove, Stop; the live badge is not exercised because the fake hub has no live stream)_

Acceptance criteria:

- [ ] Shows thumbnail, title, a progress scrubber (seeks on release via `seek_to`), elapsed/remaining time, a live badge, a Stop button, and the queue count. `[fake]`
- [ ] Expands to a queue sheet with remove and clear (and reorder, if `move` is implemented). `[fake]`
- [ ] Updates smoothly between 1 Hz events by interpolating position while playing. `[fake]`

### E10-S03 — Trackpad surface

Platform status: iOS ☐ · Android ☐ _(Android: real multi-touch gestures pass in emulator tests; phone checks pending)_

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

Platform status: iOS ☐ · Android ☐ _(Android: Live and Compose verified against a hub that logs input; the device check on Brave is pending)_

Acceptance criteria:

- [ ] Keyboard button opens the native keyboard. Two modes:
  - **Live:** each insertion is sent as `text`, each deletion as `key backspace`
  - **Compose:** type, then Send
  - `[fake]`
- [ ] Special keys row: Esc, Tab, ←, →, ↑, ↓, Enter, Backspace, Ctrl+L, Ctrl+T, Ctrl+W, Alt+←, F11. `[fake]`
- [ ] "zażółć gęślą jaźń" and an emoji typed on the phone appear exactly in Brave on the TV. `[device]`, `[phone]`

### E10-S05 — Apps screen

Platform status: iOS ☐ · Android ☑ _(emulator: tiles from `/apps`, tap launches, the running indicator follows, long-press offers Close; the hub's `apps_changed` only fires when apps.yaml changes, so the list is also refreshed after launch/close and on focus changes)_

Acceptance criteria:

- [ ] Grid of apps from `/apps`, with icons (**[Android]** Material Symbols; **[iOS]** mapped to SF Symbols, see `architecture.md` §9) and running indicators. Tap launches; long-press shows Close (FR-APPS-03). `[fake]`
- [ ] Refreshes on `apps_changed`. `[fake]`

### E10-S06 — Actions screen

Platform status: iOS ☐ · Android ☐ _(Android: confirm dialog and toast verified on an emulator; the spinner, grouping by `group` and the monospace output sheet are not covered yet)_

Acceptance criteria:

- [ ] Grid of actions (grouped if `group` is set) with a confirmation dialog for `confirm: true`. Shows a spinner while running. `[fake]`
- [ ] When `action_finished` arrives: output `toast` → snackbar; output `sheet` → bottom sheet with a monospace output tail and the exit code (FR-ACT-02). `[fake]`

### E10-S07 — Settings

Platform status: iOS ☐ · Android ☐ _(Android: hub info, devices with revoke, layout, input, share default, TV/audio, System verified; missing on both platforms: local rename, a keep-awake switch, the SponsorBlock default)_

Acceptance criteria:

- [ ] Hubs: rename locally, forget, re-pair, and paired devices list with revoke (FR-SEC-04). `[fake]`
- [ ] Input: D-pad mode, sensitivity, scroll speed, natural scroll, haptics, keep awake. `[fake]`
- [ ] Playback: default share mode (auto/now/queue/browser, stored in the shared prefs used by the extensions), SponsorBlock default. `[fake]`
- [ ] TV and audio: audio output picker (FR-CTRL-03), TV on/standby/switch input (FR-CTRL-04), AirPlay receiver toggle (from E12). `[fake]`
- [ ] System: status view from `system status` (FR-CTRL-06); Restart hub / Reboot / Shut down with confirmation (FR-CTRL-05); about (app + hub versions). `[fake]`

### E10-S08 — Android hardware volume buttons

Platform status: Android ☐ _(built; the keys step the TV volume on an emulator, the phone check is pending)_

Acceptance criteria:

- [ ] **[Android]** While the app is in the foreground and connected, the phone's volume keys (intercepted in the activity's key handling) send `volume step ±5` instead of changing phone volume (FR-CTRL-02). This can be turned off in Settings. `[phone]`

### E10-S09 — Accessibility and polish

Platform status: iOS ☐ · Android ☐ _(Android: 18 emulator UI tests cover Remote, Trackpad, Apps, Actions, Settings, offline; TalkBack and large text are pending)_

Acceptance criteria:

- [ ] All controls have accessibility labels (**[iOS]** VoiceOver; **[Android]** TalkBack content descriptions). Large text works on all screens. Dark-first theme (FR-APP-07). `[fake]` (UI tests), `[phone]`
- [ ] UI tests (**[iOS]** XCUITest or ViewInspector-style view tests; **[Android]** Compose UI tests) cover Remote, Trackpad, Apps, Actions and Settings in the connected, reconnecting and offline states. `[fake]`

### E10-S10 — Could: Android media notification, iOS Shortcuts actions

Platform status: iOS ☐ · Android ☐ _(Android: built; the notification and its buttons verified on an emulator; the phone check is pending)_

Acceptance criteria:

- [ ] **[Android]** While connected and something is playing, an ongoing media-style notification offers play/pause and ±10 s (FR-APP-09). `[phone]`
- [ ] **[iOS]** App Intents "Send URL to Pi TV", "Play/Pause Pi TV" and "Pi TV Home", usable from Shortcuts/Siri (FR-APP-10). `[phone]`

### E10-S11 — Touch surface scrubs video like the Apple TV remote (protocol change)

Platform status: iOS ☑ (built; `[phone]` checks open) · Android ☑ (built; `[phone]` checks open) · Hub ☑ (`[device]` spike open)

**Story.** As a viewer holding the phone like a Siri Remote, when a video plays on the TV I want to rest my thumb on the touch surface and slide it left or right to move through the video, watching the time (and, where it is fast enough, the picture) follow my thumb, and have the video continue from there when I lift. A swipe must not be a stand-in for tapping Left or Right. Quick ±10 s jumps come from tapping the left or right edge of the surface, as on the Siri Remote's ring, and stay on the D-pad buttons, the transport row and the TV's own Left/Right keys (FR-INPUT-02).

**Today.** The touch surface turns every swipe into arrow keys (iOS: one arrow per drag; Android and web: one arrow per 28 px, held past an edge repeats). In mpv an arrow is `seek ±10`, so a long swipe is a burst of 10 s jumps with no sense of where it will land.

**When the surface scrubs.** Only while `foreground.app == "mpv"` and the loaded item is seekable (not `live`, `duration` known). Everywhere else (launcher, Brave, desktop, mirroring) the surface keeps today's swipe = arrow, tap = OK. The mode follows `state` events, so it switches by itself when a video starts or ends. A drag that started in one mode finishes in it.

**Gesture, in the player:**

| Touch | Result |
|---|---|
| Quick tap in the middle half of the surface | OK (play/pause), as today |
| Quick tap in the left or right quarter | `playback seek -10` / `+10`, the same as the −10 s / +10 s buttons. Taps in a row add up (three right taps = +30 s); there is no double-tap wait, each tap sends at once |
| Finger down, then mostly horizontal movement past a small slop (~10 pt) | Scrub starts. From here the finger's horizontal travel moves a target time; vertical wobble is ignored |
| Moving while scrubbing | Target moves relatively from where the scrub started (the pad is not a timeline). Speed-sensitive gain, like the pointer's: a slow drag is fine (about 1 s per 8 pt), a fast one coarse; a slow drag across the whole surface ≈ 1 min, a fast one ≈ 10 min. Clamped to 0 … duration − 1 s |
| Lift | Seek to the target. If it was playing before the scrub, it plays again |
| Drag back to within ±1 s of the start, then lift | Nothing happens (cancel) |
| Mostly vertical drag | Up/Down as today (mpv shows progress) |

A "quick tap" is a touch shorter than ~250 ms that moves less than the slop; anything else is a drag. Edge zones apply only in the player: elsewhere a tap anywhere is OK, as today.

**Acceptance criteria:**

- [x] **Hub, protocol (change in one commit, per CLAUDE.md):** a new `playback` op `scrub` with `value: {"phase": "begin" | "move" | "end" | "cancel", "position": <absolute seconds>}`, documented in `api-protocol.md` §3.4 with fixtures in `protocol/fixtures/`, and parsed by the pydantic, `PiTVKit`, `:core` and `web/app/core/` models. Optional field, so `api` is not bumped. `begin` with nothing seekable loaded answers `invalid_args`. `[fake]`
- [x] **Hub, behavior:** `begin` remembers the position and paused state and pauses. `move` shows a TV-sized OSD line with a bar, e.g. `12:34 / 45:00  (+2:10)`, and previews the frame with `seek <t> absolute+keyframes`, coalesced so that at most one seek is in flight and only the latest target is sent next. `end` seeks `absolute+exact` to the final position and restores the paused state. `cancel` returns to the remembered position and state. One scrub at a time: a `begin` from another client takes over. A scrub ends by itself (as `end` at the last target) if its client disconnects or sends nothing for 3 s, like FR-INPUT-08. Unit-tested on the fake player, including coalescing and the timeout. `[fake]`
- [ ] **Spike, recorded in `decisions.md`:** on the Pi, measure the keyframe-seek time of a 1080p YouTube stream (avc1) and a local file during a scrub (30 moves/s for 5 s). If the median is over 400 ms for YouTube, previews are skipped for network streams (only the OSD target moves; the seek happens on `end`) and the ADR says so. `[device]`
- [x] **Clients:** in Touch surface mode the gesture table above works while a seekable video plays, and the surface behaves exactly as today otherwise. Messages: `begin` once, `move` at most 30/s (inside the 50 commands/s limit), `end` or `cancel` once. The gain curve and the mode rule are pure functions in `PiTVKit` / `:core`, unit-tested with the same table of cases on both platforms. `[fake]`
- [x] **Clients, edge taps:** in the player a quick tap in the left or right quarter sends one `playback seek` with `-10` / `+10` (as the transport buttons do) and a tap in the middle sends OK; a tap that turns into a drag sends nothing until it is classified. The surface flashes `−10` / `+10` on that side (adding up while taps keep coming, e.g. `+30`) and gives a light haptic. Zone classification is a pure function in `PiTVKit` / `:core` with the same test cases on both platforms (zone boundaries, RTL layouts keep left = back). `[fake]`
- [ ] **Clients, feedback:** while scrubbing, the surface shows the target time large (`12:34`) and the change from the start (`+2:10` / `−0:45`); the Now Playing scrubber follows the target. A light haptic tick each 10 s crossed and a stronger one at the start or end of the video (haptics toggle respected). `[fake]` (view tests), `[phone]`
- [ ] **Accessibility:** with VoiceOver/TalkBack the surface offers adjustable actions (increment/decrement = `seek ±10`) while a video plays. `[phone]`
- [ ] **On the TV:** with a 20-minute YouTube video and a local file, a 3-second slow drag lands within ±2 s of the time shown on the phone at lift, playback resumes within 1.5 s (YouTube, 5 GHz Wi-Fi), and a tap in the middle still pauses and plays, and three quick taps on the right edge move +30 s. Leave the player (Back): swipes are arrows again in the launcher. `[device]`, `[phone]`
- [ ] It feels like the Apple TV remote to the owner: no accidental scrubs from taps, no play/pause from an edge tap aimed at a skip, fine control near the target, and a full-video jump takes no more than three drags on a 2-hour video. `[manual]`

Out of scope: thumbnail strips (no preview images exist for yt-dlp streams); scrubbing or edge taps when Brave or another app plays the video (swipes stay arrows there, which those apps map themselves); press-and-hold on an edge for continuous fast-forward/rewind.

### E10-S12 — TV power by infrared when the TV has no HDMI-CEC (Android, protocol change)

Platform status: iOS ☑ (hiding only) · Android ☑ (built; `[phone]` checks open) · Web ☑ (hiding only) · Hub ☑

**Story.** As anyone whose TV has no HDMI-CEC, I want an Android phone with an infrared emitter to turn the TV on and off, so I don't need the TV's own remote. Setting it up once on one phone should be enough for every IR phone in the house, and it must work for any common TV brand, not just the owner's. If neither HDMI-CEC nor infrared can reach the TV, I don't want to see TV buttons that do nothing: the app hides them and Settings says why in one line.

**Why.** Many TVs have no CEC or have it switched off, including the owner's (Philips-style menu, no CEC option; `owner-todo.md`, 2026-12-08). Then the hub's `tv` commands can't work. Today the apps still show a TV tile reading "No HDMI-CEC" and an Input tile on Home, and Settings shows TV on / TV standby buttons that fail. The web client greys its TV buttons out with a note. Many Android phones (Xiaomi, Redmi, POCO, some Honor and Huawei) have an IR emitter, and `ConsumerIrManager` can transmit with no special permission prompt.

**Choosing the method (FR-CTRL-10), per phone, per TV function:**

| Hub `state.tv.cec_available` | Phone IR emitter + code set | Method | Shown |
|---|---|---|---|
| true | any | HDMI-CEC through the hub (today's behavior) | TV tile with On/Standby, Input tile |
| false | yes, and the hub (or this phone) has a code set | Infrared from the phone | TV tile "Power" (no on/off state: IR is one-way), Input tile only if the code set has an input key |
| false | yes, no code set anywhere | none yet | No TV tiles. Settings → TV: "Set up infrared control" |
| false | no (iOS, web, Android without IR) | none | No TV tiles. Settings → TV: "TV control isn't available: the TV doesn't answer HDMI-CEC and this phone has no infrared." |

The method is worked out again when `state.tv` changes, so a TV that starts answering CEC takes over from infrared by itself, and a code set saved from another phone turns the Power tile on here without a setup. Infrared works without the hub: each phone caches the hub's code set, so the Power tile stays usable while the app is offline.

**Infrared code sets.** Bundled with the app, offline (NFR-PRIV-01), and versioned (`table_version`): a table of brands → candidate code sets, each a protocol plus device/command numbers (Philips RC5 and RC6, NEC and NECx used by LG, Samsung, TCL, Hisense and Xiaomi, Sony SIRC, Panasonic/Kaseikyo, Sharp, and the other brands the chosen source covers; at least the 15 most common TV brands, several sets each). A TV that isn't covered can still be set up with a **Pronto hex** code for its power key, the universal format printed in many manuals and code lists. Each set has `power` (toggle), and where known `power_on`, `power_off` and `input`. `:core` turns them into `ConsumerIrManager.transmit(frequency, pattern)` timings. The data's source and licence are recorded in `decisions.md` before any third-party table is copied; a hand-written table from public protocol specs is the fallback.

**Which brand.** The hub reads the TV's EDID (`/sys/class/drm/*-HDMI-A-*/edid`: the 3-letter manufacturer ID such as `PHL`, `SAM`, `GSM` for LG, `SNY`, and the monitor name) and reports it as `state.tv.brand` / `state.tv.model`. This works with or without CEC. Setup starts on that brand; without EDID it starts on a searchable brand list.

**Setup (Settings → TV → Set up infrared control):** confirm or pick the brand, point the phone at the TV, tap "Send power". "Did the TV turn off?" Yes saves that code set; No tries the next. A final "Turn it back on" check. "Other brand" walks through every set; "Enter a code" takes a Pronto hex power code. The choice is saved **on the hub** (`tv` op `ir_set` with `{"set_id", "table_version"}` or `{"pronto": {"power": "0000 006D …"}}`, reported as `state.tv.ir`), so every Android phone with IR paired to that hub uses it. "Forget infrared setup" (`ir_clear`) undoes it for all phones. Each hub keeps its own choice, so several TVs each with a Pi TV work independently.

**Acceptance criteria:**

- [ ] **Spike:** on the owner's Android phone (it has an emitter), record `getCarrierFrequencies()` and whether the setup finds a working code for the owner's TV, and which one. Also record the TV's EDID manufacturer ID and name. Choose the code table's source and licence and record them in `decisions.md`. If any other TV or IR phone is at hand, repeat the check there and record it too. `[phone]`, `[manual]`
- [x] **Hub, protocol (change in one commit, per CLAUDE.md):** optional `state.tv` fields `brand`, `model` (from EDID, `null` when unreadable) and `ir` (`null` or the saved code set); `tv` ops `ir_set` and `ir_clear`. `ir_set` validates the shape and caps a Pronto string at 1 KB, and is stored in the hub's state directory (not a user config file). Documented in `api-protocol.md`, with fixtures and pydantic, `PiTVKit`, `:core` and web models. The EDID parser is tested on sample EDIDs from several brands; a fake DRM backend covers a missing or empty EDID. `[fake]`
- [x] **[Android]** `:core` encodes RC5, RC6, NEC/NECx, SIRC (12/15/20-bit), Kaseikyo and Sharp, and decodes Pronto hex, into timing patterns, unit-tested against reference timings, including RC5/RC6 toggle bits flipping between presses, patterns under the 2 s transmit limit, and a frequency the emitter does not support being rejected. `[fake]`
- [x] **[Android]** IR sits behind an interface (`IrTransmitter`) with a fake that records what was sent; the manifest declares `TRANSMIT_IR` and `<uses-feature android:name="android.hardware.consumerir" android:required="false"/>`, so phones without IR can still install the app. `[fake]`
- [x] **[Android]** The setup flow starts on the EDID brand, saves the result on the hub with `ir_set` (and caches it in DataStore for offline use), can be redone or forgotten, accepts a Pronto code, and is reachable only when the phone has an emitter and CEC is unavailable. A second phone (or the same phone after reinstalling) gets the Power tile from `state.tv.ir` with no setup. A code set from a newer `table_version` than the app knows is reported as "Update the app" instead of sending a wrong code. UI-tested with the fake transmitter and a fake hub. `[fake]`
- [x] **All clients:** method choice is a pure function (`PiTVKit`, `:core`, `web/app/core/`) tested with the four table rows. With no method, Home/Remote show no TV power or Input tiles and Settings → TV shows the one-line reason instead of buttons. Audio output and AirPlay tiles are unaffected. `[fake]`
- [x] **[Android]** With IR: the Power tile sends the code set's `power`. It gives haptic feedback and briefly shows "Sent". There is no on/off state, because IR can't read the TV back. The Input tile appears only when the set has `input`. `[fake]`, `[phone]`
- [ ] **On the owner's TV:** the Power tile turns the TV off and on from the couch at 3 m, and works with the hub stopped. The TV tiles are gone on the iPhone and in the web client, and Settings explains why. `[phone]`, `[manual]`
- [x] `user-guide.md` explains, for someone who isn't the owner: which TV control they get and why, how to set up infrared, what to do if no brand code works (Pronto code, or the TV's own remote), and that iPhones and browsers can't send infrared. `[manual]`

**Could (not needed to close the story):**

- When the code set has a discrete `power_on`, "Send to Pi TV" from the share sheet also sends it, like FR-PLAY-15 does with CEC. Never with a toggle code, which would switch a TV that is already on off.
- TV volume and mute by infrared, as an alternative volume target (like FR-CTRL-08 for CEC).

Out of scope: learning codes from the TV's remote (`ConsumerIrManager` can only transmit); IR on iOS or the web (no hardware or API); an IR transmitter on the Pi (USB blaster or GPIO LED), which would also cover iPhones and browsers: declined by the owner on 2026-12-13 to keep the project simple.

### E10-S13 — Lock-screen now playing with volume, on both phones

Platform status: iOS ☑ (built; `[phone]` checks open) · Android ☑ (built; `[phone]` checks open)

Requirements: FR-APP-12 (with FR-APP-09, FR-CTRL-02). Decision: ADR-016 (proposed; the spike below confirms it).

**Story.** As a viewer whose phone is locked in my lap, I want the phone's lock screen to show what is playing on the TV with play/pause, ±10 s and the Pi's volume, so I can pause or turn it down without unlocking and opening the app.

**Should the phone pretend to play? No (ADR-016).**
- **iOS:** the system Now Playing controls only appear for an app that is actually playing audio, so iOS gets a **Live Activity** instead.
- **Android:** the existing media notification (E10-S10, ADR-014) becomes a **remote-playback** media session, the same thing a Cast sender uses. Then the volume keys control the Pi.

**Today.**
- **Android:** a media notification with back 10 s, play/pause and forward 10 s, while connected and something is loaded (E10-S10). The phone's volume keys control the Pi only while the app is in the foreground (E10-S08).
- **iOS:** nothing on the lock screen.

**What the lock screen shows, both platforms:**
- **Information:** title, source (e.g. "YouTube"), artwork when there is one, a progress bar with elapsed and remaining time (a LIVE badge instead for live streams), and paused/playing.
- **Buttons:** −10 s · Play/Pause · +10 s · Volume − · Volume +.
- **Tapping the card:** opens the app on the Remote.
- **When it goes away:** when the hub reports `idle` (the video and the queue ended, or Stop), when the pairing is revoked, or when the user turns it off in Settings → Remote → "Show on lock screen" (default on).

**Acceptance criteria:**

- [ ] **Spike (record in ADR-016 and this epic's notes):**
  - **[Android]** On the owner's Android phone: do the volume keys reach a remote `VolumeProvider` on the lock screen and with the screen off? Does the volume panel show the Pi slider? Which notification buttons show in the compact and expanded media controls?
  - **[iOS]** On an iPhone with iOS 17+: does a `LiveActivityIntent` button run, send a command through `OneShot` and update the activity while the phone is locked, and how long does that take? Can the activity be started from the share extension or the "Send URL to Pi TV" Shortcut, or only from the app? Does free provisioning accept the extra extension (App ID count)?
  - If a check fails, the ADR says what changes. The silent-audio fallback needs the owner's yes. `[phone]`
- [ ] **[Android]** `MediaControlService`'s session uses `setPlaybackToRemote` with an absolute `VolumeProviderCompat` (0–100) that sends `volume set`/`volume step` and follows every `volume` event with `setCurrentVolume`. With the notification showing, the volume keys change the Pi's volume, on the lock screen too, without the phone's own volume moving. E10-S08's foreground key handling stays for when no notification is showing. Unit-tested with a fake session and a fake hub. `[fake]`, `[phone]`
- [ ] **[Android]** Buttons come from `PlaybackState`:
  - −10 s and +10 s take the back and forward slots
  - Volume − and Volume + are the two custom actions
  - before Android 13, the notification's own actions keep −10 s · Play/Pause · +10 s in the compact view
  - all five work on the lock screen
  - `[fake]`, `[phone]`
- [ ] **[iOS]** A Widget extension (`PiTVLiveActivity`, declared in `ios/project.yml`, `NSSupportsLiveActivities` in the app's Info.plist, shared App Group for artwork files) shows the lock-screen card and a compact Dynamic Island view. Progress uses `ProgressView(timerInterval:)` while playing and a fixed value while paused, so it moves without updates. The system's timer text counts real seconds, so at speeds other than 1× the bar's interval is scaled by the speed and the text shows the end time ("ends 21:43") instead of elapsed time. `[fake]` (view tests on the content model), `[phone]`
- [ ] **[iOS]** The five buttons are `LiveActivityIntent`s:
  - each sends its command through the existing `OneShot` client (Keychain token, as the Shortcuts intents do)
  - after the command it reads the hub's state and updates that activity, found by its id
  - a failure shows "Can't reach Pi TV" on the card, never a crash
  - `[fake]` (intent logic in `PiTVKit` against a fake hub), `[phone]`
- [ ] **[iOS]** Freshness without push:
  - the app starts the activity when it is in the foreground and something is playing (also right after a share from the app)
  - the app updates it on every state change while it runs and for the ~30 s of background time after leaving
  - the app ends it when the hub goes `idle`
  - `staleDate` is the earlier of the predicted end plus 30 s and **5 minutes after the last confirmed state** (one constant; the spike tunes it). Without push the card can't learn about a pause, seek or stop made elsewhere, so this caps how long it can be wrong
  - a stale card keeps its title and buttons, greys out the progress and reads "Not updated for 5 min · open Pi TV"; any button tap or opening the app makes it current again
  - `[fake]`, `[phone]`
- [x] **Both:** the content shown (title, source, elapsed/remaining, live, paused, stale) comes from one pure function per platform (`PiTVKit`, `:core`), tested with the same cases: playing, paused, live, no artwork, speed 1.5×, queue advancing to the next item, idle. `[fake]`
- [ ] **On the devices:**
  - **Both phones:** play a YouTube video from each phone, lock it, and use all five buttons from the lock screen; the TV reacts each time.
  - **[Android]** The volume keys change the Pi's volume while locked.
  - **[iOS]** After pausing from the TV's own remote, the card goes stale within 5 minutes, and is right again within 2 s of tapping any of its buttons.
  - **Both:** when the video ends, the card goes (Android at once; iOS on the next refresh or at `staleDate`).
  - `[phone]`, `[manual]`
- [ ] `user-guide.md` says what the lock screen shows on each phone, that iPhones update the card only when the app has run recently, and how to turn it off. `[manual]`

Out of scope:
- **Showing the card when playback starts while the app is closed:** both systems need the app in the foreground to start one. Push would need cloud services.
- **The iPhone's volume keys on the lock screen:** only possible with the silent-audio trick.
- **The web client:** the browser's Media Session API also needs a playing audio element.
- **Scrubbing from the lock screen.**
- **Home-screen widgets** (FR-APP-11).

### E10-S14 — Could: live lock-screen card through Apple push (opt-in, off by default; protocol change)

Platform status: iOS ☑ (built, `[phone]` checks open) · Hub ☑ (`[device]` checks open) · Android: not affected

Requirements: FR-APP-13, NFR-PRIV-01 (exception), NFR-SEC-01. Decision: ADR-017. Depends on E10-S13.

**Story.** As an owner with a paid Apple developer account, I want to turn on Apple push with one command on the Pi. The iPhone's lock-screen card is then always current: it pauses when I pause from the TV remote, changes title when the queue moves on, disappears when playback stops, and appears by itself when something starts playing, even if the Pi TV app hasn't been opened. Without that command nothing leaves my network, exactly as before.

**How it works.**
1. **The iPhone registers.** With push built in and the hub reporting `push.enabled`, the app sends the hub two kinds of token over the LAN:
   - its **push-to-start token** (iOS 17.2+), once and whenever it changes
   - each card's **update token**, when the card starts
2. **The hub pushes changes.** It watches playback and, on each change, sends one Live Activity push to every registered card. Changes are: status, item, paused, speed, a jump of more than 2 s from the predicted position, and volume.
   - **Debounced:** pushes go out at most every 500 ms.
   - **Priority 10:** play/pause, item and stop.
   - **Priority 5:** volume, plus a refresh every 10 minutes while playing.
   - **`stale-date`:** each push sets the earlier of the predicted end + 30 s and now + 15 min.
3. **The hub starts and ends cards.**
   - **Start:** when playback goes from idle to playing, the hub push-to-starts a card on every opted-in iPhone that has no card yet.
   - **End:** when the hub goes idle, it ends every card with `dismissal-date` now + 10 s.
4. **Everything else stays as in E10-S13.** The card's buttons still send commands themselves through `OneShot`. Push only makes the card's display current.

**Acceptance criteria:**

- [x] **Hub, protocol (change in one commit, per CLAUDE.md):**
  - `/info` and `hello` gain `push: {"enabled": bool}`.
  - A new `push` command with `op` ∈ `register` and `unregister`. The args are `{"kind": "start" | "update", "token": "<hex>", "env": "sandbox" | "production", "activity_id": "…"}`; `activity_id` is required for `update` only.
  - `register` while push is off answers `unavailable`.
  - Documented in `api-protocol.md` with fixtures, pydantic and `PiTVKit` models. `:core` and the web parsers accept and ignore the new `/info` field.
  - Optional additions, so `api` is not bumped.
  - `[fake]`
- [x] **Hub, storage and secrets (NFR-SEC-01):**
  - **Files:** the key at `~/.local/state/pitv/apns/AuthKey.p8` and the settings and tokens in `~/.local/state/pitv/push.json`, both 0600.
  - **Never logged:** neither push tokens nor the key appear in logs, `doctor` or `status`; logs show only a token's last 6 characters.
  - **Cleanup:** revoking a device deletes its tokens.
  - Covered by the existing redaction tests, extended.
  - `[fake]`
- [x] **Hub, sending (`backends/apns.py` behind an interface, with a fake that records pushes):**
  - **Transport:** HTTP/2 to `api.push.apple.com` (or `api.sandbox.push.apple.com` when the token says `sandbox`).
  - **Auth:** a token signed with ES256 from the `.p8` key, reused for 40 minutes (Apple rejects tokens older than an hour and refreshes more often than every 20 minutes).
  - **Headers:** `apns-push-type: liveactivity` and `apns-topic: <bundle id>.push-type.liveactivity`. Payloads use `event` `start` / `update` / `end` with `content-state`, `timestamp`, `stale-date` and `dismissal-date`.
  - **Errors:**
    - `410` or `BadDeviceToken` drops the token.
    - `403` (bad key or team) turns push to `error` in `doctor` and stops sending until `pitvctl push enable` runs again.
    - Network errors retry once, then wait for the next change.
  - **Isolation:** sending never blocks playback or the WebSocket.
  - **Dependencies:** `httpx[http2]` and `cryptography`, pinned in the lockfile.
  - Unit-tested against the fake and against a local HTTP/2 test server that checks headers, signature and payload.
  - `[fake]`
- [x] **Hub, change detection:** the rules in "How it works" (what triggers a push, debounce, priorities, refresh, `stale-date`, push-to-start on idle → playing, end on idle) are a pure function from old and new state to pushes, tested case by case. A second phone pausing and the queue advancing each produce exactly one update per card. `[fake]`
- [ ] **CLI:**
  - `pitvctl push enable --key <path> --key-id <KEYID> --team-id <TEAMID> --bundle-id <bundle id of the iOS app> [--no-titles]`:
    - validates the key by signing a token
    - copies the key into the state directory (0600)
    - tells the user to delete their copy
    - turns push on without a hub restart
  - `pitvctl push status`: off / on / error, the bundle id, the number of registered iPhones and cards, and the last push result. Never the key or tokens.
  - `pitvctl push test`: push-to-starts a "Pi TV push test" card for 30 s on every registered iPhone, and reports per-device results.
  - `pitvctl push disable`: stops sending, ends open cards with a last push, and deletes the key and every token.
  - `pitvctl doctor` gains a `push` check: off is OK; on checks key validity and that Apple's host is reachable.
  - `[fake]`, `[device]`
- [x] **iOS build:**
  - `PITV_PUSH = YES` in `ios/Config/Signing.xcconfig` selects an entitlements file with `aps-environment` (development for Debug, production for Release), and `Signing.example.xcconfig` documents it.
  - The default (`NO`) builds without the entitlement, so free provisioning keeps working.
  - `NSSupportsLiveActivitiesFrequentUpdates = YES` in Info.plist.
  - `[fake]` (both settings build)
- [ ] **iOS app:**
  - **When it registers:** with the entitlement built in and `push.enabled` from the hub, it registers its push-to-start token (iOS 17.2+) and each card's update token. It re-registers when either changes and unregisters when the user opts out.
  - **Settings → Remote:** a "Live lock-screen updates (Apple push)" switch, shown only when both sides support it. Default on once the owner has enabled push on the Pi. The line under it says what goes to Apple.
  - **Hub-started cards:** a card started by push-to-start is adopted when the app next runs. Its update token is registered and no second card is started.
  - **Logic:** token handling lives in `PiTVKit`, tested with a fake ActivityKit wrapper.
  - `[fake]`
- [ ] **On the devices (paid account, owner's iPhone, real Pi):**
  1. With push on and the app force-quit, play a video from `pitvctl`: the card appears on the locked iPhone within 5 s.
  2. Pause from the TV's own remote: the card shows paused within 3 s.
  3. Let the queue advance: the title changes.
  4. Stop: the card goes.
  5. After `pitvctl push disable`, the same steps behave like E10-S13 and `push.json` and the key are gone.
  6. With the Pi's internet unplugged, playback and the LAN controls still work and the card falls back to the stale rule.
  - `[device]`, `[phone]`, `[manual]`
- [x] **README:**
  - The "LAN only" bullet gains: "Exception, off by default: live iPhone lock-screen updates through Apple push, see below."
  - A new section, **"Optional: live iPhone lock-screen updates (Apple push)"**, that says:
    - it is **off by default** and nothing leaves the network until you turn it on
    - exactly what is sent to Apple and what `--no-titles` changes
    - it needs a paid Apple developer account
    - how to turn it on:
      1. In the Apple developer portal: Certificates, IDs & Profiles → Keys → +, tick "Apple Push Notifications service (APNs)", download the `.p8` (it can be downloaded only once), and note the Key ID and your Team ID.
      2. In `ios/Config/Signing.xcconfig` set `PITV_PUSH = YES`, run `cd ios && xcodegen generate`, then build and install the app.
      3. Copy the key to the Pi and enable push:
         ```bash
         scp AuthKey_ABC123XYZ.p8 pitv:/tmp/
         ssh pitv 'pitvctl push enable --key /tmp/AuthKey_ABC123XYZ.p8 --key-id ABC123XYZ --team-id TEAM123456 --bundle-id com.example.pitv.app && rm /tmp/AuthKey_ABC123XYZ.p8'
         ```
      4. Open the Pi TV app once on each iPhone, then check with `ssh pitv pitvctl push test`.
    - how to turn it off: `ssh pitv pitvctl push disable`; optionally revoke the key in the developer portal.
  - `[manual]`
- [x] **Docs:**
  - `architecture.md` lists the two new state files.
  - `user-guide.md` explains the switch on the iPhone.
  - `api-protocol.md` notes that `push` exists only for this.
  - E14-S01's outbound-traffic review lists the Apple hosts as allowed only while push is on.
  - `[manual]`

Out of scope:
- Alert or badge notifications of any kind.
- Push for Android, which doesn't need it (ADR-014), and for the web client.
- Pushing artwork.
- Local Push Connectivity (ADR-017).
- A relay server.

### E10-S15 — Adaptive center layout

Platform status: iOS ☑ · Android ☑ _(both built and tested against the fake hub; `[phone]` check open)_

Requirements: FR-APP-05, NFR-UX-01. Decision: ADR-013 (addition of 2026-12-23).

**Story.** As the owner, I like that the Adaptive layout follows the TV, but the important features are too far away in it. I want a layout that mixes it with Control center, so that the main area still follows the TV and everything important stays one tap away.

Acceptance criteria:

- [x] A fourth layout, *Adaptive center* (`d`), can be chosen in Settings → Layout, from the app icon's menu, with the *Set Pi TV layout* intent (iOS) and with `SET_LAYOUT` (Android). The other layouts work as before. `[fake]`
- [x] The main area shows the D-pad, the player or the trackpad by what is on the TV, and can be switched by hand. `[fake]`
- [x] App and action shortcuts, TV power, Keyboard, D-pad/Trackpad, Controls, Back, Home, play/pause and volume are visible in every context and do not move between them. `[fake]`
- [x] The D-pad does not move when a video starts. `[fake]`
- [x] *Controls* opens the full control center: TV, input, output, AirPlay, volume slider, apps, all actions, system. `[fake]`
- [ ] It follows the real TV (launcher, video, browser, app), and feels right in one hand. `[phone]`

## Android: open items and owner steps

Android is built for every story here; what is left needs the owner's phone or is a gap shared with iOS.

**Phone checks (install with `cd android && ./gradlew installDebug` while the phone is the only device, or from Android Studio):**

1. **S01/S03 feel:** in One remote, D-pad mode: press the arrows, OK, Back, Home, Play/Pause; check haptics. Switch to Trackpad: one finger moves, tap clicks, two-finger tap right-clicks, two fingers scroll, hold then drag selects text. Move the pointer continuously for 2 minutes and look for stutter on the TV (NFR-PERF-02).
2. **S04:** open the keyboard (Live) and type `zażółć gęślą jaźń` and an emoji into Brave on the TV; they must appear exactly.
3. **S08:** with the app open and connected press the phone's volume keys: the TV volume steps by 5 and the phone's volume panel does not appear. Turn the switch off in Settings and check the phone volume changes.
4. **S10:** on Android 13+ start a video, accept the notification prompt, lock the phone: the lock screen shows back 10 s / play / forward 10 s and they work. Leave the app: it stays. Swipe it away: it goes until the next video.
5. **S09:** TalkBack: every control speaks a label; the power buttons offer a "Confirm" action. Large text (Settings → Display → Font size → largest) on Remote, Home and Settings.
6. Home-screen: long-press the icon, switch layouts; Settings → pin Play/Pause and Home; check them from the home screen.
7. NFR-PERF-01: button → key latency on 5 GHz Wi-Fi with `tools/perf/latency.py`.

**Gaps, same on iOS and Android (decide whether to build them):** rename a hub locally; a keep-awake switch in Settings (Android keeps the screen on in Control center's Trackpad tab only; iOS in the trackpad); SponsorBlock default (the protocol field exists); actions grouped by `group`; queue reorder (`move`); the Quick Settings tile idea (not in the requirements).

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
  - **Tests:** 43 app unit tests, 22 `:core` unit tests (5 new for `oneShot`), 18 instrumented tests on a Gradle Managed Device (`atd36`: Pixel 6, API 36, AOSP ATD image; `./gradlew atd36DebugAndroidTest`): 6 layout flows, 2 mirroring, 4 real multi-touch trackpad gestures, 4 feature flows (now playing and queue, apps launch/close, actions, settings) and 2 for the notification. ktlint clean, Android Lint 0 errors. Screenshots of each layout are written to `android/app/build/outputs/managed_device_android_test_additional_output/`.
  - **End-to-end on the emulator against a fake hub that logs injected input:** D-pad taps arrive as `KEY_ENTER/UP/ESC`; trackpad tap = left click, swipe = pointer moves, hold-and-drag = button down, moves, button up; typing "hello" arrives character by character, Backspace and Enter as keys; the four `ActionActivity` actions change hub playback as expected (pause, resume, queue); both shortcut intents persist the layout and the running app switches; the system lists the three dynamic shortcuts.
  - **Not verified (needs the owner's phone):** haptics, TalkBack, how the launcher renders the shortcut menu on the owner's launcher, Assistant/Tasker routines, one-handed reach, Adaptive against a real hub's `foreground` events, hardware volume keys on the real device (different OEMs treat them differently). Not built: Quick Settings tiles (not in the requirements).
  - **Surprises:** `./gradlew` needs a JDK (use Android Studio's bundled JBR, see `docs/dev-workflow.md`). The `adb devices` list can contain the owner's real phone: tests must be pinned to an emulator (`ANDROID_SERIAL` or the managed device) or `connected*AndroidTest` would install onto the phone. The emulator image `Medium_Phone_API_37.0` stays `offline` on this Mac (see `docs/owner-todo.md`), which is why the tests use the managed ATD image. A headless emulator returns a black system screenshot, so tests capture Compose output with `captureToImage()`.

- **2026-12-09 · E10-S10 Android playback notification (FR-APP-09), and a running-indicator fix found while testing.** See ADR-014. `MediaControlService` (foreground service, type `mediaPlayback`) shows an ongoing media-style notification with back 10 s, play/pause and forward 10 s while the phone is connected and something is loaded; it also publishes a `MediaSession` (lock screen, headset buttons, scrubbing). Pure logic is in `app/.../media/NowPlaying.kt` (9 JVM tests); a Settings switch and a one-time Android 13 permission prompt control it.
  - **Verified on the emulator against the fake hub (`MediaNotificationTest`):** the notification appears with the hub's title and "On <hub>", has three actions, uses `MediaStyle`; pressing the actions through their `PendingIntent`s pauses and resumes the hub, forward moves its position by 10 s, ending playback removes the notification, and swiping it away stops the service. The foreground service runs as type `mediaPlayback`.
  - **Found by the new feature tests, fixed on both platforms:** the hub sends `apps_changed` only when `apps.yaml` changes, so the "Running" indicator and the long-press Close never appeared after launching an app until a reconnect. Both apps now refresh the list after `launch`/`close_app` and on `foreground` events. iOS: 28 unit tests pass; the change is not covered by an iOS UI test yet.
  - **Limits:** Android 12+ refuses to start a foreground service from the background, so the notification appears once the app has been opened while something plays, not when a video is sent from another app while Pi TV is closed. The headless emulator image has no notification shade, so the on-screen look of the notification (layout, icons, artwork) is not seen; the phone check in the owner steps covers it.

- **2026-12-18 · E10-S11 touch surface scrubs (hub, iOS, Android; web is E15-S13).**
  - **Hub:** `playback` op `scrub` (`begin`/`move`/`end`/`cancel`, value `{phase, position}`), `services/scrub.py`. Pauses on `begin`, mpv `show-text` OSD with bar, keyframe previews with at most one seek in flight and only the newest target next, exact seek on `end`, restores the paused state, 3 s idle watchdog and disconnect both end it as `end`, a second client takes over, any other `playback` command settles a running scrub. New `playback.scrub_preview: all | local | none` (default `all`) so the device spike can turn previews off for network streams without a code change. 14 tests in `hub/tests/test_scrub.py`.
  - **One shared table:** `protocol/touch-surface-cases.json` (zones, gain curve, mode rule, gesture sequences, edge-tap accumulation, time text) is run by `PiTVKit` (`TouchRules.swift`), `:core` (`TouchRules.kt`) and `web/app/core/touch.js`. Same constants everywhere (slop 10, tap 250 ms, 1 s per 8 pt slow up to 13x fast, 30 moves/s, cancel within 1 s of the start).
  - **Clients:** iOS `TouchSurface` and Android `TouchSurface` use it; outside the player they behave as before (swipe = arrow, any tap = OK). Target time and change shown large while scrubbing, `+10`/`-10` flash adding up, haptic tick every 10 s, heavy at the ends, Now Playing scrubber follows the target (`AppModel.scrubTarget`). VoiceOver adjustable action on iOS and two custom actions on Android seek ±10 s.
  - **Decision:** a touch held longer than 250 ms without moving does nothing in the player (spec: "anything else is a drag"), so a lazy press can't pause a video. Outside the player nothing changed.
  - **Not done, needs the owner or the Pi:** keyframe-seek timing spike on the Pi (`decisions.md`), the TV and phone checks, the VoiceOver/TalkBack check and the feel check. Steps are in `docs/owner-todo.md`.

- **2026-12-18 · E10-S12 infrared TV control (hub, Android, hiding on iOS and web). See ADR-018.**
  - **Hub:** `edid.py` (manufacturer ID and monitor name), `backends/display.py` (`SysfsDisplay`, `FakeDisplay`), `state.tv.brand/model/ir`, `tv` ops `ir_set`/`ir_clear` (validated, stored in `tv-ir.json`). Fake hub: `PITV_FAKE_TV=no-cec` gives a TV with no CEC and a Philips EDID. 27 tests in `hub/tests/test_tv_ir.py`.
  - **Bug found and fixed on the way:** `state.tv` was only filled when someone sent a `tv` command, so a CEC TV looked CEC-less to every client until then. The hub now fills it at start-up and every 30 s while a client is connected (test: `test_the_tv_state_is_filled_at_startup_not_only_after_a_tv_command`).
  - **Android:** `:core/ir` has the encoders, Pronto decoder, the code table (13+ brands, 36 sets, 6 verified), `IrPlan` (toggle bits, "Update the app" for a newer table), `IrTransmitter` with a fake, 17 unit tests with reference timings; `ConsumerIrTransmitter`, a Power tile (and Input only if the set has it), Settings → TV with setup, redo, forget and Pronto entry, cache per hub. `InfraredUiTest` (setup against a no-CEC fake hub with a fake transmitter) passes on the Gradle-managed emulator.
  - **All clients:** `TvControl.method` with one shared table `protocol/tv-control-cases.json` (Swift, Kotlin, JS). iOS and web hide the TV tiles/buttons without CEC and Settings shows the one-line reason (Playwright test on WebKit and Chromium).
  - **Open (owner, `owner-todo.md`):** the spike on the owner's phone and TV: which set works, the carrier frequencies, the real EDID ID; confirm the Power tile at 3 m with the hub stopped; then trim the table. The code table's non-verified sets are candidates until then.

- **2026-12-18 · E10-S13 lock-screen now playing (built, phone checks open). See ADR-016.**
  - **Shared content rule:** `protocol/now-playing-cases.json` (playing, paused, live, no title, 1.5x, queue advancing, idle, error) is run by `PiTVKit` (`LiveActivityContent.make`) and by the Android `toNowPlaying` (`SharedNowPlayingCasesTest`).
  - **Android:** `MediaControlService`'s session now uses `setPlaybackToRemote` with an absolute `VolumeProvider` (0–100): the volume keys send `volume step ±5`, the volume panel's slider sends `volume set`, and every `volume` event (and the hello) updates it with `currentVolume`. Volume − and Volume + are custom actions beside the transport buttons. The existing "Show playback notification" setting is the "Show on lock screen" switch. Unit tests cover the key mapping; the keys on the lock screen and with the screen off are `[phone]`.
  - **iOS:** new extension `PiTVLiveActivity` (`ios/project.yml`; `NSSupportsLiveActivities` in the app) with the lock-screen card (title, site · hub, progress with `ProgressView(timerInterval:)` while playing and a fixed bar while paused, end time instead of a counting timer at other speeds, LIVE badge, stale and error lines) and a Dynamic Island. The five buttons are `LiveActivityIntent`s (`ios/Shared/LiveActivity`): each sends its command through `OneShot`, reads `GET /state` and updates the card (`LiveActivityRunner` in `PiTVKit`, 5 tests: right commands, state read back, idle ends the card, unreachable hub is a message). `LiveActivityController` starts the card when the app is in the foreground with something loaded, updates it on real changes only (`needsUpdate`: not on the 1 Hz position tick), and ends it on idle; `staleDate` is the earlier of the predicted end + 30 s and 5 minutes after the last confirmed state. Settings → Remote has "Show on lock screen".
  - **Choice:** artwork is not shown on the card yet (the story allows it through the App Group; no thumbnail download in the extension). The title and progress carry the card.
  - **Not done, needs the owner's iPhone and Android phone:** the spike (does a `LiveActivityIntent` run while locked, how long it takes, free-provisioning App ID count: the extra extension needs its own App ID `…app.liveactivity`, which Xcode registers on the first device build with your paid account), all `[phone]` checks, and the user guide lines (added for both phones, to be confirmed).

- **2026-12-18 · E10-S14 Apple push (hub, iOS, docs; nothing sent unless the owner turns it on). See ADR-017.**
  - **Hub:** `push_logic.py` (pure: snapshot, change kinds, `plan`, stale date, content-state), `backends/apns.py` (ES256 provider token from the `.p8` with `cryptography`, reused 40 minutes; `httpx[http2]` to `api.push.apple.com` or the sandbox; `410`/`BadDeviceToken` drops a token, `403` stops sending), `services/push.py` (registration, debounce 500 ms, one push per card, end clears tokens, a failing or slow Apple never blocks playback), `push` command (`register`/`unregister` from phones; `status`/`reload`/`test`/`disable` admin-only), `push: {enabled}` in `/info` and `hello`, `pitvctl push enable|status|test|disable`, a `push` doctor check, revocation deletes a phone's tokens. New dependencies: `httpx[http2]` (h2) and `cryptography`, imported only when push is on. 37 new tests: shared card table, every rule, tokens never in status or logs (only the last 6 characters in the log record), `disable` removes the key and tokens, the provider token verifies with the public key, and the sender is tested against a local HTTP/2 server that checks path, headers, reuse of the token and payload.
  - **iOS:** `LiveActivityContent` now encodes snake_case keys and a Unix-seconds date, so the same JSON works in an Apple push without a date strategy; `PushRegistrar` (PiTVKit, 5 tests) registers push-to-start and per-card tokens only while hub, build and the user's switch all say yes, re-registers on change and after a hub restart, unregisters on opt-out; `LiveActivityController` feeds it from `pushToStartTokenUpdates`, `activityUpdates` (adopts a card the hub started) and each card's `pushTokenUpdates`; Settings → Remote shows the switch only when hub and build support it. `PITV_PUSH = YES` selects `PiTVPush.entitlements` (`aps-environment` development for Debug, production for Release) and `NSSupportsLiveActivitiesFrequentUpdates`; the default builds without the entitlement. Both settings build for the simulator.
  - **Unknown to confirm on a device:** Apple's push-to-start payload may require an `alert`; the hub sends a small one ("Pi TV" / the title) with the start event only (never with updates), which shows once as a banner. If your iPhone shows it and you would rather not, tell me: it is a one-line change but without it Apple may refuse the start.
  - **Not done (needs your paid account, the iPhone and the Pi):** the six device checks, `pitvctl push test`, and the README steps. They are in `owner-todo.md`.

- **2026-12-18 · decision (owner):** Apple push (E10-S14) stays off for now. It remains built and off by default; the device checks wait until the owner wants it.

- **2026-12-18 · bug found on the owner's Android phone, fixed.** Scrubbing was "insanely fast": the Compose gesture loop added every event's displacement to a running total (`total += position - down.position`), so finger travel grew quadratically. It is now the distance from touch-down (`fingerTravel`). Test: `FingerTravelTest` (60 events over 1 s for a 40 dp slide scrub 5 s). The shared rules were fine; the iOS and web callers already passed the plain displacement.

- **2026-12-18 · changes asked for on the owner's phones.** (1) **Faster scrubbing:** the gain now depends on the video's length: 1 s per 8 pt when slow (unchanged), and from 800 pt/s up 150 pt cross the whole video (4 s per pt for a 10-minute video, 48 s per pt for 2 hours), blending in between; never less than the old 13x. A fast swipe of about 150 pt now covers a whole video. Same rule and shared table (`touch-surface-cases.json`) in Swift, Kotlin and the web client. (2) **On-screen feedback on the TV for every play, pause and jump:** the hub shows "Paused" / "Playing" or "+10 s" / "-10 s" with `time / duration` for 1.5 s after each `playback toggle|play|pause|seek|seek_to`, and the landing time after a scrub (verified on the real TV: "+30 s  00:00:39 / 00:10:34"). mpv only expands `${time-pos}` over IPC with the `expand-properties` prefix; the first version without it printed the raw `${...}` text on the TV. Tests: `test_every_play_pause_and_seek_shows_what_happened_on_the_tv`.

- **2026-12-23 · E10: owner feedback (iOS, Android, web).**
  - Scroll up/down repeat while held (iOS `HoldRepeatButton`, Android `HoldRepeatButton`, web already did). Timing is `ScrollRepeat` in `PiTVKit` and in the Android app.
  - iOS Adaptive layout: the browser layout's inline typing field has a "Hide keyboard" button while the keyboard is up. Android closes its keyboard with the system back gesture.
  - The player sheet has the volume bar pinned at the bottom (both apps), and the web player has the volume row.
  - A close button in every layout's header closes what is in front (`close_app` with no app).
  - E10-S10/S13: the Android notification had volume only as media-session custom actions, which Android 12 and older do not show; the owner's phone runs Android 12. It now has five notification actions, and the session's custom actions are volume −, volume +, back, forward, with no "next" so that they fit on 13+. Tests pass on the owner's phone; what the shade looks like there, and on an Android 13+ device, is not checked by eye.

- **2026-12-23 · E10-S15 Adaptive center layout (iOS, Android).** Owner request: Adaptive mixed with Control center, because Adaptive lacks quick access to important features. See the addition to ADR-013.
  - **New:** `AdaptiveCenterShell` in both apps; `MainSurface` and `QuickActionList` in both `LayoutLogic` files. No protocol change.
  - **Shared instead of copied:** the header and paste row left Adaptive (`Components/Context.swift`, `Context.kt`), and Control center's Home became `ControlCenterSections`, used by layout C's tab and D's sheet.
  - **Tests:** unit tests for the surface choice and the shortcut filter on both platforms; UI tests check that the controls stay at the same position in the launcher and browser contexts, that the D-pad stays put when a video starts, and that the control center and System open.
  - **Bug found and fixed (iOS, all layouts):** *Stop playback* in the player sheet often did nothing while a video played: each position update (one a second) redrew the sheet, rebuilt the open menu and lost the tap, as with the track menus in E13-S11. That menu, the header's context menu and the audio output menu are now redrawn only when their entries change. `testAdaptiveCenterShowsWhatIsPlaying` lost the tap in 4 of 8 runs before the fix and in none of 4 after it. The other two menus have no such test of their own.
  - **Not verified:** the layout with the real hub's `foreground` events (the fake hub always reports the launcher; the tests use the header menu), haptics and one-handed reach.
  - **Screenshots:** every state was looked at on both platforms except the Android control center sheet, which the emulator capture did not show; its test opens it and scrolls to System.
  - **Follow-up:** the web client has no layouts, so it is not affected.
