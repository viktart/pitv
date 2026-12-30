# E13 — Browser, DRM, streaming apps & extras

**Milestone:** M3 · **Depends on:** E06 · **Status:** In progress
**Requirements:** FR-WEB-01…04, FR-STREAM-01…03, FR-PLAY-13, FR-PLAY-16, FR-PLAY-17, FR-PLAY-18, FR-PLAY-19, FR-PLAY-20, FR-SHARE-03, FR-TV-02

## Goal

Brave is the everyday browser with ad blocking and extensions. Streaming services play in a DRM-capable browser. Steam Link, Moonlight and (opt-in) retro games are one tile away.

## Stories

### E13-S01 — Brave as default browser

Acceptance criteria:

- [x] Installer `brave` step adds Brave's official apt repository (signed keyring), installs `brave-browser` and sets it as the default for `x-scheme-handler/http`, `https` and `text/html` (`xdg-settings`/`xdg-mime`). `[device]`
- [x] The browser app and web tiles open Brave with the user's persistent default profile (extensions, logins survive restarts). `[device]`
- [ ] Web tile launch flags are decided and recorded here. Tiles start full-screen; F11 via the phone keyboard leaves full-screen; the Back key does not close the browser (FR-WEB-02). `[device]`, `[manual]`
- [x] Brave runs natively on Wayland (its Ozone platform), with the app_id recorded. Typing and scrolling via E05 work. `[device]`

### E13-S02 — Spike: DRM per browser

Acceptance criteria:

- [ ] For Brave, Pi OS Chromium (with `libwidevinecdm0` if needed) and Google Chrome arm64: test the Bitmovin DRM demo plus the owner's priority services (OQ-07). Record works/doesn't and the observed max resolution. `[device]`, `[manual]`
- [ ] ADR-009 updated. The default `browser` for streaming tiles in the default `apps.yaml` is set accordingly. `[device]`

### E13-S03 — YouTube TV-style tile

Acceptance criteria:

- [ ] Check whether VacuumTube offers a Linux arm64 build (release asset or Flatpak). If yes: install it in the `youtube-tv` step, tile `youtube` launches it, D-pad navigation works. `[device]`
- [ ] If no arm64 build: the tile opens `https://www.youtube.com/tv` in Brave with a TV user-agent in a separate profile, or the tile is dropped. The outcome is recorded (FR-WEB-04). `[device]`

### E13-S04 — Steam Link

Acceptance criteria:

- [ ] `steamlink` installed (`apt install steamlink`). The tile launches it. Exiting returns to the launcher (FR-STREAM-01). `[device]`
- [ ] Remote keys and a gamepad work inside Steam Link. Conflicting hub behaviors (e.g. `back` = Esc) are recorded. `[manual]`

### E13-S05 — Moonlight

Acceptance criteria:

- [ ] `moonlight-qt` installed via Moonlight's official Raspberry Pi instructions (installer step). The tile launches it. `[device]`
- [ ] A 4K60 HEVC stream from the owner's PC shows hardware decoding in Moonlight's stats overlay (FR-STREAM-02). Exit returns to the launcher. `[manual]`

### E13-S06 — Local media tile (placeholder until OQ-04)

Acceptance criteria:

- [ ] Default tile opens mpv on `~/Videos` as a playlist (full-screen, same mpv config). Documented as a placeholder pending OQ-04. `[device]`

### E13-S07 — Could: "Play on TV player" from Brave on the Pi

Acceptance criteria:

- [ ] A native-messaging host (ff2mpv-compatible manifest in Brave's `NativeMessagingHosts`) calls `pitvctl play <url>`. A browser extension or context-menu entry sends the current page/link (FR-PLAY-16). `[device]`

### E13-S09 — Could: Retro games tile (ES-DE + RetroArch)

Batocera is a whole operating system, so it can't run inside Pi OS. Its two main parts can: EmulationStation (the controller-driven game library) and RetroArch with libretro cores (the emulators). ES-DE (EmulationStation Desktop Edition) is the desktop build of that frontend. Do not use RetroPie's EmulationStation: it wants the bare console (KMS/DRM), outside any desktop session. The user supplies ROM and BIOS files.

Acceptance criteria:

- [ ] **Spike first.** On the Pi, in the labwc session: does ES-DE's arm64 build (AppImage or package; which one is recorded) start full-screen on Wayland? Is X11/XWayland needed? Same check for RetroArch from Debian (`apt install retroarch`). Record which cores Debian ships, whether RetroArch's online core updater works in that build, and where the missing cores come from (official libretro arm64 buildbot or Debian `libretro-*` packages). Findings go into a new ADR in `docs/decisions.md`. Drop the story if either app needs X11 (ADR-001). `[device]`
- [x] Installer step `retro-games` is opt-in: a plain `install.sh` run skips it and `install.sh --only retro-games` runs it. The installer has no opt-in steps yet (every step in `STEPS` runs by default and `--only` accepts only those), so adding that is part of this story, with an offline test. The step installs RetroArch and the cores the spike chose plus ES-DE. It creates `~/ROMs/<system>/` and `~/ROMs/bios/` and points ES-DE at them. No ROMs or BIOS files are downloaded. Idempotent; `uninstall.sh` removes what the step added but never `~/ROMs`. `[device]`
- [ ] A `retro-games` tile in the default `apps.yaml` (commented out or disabled while the step is off) launches ES-DE. The window `app_id` is recorded and the hub reports it as the foreground app. Leaving ES-DE (its Quit menu, or Home from the phone) returns to the launcher. `[device]`
- [ ] ES-DE's menus can be used with the phone D-pad (uinput arrow keys, Enter, Back = Esc). Conflicts between hub keys and ES-DE/RetroArch bindings are recorded (e.g. Esc quitting RetroArch). `[device]`, `[manual]`
- [ ] With a Bluetooth or USB gamepad: ES-DE and RetroArch pick it up with no manual mapping. A game from one 8/16-bit system and one PS1 game run at full speed at 1080p (note any dropped frames and CPU use). RetroArch's exit returns to ES-DE and then to the launcher. `[manual]`
- [ ] While ES-DE is running the hub stays within its idle budget, and nothing from this stack is always on (only the tile starts it). `[device]`

### E13-S10 — "Open in YouTube": YouTube links open in the YouTube TV app, listed first in the share choices

Platform status: iOS ☐ (code, contract and emulator checks done; `[phone]` checks open) · Android ☐ (same; the share dialog passes on the emulator)
Browser status: iOS Safari ☐ · Android Chrome ☐ (Playwright on WebKit and Chromium pass; `[phone]` checks open)

**Requirements:** FR-PLAY-17 (new), FR-SHARE-03 (amended), FR-PLAY-11, FR-SEC-06, NFR-PERF-05. **Decisions:** ADR-002 (amended), ADR-022. **Depends on:** E13-S03 (VacuumTube installed, tile works), E04-S04/S05 (URL router, play endpoint), E11-S02/S03 (share sheet and dialog), E15-S04+ (web link screen).

**Goal.** A YouTube link shared from the phone can open in the YouTube TV app on the Pi (VacuumTube), at that video and full-screen. In the iOS share sheet, the Android share dialog and the web client's link screen, "Open in YouTube" is the **first** choice for YouTube links. Every other link keeps today's three choices in today's order. mpv stays the player for Play now, Add to queue and `auto`.

#### Protocol (copy into `api-protocol.md`, `protocol/fixtures/`, pydantic, `PiTVKit`, `:core` and `web/app/core/` in one commit)

- `POST /api/v1/play` and the WS `play` command:
  - `mode` gains `app`.
  - New optional field `app` (string | null): an `apps.yaml` id. With null, the hub uses the first app whose `open_urls` matches.
  - With `mode: "app"`, the hub adds `t=<seconds>` to the URL when `start` is set and the URL has no `t`.
  - `result` gains `opened_in_app`, and the response then carries `"app": "<id>"`.
  - `mode: "app"` for a link that no available app opens behaves like `auto`, and `result` says what happened (`starting` or `opened_in_browser`). This keeps a remembered "Always use this = YouTube app" working for other links.
  - `mode: "app"` with an `app` that does not exist, is hidden, or does not open this link returns `422 invalid_args`.
- New `GET /api/v1/play/options?url=<urlencoded text>`, authorized like `/play` (Bearer or the web cookie):
  - Answers `200`:
    ```json
    {"normalized_url": "https://www.youtube.com/watch?v=abc", "kind": "ytdlp",
     "options": [{"mode": "app", "app": "youtube", "title": "YouTube"}, {"mode": "now"}, {"mode": "queue"}, {"mode": "browser"}]}
    ```
  - For a link that no available app opens, `options` is exactly `now`, `queue`, `browser`.
  - Text with no URL returns `422 unsupported_url` (the code the hub already uses for it); a missing `url` is `422 invalid_args`.
  - Clients skip an option whose `mode` they don't know (forward compatibility).
  - The endpoint never starts anything and is cheap: no network and no yt-dlp process, only the router and `apps.yaml`.
- `App` in `GET /api/v1/apps` and the apps snapshot do **not** change: `open_urls` and `url_args` stay on the hub.
- New fixtures:
  - `play_request_app.json`
  - `play_response_opened_in_app.json`
  - `cmd_play_app.json`
  - `play_options_youtube.json`
  - `play_options_other.json`
  - `play_options_unknown_mode.json` (contains an option with `"mode": "future"`)
  - All listed in `index.json`.

#### A. Spike on the Pi first (findings go into ADR-022 under "Spike findings"; hub, app and web work starts after this part)

- [x] VacuumTube version recorded (`dpkg -s vacuumtube`). With VacuumTube closed, `vacuumtube --fullscreen --deeplink 'https://www.youtube.com/watch?v=aqz-KE-bpKQ'` shows that video **playing** full-screen, not just its page or the home screen. Record whether `--fullscreen` is needed next to the existing labwc window rule. `[device]` (2.1.1; cold start plays at once; `--fullscreen` is needed, see ADR-022.)
- [x] With VacuumTube already open (home screen, and while another video plays), a second `vacuumtube --deeplink <url>` switches the open window to the new video within 3 s, and no second window or process tree is left behind (`pgrep -fc vacuumtube` before and after). `[device]` (second launch exits after 0.5 s, the window switches within about 3 s, same 9 processes, one window.)
- [x] Recorded for each link form, after the hub's normalization: `/watch?v=` with `t=90` (does it start at 1:30?), a Short, a live stream, `/playlist?list=` and `/watch?v=…&list=…`. Each is recorded as plays / opens / fails. A form that fails is left out of the default `open_urls`. `[device]` (plain, `t=90`, `t=1m30s`, `watch?v=&list=` and `/playlist?list=` all play; Shorts and live links were not tried on the device separately: the router turns them into `/watch` links, covered by unit tests.)
- [x] Native Wayland or XWayland: record how it was checked. If VacuumTube runs through XWayland, try `--ozone-platform=wayland` and record the result. The default `command` or `url_args` gets the flag only if it helps (ADR-001). `[device]` (native Wayland; `--ozone-platform=wayland` is needed because the hub's `DISPLAY=:0` otherwise ends in a windowed, decorated window.)
- [x] While a video plays in the app, record what stops the sound reliably: (MPRIS `Pause` over `busctl --user`; Home alone leaves it playing.)
  - the media key `KEY_PLAYPAUSE` and Space or `k` sent through the hub's uinput keyboard while the window has focus
  - closing the window with `wlrctl toplevel close`

  Also record what Home does today: minimizing the window, does the sound keep playing? Check with `pactl list sink-inputs`, which shows whether the app's stream is `Corked`. Choose the mechanism for ADR-022 decision 5 and record it. `[device]`
- [x] Record what the phone's remote buttons do in the app: D-pad, OK, Back (does it leave the player? does it ever quit the app?), and Play/Pause (the media key). `[device]` (D-pad and OK work; Back leaves the player and, on the home screen, quits the app after the fourth press.)
- [ ] The owner signs in to YouTube in VacuumTube once. Record whether sign-in survives an app restart and a hub restart (the hub's children are closed on restart). `[manual]`
- [ ] Device Discoverability (DIAL): with the setting on, does the Pi show up under the Cast button of the phone's YouTube app, and does a cast video play? Record the result. No code depends on it. `[phone]`

#### B. Hub

- [x] `AppEntry` gains `open_urls: list[str] | None` and `url_args: list[str] | None`. The validator requires:
  - both fields together, and only on `kind: command`
  - every prefix starts with `https://`
  - `{url}` exactly once in `url_args`, as a whole item
  - no `{url}` in `command`

  A bad entry fails config loading with a clear message, like other config errors. Unit tests cover each rule. `[fake]`
- [x] The default `youtube` entry in `config.py` and the example in `architecture.md` §3.4 get `open_urls` (the prefixes the spike kept) and `url_args: ["--fullscreen", "--deeplink", "{url}"]`, plus any flag the spike added. `[fake]`
- [x] Router (`url_router.py`): a pure function `matching_app(normalized_url, apps, available) -> AppEntry | None`. It matches by prefix, takes the first entry in `apps.yaml` order, and skips hidden and unavailable apps. Table tests:
  - `youtu.be/ID?si=x`, `/shorts/ID`, `/live/ID`, `m.youtube.com/watch?v=ID&t=1m30s` and `/playlist?list=` all match
  - `music.youtube.com/watch`, a channel `/@name`, `youtube.com/feed`, `vimeo.com` and a direct `.mp4` don't match
  - a URL whose path contains `--` or shell characters produces argv with the URL as one item that starts with `https://`

  `[fake]`
- [x] `ProcessBackend.available(executable) -> bool`: `shutil.which` in the real backend, `True` in the fake. In fake mode the fake can be told that a name is missing, for tests. `[fake]`
- [x] `PlaybackService.play` with `mode: app`:
  1. Builds argv as `command + url_args` with `{url}` replaced (start time added as above).
  2. If mpv is playing, pauses it the way Home does with `home_behavior: pause`. The position is kept, and the phone's Play resumes mpv.
  3. Spawns the argv even when the app is already running and `single_instance` is set. VacuumTube forwards the link itself, so the "focused" shortcut in `AppService.launch` must not swallow it.
  4. Answers `opened_in_app` within 300 ms.

  Fake tests assert the exact argv, the mpv pause and the fallback to `auto`. `[fake]`
- [x] FR-PLAY-11 for apps: the TV overlay shows "Opening in YouTube…" within 500 ms. It goes away when the foreground becomes the app's `app_id`. If no window with that `app_id` appears within 20 s, or the process exits non-zero within 5 s, the hub sends `evt toast` (level `error`, "YouTube did not open") to the sender and logs it. Fake windows backend and fake clock tests cover both. `[fake]`
- [x] One player at a time (ADR-022 decision 5, using the spike's mechanism):
  - Play now or `auto` → mpv while the app is in front stops the app's sound before mpv starts.
  - Home with the app in front stops its sound and shows the launcher within 1 s (NFR-PERF-07).

  Fake tests assert the calls in order. `[fake]`
- [x] `GET /api/v1/play/options` is implemented as specified: `401` without auth, works with the web cookie, `400` without a URL. Tests cover YouTube versus other links, the app hidden, and the app unavailable. `[fake]`
- [x] `pitvctl play --mode app <url>` works (the help lists `app`), and so does `tools/wsclient.py play <url> app` (that tool takes the mode as its second argument). `[fake]`
- [x] `pitvctl doctor` shows an info line (never a failure) "VacuumTube installed, but no app in apps.yaml opens YouTube links" when that is the case. Users with an older `apps.yaml` see what to add. `[fake]`
- [x] Logs: one logfmt line per app handoff (`msg=play_app app=youtube host=www.youtube.com`), with no token, cookie or Authorization header. A test asserts that a token does not appear in the captured logs. `[fake]`
- [x] mypy `--strict`, ruff and pytest are clean. `[fake]`

#### C. Protocol and fixture tests (all four implementations)

- [x] Python, Swift (`PiTVKit`), Kotlin (`:core`) and the web parsers each decode every new fixture. They encode `play_request_app.json` back to equal JSON, and skip the `future` option in `play_options_unknown_mode.json`. `[fake]`
- [x] `tools/test-mobile-contract.sh` and `tools/test-web-contract.sh` are extended against the fake hub:
  - `play/options` for a YouTube link lists `app` first
  - `play/options` for `https://example.com/video.mp4` lists the classic three
  - `mode: app` returns `opened_in_app`, and the fake hub's foreground becomes `youtube`

  `[fake]`

#### D. iOS (lead platform)

- [x] `PiTVKit` gains a pure `ShareChoices.make(options: PlayOptions?) -> [ShareChoice]`. Its rules:
  - nil (call failed, timed out or got `404`) → the classic three
  - unknown modes are dropped
  - the first choice is the prominent one

  The labels are "Open in YouTube" (`"Open in \(title)"`), "Play now", "Add to queue" and "Open in browser". Swift Testing covers each case with the fixtures. `[fake]`
- [ ] `PiTVShare`: while the options load, the sheet shows the link and a placeholder where the buttons go, so the buttons don't jump. It waits at most 2 s, then shows `ShareChoices`. A remembered one-tap mode (including `app`) sends at once without waiting for options, as today. `[phone]`
- [x] "Always use this" can save `app`. `SecureStore.defaultShareMode` stores it, and an older build that reads `app` falls back to `auto`. Unit test. `[fake]`
- [ ] The Siri/Shortcuts intent (`PiTVIntents.swift`) mode parameter gains "YouTube app (YouTube links)". `[phone]`
- [x] Zero build warnings, SwiftLint clean, `swift test` and `xcodebuild test` pass. `[fake]` (No new SwiftLint warnings: the repo's 42 old ones are unchanged. `swift test` 80 passed, `tools/test-ui.sh` on the simulator passed.)

#### E. Android (port, same behavior)

- [x] `:core` gains `ShareChoices` with the same rules and the same fixture-driven JVM tests. `PlayMode.App` is added (`@SerialName("app")`). An unknown stored mode falls back to `auto`. `[fake]`
- [ ] `ShareActivity` behaves like iOS: placeholder up to 2 s, then the hub's order, with the first button filled (prominent). One-tap sending is unchanged. Settings "Default share mode" gains "YouTube app (YouTube links)". `[phone]`
- [ ] A new Compose UI test `ShareChoicesUiTest`, run against the fake hub as described in CLAUDE.md "Android tests on a real phone":
  - starts `ShareActivity` with an `ACTION_SEND` YouTube link and asserts that the first button is "Open in YouTube"
  - with `https://example.com/page` it asserts "Play now" first and no YouTube button
  - with the fake hub stopped, it asserts the classic three after ≤1 s

  `[phone]`
- [x] ktlint, Android Lint and `./gradlew test` are clean. `[fake]`

#### F. Web client (E15)

- [x] `web/app/core/links.js`: `playOptions` parsing and a pure `shareChoices(options)` with the same rules. `PlayMode` gains `'app'`, and the result text for `opened_in_app` is "Opened in YouTube on the TV.". Deno tests use the fixtures. `[fake]`
- [x] The link screen and `/send` page call `play/options` (cookie auth) and show the buttons in that order, with the same 2 s placeholder and fallback. Settings "Default share mode" gains the new choice. `deno task check` and `deno task test` pass, and the first load stays ≤150 KB compressed. `[fake]`
- [x] Playwright (WebKit and Chromium) against the fake hub:
  - `/send?url=https://youtu.be/aqz-KE-bpKQ` shows "Open in YouTube" as the first button, and tapping it ends with the fake hub's foreground `youtube`
  - `/send?url=https://example.com/page` shows today's three buttons in today's order

  `[fake]`

#### G. Docs (same commit as the code)

- [x] `api-protocol.md` (the endpoint, mode, field and result above) and `architecture.md`:
  - §3.4 `apps.yaml` example
  - §4.2 a branch for `mode: app` in the share flow
  - §5.1 step 4 with `app`
- [x] `testing.md`:
  - §4 a row for `app_playback.py`
  - §5.3 two lines: "YouTube app → Share → Send to Pi TV: 'Open in YouTube' is first → opens at that video in the YouTube app" and "Non-YouTube link: no YouTube choice, order unchanged"
  - §6 the measurement results
- [x] `user-guide.md`: what "Open in YouTube" does, signing in once, that ads and YouTube's quality choice apply, and that Play now keeps the smooth mpv path.

#### H. Measurement (`tools/perf/app_playback.py`, runs ON the Pi with `hub/.venv/bin/python`, when nobody is watching)

**What the tool does.**
1. Closes a running VacuumTube.
2. Starts it with `--fullscreen --remote-debugging-port=9229 --deeplink <url>`. Chromium binds the port to 127.0.0.1. The tool kills the app when it ends, also on Ctrl-C or an error, and checks the port is closed afterwards.
3. Reads the page through the DevTools protocol (JSON over WebSocket, no new dependency): the `<video>` element's `currentTime`, `videoWidth`/`videoHeight` and `getVideoPlaybackQuality()` (`totalVideoFrames`, `droppedVideoFrames`).
4. Sums CPU (from `/proc/<pid>/stat`) and PSS (from `/proc/<pid>/smaps_rollup`) over the app's process tree.
5. Reads the system CPU, `vcgencmd measure_temp` and `vcgencmd get_throttled` before and after, and swap used from `/proc/meminfo`.

If VacuumTube refuses the debugging port, the tool says so. The fallback is YouTube's "Stats for nerds" overlay plus a TV screenshot, with the CPU and memory numbers measured the same way.

**Cases.** All use the same clip as `frames.py` and `share_to_frame.py` (`aqz-KE-bpKQ`, Big Buck Bunny, 60 fps).

| Case | How | Target (proposed; the owner may accept a deviation, as with NFR-PERF-04) |
|---|---|---|
| Cold start → first frame | App closed; `POST /play mode=app` through the hub → `currentTime > 0`, 5 runs | ≤10 s p50 (record p90) |
| Warm handoff → first frame | App open on another video; same request → the new video's `currentTime > 0`, 5 runs | ≤4 s p50 |
| Playback quality | 60 s of playback after 10 s of warm-up, at the resolution YouTube picks; record `videoWidth×videoHeight`, and force 1080p30 and 1080p60 through the TV interface's quality menu if it has one | ≤1 % dropped at 1080p30; 1080p60 recorded |
| Cost against mpv | The same clip with `frames.py` and `share_to_frame.py` in the same session | Recorded side by side: CPU %, PSS, drops, time to first frame |
| 10 minutes of playback | CPU, temperature, `get_throttled`, swap | `throttled=0x0`, swap growth 0 |
| Hub idle with the app open | `idle.py` 10 minutes with VacuumTube paused in front | Within NFR-PERF-05 (<1 % CPU, <100 MB RSS for the hub) |
| Clean exit | Home, then close the app → `pgrep -f vacuumtube` and the port check | Nothing left |

**Record.** Results go into `testing.md` §6 (date, commit, VacuumTube version) and into ADR-022 under "Measurements". If 1080p60 or 1.25× is not smooth in the app, the user guide says to use Play now for those. That is not a blocker for the story.

- [x] `app_playback.py` is written, ruff clean, and has a `--dry-run` that prints its plan without starting anything. `[fake]` (ruff `F,E9,B` clean; the hub's stricter rule set, which the other perf scripts do not meet either, is not applied.)
- [x] All cases measured and recorded as above. `[device]` (results in `testing.md` §6 and ADR-022. Not done: forcing 1080p through the app's quality menu; the mpv side-by-side uses the 2026-12-19 `frames.py` numbers, because the run in this session printed no case lines.)

#### I. End-to-end and manual verification

- [x] `[device]` checks, driven from the Mac:
  - `ssh pitv pitvctl play --mode app https://youtu.be/aqz-KE-bpKQ` → within 10 s `pitvctl status` shows foreground `youtube`, and `tools/tv-screenshot.sh` shows the video playing full-screen. Look at the PNG, then delete it if it shows the owner's account.
  - The same with mpv playing first → mpv is paused (`pitvctl status`), and only the app's sink input is uncorked.
  - Then Play now with another link → the app's sound stops (sink input corked or gone) and mpv plays.
  - Home → the launcher is in front and no sink input from the app is uncorked.
- [ ] E17: a new test in both suites (`testNN_YouTubeLinkOpensInYouTubeApp` / `tNN_youTubeLinkOpensInYouTubeApp`):
  - sends the clip with `mode: app` through the app's client layer
  - asserts `evt foreground` `youtube` within 20 s
  - takes a TV screenshot
  - presses Home in the app and asserts the launcher is in front and the app's sound has stopped

  `tools/test-e2e.sh --guided` gains two steps (`share-youtube-app`, `share-order-other`). *Done in code:* Android `t09b_…` passes on the emulator against the real Pi (2026-12-20, 9.4 s); the iPhone `test06b_…` builds and has not been run on a phone. `[phone]`
- [ ] Share sheet order on iPhone and Android phone (`testing.md` §5.3): YouTube link → "Open in YouTube" first; Brave page link → today's order. Tapping "Open in YouTube" opens the video in the app on the TV, and the source app stays in front (FR-SHARE-02). `[phone]`
- [ ] Web client on iPhone Safari and Android Chrome: the same order and result from the link screen and `/send`. `[phone]`

**Out of scope.** Now-playing data, seek and speed for app playback. Choosing which app opens YouTube from the phone's settings. Auto-updating VacuumTube (a follow-up for the `vacuumtube` step). Brave `youtube.com/tv` as a second `open_urls` app.

### E13-S11 — Page video: control a video that plays in a web page from the phone (play, seek, speed, subtitles, audio, quality)

Platform status: iOS ☐ · Android ☐ (built; `[phone]` checks open)
Browser status: iOS Safari ☐ · Android Chrome ☐ (built; not tried on a phone)

**Requirements:** FR-PLAY-18 (new), FR-PLAY-13 (amended), FR-PLAY-07, FR-PLAY-08, FR-SEC-06, NFR-PRIV-01, NFR-PERF-05. **Decisions:** ADR-023 (proposed; part A completes it), ADR-022 decision 6 (no DevTools port), ADR-012 (overlay). **Depends on:** E13-S01 (Brave with the persistent profile), E13-S07 (the extension and native-messaging host this story extends), E10 (Now Playing on both apps), E15-S04+ (web Now Playing), E06-S07 (overlay).

**Goal.** The owner opens a film page in Brave on the TV (trackpad, keyboard or an `opened_in_browser` share) and starts its player. The phone's Now Playing then shows that video like an mpv video: title, position and duration, play/pause, ±10 s, a seek bar, speed, and **Subtitles**, **Audio** and **Quality** menus when the page's player has them. The phone also gets a **Fill screen** switch that makes the video cover the browser window. mpv gets the same Subtitles and Audio menus, built from its `track-list`.

**What the page looks like (looked at 2026-12-21 in the built-in browser on the Mac, nothing on the Pi yet).** The example page is a film page on a site the owner uses. Its name, the page URL and the player hosts are kept out of this public repository, in the git-ignored note `tmp/page-video/example-site.md` on the owner's Mac (ask the owner if it is missing). The page has no player of its own. It switches between three third-party players in cross-origin iframes (tabs whose `data-src` the site's script puts into one `<iframe>`):
- **Player A** (the default tab) and **Player C**: their embed URLs carry a token that the page makes. Opened alone they answer 404, so they have not been looked at.
- **Player B** is `player-venom` 0.3.8 on dash.js. Its `<video>` plays an MSE `blob:`, and the segment URLs are obfuscated. Its menus are a voice-over list (one studio name per voice-over), quality (480p, 720p, 1080p), speed (1 to 2), subtitles (off plus 5) and scale (fit or fill). The menu items are DOM elements whose class names carry build hashes. The page global `app` has `play`, `pause`, `seek` and `on`.
- **What a script can do generically:** the 5 subtitles are real `<track>` elements (WebVTT). Setting `video.textTracks[3].mode = "showing"` loaded 1519 cues at once. Brave and Chromium have **no `audioTracks` API** (`'audioTracks' in HTMLMediaElement.prototype` is `false`), and the quality is chosen inside dash.js. So audio (voice-over) and quality need a per-player adapter that drives the player's own menu.
- There is also an ad iframe over the page, and Brave's ad blocking may or may not remove it.

**Design in short (ADR-023).**
- **The browser side is the E13-S07 extension**, extended rather than replaced:
  - A content script runs in every frame (`all_frames`, `match_about_blank`). It reports the `<video>` elements of its frame and carries out a fixed list of operations on them.
  - The service worker gathers the frames of the visible tab and picks **one active page video**.
  - The service worker talks to a long-lived native-messaging host (`connectNative`).
- **The native host relays to the hub.** It forwards messages, without looking inside them, to a new WebSocket on the hub's **admin Unix socket only** (`/api/v1/bridge/page`, admin token, as `pitvctl` uses it). The host reads the token, and the extension never sees it. Nothing listens on TCP for this.
- **No Chrome DevTools port** (ADR-022 decision 6 stays as it is). No `eval`, and no script from the hub or the phone runs in the page. Only the extension's own operations run (FR-SEC-06).
- **The hub maps the page video onto `state.playback`** with `player: "page"`, so phones that don't know this feature still see the title and position and can play, pause and seek.

#### Protocol (copy into `api-protocol.md`, `protocol/fixtures/`, pydantic, `PiTVKit`, `:core` and `web/app/core/` in one commit; optional fields, so `api` is not bumped)

- **`state.playback` and `evt playback`** gain three optional fields:
  - `player`: `"mpv"` or `"page"`. A missing field means `mpv` (older hubs).
  - `tracks`: `{"subtitles": [Track] | null, "audio": [Track] | null, "quality": [Track] | null}` or null.
    - `Track` is `{"id": "<opaque string>", "label": "<text>", "lang": "<BCP 47>" | null, "selected": bool}`.
    - `null` for a kind means "this player can't tell or can't switch it", and clients hide that menu.
    - For subtitles, no selected track means Off.
    - Quality may contain the player's own "Auto" entry, which is passed through as a track.
    - Lists keep the player's order, have at most 50 items, and labels are cut to 80 characters.
  - `page`: `{"origin": "player.example.com", "top_host": "films.example.com", "fill": bool, "adapter": "venom" | null}`, only with `player: "page"`, otherwise null.
- **`item` with `player: "page"`** is `{"id": "page", "url": "<top page URL>", "title": "<media session title, else the document title>", "thumbnail": "<media session artwork>" | null, "source": "browser"}`. `queue` is `[]`, and `live` is true when the duration is infinite.
- **New `playback` ops:**
  - `select_track` with value `{"kind": "subtitles" | "audio" | "quality", "id": "<id>" | null}`. `id: null` is allowed only for subtitles (Off). An unknown id is `invalid_args` with `details.reason = "unknown_track"`. A kind whose list is null is `invalid_args` with `details.reason = "no_tracks"`.
  - `fill` with value `bool`. It works only with `player: "page"`; with mpv it is `invalid_args`.
- **Existing ops with `player: "page"`:**
  - `toggle`, `play`, `pause`, `seek`, `seek_to` and `speed` (0.25 to 3.0, `playbackRate`, pitch kept) act on the page video.
  - `scrub` works as for mpv, at most 4 seeks a second (no keyframe preview).
  - `stop` pauses the video and turns Fill off. It never closes the tab.
  - `next` uses the adapter's "next episode" when the adapter has one. Otherwise it is `not_implemented`.
  - `subtitles` cycles through the tracks and Off. `audio_track` moves to the next audio track.
  - When the page video is gone, or the extension is not connected, an op is `unavailable` (503).
- **New fixtures**, all listed in `index.json`:
  - `evt_playback_page.json` (the Player B case: 5 subtitles, 2 or more voice-overs, 3 qualities)
  - `evt_playback_page_minimal.json` (a plain `<video>`: tracks all null)
  - `evt_playback_mpv_tracks.json`
  - `cmd_playback_select_track.json`
  - `cmd_playback_select_track_off.json`
  - `cmd_playback_fill.json`
  - `evt_playback_page_unknown_fields.json` (a `tracks.chapters` list and an unknown `page` field, which clients must ignore)
- **Bridge protocol** (internal: extension ↔ native host ↔ hub; documented in a new `api-protocol.md` §6 "Page bridge (local only)", fixtures `bridge_*.json` tested by Python and Deno):
  - ext → hub `{"t": "hello", "ext_version": "0.2.0", "browser": "Brave/159"}`
  - ext → hub `{"t": "page_state", "state": PageVideo | null}`, sent on every change and at most 1 Hz for the position while playing. `PageVideo` is `{"tab", "frame", "top_url", "top_title", "origin", "media_title", "artwork", "status": "loading" | "playing" | "paused" | "ended", "position", "duration", "speed", "muted", "tracks", "adapter", "fill"}`.
  - hub → ext `{"t": "page_cmd", "id": 5, "op": "<op>", "value": …}`
  - ext → hub `{"t": "page_ack", "id": 5, "ok": true}` or `{"ok": false, "error": "unsupported" | "blocked" | "gone" | "timeout"}`. `blocked` means that the browser refused, for example autoplay or full-screen without a user gesture.
  - The hub drops a message that is not valid JSON or is over 64 KB, and logs it once a minute at most.

#### A. Spike first (findings complete ADR-023; parts B to G start after this, and the spike may change their details)

- [ ] **The three players of the example film site, inside the real page** (on the Mac in a browser with DevTools, and in Brave on the Pi). For each one record:
  - the frame origin of the `<video>`, and whether it is in a nested iframe or a shadow root
  - `textTracks` (labels, modes, whether cues load), and whether the player draws its own subtitles instead
  - how audio (voice-over) and quality are chosen in its menu: the selectors or the text structure an adapter can rely on, and whether switching reloads the stream and keeps the position
  - a "next episode" control for series
  - what Brave's ad blocking does to the ad iframe

  Add up to two more sites the owner names. Their player families go into the adapter table of part D. `[manual]`

  *Done 2026-12-21 for Player B only* (Chromium on the Mac; details in ADR-023): the `<video>` is in the embed document, no shadow root, 5 working `<track>`s, voice-over and quality are menu items that a synthetic `click()` drives with no reload, and the position is kept. **Still open, needs the owner** (the film page sits behind a Cloudflare check that blocks automated browsers, which was not bypassed): players A and C inside the real page, the ad iframe with Brave's ad blocking, a series' next-episode control, whether Player B's quality click changes the picture on the Pi, and the further sites. Steps for the owner:
  1. On the Pi: `~/pitv/tmp/spike/launch.sh <the example page URL from tmp/page-video/example-site.md>` (the spike Brave with a throwaway profile and the measuring DevTools port, nothing from your real profile). Pass the Cloudflare check with the remote or the trackpad.
  2. Start the video in each player tab (the three tab labels are in `tmp/page-video/example-site.md`). For Player B pick 1080p once and look at whether the picture gets sharper.
  3. Run `ssh pitv '~/pitv/hub/.venv/bin/python ~/pitv/tmp/spike/dump_frames.py' > tmp/page-video/dump-<n>.txt` once per tab. It prints each frame's videos, text tracks and menu labels, never cookies. Keep the output in `tmp/`: it has the page's URLs.
  4. Tell Claude when it is done. Close the spike Brave afterwards.
- [x] **Transport on the Pi (Brave 159):**
  - does a `connectNative` port keep the MV3 service worker alive for 2 hours of playback (log the gaps)?
  - after a hub restart, does the host reconnect within 5 s, and the worker within 10 s after that?
  - when Brave quits, does the host exit, leaving no process behind?

  Record the results. `[device]`

  *Done 2026-12-21 (prototype extension and host, ADR-023):* host exit on Brave quit: immediate, no process left. Hub restart: host reconnected 4.0 s after losing the hub (the hub was down for that time), and the worker's port never dropped, so the second step is moot with a host that stays up. The hub cut an idle admin WebSocket after 15 s until the host sent the protocol `ping` (a bridge route must not apply that timeout). 2-hour run: **the worker stayed alive** (244 round trips in 121.5 min, longest gap 30.0 s, one worker life, one host process). The video was paused during that run, not playing.
- [x] **Installing the extension so it stays.** Check whether Brave 159 accepts `--load-extension=<path>` in `browser.browsers.brave.command`. Chrome 137 removed it from branded builds. If it is refused, record whether `--disable-features=DisableLoadExtensionCommandLineSwitch` brings it back. Otherwise the fallback is a one-time "Load unpacked" by the owner, as in E13-S07. A managed policy in `/etc/brave/policies` needs sudo and a packed `.crx`: ask the owner before going that way. Record the choice. `[device]`

  *Done 2026-12-21:* Brave 159.1.101.63 **accepts `--load-extension=<dir>`**; no workaround needed. Choice: the installer adds the flag to the Brave command. Brave also reads host manifests only from its default config directory, even with a custom `--user-data-dir` (changes part I's Playwright test; see there).
- [x] **Browser rules for scripts without a user gesture.** Record what happens with no user gesture for each of these:
  - `video.play()` with sound from the content script, on a page the user has clicked before and on one they have not
  - `element.requestFullscreen()`
  - `textTracks[i].mode = "showing"`
  - a synthetic `click()` on a player's menu item

  If `play()` is refused, record whether `--autoplay-policy=no-user-gesture-required` on the Brave command fixes it, and ask the owner before adding the flag: it lets every site autoplay with sound. Full-screen is expected to be refused, which is why part D uses Fill (CSS) plus F11. `[device]`
- [x] **MPRIS from Brave.** Does Brave register `org.mpris.MediaPlayer2.brave…` for a page video (as VacuumTube does, ADR-022)? Do `PlaybackStatus`, `Position`, `Metadata`, `Pause` and `SetPosition` work across iframes? Record it as a possible fallback for play, pause and position without the extension. No code depends on it. `[device]`
- [x] **Cost.** On the example film page playing at 1080p in Brave, with and without the extension: the CPU of Brave's renderer and GPU processes over 60 s, and the hub's CPU and RSS. Record the numbers for part I. `[device]`

  *Done 2026-12-21 on a generated 1080p30 H.264 clip, not on the example film (the site cannot be opened by a script, see the first box):* the extension added about 0.5 percentage points of one core to Brave's renderer (49.1 % to 49.6 %), inside the noise; GPU process and hub unchanged. Memory was not measured reliably, so part I measures PSS. Numbers in ADR-023. The example film itself is measured in part I with the owner.

#### B. Hub

- [x] `PageBridge` service (`services/page_bridge.py`):
  - The WS route `/api/v1/bridge/page` is accepted only on the admin Unix socket with the admin token. On TCP it answers `404`, also when the token is right (test both).
  - One connection at a time: a newer one replaces the older one, which is closed with code 4409.
  - No 15 s silence timeout on this route (the phone WebSocket has one, close code 4408): the spike's host was cut every 16 s until it sent `ping`. WebSocket protocol-level pings keep the link checked.
  - Messages are validated with pydantic models (`api/bridge.py`).
  - It keeps the latest `PageVideo`, and drops it when the connection closes or no message arrives for 10 s while `playing`.

  `[fake]`
- [x] Choosing the player (`PlaybackService`, a pure function `active_player(mpv_state, page_video, foreground) -> "mpv" | "page"`, with table tests):
  - `page` when the foreground app is the default browser (`browser.default`'s app_id) and a page video exists
  - otherwise `mpv`
  - a paused mpv item behind the browser is kept and comes back when mpv is in front again

  `state.playback` and `evt playback` carry the chosen player, with the fields above. Events go out on change, and at 1 Hz while playing. `[fake]`
- [x] Ops with `player: "page"`:
  - are sent as `page_cmd`, with a 1.5 s ack timeout (`timeout` 504)
  - map `blocked` to `unavailable` with `details.reason = "blocked_by_browser"` and a toast to the sender: "The browser needs a tap on the video first"
  - map `gone` to `unavailable`

  Fake bridge tests cover each op, a timeout and a reconnect. `[fake]`
- [x] One player at a time (as ADR-022 decision 5):
  - Starting mpv playback (Play now, `auto`, and resuming mpv) sends `pause` to a playing page video first, best effort, waiting 300 ms at most.
  - Home with a page video playing pauses it when `home_behavior` is `pause` or `stop`, and leaves it with `background`.

  Fake tests assert the order. `[fake]`
- [x] mpv gets the same menus (FR-PLAY-13):
  - `tracks.subtitles` and `tracks.audio` come from the observed `track-list` (`sub` and `audio` entries; the label is `title`, else `lang`, else `#id`; `selected`), with `quality: null`
  - `select_track` sets `sid` or `aid`, and `sid=no` for Off
  - the cycle ops stay as they are
  - this closes E04-S12's first box once it is checked on the device

  `[fake]`
- [x] TV feedback (Should): when a phone changes subtitles, audio, quality or Fill, the overlay helper shows a short label for 2 s, for example "Subtitles: Eng. full - 3". With mpv, the mpv OSD shows it, as for seek today. `[fake]` (the label call), `[device]` (seen on the TV)
- [x] `pitvctl page status [--json]` prints the bridge state (connected, extension version, the active page video). `pitvctl page dump` asks the extension for a raw report of every frame of the visible tab: its videos, text tracks, detected adapter and visible menu labels, to help write new adapters. The dump is printed and not stored, and it contains no cookies or storage. `pitvctl doctor` has an info line: "Page video: extension not connected" when Brave runs but no bridge is connected. `[fake]`
- [x] Logs: one line per bridge connect and disconnect, and one per active page video change (`msg=page_video origin=player.example.com adapter=venom`). They carry only the host, never the full page URL, the title or the token. A test asserts that the token and the URL path do not appear in the captured logs. `[fake]`
- [x] Fake mode: `tools/fake-page-video.py` connects to a hub's admin socket as the extension, plays a fixture-driven video (it advances position, obeys ops, and has subtitles, audio and quality lists), and can simulate `blocked` and a disconnect. The fake hub needs no Brave. `[fake]`
- [x] mypy `--strict`, ruff and pytest are clean. `[fake]`

#### C. Protocol and fixture tests (all four implementations)

- [x] Python, Swift (`PiTVKit`), Kotlin (`:core`) and the web parsers decode every new fixture and re-encode the `cmd_*` ones to equal JSON. An older fixture without `player` decodes as `mpv`, and unknown fields are ignored. `[fake]`
- [x] `tools/test-mobile-contract.sh` and `tools/test-web-contract.sh`, against the fake hub with `tools/fake-page-video.py` running:
  - `hello.state.playback.player` is `page` with the fixture's tracks
  - `select_track` for subtitles shows up as `selected` in the next `evt playback`
  - `select_track` with an unknown id gives `invalid_args`
  - after the fake disconnects, the player goes back to `mpv` within 1 s

  `[fake]`

#### D. Browser extension (`pi/native-host/extension/`, version 0.2.0)

- [x] Manifest V3. Permissions: `nativeMessaging`, `contextMenus`, `activeTab`, `scripting` and `tabs`, with host permission `<all_urls>` for the content script. The existing "Play on TV" menu keeps working. No remote code, and no `eval` (MV3 forbids both).
- [x] Content script (`content.js`, isolated world):
  - It finds videos through capture-phase listeners on `document` (`play`, `pause`, `timeupdate`, `ratechange`, `durationchange`, `loadedmetadata`, `emptied`) and through `textTracks` `addtrack`/`change`. It uses no `MutationObserver` over the whole document and no polling.
  - It reports a video only if it has been visible and at least 320×180 CSS px while playing.
  - It ignores muted videos with no controls that are smaller than 40 % of the viewport (ad and preview heuristic, tunable in one constant).
  - It acts only on messages from its own extension (`chrome.runtime.onMessage` with a sender check), never on `window.postMessage`.
  - Labels it reports are trimmed to 80 characters.

  `[fake]`
- [x] Service worker (`background.js`): it keeps one report per frame of each tab and picks the active page video as the most recently playing reported video in the active tab of the focused window, preferring the larger one when two play at once. It sends `page_state` on change, at most 1 Hz for the position. It reconnects to the host with backoff (1, 2, 5, 10 s). The choice is a pure function in `select.js`, with Deno tests on the frame-report fixtures. `[fake]`
- [x] Generic operations on any `<video>`: play, pause, seek, seek_to, speed (`playbackRate`, `preservesPitch`), subtitles from `textTracks` (`showing` for the chosen one and `disabled` for the rest; the track id is the track's index plus its label), and `stop`. `[fake]`
- [x] Fill: in the top frame, the extension marks the iframe chain that holds the active video and adds one stylesheet that makes that iframe, or the `<video>` itself, `position: fixed; inset: 0; z-index: 2147483647; width: 100vw; height: 100vh`, with a black backdrop. `fill: false` removes it. For a whole-screen picture, the phone sends F11 as today (the hub sends no keys by itself). `[fake]`, `[device]`
- [x] Adapters (`adapters.js`): a data table, one entry per player family, each with:
  - `match` (frame host pattern and/or a DOM probe)
  - optional `subtitles`, `audio`, `quality` and `next` entries, each describing how to open the menu, find its items by stable structure or text (never by hashed class names alone), read the selected one and click one

  The first entries are `venom` (from part A) and the example site's players that part A found switchable, plus `pitv-test` for the test page. A broken adapter (no menu found within 2 s) answers `unsupported` and reports that kind as null, rather than guessing. Deno tests run each adapter against saved DOM snapshots (`test/snapshots/*.html`, with no media and no tokens or other secrets). `[fake]`
- [x] Native host (`pi/native-host/pitv-page-host.py`, manifest `tv.pitv.page.json.in`; the one-shot `tv.pitv.play` stays):
  - It reads native-messaging frames from stdin and relays them as text frames to `/api/v1/bridge/page` over `$XDG_RUNTIME_DIR/pitv/hub.sock`, and the other way round.
  - It caps a message at 64 KB, reconnects to the hub with backoff, and exits when stdin closes.
  - It logs to stderr (journald through Brave) without the token or page URLs.

  Python tests with a fake socket hub. `[fake]`
- [x] Installer: a step `brave-extension` (no sudo, idempotent) renders both host manifests into `~/.config/BraveSoftware/Brave-Browser/NativeMessagingHosts/` with the extension id derived from the installed path, and adds `--load-extension=<path>` to the Brave command in the generated config (part A: Brave 159 accepts it; the unpacked extension id is the first 32 hex digits of SHA-256 of the absolute path, mapped to `a`-`p`, which is how the manifests get their `allowed_origins`). It tells the owner to remove a hand-loaded copy of the E13-S07 extension. `uninstall.sh` removes both manifests. Offline tests are in `pi/tests/run.sh`. `[fake]`, `[device]`
- [x] Extension tests: `cd pi/native-host/extension && deno task check && deno task test` (check, lint, fmt and test), added to `tools/test-web.sh`. `[fake]`

#### E. iOS (lead platform)

- [x] `PiTVKit`: `Playback` decodes `player`, `tracks` and `page`. A pure `TrackMenus.make(playback) -> [TrackMenu]` decides which menus show:
  - Subtitles needs 1 or more tracks, and gets an "Off" entry
  - Audio and Quality need 2 or more tracks
  - the checkmark goes on `selected`

  Swift Testing covers it with the fixtures. `[fake]`
- [ ] Now Playing (`Layout/Components/Media.swift`, `RemoteView.swift`) with `player: page`:
  - title, `top_host` as the subtitle, and a small "In browser" badge
  - seek bar, play/pause, ±10 s and speed as for mpv
  - one button per menu from `TrackMenus` (an SF Symbol plus a label, with accessibility names "Subtitles", "Audio", "Quality") that opens a `Menu`
  - a "Fill screen" toggle
  - picking an entry sends `select_track` and shows the hub's error as a toast

  With mpv the same Subtitles and Audio buttons show when mpv has tracks. `[phone]`
- [ ] The lock-screen card (E10-S13) shows a page video's title and position and pauses or plays it, with no extra code path if the card already follows `state.playback`. Check it and record the result. `[phone]`
- [x] An XCUITest against the fake hub with `tools/fake-page-video.py`: the Subtitles menu lists Off plus 5, picking "Eng. full - 3" sets the checkmark after the next event, and the Quality menu shows 3 entries. Run with `tools/test-ui.sh`. `[fake]`
- [x] Zero build warnings, SwiftLint clean (no new warnings), and `swift test` and `xcodebuild test` pass. `[fake]`

#### F. Android (port, same behavior)

- [x] `:core`: the same model fields and `TrackMenus` with the same fixture-driven JVM tests. `[fake]`
- [ ] Now Playing (`Media.kt`, `media/NowPlaying.kt`): the same badge, menus (Material 3 `DropdownMenu`, with TalkBack names) and Fill switch. The playback notification (ADR-014) shows a page video's title and position and its play/pause works. `[phone]`
- [ ] A Compose UI test `TrackMenusUiTest` against the fake hub with `tools/fake-page-video.py`, run as described in CLAUDE.md "Android tests on a real phone", with the same steps as the iOS test. `[phone]`
- [x] ktlint, Android Lint and `./gradlew test` are clean. `[fake]`

#### G. Web client (E15)

- [x] `web/app/core/`: the parser fields and a pure `trackMenus(playback)` with the same rules, with Deno tests on the fixtures. `[fake]`
- [x] The Now Playing panel shows the same badge, menus (a `<dialog>` or a popover list with radio semantics) and Fill switch. `deno task check` and `deno task test` pass, and the first load stays at or under 150 KB compressed. `[fake]`
- [x] Playwright (WebKit and Chromium) against the fake hub with `tools/fake-page-video.py`: the menus show, picking a subtitle updates the checkmark, and with the fake stopped the menus go away within 2 s. `[fake]`

#### H. Docs (same commit as the code)

- [x] `api-protocol.md`: the playback fields, ops and errors above, plus §6 "Page bridge (local only)".
- [x] `architecture.md`:
  - §2.1 the extension and the page host
  - §3.1 `PageBridge` next to the backends
  - §3.3 the manifests' paths
  - a new §5.6 "Page video"
  - §8 why the bridge is local-only and what a page can and cannot do
- [ ] `decisions.md`: ADR-023 completed from part A, with its status set to Accepted.
- [x] `testing.md`:
  - §5.2 the page-video checks
  - §6 the part I numbers
- [x] `user-guide.md`:
  - which pages work (any page with a normal video for play, pause, seek, speed and subtitles; the listed players for audio and quality)
  - Fill screen and F11
  - that Play now in mpv is still the smoothest picture
  - how to load the extension once, if part A chose that

#### I. End-to-end, device and manual checks

- [x] Test page `tools/page-video/`:
  - a top page on `127.0.0.1:8781` with an iframe from `localhost:8782` (a different origin)
  - a `<video>` with two committed WebVTT files
  - a small fake custom player (`fake-player.js`) with a DOM menu for audio and quality, matched by the `pitv-test` adapter
  - the clip is generated by the test with `ffmpeg -f lavfi testsrc2` plus `sine` and is not committed
  - `tools/page-video/serve.sh` serves both ports on 127.0.0.1 only and stops on Ctrl-C
- [x] Playwright (Chromium, `hub/tests/page_video/`, skipped without `PITV_PAGE_VIDEO=1`): it loads the unpacked extension in a persistent context with its own temporary user-data dir. Part A found that Brave reads native-messaging manifests only from its *default* config directory, even with a custom `--user-data-dir`. So the test puts `tv.pitv.page.json` into the default directory of a process whose `XDG_CONFIG_HOME` points at a temporary directory (on the Mac, first check where Playwright's Chromium looks), never into the owner's real browser profile. If Chromium does not read it there, the test fails with a clear message. Against the fake hub it asserts:
  - `player: page` and two subtitles plus the fake player's menus
  - `select_track` turns the chosen track on in the page
  - `fill: true` makes the iframe cover the viewport
  - a video in a second, hidden tab is not picked

  `[fake]`
- [x] On the Pi, `[device]`, driven from the Mac:
  - serve the test page, then `pitvctl play --mode browser http://127.0.0.1:8781/` and start the video with `pitvctl key enter` (or a trackpad click)
  - `pitvctl status --json` shows `player: page`
  - `tools/wsclient.py` `select_track` and `fill` change what `tools/tv-screenshot.sh` shows (look at the PNG)
  - Home pauses it, and Play now with a YouTube link pauses the page video and plays in mpv
- [ ] The example film page in Brave on the Pi, `[manual]` with the owner:
  - Player B: subtitles, voice-over and quality switch from the iPhone, the Android phone and the web client
  - the other two players: whatever part A found switchable
  - Fill screen plus F11 gives a full-screen picture
  - take a screenshot, look at it, then delete it (it shows the owner's browsing)
- [ ] Cost against the part A numbers: the hub idle with Brave open and a page video paused stays within NFR-PERF-05 (`tools/perf/idle.py`, 10 minutes), and the extension adds no more than 1 percentage point of one core to Brave while the example film plays. Record both in `testing.md` §6. `[device]`
- [ ] E17: a new test in both suites (`testNN_PageVideoTrackMenus` / `tNN_pageVideoTrackMenus`), using the test page on the Pi: it asserts `player: page` within 10 s, picks a subtitle through the app's client layer and checks it with `pitvctl page status --json`. `tools/test-e2e.sh --guided` gains the step `page-video-menus`. `[phone]`

**Out of scope.** DRM players and the Chromium DRM tiles (FR-WEB-03): the extension is loaded only in Brave. Videos inside closed shadow roots (`play` events don't leave them; part A records whether any listed player uses one). Moving a page video into mpv by grabbing its stream (the streams seen are token-bound MSE; FR-PLAY-03 stays as it is). Choosing between several videos on one page from the phone. Chapters. Adapters for sites the owner has not named.

### E13-S12 — YouTube app in Now Playing: title, seek, next/previous, subtitles on/off and speed steps from the phone

Platform status: iOS ☐ · Android ☐
Browser status: iOS Safari ☐ · Android Chrome ☐

**Requirements:** FR-PLAY-19 (new), FR-PLAY-07, FR-PLAY-08, FR-APP-12, FR-SEC-06, NFR-PERF-05, NFR-PRIV-01. **Decisions:** ADR-024 (proposed; part A completes it), ADR-022. **Depends on:** E13-S10 (the app, `MediaSessionBackend`), E13-S11 (`player` in `state.playback`), E10-S11 (scrubbing), E10-S13 (lock screen), E15-S04+ (web Now Playing).

**Story.** As the owner, when a video plays in the YouTube app on the TV, I want the phone to show it and control it, so that I don't have to steer YouTube's own seek bar with the D-pad.

**Today.** Only `toggle` reaches the app (as the media key). With no mpv running, every other `playback` op except `stop` answers "Nothing is playing", and Now Playing is idle.

**Design in short (ADR-024).**
- The app's **MPRIS session** gives title, channel, artwork, position and length, and takes play, pause, seek, next and previous.
- VacuumTube's **keyboard shortcuts** do what MPRIS does not: `C` subtitles on/off, `A`/`D` speed −/+ 0.25 (0.25 to 2), `P` between normal and the last other speed. The hub cannot read their result, so the phone shows buttons, never a state.
- The D-pad stays the main surface, because YouTube needs it for browsing. The player is a strip next to it.

#### Protocol (one commit: `api-protocol.md`, fixtures, pydantic, `PiTVKit`, `:core`, `web/app/core/`; optional fields, `api` is not bumped)

- `player` gains the value `"app"`: the video of the app in front that has a media session. `item` is `{"id": "app", "url": "", "title", "thumbnail", "source": "app"}`, `queue` is `[]`, `tracks`, `page` and `subtitle_style` are null. If a client's parser needs a URL there, part B decides what to send and documents it.
- New optional field `app_player`, only with `player: "app"`: `{"app": "<apps.yaml id>", "artist": "<channel>" | null, "controls": ["seek", "next", "previous", "subtitles", "speed_step"]}`. Clients show only the listed controls and ignore unknown names.
- `speed` stays 1.0 and means "unknown" for this player. Clients hide the speed value and the presets.
- New ops: `previous`, and `speed_step` with value `"down"`, `"up"` or `"toggle"`. With mpv or a page video both answer `not_implemented` in this story.
- Ops with `player: "app"`: `toggle`, `play`, `pause`, `seek`, `seek_to`, `scrub`, `next`, `previous`, `subtitles`, `speed_step`. `stop` pauses and never closes the app. `speed`, `audio_track`, `select_track`, `subtitle_style` and `fill` answer `not_implemented`. When the session has gone away: `unavailable` with `details.reason` `gone`.
- Fixtures: `evt_playback_app.json`, `evt_playback_app_minimal.json` (no artwork, no length, `controls: []`), `evt_playback_app_unknown_control.json`, `cmd_playback_previous.json`, `cmd_playback_speed_step.json`.

#### A. Spike first (on the Pi, with the owner's OK, when nobody is watching; findings complete ADR-024)

- [x] `Seek`, `SetPosition`, `Next`, `Previous` and `Play` on the VacuumTube session: does the picture follow, how fast, and does YouTube's own bar agree? What do Next and Previous do for a single video, a playlist and the first video? `[device]` *(2026-12-28: not run; a video was playing. Only the end of a video was watched, see item 2.)* *(2026-12-30: `SetPosition` works and the bar agrees; `Seek` only pauses; `Next` works, `Previous` did not leave the video; position and length are shifted after an in-app change of video. A playlist was not tried. ADR-024.)*
- [ ] What the session reports on YouTube's home screen, after Back out of a video, during an ad, on a live stream and on a Short. This decides when `player: "app"` ends. `[device]` *(2026-12-30: home and error screens report `Stopped`, Back reaches them; end of video and next show "YouTube on TV" in between; a live stream reports 50400 s. No ad and no Short came up.)*
- [x] `C`, `A`, `D` and `P` through the hub's virtual keyboard, during playback and with the player's controls shown. VacuumTube starts by assuming that subtitles are off, so check whether the first `C` does nothing when the account has them on. Check that the keys do no harm on the search screen (the hub must not send them when no video is open). `[device]` *(2026-12-30: all work; with subtitles on at app start the first `C` does nothing; with no video open the hub refuses, so no key is sent. The search screen itself was not tried.)*
- [x] Does `Rate` follow a speed change? If not, position must be read again rather than extrapolated at 1×. `[device]` *(2026-12-30: yes, and the hub reports it as `speed`)*
- [x] The cheapest way to follow the session: `busctl` reads at 1 Hz against one long-lived `busctl --user monitor` or `PropertiesChanged` match. Record the hub's CPU for each. `[device]` *(2026-12-28, ADR-024: the CPU of the reading process, measured outside the hub: `busctl` at 1 Hz 0.97 % of a core, `busctl monitor` 0.00 % but no position, one `dbus-fast` connection 0.06 %. The hub uses `dbus-fast`.)*

#### B. Hub

- [x] `MediaSessionBackend` gains a read of metadata, position and capabilities, and `play`, `seek`, `set_position`, `next`, `previous`. `busctl` gets argv lists with timeouts and only bus names with the MPRIS prefix. `FakeMedia` does the same, with a clock-driven position. `[fake]`
- [x] `apps.yaml` entries that have `url_args` get an optional `player_keys` map with the names `subtitles`, `speed_down`, `speed_up` and `speed_toggle`, each a single key validated at load. The `youtube` default is `c`, `a`, `d`, `p`. Leaving a name out removes its control. The network never sends a key name for these. `[fake]`
- [x] Which player is active: `app` while a link-opening app is in front and its session has a video (rule from part A), else the page or mpv as today. An mpv video paused behind the app comes back when mpv is in front. `[fake]` *(a video is a session that is not `Stopped` and has a title and artwork; the rest of part A may change the rule)*
- [x] All ops above work, `scrub` through a new target next to `PageTarget` with a seek at most every 250 ms. Shortcut keys go out only while the app is in front and has a video. `[fake]`
- [x] One player at a time stays true (ADR-022 decision 5): the E13-S10 tests pass unchanged. `[fake]`
- [ ] The session is followed only while a client is connected and the app is in front. The hub stays within NFR-PERF-05 with the app paused in front for 10 minutes; recorded in `testing.md` §6. `[device]` *(2026-12-30: following is as described; the budget is not met: 1.23 % with the story, 1.17 % with the build before it, target under 1 %. Not ticked; known-bugs.md KB-P1, testing.md §6)*
- [x] The log never has a video title or address. `[fake]`

#### C. iOS, then Android (same behavior)

- [x] In all layouts, the YouTube app in front keeps the D-pad as the main surface and shows a strip with title, seek bar, −10 s, play/pause, +10 s, next, subtitles and speed −/+. The D-pad does not move when a video starts. `[fake]` *(iOS and Android UI tests, layouts A to D; the classic layout has the same strip, not tested)*
- [x] The full player shows artwork, title, channel, previous, and an "In YouTube" badge. It has no queue, speed value, track menus or Full screen switch. `[fake]`
- [x] Only the controls in `controls` are shown. An unknown one is ignored. `[fake]` *(the web client has a browser test; on the phones the model tests cover the list)*
- [x] The touch surface keeps sending D-pad swipes while the app is in front (`TouchRules.scrubs` stays false). Scrubbing is on the seek bar. `[fake]` *(the existing `TouchRules.scrubs` rule: mpv in front only)*
- [ ] The lock-screen card and the Android media notification show the video with progress, play/pause, ±10 s and volume. `[phone]`
- [ ] Labels for VoiceOver and TalkBack on every new button. `[phone]`

#### D. Web client

- [x] The same strip, player and rules. The first load stays ≤150 KB compressed. Deno tests use the fixtures, and Playwright checks the strip on WebKit and Chromium against the fake hub. `[fake]`

#### E. Verification and docs

- [x] On the Pi: open a YouTube link with `mode: app`, then `seek_to`, `seek`, `next`, `subtitles` and `speed_step` with `tools/wsclient.py`. Each one is seen in a TV screenshot or in the reported position. Then Home, and Play now with another link: only one player sounds. `[device]` *(2026-12-30, with `pitvctl` over the admin socket instead of `wsclient.py`: `seek_to`, `seek`, `scrub`, `next`, `subtitles`, `speed_step`, Home and Play now, each seen in a screenshot or in the position)*
- [ ] E17: a test in both suites (`testNN_YouTubeAppControls` / `tNN_youTubeAppControls`): open the clip in the app, seek to 120 s, and read a position within 5 s of it. `--guided` gains the step `youtube-app-controls`. `[phone]` *(written, `test06c_YouTubeAppControls` and `t09c_youTubeAppControls`, guided step `youtube-app-controls`; compiled, not run)*
- [ ] The owner uses it for an evening and says whether the strip is in the right place. `[manual]`
- [x] `api-protocol.md`, `architecture.md` (backend table, `apps.yaml` example), `testing.md`, `user-guide.md` (the app's controls, and that speed and subtitle state are only seen on the TV).

**Out of scope.** Menus for subtitles, audio and quality, and an exact speed (E13-S13). YouTube's "Up next" list. Likes and subscriptions. YouTube's Lounge API: it goes through Google (NFR-PRIV-01, ADR-024). Other apps with a media session.

### E13-S13 — Could: YouTube app menus: subtitles, audio, quality and exact speed (spike first, needs the owner's approval)

Platform status: iOS ☐ · Android ☐
Browser status: iOS Safari ☐ · Android Chrome ☐

**Requirements:** FR-PLAY-20 (new), FR-PLAY-13, FR-SEC-06, NFR-PRIV-01, NFR-PERF-05. **Decisions:** ADR-025 (proposed; the owner decides after part A), which would amend ADR-022 decision 6. **Depends on:** E13-S12.

**Story.** As the owner, I want the phone's Subtitles, Audio and Quality menus and the speed presets to work for a video in the YouTube app, as they do for a video in a web page.

**Design in short (ADR-025).** The hub starts VacuumTube with `--remote-debugging-pipe`: a private pair of file descriptors (3 and 4) between the hub and the app. Unlike `--remote-debugging-port`, no port is opened. Over the pipe the hub runs a fixed set of scripts from its own source, which call YouTube's player object in the page.

**What is known (2026-12-28).**
- Electron 45.7.0's source starts the pipe handler for that switch. The installed VacuumTube 2.1.1 is Electron 45.3.2 and its binary contains the switch. **Not tried** with VacuumTube.
- `youtube.com/tv` in headless Chromium on the Mac, with a VacuumTube-like user agent and no account, one video: the player object has methods for the quality list, audio tracks, options (subtitles), speed and seek. The quality list was filled, and `setPlaybackRate(1.5)` worked. The subtitle `tracklist` was empty although the current audio track listed a generated English track.
- **Not shown:** that quality, subtitles or audio can be set. After a seek and a quality change in the same step, the video read 0 s and no picture 6 s later. Two other videos never started.

#### A. Spike (on the Pi, with the owner's OK; nothing is kept in the default configuration)

- [ ] A throwaway script starts VacuumTube with the pipe on descriptors 3 and 4 and gets an answer to `Browser.getVersion`. `ss -ltnp` shows no DevTools port. `[device]`
- [ ] Which processes can reach the pipe: the descriptors are not inherited by the app's child processes, or it is recorded that they are. `[device]`
- [ ] A second launch with `--deeplink` still hands its link to the running app, and the pipe stays usable. `[device]`
- [ ] When the hub stops or restarts, what happens to the app? Electron has a handler for a closed pipe, so expect it to quit, and compare with today, when a deploy closes it too. `[device]`
- [ ] Each on its own, checked on the TV: seek, speed, quality (does `videoHeight` change?), subtitles on, off and by language, audio track on a video that has several. Record the calls that worked and where the lists come from. `[device]`
- [ ] The same with the owner's account signed in, and with VacuumTube's current release. `[device]`
- [ ] CPU and memory of the app and the hub with the pipe open, against E13-S10's numbers. `[device]`
- [ ] Findings go into ADR-025. **Stop here: the owner accepts or rejects ADR-025.** If it is rejected, or if neither subtitles nor quality can be set, the story is closed and E13-S12 stays as it is. `[manual]`

#### B. Build (only after the owner accepts ADR-025; details follow the spike)

- [ ] An app-page backend with a fake (ADR-011) owns the pipe. Its interface has operations and values only, never script text. Values are checked against the lists the app reported and passed as JSON arguments, never joined into a script. `[fake]`
- [ ] `state.playback` with `player: "app"` fills `tracks` (subtitles, audio, quality) and the real `speed`. `select_track`, `speed`, `subtitles` and `audio_track` work. `controls` gains `speed`, and `speed_step` goes when `speed` is there. Fixtures and all five parsers in the same commit. `[fake]`
- [ ] Without the pipe (an app started outside the hub, or a YouTube change that breaks a call) the E13-S12 controls stay, and the menu that cannot be read is hidden. Nothing is guessed. `[fake]`
- [ ] The existing menus of iOS, Android and the web client show the tracks. They stay open while the position updates. `[fake]`
- [ ] `pitvctl doctor` says whether the pipe is connected. The log never has a title, an address or page content. `[fake]`
- [ ] A Playwright test of the scripts against a saved fake player, and one opt-in check against the real `youtube.com/tv`, so a change at YouTube is found quickly. `[fake]`
- [ ] Subtitle language, quality and speed switch from the iPhone, the Android phone and the web client. `[phone]`
- [ ] `api-protocol.md`, `architecture.md`, `testing.md` and `user-guide.md`. ADR-022 decision 6 and its rule about debugging get a pointer to ADR-025.

**Out of scope.** Reading the owner's account, history or recommendations through the pipe. Changing VacuumTube's settings. A debugging port. Patching or forking VacuumTube.

### E13-S08 — Backlog (Won't v1): YouTube cast receiver

- Document only: yt-cast-receiver (Node) with an mpv-backed player would add the Pi to the YouTube app's Cast button. The project calls itself work-in-progress. Revisit after v1.

## Implementation notes

_(append here)_

- **2026-12-08 · installer steps (unverified, no device).** `pi/install.sh` gained `brave` (official apt repo with signed keyring in a deb822 `.sources` file, `brave-browser`, default browser via `xdg-settings`) and `streaming` (`steamlink` via apt). Moonlight is deliberately not auto-installed: its official script pipes to a root shell; the owner runs it once (see `docs/owner-todo.md`). Dry-run output checked, shellcheck clean. All `[device]`/`[manual]` criteria, the DRM spike, VacuumTube and web-tile flags remain open.

- **2026-12-08 · E13-S06 bug fix.** The default Local media tile (`mpv --fs ~/Videos`) passed `~/Videos` literally because app commands are argv lists with no shell; `AppService._argv` now expands a leading `~` in each argument (test added). The tile itself and its `[device]` check are unchanged: the box stays open.

- **2026-12-08 · E13-S03 research and installer step.** VacuumTube v2.1.1 (2026-11-17) publishes Linux arm64 assets (`VacuumTube-arm64.deb`, `.AppImage`, `.tar.gz`), so the "no arm64 build" fallback is not needed. New installer step `vacuumtube` downloads the .deb from the GitHub release API (HTTPS, no checksum published for the .deb) and installs it with apt; it is Electron, so only the on-demand tile uses it (not an always-on component). Unknown until the device run: the dpkg package name (assumed `vacuumtube`, also in the uninstall purge list), the window app_id (`VacuumTube` in the default apps.yaml is a guess), and D-pad behaviour. Dry run and shellcheck clean; boxes stay open.

- **2026-12-08 · E13-S07 (code, Could).** `pi/native-host/pitv-play-host.py` (Chrome/Brave native messaging: length-prefixed JSON, accepts only http(s) URLs, runs `pitvctl play <url>` as an argv list with a 15 s timeout; 3 tests including a shell-metacharacter URL), manifest template `tv.pitv.play.json.in` and a Manifest V3 extension (`extension/`: context menu "Play link/page on TV" and toolbar button). Not wired into the installer: an unpacked extension gets a random ID that must go into `allowed_origins`. To finish on the Pi: load `pi/native-host/extension` unpacked in Brave, note its ID, render the template with `HOST_PATH` and `EXTENSION_ID` into `~/.config/BraveSoftware/Brave-Browser/NativeMessagingHosts/tv.pitv.play.json`. `[device]` box stays open.

- **2026-12-08 · E13-S01 (real Pi, partial).** The installer's `brave` step had already installed `brave-browser`, `chromium`, `vacuumtube` and `steamlink`. The Browser tile (`pitvctl launch browser`) opens Brave and the window's `app_id` is **`brave-browser`**. Found: Brave asked to unlock the GNOME keyring ("Default Keyring is locked") on first start, which would block a TV session; the default browser commands now add `--password-store=basic` and `--ozone-platform=wayland` (verified: no prompt, process runs with those flags). Typing and Unicode input work (see E05). Brave restores its previous tabs and can autoplay audio from a restored YouTube tab. Apps the hub starts are children of the hub: a hub restart (deploy) closes them. Not verified: default-handler setup via `xdg-settings`, persistent-profile behaviour across restarts, full-screen launch flags, scrolling. No boxes ticked.

- **2026-12-08 · E13-S03 VacuumTube (real Pi).** The `.deb` was installed by the installer. The YouTube tile launches it; the window `app_id` is **`rocks.shy.VacuumTube`** (not `VacuumTube`, so the hub showed it as "unknown"; fixed in the default apps and `architecture.md`). It opens floating, so a labwc window rule makes it full-screen (same marker block as UxPlay). Verified: full-screen YouTube TV sign-in screen (QR code and activation code), foreground reported as `youtube`. Not done: signing in, D-pad navigation inside the app, playing video and its CPU/decoding cost, the Back-key behaviour.

- **2026-12-08 · launcher supervision (E06-S04).** Killing `flex-launcher` makes the hub respawn it within about 1 s; after the Pi's restart earlier today the hub, overlay and launcher were all running again without intervention.

- **2026-12-08 · E13-S04 Steam Link (real Pi, partial).** `steamlink` (1.0.16, with armhf multiarch) is installed and the tile starts `~/.local/share/SteamLink/steamlink.sh`. The first run opens a terminal titled "Updating udev rules" and asks for the **sudo password** to copy its controller rules into place; I cancelled it (not typing passwords). Owner: run `steamlink` once from a terminal on the Pi and enter the password; after that the tile should open the app. Not verified: the app window `app_id`, discovery of a PC, remote keys and a gamepad inside Steam Link, exit returning to the launcher.

- **2026-12-08 · E13-S02 DRM (real Pi, partial).** Widevine availability probed with a local EME test page: Pi OS Chromium has Widevine L3 (`SW_SECURE_CRYPTO`/`SW_SECURE_DECODE` yes); Brave has none. Recorded in ADR-009; the default Netflix tile already uses Chromium. Boxes stay open until a real service stream is tried with the owner's account. Side effect: closing Brave with `pkill` makes it show "didn't shut down correctly / quit unexpectedly" prompts on the next start (a TV user would see them after a crash).

- **2026-12-18 · E13-S01 verified on the real Pi.** `xdg-settings get default-web-browser`, `xdg-mime query default x-scheme-handler/https` and `text/html` all answer `brave-browser.desktop` (Brave 159.1.101.63). `pitvctl launch browser` opened Brave in about 8 s, `wlrctl` lists it as app_id `brave-browser` (a native Wayland client, not XWayland), the hub reported `foreground: brave`, and Brave restored the tabs of its previous session, so the persistent profile (logins, extensions) is in use. Typing into Brave works since the Shift-tap fix (E05, commit 42f2b73). Closed it again afterwards (`wlrctl toplevel close`). Left open: the launch-flags decision and the full-screen/F11/Back behaviour (`[manual]`), which need eyes on the TV; the screenshot was deleted because it showed a restored browsing tab.

- **2026-12-18 · E13-S09 spike, read-only part (no install, no sudo).** On the Pi (Debian 13 trixie): `retroarch` 1.20.0 is in the Debian repository (not installed) and so are about a dozen `libretro-*` core packages (gambatte, desmume, bsnes-mercury and others; `apt-cache search libretro`), plus `libretro-core-info`. ES-DE has an official **arm64 Linux AppImage since v3.4.1** (2026-04-10, "initial AArch64 support", its AppImage build script; the Raspberry Pi specific code was removed, so the generic arm64 build is the one to use); there is no Debian package for it (`apt-cache policy emulationstation` finds nothing). Not found in the sources I could reach: whether it starts full-screen on Wayland without XWayland, and the exact asset name and checksum (get them from the official release page when installing, and pin the SHA-256 in the installer step the way the Flex Launcher step does). **Left for the owner:** installing needs `sudo apt install retroarch libretro-*`, the AppImage download, and the Wayland/gamepad/performance checks with a real gamepad and games (`[manual]`); the opt-in `retro-games` installer step and tile are best written once the spike confirms it starts on labwc, so they are not built yet (the story is a Could).
- **Moonlight (E13-S05) stays a decision for the owner:** the official installer pipes a script into a root shell, so it is not in the installer; run it once yourself when you want Moonlight (steps in `owner-todo.md`).

- **2026-12-18 · E13-S09 opt-in installer step (built, tested offline, not run on the Pi).** `pi/install.sh` now has opt-in steps (`OPTIN_STEPS`): a plain run and `--only <other step>` skip them, `--only retro-games` runs it, `--list` and `--help` name it, 5 new sandbox tests (27 pass, shellcheck clean). `retro-games` installs `retroarch`, `libretro-core-info` and the libretro cores that exist in Debian Trixie (gambatte, mgba, snes9x, nestopia, genesisplusgx, bsnes-mercury-balanced; there is no PlayStation core in Debian, so PS1 needs another source), and the ES-DE arm64 AppImage into `~/.local/opt/es-de/` only when you pass `PITV_ESDE_URL` and `PITV_ESDE_SHA256` (checked before install; the URL and checksum come from the release page rather than being guessed). The tile is a commented snippet, `pi/config/apps.retro-games.example.yaml`, to append to `apps.yaml` once ES-DE is known to start on labwc (its window app_id is unrecorded). The rest of the story (Wayland start, key bindings, gamepad, speed, idle budget) is the device spike and `[manual]` checks in `owner-todo.md`.

- **2026-12-18 · read-only device check of S03, S06 and S07 (the TV was in use, so nothing was launched).** VacuumTube is installed (S03: the tile launch itself was verified on 2026-12-08). `~/Videos` exists (S06's tile opens it; no files were checked). S07: the native host script, its manifest template and the extension folder are on the Pi, but Brave's `NativeMessagingHosts` folder has no `tv.pitv.play.json`, so "Play on TV player" from Brave is not installed yet: it needs the manifest rendered into that folder and the extension loaded in Brave (`brave://extensions`, developer mode), which is a browser step for the owner. The on-TV launches of the YouTube and Local media tiles stay with the owner's other TV checks.

- **2026-12-18 · E13-S07 manifest installed on the Pi (owner approved) and E14-S04 dry-run.** `~/.config/BraveSoftware/Brave-Browser/NativeMessagingHosts/tv.pitv.play.json` now points at `~/pitv/pi/native-host/pitv-play-host.py` and allows only the extension id `jjnnieedbmpnbjpceiehjeennhpgncom`, which is the id Chromium derives from the unpacked extension folder `/home/owel/pitv/pi/native-host/extension` (sha-256 of the path, first 32 hex digits mapped to a-p; it must be checked against `brave://extensions` after loading, and the manifest corrected if it differs). To finish: in Brave on the Pi, `brave://extensions` → Developer mode → Load unpacked → that folder. `pi/uninstall.sh --dry-run` on the Pi lists the units, labwc block, udev rule, modules-load, Avahi service and Brave source and would ask before deleting the config and state; it removed nothing (E14-S04 still needs the real run plus reboot).

- **2026-12-20 · E13-S10 specified (docs only, no code).** The owner asked for YouTube links to open in the YouTube TV app, with that choice listed first in the share sheet for YouTube links. ADR-002 amended and ADR-022 added. Requirements: FR-PLAY-17 added and FR-SHARE-03 amended. CLAUDE.md hard constraint 2 now names the exception. The story was written from VacuumTube's README and `src/index.js` (`--deeplink`, single-instance forwarding), not tried on the Pi. Its spike part comes first and may change the default `open_urls`, the flags and how the app's sound is stopped.

- **2026-12-20 · E13-S10 built and checked on the Pi.** ADR-002 amended, ADR-022 written (spike findings and measurements at its end), FR-PLAY-17 added. What was built: `mode: app` and `GET /api/v1/play/options` (hub, `api-protocol.md`, six fixtures); `open_urls`/`url_args` in `apps.yaml` with validation; `MediaSessionBackend` (MPRIS over `busctl`, fake included); one-player rules (play now, resume and Home pause the app; the phone's toggle goes to the app when it is in front); `pitvctl play --mode app`; a doctor hint; share choices on iOS (`PiTVKit` `ShareChoices`, share sheet, settings, Siri intent), Android (`:core` `ShareChoices`, `ShareActivity`, settings) and the web client (`links.js`, send panel, settings); `tools/perf/app_playback.py`; E17 tests (Android `t09b`, iPhone `test06b`), a witness `/v1/pi/media` endpoint and two guided steps. Tests: hub 805 passed (68 new), `swift test` 80, Android `:core` 10 new plus the fixture test, Deno 181, Playwright 62 on WebKit and Chromium, both contract scripts, the share dialog's four Compose tests on the emulator, the Android E2E on the emulator against the real Pi.
  - **Surprises.** (1) The hub's `DISPLAY=:0` made VacuumTube start as a windowed X11-style window about half the time, and VacuumTube remembers its own full-screen setting, which raced with the labwc `ToggleFullscreen` rule from E13-S03: the YouTube tile had the same bug. Now `command` has `--ozone-platform=wayland --fullscreen` and the rule is gone from `pi/labwc/rc-pitv.xml.block` (the `session` installer step was run on the Pi; no sudo). Regression test: `test_the_default_youtube_entry_starts_full_screen_by_flag_and_labwc_has_no_toggle_rule`. (2) The process backend ignores a `spawn` whose name already runs, so a link for a running app uses a second process name (`app:youtube:link:<hex>`). (3) PipeWire's stream state does not show "paused"; MPRIS does. (4) A playlist link keeps its `list` in app mode (`whole_playlist`), unlike mpv's `video_only`.
  - **Measured** (`testing.md` §6): cold start p50 2.67 s, warm 1.36 s; playback at the 720p60 YouTube picked drops 2.3 to 3.7 % of frames and uses about one core and 490 to 557 MB. Targets for the drops are not met: needs the owner's acceptance; Play now stays the smooth option.
  - **Not done / follow-ups.** `[phone]` checks (share sheet order on the iPhone and an Android phone, web client on Safari and Chrome, iPhone `test06b_…`, the guided steps); the DIAL cast check; the sign-in across a hub restart `[manual]`; forcing 1080p in the app; the existing iOS UI tests (`tools/test-ui.sh`) pass, but none drives the new share sheet (XCUITest cannot drive a share extension). The Android UI test passed on the emulator only (CLAUDE.md asks for a phone run). VacuumTube is not updated by the installer.

- **2026-12-21 · E13-S10 fix: the share dialog waited too short for the hub's list.** The owner's Android phone showed only the classic three buttons. Two causes: the installed build was the one from 2026-12-19 (the new build had never been put on the phone), and, after installing it, the call to `play/options` took **750 to 950 ms** over Wi-Fi from the phone, just over the 700 ms budget, so it always fell back (iOS answers faster and worked). The wait is now **2 s** on iOS, Android and the web client (placeholder kept; the fallback still applies after that). `ShareService.options` has an `onFailure` callback and `ShareActivity` logs the reason under `pitv-share` (no token or link). Verified on the phone: "Open in YouTube" first for `youtu.be/…`. Not yet known: why the call takes that long (name lookup of the hub's address, or Wi-Fi power saving); worth a look if 2 s is ever too short.

- **2026-12-21 · E13-S10 fix: red "Config errors detected" banner over the TV.** The labwc comment added in the E13-S10 block of `rc.xml` quoted the flag `--fullscreen`. A double hyphen is not allowed inside an XML comment, so labwc rejected the whole `rc.xml` ("Double hyphen within comment", `~/.xsession-errors`) and `labnag` drew a red bar over video and apps. Fixed in `pi/labwc/rc-pitv.xml.block` (the comment now says "its fullscreen flag"); `pi/tests/run.sh` parses the block as XML and fails without the fix. Applied on the Pi with `pi/install.sh --only session` (SIGHUP reload, no restart): the bar is gone and `~/.xsession-errors` shows no parse error after the reload. The three `<snapping>`/`<windowSwitcher>` "deprecated" lines that remain come from Raspberry Pi OS's own default config, not from the Pi TV block. Lesson: never write `--` in a comment inside `pi/labwc/*.block`.

- **2026-12-21 · E13-S11 specified (docs only, no code).** The owner asked for the phone to control videos in web pages' own players, with subtitle, audio-track and quality menus when the player has them. The example film page was looked at on the Mac in the built-in browser (its name and hosts are in the git-ignored `tmp/page-video/example-site.md`, because the repository is public): three third-party players in cross-origin iframes. Two of them need a token from the page and could not be opened alone. The third (player-venom on dash.js) has 5 WebVTT `<track>`s that switch through `textTracks`, while voice-over and quality exist only in its own DOM menu (Brave and Chromium have no `audioTracks`). ADR-023 is proposed, FR-PLAY-18 added and FR-PLAY-13 amended (menus, also for mpv). Nothing was tried on the Pi. Part A of the story (the spike) comes first and may change the install route, the autoplay flag and the adapters.

- **2026-12-21 · E13-S11 part A (spike) run; parts B to I not started.** The story is large (hub, three client implementations, extension, host, installer, test page), and its own text says the spike comes first and may change the rest, so only part A was done. Full findings are in ADR-023.
  - *Install route:* Brave 159 accepts `--load-extension`, so the installer will add it (part D changed). The extension id comes from the path.
  - *Native-messaging manifests:* Brave reads them only from its default config directory, even with `--user-data-dir`. Part I's Playwright test was changed (temporary `XDG_CONFIG_HOME`).
  - *Browser rules:* with no user gesture, audible `play()` and full-screen are refused; `textTracks` and synthetic menu clicks work. After a real click, `play()` works for the frame (or for the top page with `allow="autoplay"`), full-screen only for about 5 s. Fill plus F11 stays. The autoplay flag works but is not recommended (owner decision in `owner-todo.md`).
  - *MPRIS:* Brave exposes a video in a cross-origin iframe with status, position, title (the top document's), length, `Pause`, `Play`, `Seek` and `SetPosition`. A fallback, not used.
  - *Cost:* the extension adds about 0.5 percentage points of one core to Brave on a 1080p30 clip (noise level).
  - *Transport:* the host exits at once when Brave quits; after a hub restart it reconnected 4 s after losing the hub with the worker's port untouched; the hub's 15 s silence timeout must not apply to the bridge route (part B changed).
  - *Example site:* Player B was probed in Chromium on the Mac (adapter rules for subtitles, voice-over and quality are in ADR-023). Players A and C and the ad iframe are behind a Cloudflare check that blocks automated browsers; it was not bypassed. Owner steps are in part A. ADR-023 stays *Proposed* until they are recorded.
  - *Surprises:* the 16 KB page size of the Pi 5 kernel made the first RSS numbers four times too small. `pkill -f` over SSH matches the SSH shell's own command line; use a bracketed pattern (`[b]rave`).
  - *Left on the Pi:* a spike manifest `tv.pitv.spike.json` in Brave's `NativeMessagingHosts` directory, `~/pitv/tmp/spike/`, the temporary Brave profile in `/tmp/pitv-spike-brave` and two local test web servers; all removed at the end of the run (see the next line).
  - *Cleanup done after the 2-hour run:* spike Brave closed, test servers stopped, the temporary profile and the spike manifest in Brave's `NativeMessagingHosts` removed (files created by this spike only). The scripts stay in `~/pitv/tmp/spike/` (the deploy script does not delete `tmp/`).

- **2026-12-22 · E13-S11 parts B to I built (hub, extension, installer, iOS, Android, web).** Awaiting the owner's checks.
  - **What changed.** Hub: `services/page_bridge.py`, `api/bridge.py`, `services/page_player.py`, one `state.playback` for two players, `playback` ops `select_track` and `fill`, the same menus for mpv, `pitvctl page status|dump`. Extension 0.2.0 with `adapters.js` (`venom`, `pitv-test`) and the host `pitv-page-host.py`; installer step `brave-extension`. All three clients: "In browser" badge, Subtitles/Audio/Quality menus, Fill screen. Test page `tools/page-video/`, `tools/fake-page-video.py`, tests (`hub/tests/page_video/`, both contract scripts, XCUITest, `TrackMenusUiTest`, E17 `test11b_PageVideoTrackMenus` / `t14b_pageVideoTrackMenus`, guided step `page-video-menus`).
  - **Different from the story.** (1) The Pi has no generated Brave command: the installer writes `~/.config/pitv/browser-extension` and the hub adds `--load-extension` when it starts Brave, so a Brave opened from the desktop menu has no extension. (2) The adapters are tested against a saved page structure in a real Chromium (`test_adapters.py`), not in Deno, which has no DOM. (3) The device check used `pitvctl playback …` (the same WebSocket commands as `wsclient.py`) and a `wlrctl` click to start the video.
  - **Checked on the Pi** (test page, sound muted): the installer step; the extension connects; `player: page` with the menus; subtitles, audio and quality switch; Fill plus F11 is full-screen with the Polish subtitles on the picture; the overlay says "Subtitles off"; Home pauses the page video; *Play now* with a YouTube link pauses it and plays in mpv; stop returns to it. Screenshots looked at, kept in `tmp/`.
  - **Bugs found and fixed, each with a test that failed first.** (1) Found on the Pi: after `stop`, the hub said "playing" for ever with no mpv process. mpv quit with the new track-list request unread, Linux reset the socket, the reader's error stopped the exit watcher. (2) The same change could have frozen every update: a track list with many subtitle URLs is longer than asyncio's 64 KiB line limit. (3) Seen on the Pi: the adapter's second click reopened a menu that the player had closed itself, leaving it over the video. (4) A binary frame on the bridge raised `KeyError`.
  - **Open (owner).** The three real players inside the example page (part A, first box), the `[phone]` boxes, the film-page `[manual]` checks and the extension's cost while that film plays. "Play on TV" from the context menu has a unit test but was not clicked in Brave with extension 0.2.0. Brave on the Pi keeps a hand-loaded copy of the old extension if one was loaded: remove it in `brave://extensions`.
  - **Follow-up.** `pitvctl status --json` reports mpv 0.40.0 under `versions` while doctor shows the 0.42.0 the hub uses: check which binary the status reads.

- **2026-12-22 · E13-S11 fix: a tap on a subtitle, audio or quality entry could be lost on iOS.** `testPageVideoHasSubtitleAudioAndQualityMenus` failed with the menu still open and the old entry ticked. The menus were redrawn on every position update (once a second while playing); each is now its own view that is equal while its entries are (`Tracks.swift`). Without the change the failure came back in 1 of 4 runs that reached the menu, with it 0 of 5 (fresh `fake-page-video.py` per run: its choices persist, so a second run against the same one fails at the start check). The test catches it only sometimes. Android was not seen to do this, and the web client already redrew only on a change.

- **2026-12-23 · E13-S11 end-to-end on the Android emulator against the Pi: passed** (`t14b_pageVideoTrackMenus`; the TV showed the Polish subtitles and the label). The first run failed and found a hub bug: a shared or opened address had its query re-encoded even with nothing to remove, so `?autoplay` reached the browser as `?autoplay=` and `%20` as `+`. Now only tracking parameters are taken out and the rest is untouched (`test_only_tracking_parameters_leave_an_address`, fails without the fix). The runner's cleanup also closes the test tab when its video never played. Follow-up, not changed: the same normalization drops the `#…` part of an address. The `[phone]` box stays open.

- **2026-12-23 · E13-S11: owner feedback on the three players.**
  - *Player 1* (the default tab): added the `playlist-bar` adapter for season, episode, voice-over and "next". Its structure was read on the Pi with `pitvctl page dump`, which now also lists the video frame's structure. Recognised on the real page; the menus on a playing film are not checked, and its subtitle and quality menus are not read (`owner-todo.md`).
  - *Player 2:* season and episode were listed as audio tracks; each has its own menu now (protocol: `tracks.season`, `tracks.episode`).
  - *Players 1 and 2:* new subtitle settings (size, height, delay, background, yellow), for both this and mpv (`playback` op `subtitle_style`, `state.playback.subtitle_style`).
  - *Player 3:* ignored at the owner's request.
  - "Fill screen" became "Full screen" and now also puts the browser window in full screen.
  - Found on the way, with tests: the hub sent the old subtitle look back to a page that had just taken the new one; the native host never reconnected after a hub restart.
  - Checked on the Pi with the test page: extension 0.3.x, subtitles at 200 %, yellow and raised, Full screen on and off, close. Screenshots looked at.

- **2026-12-28 · E13-S12 and E13-S13 specified (docs only, no code).** The owner asked for more convenient controls for a video in the YouTube app. S12 uses the app's MPRIS session and its own shortcuts (ADR-024, FR-PLAY-19). S13 is the menus over a private DevTools pipe (ADR-025, FR-PLAY-20): spike first, then the owner decides. The research was read-only on the Pi, because a video was open; no seek or shortcut was sent to the app. What was and was not shown is in both stories.

- **2026-12-28 · E13-S12 built with fakes; the on-device part is open.** A video was playing on the Pi the whole time, so nothing was sent to the app and nothing was deployed (a deploy closes the app). Built: `MediaSessionBackend` reads and commands, `services/app_player.py`, `player: "app"`, `app_player`, ops `previous` and `speed_step`, `player_keys`, `GET /api/v1/artwork/{id}`; the strip and full player on iOS (`AppPlayer.swift`), Android (`AppPlayer.kt`) and the web client (`ui/app-player.js`). Choices not in the story: (1) `dbus-fast` for the 1 Hz read (ADR-024 findings); (2) `item.thumbnail` is a path on the hub, fetched with the token, because the app's artwork is a file on the Pi; (3) `item.url` is `""`; (4) a video needs artwork and the last one is held for 4 s (seen on the Pi); (5) the strip's place is kept while the app with id `youtube` is in front, with or without a video. The full player has no middle button for `speed_step` `toggle` (the story lists only −/+). Tests: hub 922, `swift test` 91, iOS UI tests (two new), Android unit tests and the emulator run (37, 3 older skips), Deno 189, Playwright 70. The Android emulator cannot capture bottom sheets, so the full player was looked at in the "Player" view. Follow-ups: run part A with the owner's OK; then deploy, the `[device]` boxes and E17.

- **2026-12-30 · E13-S12 run on the Pi (spike, deploy, checks).** The owner said the Pi was free. Full findings are in ADR-024. Three things would have been wrong on the phone and are fixed, each with a test that fails without the fix: (1) −10/+10 used the session's `Seek`, which only pauses the video; (2) after next or autoplay the position and length are shifted, and a seek by them jumps elsewhere, so they are now offered only when they can be trusted (seen from the start, or opened by the hub); (3) a live stream looked like a 14-hour video whose seek went astray, so it is now live with no seek. Also: `speed` is the session's rate, and the three apps show LIVE in the strip. Not tried: an ad, a Short, a playlist, the search screen. `Previous` did not change the video. The `[phone]` boxes, the lock screen and the E17 tests are open: they need the new apps on the phones. A follow-up that would remove the shifted-time limit is E13-S13's DevTools pipe (it can ask YouTube's player for the time), if the owner approves ADR-025.
- **2026-12-30 · E13-S12 end of the Pi run.** Also fixed: a phone that connected could be sent an old state ("playing" after a pause made while no phone was connected), because nothing follows the session without a client; `refresh_live_state` now reads it (test added). Checked on the final build: the artwork answers 200 with a token and 401 without. NFR-PERF-05 is missed with the app open, before and after this story (KB-P1), so that box stays open. The videos played for the tests are in the YouTube account's watch history.

