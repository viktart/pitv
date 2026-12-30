# Pi TV — Architecture Decision Records

Status values: **Accepted** · **Pending spike** (to be confirmed or changed by the named spike story) · **Superseded**.

When a spike finishes, record its findings under the ADR (date, setup, measurements, outcome) and update its status. Add new ADRs at the end; don't renumber.

---

## ADR-001 — Stay on Raspberry Pi OS's default labwc Wayland session

**Status:** Accepted

**Context.** Several tools (KDE Connect remote input, Flex Launcher's author's recommendation, older VNC servers) prefer X11. Plasma Bigscreen would replace the desktop entirely. The owner wants the stock Pi OS desktop to stay as it is.

**Decision.** Everything must work in the default labwc Wayland session. No component may require X11, another compositor or another desktop environment.

**Consequences.**

- Remote input uses kernel uinput plus the Wayland virtual-keyboard protocol (`wtype`), not KDE Connect (ADR-005).
- Window control uses wlr protocols (`wlrctl`) or labwc keybinds (ADR-010).
- Flex Launcher on Wayland is less tested, so it gets a spike and a fallback (ADR-003).

## ADR-002 — Native playback with mpv + yt-dlp; 1080p H.264 by default

**Status:** Accepted (tuning pending spike E04-S01). **Amended 2026-12-20 by ADR-022** (owner decision): a YouTube link may open in the YouTube TV app instead of mpv when the user picks that.

**Context.** YouTube in a browser struggles on the Pi 5. The Pi 5 hardware-decodes only HEVC; H.264, VP9 and AV1 are decoded on the CPU. yt-dlp needs Deno and yt-dlp-ejs for YouTube.

**Decision.**

- Play handed-off URLs in mpv by default, spawned per session, with yt-dlp as the extractor. Modes `auto`, `now` and `queue` always use mpv.
- **Exception (ADR-022):** when the user picks "Open in YouTube" (play mode `app`), a YouTube video or playlist link opens in the YouTube TV app (VacuumTube, an Electron wrapper of youtube.com/tv) through its `apps.yaml` entry. This is the only case where handed-off video plays in a browser engine. It is never chosen without the user asking (a tap, or a remembered "Always use this").
- Default format: ≤1080p, preferring avc1 → vp9 → av01.
- Install `yt-dlp[default]` with `uv tool`, plus Deno, and auto-update daily.

**Consequences.**

- Fast startup, no browser overhead, ad-free streams.
- YouTube breakages need yt-dlp updates (handled automatically).
- 4K YouTube is out of scope by default but configurable.

**Spike E04-S01 update (2026-12-08, later): `profile=fast` fixes the remaining drops.** With the full hub-launched config, plain `vo=gpu-next` still dropped about 2.5% of 1080p60 frames over 60 s (`mistimed`/`vo-delayed` about equal to the drops, decoder drops 0, CPU ~22%); `--video-sync=display-resample` and `--interpolation=no` did not help. `profile=fast` (cheaper shaders) dropped **0** over 62 s for H.264, VP9 and AV1 at 1080p60 / 1.0x, and 0 for 1080p25 at 1.25x. `--gpu-api=opengl` dropped 1. **Chosen `pi/mpv/mpv.conf`: `vo=gpu-next`, `profile=fast`, `hwdec=auto-safe`, `fs`, `force-window=immediate`, `keep-open=no`, OSD 44 px.** Known gap against NFR-PERF-04: 1080p60 at 1.25x needs 75 frames/s on a 60 Hz TV, so it drops about 20% of frames (742 in 62 s measured); that cannot be fixed in software, and 1080p30 or lower at 1.25x is fine. Needs the owner's acceptance. Not measured: 1080p30 at 1.0x (the run produced no output), time to first frame.

**Spike E04-S01 findings (partial, 2026-12-08, Pi 5 4 GB, mpv 0.40.0, yt-dlp 2026.12.07, TV 1080p60 over HDMI-A-2, Big Buck Bunny 60fps from YouTube, 25 s per cell, speed 1.0x unless noted):**

| VO | codec 1080p60 | VO drops | decoder drops | CPU busy |
|---|---|---|---|---|
| `gpu` (mpv default) | avc1 | 557 (about 37%) | 0 | ~22% |
| `gpu` (opengl API) | avc1 | 619 | 0 | n/m |
| **`gpu-next`** | avc1 | **0** | 0 | ~22% |
| **`gpu-next`** | vp9 | **0** | 0 | ~22% |
| `gpu-next` | av01 | 113 (about 7%) | 0 | ~34% |
| `gpu-next`, speed 1.25 | avc1 | 300 (expected: 75 fps of source on a 60 Hz panel) | 0 | ~28% |
| `dmabuf-wayland` | avc1 | n/a: needs a hardware-decodable codec, no output for software h264 | | |

- **Set `vo=gpu-next` in mpv.conf.** mpv's default `gpu` drops about a third of 1080p60 frames while the decoder keeps up and the CPU is mostly idle, so it is a presentation problem, not decode speed. This changes the earlier assumption that H.264 CPU decode is the limit.
- CPU decode of 1080p60 avc1 and vp9 is comfortable (about 78% idle) and the SoC stays at 38-39 C, no throttling (`throttled=0x0`). av01 is borderline and drops frames, which supports the avc1 → vp9 → av01 preference.
- **HEVC hardware decode works** with `hwdec=auto-safe` (mpv reports `hwdec-current=drm`) on a local 1080p30 HEVC file. `hwdec=v4l2request` reports `no` and is not needed.
- At 1.25x on a 60 Hz TV, 60 fps content inherently drops 20% of frames; 30 fps content should not. Not yet measured.
- **Not done:** 1080p30 cells, 60 s windows, speed 1.25 for vp9/av01, time to first frame (about 4.5 s is spent in yt-dlp before the first frame in the first run), a 1.25x pass on 30 fps content, and the owner's agreement on NFR-PERF-04. Epic boxes stay unticked except the HEVC one.

## ADR-003 — Flex Launcher as the TV launcher; GTK4 launcher as contingency

**Status:** Pending spike E06-S01

**Context.**

- We need a lightweight native 10-foot launcher that runs on labwc.
- Flex Launcher (SDL2) supports both X11 and Wayland, ships arm64 packages, navigates with arrows/Enter and runs arbitrary commands per tile. Its author recommends X11.
- Plasma Bigscreen needs KDE, and Pegasus is game-focused, so both are rejected.

**Decision.**

- Use Flex Launcher, with its config generated from `apps.yaml`.
- If the spike shows blocking issues on labwc, build `pitv-launcher` (GTK4/PyGObject, same `apps.yaml`), as specified in E06-S08. Blocking issues are: no reliable full-screen, broken keyboard navigation, focus problems returning from apps, or >80 MB RSS.

**Spike E06-S01 findings:** _to be filled_.

**Spike E06-S01 findings (partial, 2026-12-08, real Pi 5, Flex Launcher 2.2 arm64 .deb from the project's GitHub release, labwc 0.20.2):**

- Runs natively on Wayland under labwc with `SDL_VIDEODRIVER=wayland SDL_VIDEO_WAYLAND_WMCLASS=pitv-launcher`: full-screen, undecorated, and `wlrctl toplevel list` reports `app_id` **`pitv-launcher`** (title "Flex Launcher"). Screenshot shows the rendered tiles from the generated `config.ini`.
- A remote key from the hub (`pitvctl key right`, i.e. the uinput keyboard) moves the highlight in the launcher, so hub to uinput to labwc to SDL works.
- `wlrctl toplevel focus` / `minimize` / `find ... state:minimized` work on it and on the terminal.
- Idle: **~91 MB RSS** (target < 80 MB) and ~1.3-3.9% CPU on one core in the first seconds (target about 0%). Slightly over the memory target; decide whether to accept or tune (no icons loaded yet).
- Icons are not generated yet (E06-S03): tiles show text only and the log lists missing `~/.config/flex-launcher/icons/*.png`.
- **Not done:** `OnLaunch` settings, app_ids for mpv, Brave, Chromium, UxPlay, Steam Link and Moonlight, close/fullscreen tests, the final decision. Flex Launcher looks acceptable so far; the contingency story E06-S08 is not triggered.

## ADR-004 — Hub implemented in Python (asyncio + FastAPI)

**Status:** Accepted

**Context.** The hub coordinates subprocesses, Unix-socket IPC, uinput and a small HTTP/WS API. yt-dlp is a Python library, and its extractors can classify URLs in-process.

**Decision.**

- Python 3.13 (Debian 13 default), managed with `uv`.
- FastAPI + uvicorn, pydantic v2, python-evdev, Typer for the CLI.
- mypy `--strict` and ruff.

**Consequences.**

- Fast iteration and direct yt-dlp integration.
- Performance is ample for LAN control rates.
- python-evdev is Linux-only, so it is imported only by the real uinput backend; fakes work on macOS.

## ADR-005 — Input via uinput (keys, pointer) + wtype (Unicode text)

**Status:** Pending spike E05-S01

**Context.**

- uinput devices are seen by libinput like real hardware and work in any compositor without permission prompts.
- uinput can't type arbitrary Unicode independent of the keyboard layout (e.g. Polish diacritics).
- `wtype` uses `zwp_virtual_keyboard_v1` with a custom keymap, which labwc supports (Pi OS uses an on-screen keyboard with it).

**Decision.**

- Keys and pointer go through python-evdev uinput devices.
- Text strings go through `wtype`.
- Fallback for text if wtype fails: clipboard (`wl-copy`) + paste shortcut.

**Spike E05-S01 findings:** _to be filled_ (device visibility, latency, Unicode in Brave/terminal, libinput acceleration on the virtual pointer, labwc per-device config).

**Spike E05-S01 findings (partial, 2026-12-08, real Pi 5, labwc 0.20.2, libinput via labwc):**

- **First real run found a bug:** `UinputBackend` registered every `KEY_*` constant, including `KEY_CNT`, and the kernel rejected the device with EINVAL, so the hub silently fell back to "input backend: not implemented yet". Fixed (`keyboard_codes()` keeps codes `0 < code <= KEY_MAX`) and covered by a unit test. After the fix `/proc/bus/input/devices` lists "Pi TV Keyboard" and "Pi TV Pointer".
- **Text:** `pitvctl text "echo zażółć gęślą jaźń 😀 ABC"` typed correctly into a Terminal (diacritics and emoji intact, no layout dependence). Brave and mpv not yet tested.
- **Acceleration:** libinput's default adaptive profile accelerates the virtual pointer (a 20-unit step at 60 Hz came out as 38.5; a 1-unit step as 0.3-0.9). labwc can set a flat profile by device name; the installer now adds this to `~/.config/labwc/rc.xml` inside XML marker comments and sends labwc SIGHUP:
  ```xml
  <libinput>
    <device category="Pi TV Pointer">
      <accelProfile>flat</accelProfile>
      <pointerSpeed>0</pointerSpeed>
    </device>
  </libinput>
  ```
  Verified with screenshots (`grim -c`): 300 px sent as 300x1 and as 15x20 both land the cursor at x~300 with the block; without it the cursor ends up elsewhere. Note `libinput debug-events` cannot verify this (it uses its own default libinput context).
- **Latency (later the same day):** key emit to mpv reaction p50 5.6 ms, p90 32.7 ms (see E05 notes). Input into Brave works (address bar, Unicode incl. emoji via clipboard paste), mpv responds to Enter/arrow keys.
- **Not done:** final status of ADR-005.

## ADR-006 — Mobile: two native apps (Swift/SwiftUI and Kotlin/Jetpack Compose)

**Status:** Accepted (revised: Flutter dropped at the owner's request). Amended by ADR-015: a secondary browser client served by the hub is allowed. The decision below, two native apps as the primary clients, is unchanged.

**Context.**

- The owner wants native apps for iOS and Android, not a web UI and not a cross-platform framework.
- Share targets must run inside the source app (iOS Share Extension, Android translucent activity) and must read the pairing token.
- The owner already has an iOS/Android toolchain on the Mac (Xcode, Android Studio, Gradle).

**Decision.**

- **iOS:** Swift + SwiftUI (iOS 17+, Observation framework), Network framework `NWBrowser` for discovery, `URLSessionWebSocketTask` for the WebSocket. The Xcode project is generated from `ios/project.yml` with XcodeGen, so Claude Code can change targets without editing `.pbxproj` files. A local Swift package **`PiTVKit`** holds:
  - protocol models
  - hub client
  - discovery
  - secure store (Keychain access group + App Group)
  - URL extraction

  Both the app and the `PiTVShare` extension use it.
- **Android:** Kotlin + Jetpack Compose (Material 3, API 29+), `NsdManager` for discovery, OkHttp for HTTP and WebSocket, kotlinx.serialization, coroutines/Flow. The module **`:core`** holds the same responsibilities as `PiTVKit`. It is used by `:app`, including `ShareActivity`.
- **No shared code** between the platforms. Consistency comes from `api-protocol.md`, the shared `protocol/fixtures/`, and the same acceptance criteria applied to both (E09–E11).
- Kotlin Multiplatform for the core was considered and rejected for v1: it adds build complexity, and the shared surface (models + client) is small.

**Consequences.**

- Two codebases, so features are built twice. To get a working app sooner, the lead platform (OQ-01) is built first (M2a), then the second (M2b).
- Each platform gets first-class native features: App Intents on iOS; volume-key handling and media notifications on Android.
- iOS builds need the owner's Mac. Free provisioning means reinstalling every 7 days.

## ADR-007 — Discovery via mDNS `_pitv._tcp`

**Status:** Accepted

**Decision.**

- On the Pi, publish with a static Avahi service file (Avahi already runs on Pi OS; this avoids two mDNS responders).
- In fake mode on a Mac/Linux dev machine, publish with python-zeroconf.
- TXT: `id`, `api`, `ver`.
- The apps use `NWBrowser` (iOS) and `NsdManager` (Android), with manual host:port as fallback.

## ADR-008 — LAN-only security with on-TV pairing codes and bearer tokens

**Status:** Accepted (TLS pinning deferred to E14-S02)

**Decision.**

- Source-IP filter to local networks.
- 6-digit pairing code shown on the TV (120 s, 5 attempts, 60 s lockout).
- 256-bit bearer tokens, stored hashed on the hub and in secure storage on phones.
- No arbitrary-command endpoint.
- v1 runs plain HTTP/WS on the LAN.

**Consequences.**

- A device on the LAN that sniffs traffic could capture a token. Accepted for v1 on a trusted home network.
- TLS with a certificate fingerprint pinned at pairing is planned.

## ADR-009 — Brave as default browser; per-tile browser for DRM

**Status:** Pending spike E13-S02

**Context.**

- The owner wants Brave for its built-in ad blocking.
- Widevine DRM on Linux arm64 is available in Chrome and the Pi's Chromium. Brave arm64 DRM is unverified.
- Netflix limits Linux browsers to about 720p.

**Decision.**

- Brave is the system default browser (`x-scheme-handler/http(s)`).
- Each web tile may name a different browser, from the `browser.browsers` map in `config.yaml`.

**Spike E13-S02 findings:** _to be filled_ (Bitmovin DRM test + at least one real service per browser, max resolution).

**Spike E13-S02 findings (partial, 2026-12-08, real Pi 5, Raspberry Pi OS Trixie):** a local test page asked each browser for Widevine via `requestMediaKeySystemAccess` (H.264 `cenc`):

| Browser | SW_SECURE_CRYPTO | SW_SECURE_DECODE | HW_SECURE_ALL |
|---|---|---|---|
| Pi OS Chromium 156 (`libwidevinecdm0` 4.10.2662.3 installed from the Pi repo) | yes | yes | no |
| Brave (official arm64 build) | **no** | **no** | no |

So Brave has no usable Widevine on this Pi (the Bitmovin DRM demo also reports "No DRM" there), while Chromium has Widevine **L3** (software), which services cap at about 720p. This confirms the plan: **Brave for general browsing, Chromium for DRM streaming tiles** (the default `netflix` tile already uses `browser: chromium`). Not tested: an actual Netflix/Disney+ stream (needs the owner's account), Google Chrome arm64, what resolution each service delivers, HDMI mirroring black screens.

## ADR-010 — Window management on labwc via wlrctl, keybind fallback

**Status:** Pending spike E06-S01

**Context.** labwc has no IPC or D-Bus control. It implements wlr-foreign-toplevel-management, which taskbars use to list, focus and minimize windows.

**Decision.**

- `WindowBackend` uses `wlrctl toplevel …`.
- If a needed operation is missing (e.g. setting full-screen), use labwc keybinds in a marked `rc.xml` block, triggered via the uinput keyboard.

**Spike findings:** _to be filled_ (app_ids for each app, which operations work, timings for Home ≤1 s).

## ADR-011 — Fake backends and shared protocol fixtures

**Status:** Accepted

**Decision.**

- Every backend has a fake. `pitv-hub --fake` runs on macOS/Linux, advertises over zeroconf and simulates playback, so the app can be built without the Pi.
- `protocol/fixtures/*.json` are validated by the Python, Swift (`PiTVKit`) and Kotlin (`:core`) test suites.

## ADR-012 — On-TV overlay via a GTK4 layer-shell helper

**Status:** Pending spike E06-S07

**Context.** The pairing code (Must), volume bar, loading and toasts must appear above full-screen apps. Flex Launcher can't show dynamic text. mpv's OSD exists only while mpv runs.

**Decision.**

- `pitv-overlay` is a persistent Python + GTK4 + gtk4-layer-shell process on the `overlay` layer, without keyboard focus. It is controlled by the hub over a Unix socket (JSON lines).
- Fallback if layer-shell isn't usable: `notify-send` for toasts, plus a small undecorated always-on-top window for the pairing code.

**Spike E06-S07 findings (2026-12-08, real Pi 5, labwc 0.20.2, GTK4 + gtk4-layer-shell 1.0.4):**

- **Layer-shell works on labwc: a toast sent to `overlay.sock` is drawn above a full-screen mpv window** (screenshot confirmed). No notify-send fallback needed.
- The helper only works with **`LD_PRELOAD=libgtk4-layer-shell.so.0`** (gtk4-layer-shell must be linked before libwayland; without it the layer surface fails to initialise and nothing shows).
- **`GSK_RENDERER=cairo`** cuts RSS from ~131 MB (Vulkan renderer, which also logs a harmless Vulkan driver error) to ~50 MB, both at 0% idle CPU. Cairo is used.
- New `pi/systemd/pitv-overlay.service` (wanted by `pitv-session.target`, `MemoryMax=150M`) carries these variables; `doctor`'s overlay check now matches `pitv[-_]overlay` and reports OK.
- Not done: volume, loading, pairing-code and clear messages on screen; visibility over Brave; behaviour with the launcher.

**Launcher env (E06-S01 follow-up):** the hub spawns Flex Launcher with `DISPLAY` set, so SDL chose XWayland and the window showed as `flex-launcher`. The supervisor now also sets `SDL_VIDEODRIVER=wayland`; the window then reports `app_id` `pitv-launcher` when started by the hub (idle ~87 MB RSS).

## ADR-013 — iOS layout trial: three concepts behind one switch

**Status:** Trial (2026-12-09). Collapse to one layout, and delete the rest, when the owner has chosen.

**Context.** The first iOS UI (four tabs) buried Play/Pause and volume under the Now Playing card, moved the D-pad when playback started, hid TV power/input/output in Settings and made risky actions look like harmless ones. Three redesigns were drawn (A One remote, B Adaptive, C Control center) and the owner wants to live with all of them before choosing.

**Decision.**

- All layouts are arrangements of the same shared components (`ios/PiTV/Layout/Components/`: D-pad, trackpad, keyboard, mini player, player panel, volume, TV tiles, apps, actions, power). A layout is a shell that arranges them: `OneRemoteShell`, `AdaptiveShell`, `ControlCenterShell`. `classic` keeps the original tabs as a baseline.
- The choice (`RemoteLayout`, stored in `UserDefaults` key `remoteLayout`, default One remote) switches live: Settings → Layout, home-screen quick actions (dynamic items, a checkmark on the current one), the `Set Pi TV layout` App Intent, and `-uitest-layout a|b|c|d|classic` for tests (applies to that launch only, not saved).
- Adaptive follows `state.foreground` from the hub (`launcher`, `mpv`, `desktop`, `mirroring`, `unknown`, an `apps.yaml` id or a browser name) and can be overridden from its header menu.
- Siri Shortcuts (FR-APP-10) use App Intents in the app target and a short-lived hub connection (`PiTVKit.OneShot`), so they work without the UI running.

- Android has the same four layouts (`android/app/.../OneRemoteShell.kt`, `AdaptiveShell.kt`, `ControlCenterShell.kt`, and `ClassicShell.kt` for the original tabs) built from shared Compose components, with the same palette and behavior. Switching: Settings → Layout, launcher shortcuts (long-press the icon; the current layout is marked "(current)"), and `uitest_layout` for tests, which only debuggable builds honour. The Siri Shortcuts counterpart is `ActionActivity`: headless intent actions (`tv.pitv.app.action.PLAY_PAUSE`, `HOME`, `SEND_URL`, `SET_LAYOUT`) that talk to the hub over `tv.pitv.core.oneShot`, which Settings can pin to the home screen and automation apps or Assistant routines can call.

**Consequences.** Both apps carry all four layouts until the owner chooses; then the others are deleted from both. The extra layouts cost no protocol change. `ActionActivity` is exported so automations can call it: it can only drive the TV the phone is already paired with, as the exported share target already can.

**Added 2026-12-23 (E10-S15): a fourth concept, D Adaptive center.** The owner likes Adaptive but finds the important features too far away in it, and asked for a mix with Control center. `AdaptiveCenterShell` (id `d`, both apps) keeps Adaptive's middle and header and puts Control center within reach:

- The middle follows the TV: D-pad, player or trackpad (`MainSurface.pair`).
- Below it, in the same place in every context: a strip of app and action shortcuts, a row of tiles (TV power, Keyboard, D-pad/Trackpad, Controls), and a bar with Back, Home, play/pause and volume.
- **Controls** opens Control center's Home as a sheet (`ControlCenterSections`, the same code as layout C's tab).
- Actions that ask first (`confirm: true`) are not in the strip, so a scroll can't start one by accident. They are in the sheet.
- The mini player takes the paste row's place, so the D-pad does not move when a video starts.
- Adaptive's inline typing field is not carried over; the Keyboard tile opens the full keyboard, and the trackpad gets the room.

A, B and C are unchanged. The default stays One remote.

## ADR-014 — Android playback notification: a foreground service with its own connection

**Status:** Accepted (2026-12-09), E10-S10 / FR-APP-09.

**Context.** The notification's value is the lock screen and shade controls while the phone is locked or the app is closed. Android freezes a backgrounded app's network connection within minutes, and the app's own `HubClient` lives in an activity-scoped `ViewModel` that dies when the activity does.

**Decision.**

- `MediaControlService` is a foreground service of type `mediaPlayback` (the type Google's own Cast remote notification uses; permissions `FOREGROUND_SERVICE` and `FOREGROUND_SERVICE_MEDIA_PLAYBACK`, plus `POST_NOTIFICATIONS` on Android 13+, asked once).
- It opens **its own** `HubClient` (a hello and one small `playback` event per second) rather than sharing the activity's, so it survives the activity and a swipe from Recents. A second connection costs the hub nothing it does not already handle for several phones.
- `AppModel` starts it when connected and something is loaded (`shouldShowMediaNotification`); the service stops itself when playback ends, the pairing is revoked, the hub has been unreachable for 60 s, or the notification is swiped away. A Settings switch turns the feature off.
- Buttons (back 10 s, play/pause, forward 10 s) are `PendingIntent`s to the service, so a tap works even if the process was killed. The same actions are exposed to the system through a `MediaSession` (headset buttons, Android 13+ media controls, scrubbing for seekable media).
- Position ticks only update the media session; the notification is reposted only when the title, play state or artwork changes.
- Starting a foreground service from the background is refused by Android 12+, so the notification appears when the app is opened (or already open) while something plays, not when playback starts from another app while Pi TV is closed.

**Consequences.** One more permission prompt on Android 13+. While something plays the app shows a persistent notification, which is the point. Quick Settings tiles are still not built.


## ADR-015 — Secondary browser client served by the hub

**Status:** Accepted (2026-12-11, owner). E15. Amends ADR-006: the native apps stay the primary clients. Choices marked "S01" are confirmed or changed by spike E15-S01, which runs first. OQ-08 (guest role) and OQ-09 (on by default) are still unanswered and use their defaults: full rights, on.

**Context.**

- ADR-006 ruled out a web UI as *the* remote, and the native apps are built (E09–E11).
- A native app still costs something:
  - guests and household members have to install it
  - on free provisioning the iOS app expires every 7 days (OQ-03)
  - tablets and laptops have no client
  - when an app breaks or falls behind the hub, nothing is left but `pitvctl`
- The hub already exposes every feature as protocol commands, and a browser can speak HTTP and WebSocket to it directly.

**Decision.**

- The native apps remain the primary clients. Native-only features stay native: the share extension and share activity, the playback notification, volume keys, Siri/App Intents and Keychain/Keystore storage.
- The hub serves a small browser client from its LAN port: `/` and `/app/*`. These are static files only: no server-side rendering, no CDN, and no Node or npm on the Pi or in the hub. `web.enabled` turns it off.
- **Code:** in `web/`. Plain ES2022 modules with JSDoc types, checked with `deno check`, `deno lint` and `deno fmt`, and tested with `deno test`. No framework and no runtime dependencies.
  - With no build step, the deployed files are the reviewed files.
  - Deno is already on the Pi (yt-dlp) and is one binary on the Mac.
  - Browser UI tests use Playwright for Python, in the hub's uv project.
- **Auth:** `pair/confirm` with `"session": "cookie"` sets an HttpOnly, SameSite=Strict cookie and leaves the token out of the body. Every authenticated route and the WebSocket upgrade accept that cookie. A cookie-authenticated request must carry the hub's own `Origin`, which blocks cross-site WebSocket hijacking and CSRF. Native clients keep `Authorization: Bearer`. Why a cookie:
  - page scripts never see the token, so it is never in `localStorage` or a URL
  - the WebSocket upgrade carries it automatically
  - Safari's 7-day cap on script-writable storage does not apply to a server-set cookie (S01)
- **Transport:** plain http/ws by default, the same documented risk as FR-SEC-07. Trusted TLS is optional and is needed only for the features that require a secure context: service worker, install, Wake Lock and Web Share Target (E15-S10, go/no-go from S01).
- **Protocol:** the same as every other client. The web client decodes `protocol/fixtures/` in its tests, so the contract now has four consumers: Python, Swift, Kotlin and the web client.
- **Sending links:** a paste field and a `/send?url=` page that plays only after a tap, because any site can link to it. iOS gets a bookmarklet or a Shortcut that opens `/send`. Android gets Web Share Target only with trusted TLS.

**Consequences.**

- A third client to keep in step. Fixtures and E15's criteria cover it, and each protocol change also updates `web/app/core/`.
- The hub serves about 150 KB of static files. That costs nothing at idle, and hard constraint 6 (no browser in always-on Pi components) is untouched, because the browser runs on the phone.
- New attack surface: an unauthenticated static UI and cookie auth. CSP, the Origin check, log redaction of `Cookie`/`Set-Cookie` and the E14-S01 security review cover it.
- The web client can't do mDNS, an iOS share sheet target, lock-screen controls or volume keys. E15 lists the limits, and so will the user guide.
- CLAUDE.md hard constraint 3 and FR-APP-01 now allow this secondary client explicitly (done on acceptance, 2026-12-11).

**Spike E15-S01 findings (2026-12-11, partial).**

Setup: a test page served by the Pi on http 8766 / https 8767 over Wi-Fi. Phones: an iPhone with Safari 26.6 (its UA says iOS 18_7, frozen) and an Android phone with Chrome 159 (reduced UA "Android 10"; Brave was not told apart from Chrome). The phones' reports are in `tmp/web-spike/pi-results.jsonl`.

- **Address (settled).** `pitv.local` opened on both phones (mDNS from the Pi's Avahi). The canonical address is `http://pitv.local:8765/`; the fallback is `http://<IP>:8765/`. The Pi has two addresses (eth0 192.168.1.128, wlan0 192.168.1.131), so the TV and the QR code should show the default-route one (eth0).
- **WebSocket from an `http://` page (works).** It connected on both. The browser sent an `Origin` header equal to the page's own origin on both, so the Origin rule (FR-WCL-04) is workable. Android: a socket that stayed hidden for 48.5 s was still alive on return and answered a ping in 12 ms; page-show pings took 29–83 ms. iOS: only page-load pings (26–27 ms); no lock or app-switch run was recorded.
- **Session cookie (the design holds).** `HttpOnly` worked on both: `document.cookie` stayed empty. The cookie from the login POST was sent on same-origin `fetch`, on a page reload, and on the WebSocket upgrade, on both phones.
- **Cookies are not scoped by port or scheme.** A cookie set by `http://pitv.local:8766` was sent to `https://pitv.local:8767` (iOS). So the web session cookie, which the hub sets from port 8765, goes to any other service on `pitv.local` that serves the same path. This is acceptable under the trust model (§7: trusted household LAN, all services on the Pi are the owner's). E15-S03 keeps `Path=/api/v1` and a specific name, and moves to the `__Host-` prefix once TLS is on (that prefix requires `Secure`).
- **Browser APIs.**
  - On plain http, neither phone offers a service worker, Wake Lock or Share (as expected).
  - `navigator.vibrate`: Android yes, iOS no (the Android Send verdict was ✓).
  - `getCoalescedEvents`: missing on both phones over http. On iOS over https it is present, so the browsers appear to gate it behind a secure context. The touch design must not depend on it.
  - The iPhone also loaded the https page with `isSecureContext: true` and the service worker, Wake Lock and Share APIs present. It's unknown whether the certificate was trusted or the warning was bypassed.
- **Later data:** fresh page loads 45 min (iPhone, on the https page) and 70 min (Android, http) after login still sent the cookie, on the page and on the WebSocket upgrade.
- **Closed by the owner without data (2026-12-11):** touch behavior and rates, the keyboard strategy (no event log was sent), Add to Home Screen, cookie persistence across closing the browser and a reboot, iOS lock/app-switch timing, airplane-mode recovery, and the TLS trust path with service-worker registration and Wake Lock. They are carried as risks, not findings:
  - **S05:** do not assume a Home Screen window shares the browser's cookie; it must be able to pair by itself.
  - **S07:** touch and keyboard are verified on both phones in S07's own `[phone]` criteria. The gesture machine works from plain Pointer Events (no `getCoalescedEvents`), and Live typing diffs `input` events by grapheme next to a Compose mode, because the keyboard strategy was never measured.
  - **S10:** stays optional and starts with its own certificate-trust check on both phones; until then no feature may require a secure context.
  - **S10 closed as Won't (owner decision, 2026-12-12).** Why it was not worth it: the hub's certificate has no subject-alternative-name, so browsers cannot trust it by name; a trusted one needs a new certificate installed on every phone, and turning TLS on makes every native app pair again. What the web client does without a secure context: everything except a service worker (no offline shell, so a browser error page shows when the Pi is off), Wake Lock (the phone's screen may sleep while the remote is open) and an Android Web Share Target (sending links stays with the paste box, the bookmark and the iPhone Shortcut). No feature depends on a secure context. Reopen this if keep-screen-on or the Android share entry turns out to matter.

## ADR-016 — Lock-screen now playing for playback on the TV: no fake audio

**Status:** Proposed (2026-12-13), E10-S13 / FR-APP-12. Built 2026-12-18 as decided (Android remote-playback session with a remote `VolumeProvider`; iOS Live Activity with `LiveActivityIntent` buttons, no silent audio). The spike in E10-S13 still has to confirm it on the owner's phones.

**Context.** The owner wants the phones to show what the Pi is playing on the lock screen, with volume buttons if possible. The media plays on the TV, not on the phone. Both systems built their lock-screen media surfaces around media playing on the phone, so the question is whether the phone should pretend to play something.

**What the research found (2026-12-13):**

- **iOS, Now Playing (`MPNowPlayingInfoCenter` / `MPRemoteCommandCenter`):** shows only for the app that holds an active, non-mixable `AVAudioSession` and is actually playing. An Apple engineer, about an app controlling an external streamer: "The audio hardware needs to be engaged" ([forum 760485](https://developer.apple.com/forums/thread/760485)), citing App Review guideline 2.5.4 on background audio. The newer NowPlaying framework (`MediaSession`, `requestToBecomeSystemPrimary()`) only describes "media that's playing on the current device", and must be called in the foreground ([Apple docs](https://developer.apple.com/documentation/nowplaying/publishing-media-sessions)). So on iOS the only way into the system Now Playing controls is to play (silent) audio.
- **iOS, Live Activities:** since iOS 17, buttons in a Live Activity run `LiveActivityIntent`s in the app's process and can update the activity locally, with no push ([Apple docs](https://developer.apple.com/documentation/widgetkit/adding-interactivity-to-widgets-and-live-activities)). Look the activity up by id inside the intent; developers report a 1–2 s delay before the update renders ([forum 832213](https://developer.apple.com/forums/thread/832213)). An activity can only be started while the app is in the foreground unless push-to-start is used, and push needs APNs, which NFR-PRIV-01 rules out. `ProgressView(timerInterval:)` and `Text(timerInterval:)` let the system move the progress bar without the app running.
- **Android, media notification:** since Android 13 the media controls take their buttons from the session's `PlaybackState` (actions and custom actions), not from the notification's actions ([Android docs](https://developer.android.com/media/implement/surfaces/mobile)). A media session does not need local audio; Cast senders use one for remote playback.
- **Android, volume:** `MediaSession.setPlaybackToRemote(VolumeProvider)` declares remote playback, so the volume keys and the system volume panel adjust the remote device ([`VolumeProvider`](https://developer.android.com/reference/android/media/VolumeProvider)). Android 12 briefly stopped sending volume keys to remote sessions and a later 12.0 patch let them through again, with limits ([Esper](https://blog.esper.io/android-12-cast-volume-changes-explained/)). The spike checks the owner's Android version.

**Options for iOS:**

| | A. Silent-audio player | B. Live Activity (chosen) |
|---|---|---|
| Lock screen look | System Now Playing, scrubbing, ±10 s | Own card on the lock screen and in the Dynamic Island |
| Volume | Only the *phone's* volume slider; volume keys can be observed (`outputVolume`) and forwarded, but they stop at 0 and 100 % and move the phone's real volume | Pi volume −/+ buttons on the card. Phone volume keys untouched |
| Live updates | Background audio keeps the app and its WebSocket alive | Only when the app runs: button taps, opening the app, ~30 s after leaving it. A pause from the TV or another phone shows on the next refresh |
| Side effects | Stops the user's music or podcast (non-mixable session is required); battery; against App Review 2.5.4 if ever distributed | One more extension target (another App ID under free provisioning) |
| Honest | No: the phone pretends to play | Yes |

**Decision (proposed).** The phone does **not** pretend to play.

- **Android:** keep ADR-014's foreground service and media session, and switch the session to remote playback with a `VolumeProvider` bound to the Pi's volume. That is the system's own model for "this phone controls playback elsewhere".
- **iOS:** use a Live Activity with interactive buttons, with the progress driven by timer dates so it moves on its own. Accept the update gaps: the card marks itself stale 5 minutes after the last confirmed state (or at the predicted end, if sooner), so a pause, seek or stop made elsewhere shows as "not updated" rather than staying wrong for the rest of the video.
- **Fallback:** option A only if the Live Activity spike fails, and only with the owner's agreement.
- **Later:** ADR-017 adds opt-in Apple push on top, for owners with a paid developer account.

**Consequences.**

- One more permission prompt on iOS (Live Activities can be turned off per app by the user).
- One more iOS target.
- Neither platform can make the card appear when playback starts while the app is closed, because both need the app in the foreground to start it (Android 12+ foreground-service rule, iOS ActivityKit without push). It appears the next time the app is opened while something plays, or right after sharing a link from the app.

## ADR-017 — Opt-in Apple push for the iOS lock-screen card

**Status:** Accepted (2026-12-13, owner). E10-S14 / FR-APP-13. Amends NFR-PRIV-01 and hard constraint 4 in `CLAUDE.md` with one exception.

**Context.**
- Without push, the iOS Live Activity (ADR-016) updates only when the app runs.
- A pause, seek or stop made elsewhere therefore shows only as a stale card after up to 5 minutes, and the card can't appear when playback starts with the app closed.
- iOS has no way for a device on the LAN to wake an app or update a Live Activity:
  - Local Push Connectivity needs an entitlement Apple grants on request for networks without internet, and it is not known to reach Live Activities.
  - The only route is Apple's push service (APNs), which needs a paid developer account.

**Decision.**

- **Off by default.** The hub sends nothing to Apple until the owner runs `pitvctl push enable` with an APNs auth key (`.p8`) from their own developer account. `pitvctl push disable` stops it and deletes the key and every stored push token.
- **What goes to Apple:**
  - each iPhone's Live Activity push tokens
  - the app's bundle id
  - the card's content: playing/paused, position, duration, speed, live flag, volume, and the title and source name
  - With `--no-titles` the title and source are left out and the card reads "Playing on Pi TV" until the app next runs. Artwork is never pushed.
  - The content can't be end-to-end encrypted, because iOS must read it to draw the card.
- **Only Live Activity pushes.** No alert or badge notifications, no other data, and no other feature may use this channel. The hub connects only to `api.push.apple.com` or `api.sandbox.push.apple.com` on port 443.
- **Two switches, both needed:**
  - **Pi:** the key is in place (`pitvctl push enable`).
  - **iOS app:** built with the push entitlement (`PITV_PUSH = YES` in `ios/Config/Signing.xcconfig`).
  - Free-provisioning builds leave the entitlement out and keep working without push.
  - Each iPhone can also opt out in Settings.
- **The fallback stays.** If push is off, fails, or the Pi is offline, the card behaves as in E10-S13, with the 5-minute stale rule as the safety net.

**Consequences.**
- The README's "LAN only" line gains this exception.
- A new secret, the APNs key, lives on the Pi (0600, never logged).
- The hub gains an HTTP/2 client and an ES256 signer as dependencies.
- E14-S01's outbound-traffic review must list the two Apple hosts as allowed only while push is on.

## ADR-018 — TV power by infrared: only from an Android phone, choice stored on the hub, hand-written code table

**Status.** Accepted 2026-12-18 (built autonomously; the spike on the owner's phone and TV is still open, see E10-S12).

**Context.** The owner's TV has no HDMI-CEC, so the hub's `tv` commands cannot work. Many Android phones have an infrared emitter (`ConsumerIrManager`, no permission prompt); iPhones and browsers cannot send infrared. An emitter on the Pi was declined by the owner (2026-12-13).

**Decision.**
- **The phone sends, the hub remembers.** The code set chosen in setup is saved on the hub (`tv` op `ir_set`, file `tv-ir.json` in the state directory) and reported in `state.tv.ir`, so every Android phone with an emitter paired to that hub works without setup. Each phone caches it (SharedPreferences, per hub) so Power works while the hub is offline. `ir_clear` forgets it for all phones.
- **The hub only reads the TV's identity:** the EDID manufacturer ID and monitor name from `/sys/class/drm` (`state.tv.brand`, `model`), with or without CEC. It never transmits.
- **Method per phone** (`TvControl.method`, one shared table `protocol/tv-control-cases.json`): CEC if the hub reports it; else infrared if this phone has an emitter and a code set; else setup (emitter, no set); else nothing, and the app hides the TV tiles and Settings says why in one line.
- **Code table is hand-written in `:core` (`IrCodeTable`, version 1), not copied from a third-party database.** No licence question, no network. Protocol encoders (NEC/NECx, Samsung32, RC5, RC6, SIRC 12/15/20, Kaseikyo, Sharp) follow the public protocol descriptions; the five sets marked `verified` (Philips RC5/RC6, Samsung32, LG NEC, Sony SIRC12, Panasonic Kaseikyo) match widely published codes (for example Samsung `E0E040BF`, Panasonic `40040100BCBD`, LG `20DF10EF`). The other brands (Hisense, TCL, Xiaomi, Vizio, Hitachi, JVC, Skyworth, Sanyo, Insignia, Grundig, Westinghouse, Sceptre, Toshiba, Sharp) are **candidates** that setup tries in turn; the user confirms by watching the TV, and a Pronto hex code covers anything else. Changing the meaning of a set bumps `IrCodeTable.VERSION`; a phone that meets a newer version says "Update the app" instead of sending a wrong code.
- **`state.tv` is now filled at start-up** and refreshed every 30 s while a client is connected. Before this it kept its defaults until a `tv` command ran (found while building this story).

**Consequences.** iOS and web only hide the TV controls when CEC is missing. The owner's phone and TV still have to confirm which set works (and the EDID ID), after which the table can be trimmed.

## ADR-019 — Bluetooth from the hub through `bluetoothctl`, one process per step

**Status.** Accepted 2026-12-18 (E16-S01, decided on the owner's Pi; pairing a new device is still to be confirmed by the owner).

**Context.** The apps need to scan for audio devices, pair, connect, disconnect and forget. The Pi runs BlueZ 5.82 with `bluetoothctl`, and the hub runs as the desktop user.

**Findings on the Pi (2026-12-18).**
- `bluetoothctl show`, `devices`, `info <addr>` and `--timeout 8 scan on` work from the normal user without `sudo` or extra groups. A speaker (Xiaomi) was already paired, trusted and connected, and PipeWire showed it as a `bluez5` sink.
- An 8-second scan listed 14 devices, only one of them an audio device: the filter matters. `info` shows `Class`, `Icon` and the `UUID` list (`Audio Sink` = `0000110b` for A2DP), enough to tell audio devices apart.
- The scan exits and discovery stops by itself with `--timeout`; killing the process stops it too.
- Not yet measured (needs the owner and a device in pairing mode): time to find a new device, pairing result text for the failure modes, PIN devices, reconnect after reboot.

**Decision.** Use the `bluetoothctl` command line, one process per step, parsed in pure functions (tested on output captured from the Pi). `pair` runs `bluetoothctl --agent NoInputNoOutput pair <addr>` (Just Works), then `trust`, then `connect`. Why not D-Bus: it would add a dependency (`dbus-fast` or similar) and an always-open bus connection to a hub that must idle under 1 % CPU, and it needs an agent object for pairing; the CLI costs a process only while someone is scanning or pairing. The hub never polls Bluetooth when nobody scans.

**Consequences.** Output text from `bluetoothctl` is a soft interface: failures are classified by their `org.bluez.Error.*` names (`not_in_pairing_mode`, `refused`, `out_of_range`, `busy`, `no_adapter`, `timeout`, `failed`); anything unknown is `failed` with a generic sentence and never echoes PINs. Devices that ask for a PIN or passkey are reported as `refused` for now; showing the passkey on the TV is a possible follow-up once the owner has a device that needs one.


## ADR-020 — YouTube playback: `visionos` client in mpv.conf, HLS first, retry on refused streams, PO tokens left open

**Status.** Accepted 2026-12-19 (found on the owner's Pi: "too often YouTube playback fails, sometimes the second try works, and the TV shows Updating yt-dlp"). A PO token provider is **not** decided: it needs the owner's approval.

**Findings (Pi 5, yt-dlp 2026.12.18, Deno 2.9.9, no PO token provider).**
- Which videos fail depends on the extraction, not on the video's availability: yt-dlp's default clients (`tv_samsung` and `visionos`) are mixed and the `tv_samsung` URLs answer **HTTP 403** (the hub only saw "mpv exited with status 2"; the 403 is in mpv's ffmpeg log). With mpv, end to end, 5 runs each: default client 7 of 20 runs played (three music videos 1/5, 0/5 and 1/5, a plain video 5/5); `player_client=visionos` 18 of 20.
- Even then YouTube hands out URLs that serve small ranges (up to about 1 MB) but answer 403 for larger or open-ended ones, which is what mpv asks for. About a third of the extractions of one video were bad. yt-dlp's own downloader fails the same way (1 of 6 with `visionos`). Per extraction, not per request: another extraction of the same video usually works. That is the "fails on the first try, plays on the second" the owner saw. yt-dlp's own guide names the cause: formats of some clients need a GVS PO token, otherwise 403.
- A probe that fetched only the first 1 KB said `visionos` was 18 of 18; it was misleading. Only mpv end to end counts.
- The `visionos` extraction is also faster: first frame about 2.5 s instead of 5 s (not yet re-measured with `share_to_frame.py`, which would bring NFR-PERF-03 from 5.16 s under 5 s).
- **"Updating yt-dlp…" on the TV:** it appeared whenever the first attempt failed for any reason (the 6 h guard is per hub process, so every hub restart allows another update) and the overlay's loading text has no timeout, so it stayed up until another overlay replaced it. A refused stream is not a yt-dlp problem, so the update never helped.

**Decision.**
1. `pi/mpv/mpv.conf.block` sets `ytdl-raw-options=extractor-args=youtube:player_client=visionos`. It lives in the config so it can be changed without a hub release; remove the line if YouTube changes things again.
2. The hub treats an `HTTP error 403/410` in mpv's log as a refused stream: it does not update yt-dlp, it extracts again, up to two times (resuming at the position it had), the second time with an empty `--ytdl-raw-options=` so yt-dlp chooses its own client. Only then does it show the error. Genuine extraction failures keep the old update-and-retry path.
3. The overlay's loading text is shown through one helper and taken down when the first frame arrives; after an update the text goes back to "Loading…" before the video starts.

**PO token provider, tried and not adopted (2026-12-19, owner approved the trial).** Installed `bgutil-ytdlp-pot-provider` 2.0.2 (yt-dlp plugin from PyPI, plus the pinned git tag 2.0.2 of its server code run with Deno in script mode, `deno install --allow-scripts=npm:canvas --frozen`, 256 MB of node_modules; the canvas binary exists for arm64). It works: yt-dlp lists `bgutil:script-deno` and generates tokens (about 2 s extra). It does not help, for this yt-dlp (2026.12.18): the clients that take a PO token (`web`, `ios`, `android`, `mweb`) are SABR-only, so yt-dlp gets no direct stream URLs from them and the token has nothing to protect (`web` reports "forcing SABR streaming"); the clients that do give 1080p URLs (`visionos`, `tv_samsung`) never ask for a token, not even with `fetch_pot=always`, and the 403s on large ranges happened with and without the provider (2 of 3 extractions bad in both). So the 403s of those clients are not a missing PO token. The plugin was removed again (`uv tool install --force --prerelease-package yt-dlp=allow "yt-dlp[default]"`, receipt back to yt-dlp alone). Revisit if yt-dlp starts supporting SABR or the working clients start asking for tokens. The checkout `~/bgutil-ytdlp-pot-provider` is still on the Pi (256 MB); delete it when convenient.

**Result on the Pi after deploying the hub change (2026-12-19).** 16 of 16 plays through the hub succeeded, including the three music videos that failed before; some needed one or two silent retries (3 to 5 s each). `share_to_frame.py`: p50 **2.38 s** (was 5.16 s: the `visionos` extraction is faster), min 2.16 s, but p90 9.5 s because about 1 play in 5 has a retry; NFR-PERF-03's p90 target (<= 8 s) is therefore missed by a little while the p50 target is now met by a wide margin.

**Consequences.** A video can still fail if three extractions in a row are refused (it did once in 9 tries before the hub retry existed, never in 16 after). The setting is tuned to what YouTube does today; `share_to_frame.py` and the mpv matrix (see the E04 notes) are the way to re-check it.

**Root causes, found later on 2026-12-19 (owner asked for research; Pi 5, mpv 0.40.0, FFmpeg 7.1.6, yt-dlp 2026.12.18).** Scripts and raw output are in `tmp/ytscripts/` and `tmp/ytresearch/` (not committed).
- **`available_at`.** yt-dlp now gives YouTube formats an `available_at` time, and googlevideo answers 403 to every request before it. For the default client (`tv_samsung`, `c=TVHTML5`) it was 2.7 to 3.3 s after yt-dlp returned: all requests 403 at once, all 206 after waiting. `visionos` URLs were already available. mpv's `ytdl_hook` waits for it only from mpv 0.42 (commit `70894ae`, "defer loading until the formats become available", released 2026-11-05). So the default client's "refused" URLs above were URLs that were not valid yet, and the hub's last retry (yt-dlp's default client) nearly always failed.
- **Open-ended requests are throttled.** FFmpeg 7.1 reads a direct stream with one open-ended Range request; googlevideo sent that at about 0.8 MB/s, about twice the video's average bitrate, in 5 of 5 runs. Sequential 10 MiB ranges on the same URLs came at 30 to 97 MB/s. yt-dlp marks every format with `http_chunk_size` 10 MiB; mpv master turns it into `curl-max-request-size` (libcurl backend, mpv 0.42) or FFmpeg's `request_size` (FFmpeg 8.1). Neither exists here. Consequence measured headless: 1080p60 at 2x stalled 4 times (5.5 s) in 60 s; the cache stayed 8 to 16 s ahead.
- **Bad extractions remain for direct streams:** 1 of 6 in a probe and 3 of 5 in a headless mpv run were refused at once; one bad URL still served bounded 10 MiB ranges for 21 MB, then 403. Not `available_at`, not IPv6 (the Pi has no IPv6 route), not a PO token (above). Cause unknown.
- **`visionos` also offers HLS** (1080p avc1 video and AAC audio as ~5 s segments). Headless mpv through `ytdl_hook`, 4 videos: **17 of 17 played**, no 403, no stall, 3.5 to 5 minutes cached within 15 s, 2x with no stall; direct streams in the same run: 2 of 5. HLS costs time to first frame: 3.25 to 3.8 s against 1.8 to 2.1 s, because mpv opens the audio and video playlists one after the other (about 0.6 s each).
- **HLS and refused segments:** with segments refused from 0:21 on (a copy of a real playlist with broken signatures), FFmpeg skipped them and mpv ended normally (`eof`, exit 0) at 0:21 of a 3:33 video. A direct stream makes mpv exit with an error instead.
- Not usable: `player_skip=webpage` (would save ~0.8 s) makes YouTube answer "Sign in to confirm you're not a bot". `--prefetch-playlist` does not work with ytdl URLs (mpv docs). SABR: yt-dlp's downloader (PR #13515) is still open and cannot write to a pipe, and mpv cannot play SABR.

**Decision, amended (2026-12-19).**
4. The format string tries each codec as HLS before the direct stream (`playback.prefer_hls: true`, architecture.md §5.2). Codec order still comes first.
5. The last retry after a refused stream keeps the `visionos` client and switches to the other kind of stream (direct if HLS was preferred) instead of yt-dlp's default client.
6. An end (`eof`) after a refused stream more than 10 s before the duration counts as a refused stream: the hub extracts again and resumes there.

**Consequences of the amendment.** The p50 of NFR-PERF-03 grows by about 1.4 s (still under 5 s); the retries that made the p90 9.5 s should mostly disappear. Re-measure with `share_to_frame.py`. If YouTube breaks HLS for `visionos`, set `playback.prefer_hls: false` (no release needed).

**Follow-up: mpv 0.42 or newer** (the owner chose to try it, 2026-12-19: ADR-021, E04-S13). It would wait for `available_at`, split direct streams into 10 MiB requests, and reuse connections (libcurl backend), so direct streams would start fast and play at full speed. (Tried: it does wait for `available_at`, but its curl backend stays off with the Pi's FFmpeg 7.1, so no split requests; see ADR-021.) Raspberry Pi OS Trixie stays on mpv 0.40; Debian has 0.42 only in sid. It needs a source build on the Pi against the Raspberry Pi FFmpeg (to keep HEVC hardware decode), with libplacebo ≥ 7.387 built too (Trixie has 7.349), meson and build dependencies from apt (installer step with sudo), a check of the new `ytdl_hook` defaults (`all_formats=yes`), and the E04-S01 frame-drop measurements again.

## ADR-021 — Pi TV's own mpv 0.42, built from source into `~/.local/opt/mpv` (opt-in)

**Status.** Accepted 2026-12-20 (E04-S13 done). Built on the Pi with VA-API, the hub uses it, and all TV checks pass, including zero-copy HEVC (findings below).

**Context.** ADR-020 found the two reasons direct YouTube streams fail or crawl on Trixie's mpv 0.40 with FFmpeg 7.1: mpv does not wait for yt-dlp's `available_at`, and it reads a stream with one open-ended request, which googlevideo throttles. mpv 0.42.0 (2026-11-05) waits for `available_at` and has a libcurl network backend with `--curl-max-request-size`. Trixie stays on 0.40 (Debian has 0.42 only in sid), mpv 0.42 needs libplacebo ≥ 7.387 (Trixie: 7.349), and the Raspberry Pi FFmpeg (7.1.6+rpt1) must stay, because it carries the HEVC hardware decoder (ADR-002).

**Decision.**
1. Two opt-in installer steps: `mpv-deps` installs 31 build packages with apt (sudo; 97 packages with their dependencies, no X11 server, checked with `apt-get -s`), `mpv-build` (no sudo) clones mpv `v0.42.0` (`b0841e8c…`) and libplacebo `v7.387.0` (`275f7dea…`), refuses anything but these commits, builds with meson against the system FFmpeg, and installs into `~/.local/opt/mpv` (staged, then swapped in one step). The system mpv is not touched.
2. libplacebo is a meson subproject, linked statically (mpv's README). `cplugins` is off, so mpv is not linked with `-rdynamic` and exports only what a linked library asks for (see the findings: that still includes the libplacebo functions libavfilter imports). X11, VDPAU, CUDA, SDL and disc/archive inputs are off (ADR-001); VA-API is on only for its dmabuf interop (findings); Wayland, EGL/GL, Vulkan, DRM/GBM, PipeWire/Pulse/ALSA, libcurl and LuaJIT are required (`enabled`), so a missing header fails the build instead of quietly dropping a feature.
3. The hub uses `~/.local/opt/mpv/bin/mpv` when it is there (read at hub start; `PITV_MPV` overrides, `PITV_MPV=mpv` forces the system one), asks the binary once for `--list-options`, and passes `--curl-max-request-size=10485760` (yt-dlp's `http_chunk_size`) only to an mpv that has it. With the Pi's FFmpeg 7.1 the option does nothing, because mpv keeps its curl backend off (findings); it takes effect once mpv runs with FFmpeg 8. It always passes `ytdl_hook-all_formats=no`, because 0.42 changed the default to every format as a track. `pitvctl doctor` shows the path.

**Consequences.** Building takes about a minute on the Pi (55 to 75 s measured) and the -dev packages stay installed for rebuilds. mpv is no longer updated by apt: a security fix means bumping the pins and running `mpv-build` again. Going back is deleting `~/.local/opt/mpv` (or `pi/uninstall.sh`) and restarting the hub. `prefer_hls` stays the default (findings).

**Findings on the Pi (2026-12-19, headless: no picture or sound; raw output in `tmp/ytresearch/`, not committed).**
- The build: mpv 0.42.0, libplacebo 7.387.0 (static), Raspberry Pi FFmpeg 7.1.6+rpt1, 7.3 MB, features include libcurl, LuaJIT, Wayland, EGL, Vulkan, DRM/GBM, PipeWire; no X11 in the build (the X11 libraries `ldd` lists come with the system FFmpeg, as for the system mpv). A second `mpv-build` run reports "already done"; new pins or meson options rebuild.
- **Exported libplacebo symbols:** the binary exports the 64 libplacebo functions that the system libavfilter imports; GNU ld 2.44 exports them for that library even with `-Wl,--exclude-libs,ALL` (tried). So FFmpeg's libplacebo video filter would call libplacebo 7.387 with 7.349's structures. Pi TV never uses that filter; mpv renders through its own libplacebo. Avoiding it entirely would need renamed symbols or an FFmpeg of our own: not worth it.
- **The curl backend stays off with FFmpeg 7.1.** mpv 0.42.0 enables it only for libavformat ≥ 62.15.101 (or specific 8.0/8.1 backports): older lavf closes nested I/O of sub-demuxers with the wrong function on the error path of opening (FFmpeg PR 23082, merged into master 2026-05-16, not backported). The Pi has libavformat 61.7, so mpv reads through FFmpeg's HTTP and `--curl-max-request-size` changes nothing: a local Range server saw one open-ended `bytes=0-` request with the option set, and YouTube still came at 0.8 MB/s. With `--curl-enabled=yes` the requests were split (4 MiB ranges) and a direct YouTube stream came at 34 to 54 MB/s (the whole video cached in about 2 s), but the bug is on failed or aborted opens, which a refused HLS segment produces, so the hub does **not** force it.
- **YouTube, headless, same afternoon:** HLS on 0.42 8 of 8, time to first frame 2.5 to 3.2 s (median ~2.8 s; on 0.40 3.25 to 3.8 s). Direct on 0.42 6 of 9 (the other three: the same bad-extraction 403 as on 0.40), first frame ~2.05 s; direct on 0.40 3 of 4. 0.42 reads an HLS playlist once where 0.40 fetched it twice (~0.3 s each), which is the gain.
- **`available_at`:** with yt-dlp's default client (no `visionos`), 0.42 now plays, after waiting 9 and 33 s for the stream; `visionos` stays.
- **Decision from the findings:** keep `prefer_hls: true`; do not force the curl backend; keep passing the request size for a later FFmpeg 8.
- **On the TV (same evening):** `gpu-next` on `waylandvk`, full screen, OSD and remote keys as with 0.40; `frames.py` passes (1080p60 0.03 %, CPU 19 % against 0.40's 23 %); `share_to_frame.py` p50 2.93 s, p90 3.13 s. **HEVC was `drm-copy`** (decoded in hardware, then copied to memory), where 0.40 shows it without a copy (`drm`): mpv builds its libplacebo dmabuf interop (`video/out/hwdec/dmabuf_interop_pl.c`) only with the VA-API feature. So VA-API is enabled (DRM and Wayland backends, X11 off; the Pi has no VA-API driver, the feature is only for that interop) and `libva-dev` is a build dependency.
- **Xwayland:** with `hwdec=auto-safe`, H.264 made both 0.40 and 0.42 probe CUDA, VA-API and VDPAU; FFmpeg's VDPAU probe opens X display `:0`, and labwc then starts Xwayland (86 MB) and keeps it. `hwdec-codecs=hevc` (mpv.conf) limits the search to the one codec the Pi decodes in hardware: no probes left, first frame unchanged.
- **VA-API rebuild (2026-12-20), on a synthetic 1080p30 HEVC clip (no real file was left from E04-S01, so one was generated with `ffmpeg testsrc` and deleted after):** `hwdec-current=drm`, `hwdec-interop=drmprime`, `current-vo=gpu-next` — same zero-copy path as mpv 0.40. `ldd` also shows `libva-x11.so.2` linked even with `vaapi-x11=disabled`; that is libva's own dynamic winsys loader pulling in all its backends, not mpv's video output (X11 stays off, ADR-001).

## ADR-022 — "Open in YouTube": YouTube links can open in the YouTube TV app (VacuumTube); mpv stays the default

**Status.** Accepted 2026-12-20 (owner decision). Built and checked on the Pi the same day (E13-S10); the spike findings and measurements are at the end.

**Context.** ADR-002 plays every handed-off link in mpv, because YouTube in a browser decodes on the CPU and struggles on the Pi 5. The owner also wants to open a YouTube link in the YouTube app on the TV: their account, subscriptions, history, YouTube's own TV interface and its "Up next". The YouTube tile (E13-S03) already runs VacuumTube, an Electron wrapper of `https://www.youtube.com/tv`. Its README and `src/index.js` (read 2026-12-20, v2.1.x) say:
- `vacuumtube [--fullscreen] --deeplink <url>` (or a last positional `<url>`) opens that video in the TV interface. `--deeplink` always takes the next argument, so a URL is never read as a flag. `youtu.be` links and bare `v=ID` work too.
- It is single-instance (`requestSingleInstanceLock`): a second launch hands its deeplink to the running window (`second-instance` → `webContents.send('deeplink', …)`) and quits.
- There is no `vacuumtube://` protocol handler and no environment variable for a video.
- A "Device Discoverability" setting (DIAL) lets the phone's YouTube app cast to it. It is not in `src/index.js`, so it is unverified.

**Decision.**
1. **New play mode `app`.** `POST /api/v1/play` (and the WebSocket `play` command) takes `mode: "app"` and an optional `app` (an `apps.yaml` id). The hub opens the normalized link in the first app whose `open_urls` matches it (or the named one), and answers `result: "opened_in_app"` with `app`. `auto`, `now` and `queue` stay mpv-only, and `default_share_mode` keeps its default.
2. **Apps declare which links they open.** An `apps.yaml` entry of kind `command` gets two optional fields:
   - `open_urls`: a list of URL prefixes, matched against the router's normalized URL (architecture.md §5.1). The default `youtube` entry lists `https://www.youtube.com/watch?` and `https://www.youtube.com/playlist?`. Shorts, live and `youtu.be` links are normalized to `/watch`, so they match. `music.youtube.com` links and channel pages do not match.
   - `url_args`: argv items added after `command`, where exactly one item is the whole string `{url}`. Default for `youtube`: `["--deeplink", "{url}"]`, after the entry's own `command` (`["vacuumtube", "--ozone-platform=wayland", "--fullscreen"]`, see the spike findings for why those two flags).

   Both fields are required together. `{url}` may appear only as a whole item of `url_args`, never inside `command`. The value put there is the normalized URL, which always starts with `https://`, so no shell is involved and the URL cannot be read as an option (FR-SEC-06 holds: only `apps.yaml` entries run).
3. **The hub decides the order of the choices, and the clients show them in that order.** `GET /api/v1/play/options?url=<text>` returns the normalized URL and the ordered choices. For a link that an installed app opens, `{"mode": "app", "app": "youtube", "title": "YouTube"}` comes first, followed by Play now, Add to queue and Open in browser. For any other link the list is the classic three, in today's order. The iOS share sheet, the Android share dialog and the web client's link screen show what they get, so the three clients cannot drift apart. If the call fails, takes longer than 2 s, or the hub is older (`404`), the client shows the classic three.
4. **Availability goes through a backend.** An app is offered only when `ProcessBackend.available(command[0])` is true: `shutil.which` on the Pi, always true in fake mode (ADR-011). So the option disappears when VacuumTube is not installed, and the fake hub offers it for client tests.
5. **One player at a time.** Opening a link in the app pauses mpv the way Home does with `home_behavior: pause`, so the phone can go back to it. Starting mpv playback (and resuming a paused mpv) pauses the app first, and so does Home (unless `home_behavior: background`). The mechanism is the app's MPRIS media session on the session bus (`busctl --user`), through a new `MediaSessionBackend` with a fake (ADR-011): `Pause` is idempotent, unlike the media key, which toggles and whose state the hub cannot read. While the app is in front, the phone's play/pause toggle goes out as the media key to the app, not to the paused mpv behind it.
6. **The light-Pi rule holds.** VacuumTube runs only while it is used and is never an always-on component. The hub's idle budget (NFR-PERF-05) must stay the same with the app open. Chrome DevTools remote debugging (`--remote-debugging-port`), which the measurement tool uses, is never part of an `apps.yaml` entry. Only `tools/perf/app_playback.py` passes it, bound to 127.0.0.1, for the length of a measurement run.

**Consequences.**
- App playback decodes on the CPU in Chromium. YouTube picks the format and resolution, and Pi TV's codec order, SponsorBlock and retry logic do not apply. The app shows YouTube's ads.
- While the app plays, the hub has no now-playing data (title, position, seek, speed). The phone controls the app with the D-pad and with the media keys that the remote's Play/Pause button sends when mpv has nothing loaded. The Now Playing screen stays idle.
- The app has to be signed in once on the TV (`[manual]`).
- VacuumTube comes from a GitHub `.deb` and is not updated automatically. A YouTube TV change can break it independently of yt-dlp. Updating it is a follow-up for the `vacuumtube` installer step.
- Old phones that talk to a new hub never see the new mode. New phones that talk to an old hub fall back to the classic three choices.

**Alternatives considered.**
- *Brave with `youtube.com/tv` and a TV user agent:* possible later as a second `open_urls` app, but Brave has no deeplink flag and loads the page itself, so it is not the default.
- *Cast from the phone's YouTube app to VacuumTube (DIAL):* needs no Pi TV code and is complementary. The spike part of E13-S10 checks whether it works and records the result. It cannot be reached from the share sheet or Pi TV's own apps.
- *yt-cast-receiver with mpv (E13-S08):* would keep mpv but is work in progress upstream, so it stays in the backlog.

**Spike findings (E13-S10, Pi 5, VacuumTube 2.1.1, labwc 0.20.2, 2026-12-20).**
- **`--deeplink` plays at once.** Cold start with `--deeplink 'https://www.youtube.com/watch?v=…'` shows that video playing (not its page) in about 2 to 4 s to a window. A second `vacuumtube --deeplink …` while it runs exits after 0.5 s, switches the open window within about 3 s and leaves one window and the same 9 processes. `t=90` and `t=1m30s` both start at about 1:30, `watch?v=…&list=…` and `/playlist?list=…` play (a playlist link needs `whole_playlist`, so app mode keeps the `list`). Shorts, live and `youtu.be` links are normalized to `/watch` by the router first. YouTube's page URL becomes `youtube.com/tv#/watch?v=…`.
- **Sign-in** is kept by VacuumTube's profile: the account chooser showed the owner's account after the app was closed and started again. (Not checked across a hub restart; the app is a child of the hub, so a deploy closes it.)
- **Native Wayland.** No Xwayland process, windows show up with `app_id` `rocks.shy.VacuumTube`.
- **Sound.** PipeWire's stream state is not a usable "paused" signal (it stayed `running` while paused). The media key, Space and OK each toggle the video (read from the page's `<video>`), but a toggle needs the state. The app registers `org.mpris.MediaPlayer2.chromium.instance<pid>`: `PlaybackStatus` follows the page, `Pause` is idempotent, `Metadata` has the title and length. That is the mechanism (decision 5). Home alone leaves the app playing behind the launcher, with sound.
- **Remote keys in the app.** D-pad and OK work. Back leaves the player (video paused) and on YouTube's home screen goes on to quit the app after the fourth press, which brings the launcher back. Play/Pause: the media key works.
- **Full-screen was the surprise.** The hub's environment has `DISPLAY=:0` (ADR-021). With it, VacuumTube started from the hub was a windowed, decorated window about half the time. VacuumTube also *remembers* its own full-screen setting (`config.fullscreen`, written on every enter/leave event), and the labwc rule `ToggleFullscreen` for it (E13-S03) then raced with that setting, so the window came up in the opposite state every other launch. The same bug affected the YouTube tile. Fix: the default entry runs `vacuumtube --ozone-platform=wayland --fullscreen` (`--fullscreen` is a "forced" mode that is not remembered; the browsers already got the Wayland flag for the same reason in E13-S01) and the rule was removed from `pi/labwc/rc-pitv.xml.block`. Checked: 4 cold starts and a tile launch through the hub, all full-screen. `labwc` has no non-toggling full-screen action.
- **Not done here:** the phone's own YouTube app Cast button (DIAL, "Device Discoverability") needs the phone; no code depends on it.

**Measurements (E13-S10, 2026-12-20, `tools/perf/app_playback.py`; details and the mpv comparison in `testing.md` §6).**
- **Start:** cold 2.67 s p50 (5 runs), warm handoff 1.36 s p50. Faster than mpv's 2.9 to 3.0 s because there is no yt-dlp step.
- **Playback:** YouTube's automatic quality picked 1280x720 at 60 fps. **2.3 to 3.7 % of frames dropped** (mpv: 0.03 % at 1080p60), the app used about one full core (machine 28 to 33 %) and 490 to 557 MB (PSS, growing about 7 MB a minute over the 10 minutes), 41 to 44 C, no throttling, no swap. This is the Chromium software-decode cost the Consequences section expected. Not tried: forcing 1080p through the app's quality menu.
- **Hub idle** with the app open and paused: 0.98 % CPU, 69.9 MB. **Exit** is clean: nothing left after closing, debugging port closed.
- **Decision for the owner:** the app is the right choice for "my account, subscriptions, YouTube's own interface" and the wrong one for the smoothest picture, which stays Play now. The mode is opt-in everywhere, so no change of default is proposed.

## ADR-023 — Page video: a Brave extension and a local-only bridge give the phone control of a video in a web page

**Status.** Proposed 2026-12-21 (owner request). The spike (E13-S11 part A) ran on 2026-12-21 and confirmed decisions 1 to 6 wherever it could look (findings below), with two design changes. It becomes Accepted when the owner-side checks it could not do are recorded: the example site's players A and C, the next-episode control and the ad iframe (the site is behind a Cloudflare check that blocks automated browsers), and whether Player B's quality menu changes the picture on the Pi.

**Context.** The owner watches films on sites whose players are not handed off to mpv: the page embeds third-party players in cross-origin iframes, plays MSE `blob:` streams with token-bound, obfuscated segment URLs, and offers its own menus for voice-over, quality and subtitles. The owner wants the phone's Now Playing to control those videos like mpv videos, with Subtitles, Audio and Quality menus when the player has them. The example film page (looked at 2026-12-21 on the Mac; details in E13-S11, and the site's name in the git-ignored `tmp/page-video/example-site.md`) showed:
- Subtitles are often real `<track>` elements. Setting `textTracks[i].mode` switches them, with no help from the player.
- Brave and Chromium have no `audioTracks` API, and the quality lives inside the player's dash.js or hls.js. Audio (the voice-over) and quality can only be switched through the player's own menu.
- The player sits in a cross-origin iframe, so a script in the top page cannot reach it. Only a script running in that frame can.

**Decision.**
1. **The E13-S07 extension is extended.** A content script in every frame reports its `<video>` elements and carries out a fixed list of operations: play, pause, seek, speed, subtitles through `textTracks`, Fill, and adapter operations. The service worker picks one active page video in the visible tab.
2. **Per-player adapters are data.** Audio, quality and "next episode" use a table of adapters, one per player family, that open the player's menu and click an item, found by stable structure or text. An adapter that does not find its menu reports that kind as unavailable rather than guessing.
3. **A local-only bridge.** The service worker talks to a long-lived native-messaging host (`tv.pitv.page`), which relays to `/api/v1/bridge/page` on the hub's **admin Unix socket**, authenticated with the admin token as `pitvctl` is. The token stays in the host and never reaches the extension or the page. Nothing new listens on TCP.
4. **No DevTools port and no remote script.** Chrome's `--remote-debugging-port` stays limited to measurement runs (ADR-022 decision 6). The hub and the phone send operation names and values, never code. The extension uses no `eval` or remote code (MV3). FR-SEC-06 holds.
5. **One `state.playback`, two players.** The hub reports the page video as `player: "page"` in `state.playback` while the browser is in front, and mpv otherwise. Older clients still see the title and position and can play, pause and seek. The new optional `tracks` field (subtitles, audio, quality) and the `select_track` op serve mpv too, from its `track-list` (FR-PLAY-13).
6. **One player at a time**, as in ADR-022 decision 5. Starting mpv pauses a playing page video, and Home pauses it as it pauses mpv.

**Consequences.**
- Play, pause, seek, speed and subtitles work on most pages with a normal `<video>`. Audio and quality work only for listed player families, and an adapter can break when a site changes its player. `pitvctl page dump` exists to make new and fixed adapters quick to write.
- The browser still decodes on the CPU. mpv's Play now stays the smoothest picture for anything yt-dlp can play.
- Full-screen cannot be requested without a user gesture, so the phone gets Fill (CSS) plus the existing F11 key.
- The extension needs host access to all sites in the owner's Brave profile. It reports only video state, page URL and title to the hub. The hub logs only the host. It all stays on the LAN (NFR-PRIV-01).
- ADR-002 is unchanged. No handed-off link is moved into the browser by this feature: it controls a video that the user opened in the browser.

**Alternatives considered.**
- *Chrome DevTools protocol (`--remote-debugging-port`):* it reaches every frame with no extension, but any local process could then drive the browser and read its cookies. It is rejected, as in ADR-022.
- *Brave's MPRIS media session:* play, pause and position, with nothing to install. It has no subtitles, audio or quality, and it may not cover iframes. The spike records it as a fallback.
- *Grabbing the stream and handing it to mpv:* mpv's own track menus would then apply. The streams seen are token-bound MSE with obfuscated segment URLs, so this is not general. FR-PLAY-03 already opens what mpv can't play in the browser.
- *An extension WebSocket straight to the hub's TCP port with a device token:* simpler, but the token would sit in the extension's storage, where any page-side bug could reach it. Rejected in favour of the host.

**Spike findings (E13-S11 part A, Pi 5, Brave 159.1.101.63, labwc, 2026-12-21).** The prototype was a throwaway MV3 extension (service worker, content script in all frames), a Python native host that relays to the hub's admin socket, and a test page with a `<video>` in a cross-origin iframe (`127.0.0.1:8781` top page, `localhost:8782` player). It ran in a second Brave with a temporary profile and `--remote-debugging-port` for measuring only (ADR-022 decision 6). The prototype lives in the git-ignored `tmp/page-video/spike/`. The example site's name stays in `tmp/page-video/example-site.md`.

- **Installing the extension: `--load-extension` works.** Brave 159 accepts `--load-extension=<dir>` on its command line, and the service worker was running 12 s after launch. No `--disable-features=...` workaround and no "Load unpacked" are needed. **Design change:** the installer adds `--load-extension=<path>` to the Brave command in the generated config (the `brave-extension` step of part D). The unpacked extension id is derived from the absolute path (first 32 hex digits of SHA-256, mapped to `a` to `p`), so the host manifest's `allowed_origins` can be rendered without opening the browser (checked: the derived id equals the id Brave reported). The flag is not tied to a profile, so it should work for the owner's persistent profile, but only a temporary profile was tried. If the owner already loaded the E13-S07 extension by hand, remove that copy, or the same extension exists twice.
- **Native-messaging manifests are read from Brave's default config directory, even with `--user-data-dir`.** With a temporary `--user-data-dir`, a manifest in `<that dir>/NativeMessagingHosts/` was not found ("Specified native messaging host not found."). It worked from `~/.config/BraveSoftware/Brave-Browser/NativeMessagingHosts/`. **Design change:** part I's Playwright test cannot put the manifest in its own temporary profile dir as planned. On Linux the default directory follows `XDG_CONFIG_HOME` (set it to a temporary directory for the test process); where Playwright's Chromium looks on the Mac was not checked, so part I verifies it first.
- **One port, one host process.** Every `connectNative` call starts its own host process (two ports were two processes). The worker keeps exactly one port.
- **Transport.**
  - When Brave is stopped (SIGTERM), the host sees EOF on stdin and exits at once: no host process was left.
  - After `systemctl --user restart pitv-hub` the host reconnected to the hub 4.0 s after losing it (the hub was down for those seconds, and the host retries every 1 s). The worker's port was never affected (same worker start time before and after).
  - The hub's WebSocket closes a connection that is silent for 15 s (close code 4408). The prototype host first had no keepalive and was cut every 16 s. **For part B:** the bridge route must not apply the 15 s application-level timeout, or the host must send the protocol `ping` every 5 s. Protocol-level WebSocket pings are enough for the bridge, so the route has no extra timeout.
  - **2 hours with the port open: the worker stayed alive.** A tick from the host every 30 s and an answer from the worker: 244 round trips over 121.5 min, the longest gap 30.0 s (the interval itself), **one** worker life (it was 7291 s old at the end, so it was never stopped and restarted), one host process. Without a native port an MV3 worker is stopped after about 30 s of idling. The page was open with the video **paused** (the run was about the port, and playback only adds activity); the 1080p playback runs above were 85 s long.
- **Browser rules for scripts without a user gesture** (content script in the cross-origin iframe, started from the service worker; user clicks were real pointer clicks through `wlrctl`):
  - `video.play()` with sound: refused (`NotAllowedError`) on a page nobody has clicked. Allowed once the user has clicked in the frame, or in the top page when the iframe carries `allow="autoplay"`. A click on the top page does not help an iframe without `allow`. With `--autoplay-policy=no-user-gesture-required` it works everywhere, including an iframe without `allow` and no click. It lets every site autoplay with sound. **Decided by the owner 2026-12-23: the flag is not added.** The owner clicks the page's play button to start a film, which gives the frame activation, and the "blocked" toast covers the rest.
  - `element.requestFullscreen()`: refused (`TypeError: Permissions check failed`) with no activation. It worked 1 s after a real click and was refused again 12 s later, because full-screen needs a fresh (transient) activation. So the plan stands: Fill (CSS) plus F11.
  - `textTracks[i].mode = "showing"`: works with no gesture at any time, and cues load (2 cues in the test, 1671 on the example film's English track).
  - A synthetic `element.click()` on a menu item: works with no gesture (the item's handler ran). This is what the adapters use.
- **MPRIS is a usable fallback.** Brave registers `org.mpris.MediaPlayer2.brave.instance<pid>` and it covers a video inside a cross-origin iframe. With the video playing: `PlaybackStatus` was `Playing`, `Position` and `mpris:length` were right, `xesam:title` is the **top document's title**, `CanPause` and `CanSeek` were true, and `Pause`, `Play`, `Seek` and `SetPosition` all worked. While nothing had played, the player existed with status `Stopped` and length 0. It has no subtitles, audio or quality, no artwork was seen, and a page can hold several players. No code depends on it. If the extension is not connected, the hub could use it for play, pause, seek and position only.
- **Cost** (1080p30 H.264 test clip generated with `testsrc2`, looped, in an iframe, 60 s after a 25 s settle, `tools/perf`-style `/proc` sampling; one run each):

  | | Brave renderer | GPU process | Brave browser | Brave total | dropped frames after 25 s |
  |---|---|---|---|---|---|
  | without the extension | 49.1 % | 16.2 % | 2.6 % | 69.0 % | 0 |
  | with the extension (content script in every frame, native port open) | 49.6 % | 16.1 % | 2.4 % | 69.1 % | 3 |

  The difference is inside the noise: about 0.5 percentage points of one core, and the budget in part I is 1. The hub measured 2.4 to 2.9 % of one core in both runs, with Brave playing in front (this is not a hub-idle figure, and the hub-idle run stays in part I). Memory of the extension was not measured reliably (the first RSS numbers used the wrong page size: the Pi 5 kernel has 16 KB pages), so part I measures it with PSS.
- **The example site (Player B only; players A and C could not be opened).** The film page sits behind a **Cloudflare Turnstile check** that answers an automated browser (headless Chromium) with 403. The check was not bypassed. Players A and C answer 404 outside the page. Only the owner, in a normal browser, can pass the check, so the "inside the real page" items stay open (owner steps in E13-S11 part A). Player B (`player-venom` 0.3.8 on dash.js) opens on its own and was probed in Chromium on the Mac:
  - Frame: the `<video>` is in the embed document itself (one iframe below the film page), with **no shadow roots**. It has `controls=false`, plays an MSE `blob:`, and `'audioTracks' in video` is false.
  - **Subtitles:** 5 `<track>` elements, all `disabled` at first. Setting `textTracks[i].mode` works, but the player's own menu does not follow it. Clicking the player's menu item sets the tracks itself (the chosen one `showing`, the others `hidden`) and marks the item active. **Adapter rule:** for subtitles use the player's menu item whose text equals a track's `label`, so the menu state and the browser state agree. The generic `textTracks` route stays as the fallback.
  - **Voice-over (audio):** a dropdown at the top left (`.dropdown_ .head_`, three entries on this film). Clicking the head opens the list (`.dyn_ .menu_`). A click on the second entry changed the head's text to that entry and playback went on from the same position (613.5 s to 615.0 s a second later, no reload, no pause).
  - **Quality and the other settings:** one gear button (the one holding `span.quality_`). Its menu is rebuilt each time it opens, with sections in this order: quality, speed, subtitles, scale (fit or fill), then links. Section titles are partly localized (English `quality`, `subtitles`, Russian `Масштаб`), so an adapter must not match on them. **Adapter rule:** recognize options by content: quality options match `^\d{3,4}p$`, speed options are numbers, and the subtitle options are Off plus the track labels. A synthetic click on `1080p` marked it active and playback continued from the same position. **Open:** the picture stayed 864×360 for 40 s after the click in headless Chromium, so a quality change did not show. Check it on the Pi with a real playback.
  - **Class names** carry a 3-character build hash (`item_151`, `bgFill_2kK`, `active_2WE`). The prefix before the underscore is stable within a build; the adapter matches `[class*="item_"]` and `[class*="active_"]` and never a full class name.
  - Controls are hidden until the pointer moves (Playwright's real click found them "outside of the viewport"), but a script's `element.click()` does not need them visible.
  - Tooltips of the control bar: Share, Pause, Picture in Picture, Mute, Settings, Fullscreen. **No "next episode" control** on this film (it is a single film). A series is not covered.
- **Owner feedback on the real players (2026-12-23).**
  - The example site's first player (the one behind the token) is PlayerJS with a bar above it: season, episode and voice-over as plain button lists, and a "next episode" button. Adapter `playlist-bar`. A click on a hidden entry works, so nothing is opened. Its own settings (quality, subtitles) are drawn by PlayerJS and are not read yet.
  - In `player-venom` a series has three dropdowns built alike. The adapter tells season and episode from voice-over by the text of their entries, and opens the dropdown its entries are in.
  - "Fill screen" left the browser's bars on the TV, so the phones' switch is now "Full screen": Fill, then F11 unless the window already is full screen.
  - Subtitle settings work on any `<track>` subtitles that the browser draws itself (checked on the Pi: size, color, height). A player that draws its own subtitles is not affected.
  - The third player is left out (owner).
  - Brave that the hub started writes to a pipe of that hub. After a hub restart the native host's next log line raised inside its retry loop, and it never reconnected. It now drops a line nobody reads (test added; checked on the Pi with two restarts).
  - Brave keeps the extension's service worker cached: a changed `background.js` did not run even with a higher manifest version and a browser restart. Content scripts are read fresh. See `known-bugs.md`.
- **Implementation (E13-S11 parts B to I, 2026-12-22).** Built as decided, with these differences:
  - There is no generated Brave command on the Pi, so the installer writes the extension's folder to `~/.config/pitv/browser-extension` and the hub adds `--load-extension` when it starts Brave. A Brave started from the desktop menu does not load it.
  - The bridge route has no application-level timeout; uvicorn's WebSocket pings (20 s) on the admin server notice a dead host.
  - The player adapters are tested against a saved page structure in a real Chromium (`hub/tests/page_video/`), not in Deno, which has no DOM.
  - The extension test runs on the Mac with Playwright's Chromium in a temporary home, where it finds the native-messaging manifest; nothing touches a real profile.
- **Not covered, owner steps:** players A and C inside the real page, the ad iframe and Brave's ad blocking, "next episode" for series, and the further sites. `tmp/page-video/spike/pi/dump_frames.py` (git-ignored; it prints every frame's video, text tracks, shadow-root count and menu labels, through the measurement DevTools port) is ready to run on the Pi while the owner has the real page open and has passed the check on the TV.

## ADR-024 — The YouTube app as a third player: MPRIS and the app's own shortcuts

**Status.** Accepted 2026-12-30: the spike ran on the Pi (findings below) and the design holds with the changes listed there. Decision 4's example no longer applies to speed, which the hub can read.

**Context.** ADR-022 left the YouTube app (VacuumTube) without now-playing data: the phone has a play/pause toggle and the D-pad. The owner wants more convenient controls. Read-only checks on the Pi (VacuumTube 2.1.1, 2026-12-28) showed that the app's MPRIS session has the title, artist, artwork, length and position, and reports that it can seek and go to the next and previous video. Its minimum and maximum rate are both 1, so MPRIS offers no speed. VacuumTube's source has shortcuts for subtitles (`C`) and speed (`A`, `D`, `P`).

**Decision.**
1. **`state.playback` gets a third player, `app`**, active while a link-opening app is in front and its session has a video.
2. **MPRIS carries what it can:** state, position, play, pause, seek, next, previous.
3. **The app's shortcuts carry subtitles on/off and speed steps.** The keys are data in `apps.yaml` (`player_keys`). The phone names an operation, never a key (FR-SEC-06).
4. **The hub says which controls exist** (`app_player.controls`), and clients show only those. State the hub cannot read (speed, subtitles) is not shown.
5. **The D-pad stays the main surface** in front of the app, with the player as a strip.

**Consequences.** Nothing new is installed and nothing new listens on the network. Speed and subtitles are blind toggles, seen only on the TV. A VacuumTube update can change its shortcuts, which `apps.yaml` can follow. The hub has one more thing to poll, limited to the time the app is in front and a client is connected.

**Findings so far (Pi 5, VacuumTube 2.1.1, 2026-12-28, read only).**
- **Reading the session.** `GetAll` once a second: a `busctl` process per read cost 0.97 % of one core (the hub's whole idle budget, NFR-PERF-05); a long-lived `busctl monitor` cost 0.00 % but has no position (6 `PropertiesChanged` in 60 s); one open D-Bus connection with `dbus-fast` cost 0.06 %, and 0.05 % through the hub's own backend. **So the hub reads over `dbus-fast`** (new in the `linux` extra) and keeps `busctl` for commands.
- **Artwork** is a `file:///tmp/.org.chromium.Chromium.*` PNG, 150x112, about 27 KB, mode 0600. A phone cannot open it, so the hub serves it (authenticated, `GET /api/v1/artwork/{id}`). It is small, so it looks soft in the full player.
- **End of a video:** YouTube goes on to the next one and the session never says `Stopped`. For a second or two it shows the title "YouTube on TV" (the page's), no artwork, position 0 and already the next length. So a video needs artwork too, and the last one is held for 4 s.
- **Position** advanced correctly while playing. `Rate`, `MinimumRate` and `MaximumRate` were 1.

**Findings, second part (same Pi, 2026-12-30, with the hub deployed; each seen in a TV screenshot or in the position).**
- **`SetPosition` works**, paused and playing, and YouTube's own bar agrees. **`Seek` does not:** it answers success, does not move and pauses the video. The hub never calls it.
- **Position and length are wrong after the app changes video by itself.** After `next` and after picking from "Up next", both were shifted by the same amount (1089 s and 1170 s on videos of 862 s and 808 s), while `SetPosition` takes time within the video. The shift cannot be read from the session and does not follow from the old video's position. A link opened through `--deeplink` has no shift, also in a running app and when YouTube resumes it part-way. **So** position, length and seek are offered only for a video first seen below 5 s or opened by the hub.
- **`Rate` follows the app's speed keys** (1.0 → 1.5, position 15 s in 10 s; 0 while paused). The hub reports it as `speed`.
- **Shortcuts** `A`, `D`, `P` work during playback. `C` turns subtitles on and off; when the app starts with them on, the first `C` does nothing.
- **When a video ends for the phone:** YouTube's home screen and an error screen report `Stopped`, so the player leaves at once. On the "Up next" screen the session stays `Paused` with the old video.
- **Live streams** (two checked) reported a length of 50400 s and a position near 46800 s; a seek by those numbers went somewhere else. The hub shows them as live, without position or seek. A real video of exactly 14 h would be treated the same.
- **`Next`** goes to the next video. **`Previous`** did not leave the current video in either try.

**Alternatives considered.**
- *YouTube's Lounge API* (the protocol behind casting; the `pyytlounge` library has seek, speed, subtitles and skip ad): commands go through `www.youtube.com/api/lounge`, so this breaks NFR-PRIV-01 for the hub. It is also undocumented, and that library has no quality or audio choice. Rejected.
- *Cast from the phone's own YouTube app:* needs no code. The app's discovery is on and answers on the Pi itself. Not tested from a phone. It stays available next to this.
- *Reading the page through DevTools:* ADR-025.

## ADR-025 — A private DevTools pipe to the YouTube app, for its subtitle, audio and quality menus

**Status.** Proposed 2026-12-28. **Not approved.** The spike in E13-S13 part A runs first, then the owner decides. Until then ADR-022 decision 6 stands in full.

**Context.** Neither MPRIS nor VacuumTube's shortcuts can list or choose subtitles, audio tracks or quality. YouTube's player object in the page has methods for them. ADR-022 decision 6 and ADR-023 decision 4 rule out `--remote-debugging-port`, because any local process could then drive the browser and read its cookies. Chromium's `--remote-debugging-pipe` uses two inherited file descriptors instead of a port. Electron's source supports it.

**Proposed decision.**
1. The hub starts the YouTube app with `--remote-debugging-pipe` and keeps the only other end. No port is opened. The ban on the port stays, and Brave is not affected.
2. The hub runs only scripts from its own source. The network sends operation names and values. Values are checked against the lists the app reported.
3. The hub reads only the state of the player. It never reads cookies, storage or account data.
4. Without the pipe, everything of ADR-024 still works.

**Consequences.**
- The hub process could technically do anything in the signed-in YouTube page. This is the price the owner has to accept: a flaw in the hub would reach the owner's YouTube session.
- The player object is not a public interface. YouTube can change it at any time.
- The app's life is tied to the hub's: when the pipe closes, the app is expected to quit (to be checked).

**Open questions for the spike.** Whether VacuumTube works with the pipe at all, whether subtitles, audio and quality can really be set, and what a hub restart does. The Mac test showed the methods, a quality list and a working speed change, and nothing more.

**Alternatives considered.**
- *Stay with ADR-024:* the menus are still reachable with the D-pad on the TV. This is the fallback.
- *A fork or patch of VacuumTube with its own local interface:* no DevTools, but a build to maintain for every release.
- *Driving YouTube's on-screen menus with key presses:* blind, and it breaks with every layout change.
