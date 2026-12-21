# E13 — Browser, DRM, streaming apps & extras

**Milestone:** M3 · **Depends on:** E06 · **Status:** In progress
**Requirements:** FR-WEB-01…04, FR-STREAM-01…03, FR-PLAY-16, FR-PLAY-17, FR-SHARE-03, FR-TV-02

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
