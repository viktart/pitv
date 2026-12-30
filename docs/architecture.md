# Pi TV — Architecture

Read `requirements.md` first. Decisions and their reasons are in `decisions.md` (ADR-xxx). The phone ↔ Pi contract is in `api-protocol.md`.

## 1. System overview

```mermaid
flowchart LR
  subgraph Phone["Phone: native iOS app (SwiftUI) or Android app (Compose)"]
    APP["Pi TV app<br/>(UI + PiTVKit / :core)"]
    SHX["Share target<br/>(PiTVShare / ShareActivity)"]
    SS[("Secure store<br/>Keychain / Keystore")]
    APP --- SS
    SHX --- SS
  end

  subgraph Pi["Raspberry Pi 5 · Raspberry Pi OS · labwc (Wayland)"]
    HUB["pitv-hub<br/>(Python, asyncio)"]
    CLI["pitvctl"]
    LAUNCH["Launcher<br/>(Flex Launcher)"]
    OVL["pitv-overlay<br/>(GTK4 layer-shell)"]
    MPV["mpv + yt-dlp + Deno"]
    BR["Brave / DRM browser"]
    UX["UxPlay"]
    SCR["scrcpy + adb"]
    GAME["Steam Link / Moonlight"]
    SYS["uinput · wtype · wlrctl<br/>wpctl · cec-ctl · grim"]
    AVAHI["Avahi (mDNS)"]
    HUB --> MPV & BR & UX & SCR & GAME & SYS & OVL
    LAUNCH -- "tiles run" --> CLI --> HUB
  end

  APP -- "HTTP + WebSocket (LAN)" --> HUB
  SHX -- "HTTP POST /play" --> HUB
  APP -. "mDNS _pitv._tcp" .-> AVAHI
  Mac["Mac (dev)"] -- "SSH" --> Pi
```

**Principles**

1. **The Pi does the heavy lifting; the phone sends intents.** The phone sends a URL, a key or a pointer delta. The Pi fetches and plays the media itself at TV resolution.
2. **Native everywhere and no browser in always-on paths.** Video plays in mpv and the launcher is native. A browser runs only when the user opens a web tile.
3. **Stay on the stock desktop.** Everything works inside the default labwc Wayland session (ADR-001).
4. **Hardware behind interfaces.** Every OS interaction is a backend with a fake, so the hub and the app can be built on a Mac (ADR-011).

## 2. Components

### 2.1 On the Pi

| Component | Tech | Responsibility |
|---|---|---|
| `pitv-hub` | Python 3.13, asyncio, FastAPI + uvicorn, pydantic v2 | HTTP + WebSocket API, pairing/auth, state and event bus, orchestration of all backends |
| `pitvctl` | Python (same package), Typer | CLI for humans, SSH sessions and launcher tiles; talks to the hub over a local admin socket |
| Launcher | Flex Launcher (SDL2, arm64 .deb), config generated from `apps.yaml` | 10-foot home screen; contingency: `pitv-launcher` in GTK4 (ADR-003) |
| `pitv-overlay` | Python + GTK4 + gtk4-layer-shell, persistent helper | Toasts, volume bar, loading, pairing code above all windows (ADR-012) |
| Video | mpv + yt-dlp (`yt-dlp[default]`, includes yt-dlp-ejs) + Deno | Playback, spawned per session with a JSON IPC socket (ADR-002) |
| Browser | Brave (default), Chromium/Chrome for DRM tiles | Web tiles and general browsing (ADR-009) |
| Browser extension "Pi TV" | Manifest V3 in `pi/native-host/extension/`, loaded into Brave by the hub | "Play on TV" (FR-PLAY-16) and reporting and controlling a video in a web page (FR-PLAY-18, ADR-023) |
| Page host | `pitv-page-host.py`, started by Brave (native messaging) with the hub's Python | Relays the extension to the hub's admin socket. Runs only while Brave does |
| Input | `/dev/uinput` via python-evdev, plus `wtype` for Unicode text | Virtual keyboard + pointer (ADR-005) |
| Windows | `wlrctl` (wlr-foreign-toplevel-management), labwc keybinds as fallback | Focus, minimize and close windows for Home/Desktop (ADR-010) |
| Audio | PipeWire/WirePlumber via `wpctl` | Volume, mute, sink selection |
| TV | Kernel CEC via `cec-ctl` (v4l-utils) | Wake, standby, active source, optional remote passthrough |
| Mirroring | UxPlay (AirPlay), scrcpy + adb (Android) | Screen mirroring |
| Game streaming | `steamlink`, `moonlight-qt` | Launched as tiles |
| Retro games (opt-in, planned E13-S09) | ES-DE frontend + RetroArch with libretro cores | Launched as a tile; nothing always-on |
| Discovery | Avahi static service file | Advertise `_pitv._tcp` (ADR-007) |
| Screenshots | `grim` | Debug screenshots of the TV |
| Web client files | Static ES modules from `web/app/`, served by the hub itself (ADR-015) | Browser remote for phones that have no app: `GET /` and `GET /app/*` on the hub's LAN port, no extra process |
| Units | systemd **user** units + labwc autostart | Start everything inside the graphical session |

### 2.2 On the phone

There are two native apps with the same features and no shared code (ADR-006).

| Concern | iOS (Swift) | Android (Kotlin) |
|---|---|---|
| UI | SwiftUI, Observation (`@Observable`), `NavigationStack` + `TabView` | Jetpack Compose, Material 3, Navigation Compose, ViewModel |
| Core library (shared with share target) | Local Swift package `PiTVKit` (iOS 17 + macOS 14, so `swift test` runs on the Mac) | Gradle module `:core` (plain-Kotlin parts tested on the JVM) |
| Protocol models | `Codable` | kotlinx.serialization |
| HTTP / WebSocket | `URLSession` / `URLSessionWebSocketTask` | OkHttp (HTTP + WebSocket) |
| Async | Swift concurrency (`async/await`, `AsyncStream`) | Coroutines + `Flow` |
| Discovery | Network framework `NWBrowser` (Bonjour + TXT) | `NsdManager` (+ multicast lock while browsing) |
| Secure store | Keychain with a shared access group; App Group `UserDefaults` for non-secret prefs | Android Keystore AES-GCM key + DataStore |
| Share target | `PiTVShare` Share Extension (SwiftUI sheet) | `ShareActivity`, translucent, Compose dialog |
| Project setup | XcodeGen `ios/project.yml` → generated `.xcodeproj` (git-ignored) | Gradle Kotlin DSL + version catalog |
| Lint / tests | SwiftLint · Swift Testing/XCTest · XCUITest | ktlint + Android Lint · JUnit · Compose UI tests |
| Platform extras | App Intents (Shortcuts/Siri), Could | Volume-key control; media notification (Could) |

## 3. Hub internals

```
hub/src/pitv_hub/
  __main__.py            # entry: pitv-hub [--fake] [--config-dir]
  cli.py                 # pitvctl (Typer)
  config.py              # pydantic models for config.yaml, apps.yaml, actions.yaml; reload
  app.py                 # builds services + backends, lifecycle, signal handling
  api/
    http.py              # FastAPI routes /api/v1/*
    ws.py                # WebSocket session: hello, cmd dispatch, ptr channel, heartbeat
    auth.py              # bearer auth, source-IP filter, rate limits
    webclient.py         # static files of the browser client: GET / and /app/*, headers, no way out of the root (E15)
    models.py            # protocol models (single source; exported to JSON Schema)
  services/
    events.py            # in-process event bus (asyncio), state snapshot
    pairing.py           # codes, attempts, lockout, device store (hashed tokens)
    playback.py          # URL router → player/browser, queue, now-playing, retries
    url_router.py        # normalize + classify URLs
    input.py             # key map, text, pointer coalescing, stuck-key safety
    windows.py           # Home / Desktop / TV mode, foreground tracking
    apps.py              # registry, launch / focus / close, supervision
    actions.py           # run configured commands, capture output
    system.py            # volume, sinks, CEC, power, status
    mirroring.py         # UxPlay + scrcpy sessions
    overlay.py           # client for pitv-overlay helper
  backends/
    base.py              # typing.Protocol interfaces
    mpv.py  uinput.py  wtype.py  wlrctl.py  wpctl.py  cec.py
    process.py  uxplay.py  scrcpy.py  overlay_gtk.py  systemctl.py
    fake/                # in-memory fakes for all of the above
```

### 3.1 Backend interfaces (summary)

| Interface | Key methods / events |
|---|---|
| `PlayerBackend` | `start(url, opts)`, `enqueue(url)`, `command(name, *args)`, `get(prop)`, `stop()`; events: `property_changed`, `ended(reason)`, `log(level, text)` |
| `InputBackend` | `key(code, action)`, `combo(keys)`, `pointer(dx, dy)`, `button(btn, action)`, `scroll(dx, dy)`, `release_all()` |
| `TextBackend` | `type_text(str)` |
| `WindowBackend` | `list()`, `focused()`, `focus(app_id)`, `minimize(app_id)`, `close(app_id)`, `set_fullscreen(app_id, bool)` |
| `AudioBackend` | `volume()`, `set_volume(pct)`, `step(delta)`, `set_mute(bool)`, `sinks()`, `set_default_sink(id)` |
| `CecBackend` | `power_status()`, `wake()`, `standby()`, `make_active_source()`; events: `remote_key(key)` |
| `ProcessBackend` | `spawn(argv, env, name)`, `is_running(name)`, `available(executable)` (`shutil.which`; the fake says yes unless told a program is missing), `terminate(name)`; events: `exited(name, code)` |
| `MediaSessionBackend` | `players()` (MPRIS players on the session bus: bus name, program, `Playing`/`Paused`/`Stopped`), `read(bus_name)` (status, position, length, title, artist, artwork, capabilities), `artwork(url)`, `pause` (idempotent), `play`, `seek`, `set_position`, `next`, `previous`. Real, `backends/mpris.py`: listing and commands through `busctl --user`; `read` over one open D-Bus connection (`dbus-fast`, in the `linux` extra), because a `busctl` process a second cost about 1 % of a core. Silences the YouTube app (E13-S10, ADR-022) and shows and controls its video (E13-S12, ADR-024) |
| `OverlayBackend` | `toast(text, level, ms)`, `volume(pct, muted)`, `loading(text)`, `pairing_code(code, seconds)`, `qr(rows, caption, seconds)` (E15-S12: the modules as rows of `0`/`1`, drawn centred by the overlay; the hub encodes it in `qr.py`, so the Pi needs no QR library), `clear()` |
| `MirrorBackend` | `airplay_set(enabled)`, `airplay_status()`, `android_pair(host, port, code)`, `android_connect(host, port)`, `android_start(serial)`, `android_stop()` |
| `SystemBackend` | `reboot()`, `shutdown()`, `status()` |

`PageBridge` (`services/page_bridge.py`, E13-S11) sits next to them: the browser extension's end of a page video, with `tools/fake-page-video.py` as its fake (§5.6).

The fakes record calls and simulate behavior: fake playback advances position once a second and ends at the duration; fake windows track focus; fake audio stores volume.

### 3.2 Session and process model

- Desktop auto-login starts labwc. A marked block in `~/.config/labwc/autostart` runs:
  1. `dbus-update-activation-environment --systemd WAYLAND_DISPLAY XDG_CURRENT_DESKTOP XDG_SESSION_TYPE`
  2. `systemctl --user start pitv-session.target`
- `pitv-session.target` wants `pitv-hub.service`. `pitv-uxplay.service` is optional and toggled by the hub.
- The hub starts and supervises the launcher and `pitv-overlay`, restarting them if they crash.
- mpv is spawned **per playback session** with `--input-ipc-server=$XDG_RUNTIME_DIR/pitv/mpv.sock`. It exits at the end of the queue (FR-PLAY-06).
- All child processes inherit the session environment, so GUI apps and actions can open windows (FR-ACT-03).
- The hub never needs root. System changes happen only in `pi/install.sh`.

### 3.3 Files and locations

| Path | Purpose | Owner |
|---|---|---|
| `~/pitv/` | Deployed repo checkout (code, templates) | deploy script |
| `~/.config/pitv/config.yaml` | Main config (example below) | user |
| `~/.config/pitv/apps.yaml` | Apps registry | user |
| `~/.config/pitv/actions.yaml` | Quick actions | user |
| `~/.local/state/pitv/devices.json` | Paired devices, token hashes (0600) | hub |
| `~/.local/state/pitv/admin.token` | Local CLI admin token (0600) | hub |
| `~/.local/state/pitv/tv-ir.json` | The infrared code set chosen for this TV (E10-S12, 0600) | hub |
| `~/.local/state/pitv/audio.json` | Volume ceiling, start volume, per-output volume and audio delay (E16-S03, 0600) | hub |
| `~/.local/state/pitv/push.json` | Opt-in Apple push: settings and iPhone tokens, never logged (E10-S14, 0600) | hub |
| `~/.local/state/pitv/apns/AuthKey.p8` | The owner's APNs key, only after `pitvctl push enable` (E10-S14, 0600) | hub |
| `~/pitv/web/app/` | Browser client files served by the hub (`web.root`); edit and reload, no build step | deploy script |
| `~/.local/state/pitv/install.log` | Installer log | installer |
| `~/.local/opt/mpv/` | Pi TV's own mpv 0.42 (opt-in, E04-S13, ADR-021); the hub uses it when present, else the system mpv | installer (`mpv-build`) |
| `~/.cache/pitv/mpv-build/` | Its pinned sources and build logs | installer (`mpv-build`) |
| `$XDG_RUNTIME_DIR/pitv/` | Sockets: `hub.sock` (admin), `mpv.sock`, `overlay.sock` | hub |
| `~/.config/flex-launcher/config.ini` | **Generated**, do not edit | `pitvctl launcher render` |
| `~/.config/mpv/{mpv.conf,input.conf,scripts/}` | Player config from `pi/mpv/` | installer |
| `~/.config/systemd/user/pitv-*.{service,target,timer}` | Units from `pi/systemd/` | installer |
| `~/.config/BraveSoftware/Brave-Browser/NativeMessagingHosts/tv.pitv.{play,page}.json` | Which programs the extension may start, and only that extension | installer (`brave-extension`) |
| `~/.local/share/pitv/pitv-page-host` | Wrapper that runs the page host with the hub's Python | installer (`brave-extension`) |
| `~/.config/pitv/browser-extension` | The extension's folder; when present the hub starts Brave with `--load-extension` | installer (`brave-extension`) |
| `/etc/udev/rules.d/99-pitv-uinput.rules` | uinput access for group `input` | installer (sudo) |
| `/etc/modules-load.d/pitv.conf` | Load `uinput` at boot | installer (sudo) |
| `/etc/avahi/services/pitv.service` | mDNS advertisement | installer (sudo) |

### 3.4 Configuration example

```yaml
# ~/.config/pitv/config.yaml
hub:
  id: "generated-uuid-at-install"
  name: "Pi TV"
  port: 8765
  tls: false                 # true: HTTPS/WSS with a self-signed cert (state_dir/hub-cert.pem), fingerprint in /info
  extra_allowed_networks: []        # e.g. ["100.64.0.0/10"] for Tailscale
playback:
  max_height: 1080                  # capped further by TV output height
  codec_preference: [avc1, vp9, av01]
  prefer_hls: true                  # each codec as HLS before the direct stream (ADR-020: direct YouTube streams are throttled)
  seek_step_s: 10
  scrub_preview: all                # all | local | none: frames shown while scrubbing from the touch surface (E10-S11)
  default_share_mode: auto          # auto | now | queue | browser
  playlist_behavior: video_only     # video_only | whole_playlist (for watch?v=…&list=…)
  home_behavior: pause              # pause | stop | background
  home_pause_timeout_min: 30        # pause: stop for good after this long (0 = never)
  sponsorblock:
    enabled: true
    categories: [sponsor, selfpromo, interaction]
  test_url: ""                      # short Creative Commons video for smoke tests
input:
  pointer_scale: 1.0
  scroll_scale: 1.0
  menu_key: shift+f10               # key or combo sent for the remote's `menu` key
tv:
  cec_device: auto                  # auto | /dev/cec0 | /dev/cec1
  osd_name: "Pi TV"
  wake_on_play: true
  volume_target: pi                 # pi | cec (E07-S08): cec sends step and mute as TV remote buttons (amplifier first, else TV)
  remote_passthrough: false         # TV remote → launcher/mpv (Could, E07-S04)
mirroring:
  airplay_enabled: true
  airplay_name: "Pi TV"
  airplay_youtube_hls: false
browser:
  default: brave                    # id of a browser entry below
  browsers:
    brave:    { command: ["brave-browser"], app_id: "brave-browser" }
    chromium: { command: ["chromium"],      app_id: "chromium" }
launcher:
  backend: flex-launcher            # flex-launcher | pitv-launcher
  idle_dim_minutes: 10
actions:
  hide_builtins: []                 # e.g. ["sys.shutdown"]
debug:
  screenshots: false                # enables GET /api/v1/debug/screenshot
web:
  enabled: true                     # serve the browser client at / and /app/* (ADR-015); false = 404
  root: ""                          # "" = web/app of the checkout; relative paths are relative to the checkout
```

```yaml
# ~/.config/pitv/apps.yaml
apps:
  - { id: youtube,   title: "YouTube",    icon: smart_display, kind: command, command: ["vacuumtube", "--ozone-platform=wayland", "--fullscreen"], app_id: "rocks.shy.VacuumTube", single_instance: true,
      open_urls: ["https://www.youtube.com/watch?", "https://www.youtube.com/playlist?"], url_args: ["--deeplink", "{url}"],
      player_keys: { subtitles: c, speed_down: a, speed_up: d, speed_toggle: p } }
  - { id: browser,   title: "Browser",    icon: public,        kind: browser, single_instance: true }
  - { id: steamlink, title: "Steam Link", icon: sports_esports,kind: command, command: ["steamlink"] }
  - { id: desktop,   title: "Desktop",    icon: desktop_windows,kind: builtin, builtin: desktop }
  - { id: netflix,   title: "Netflix",    icon: movie,         kind: web, url: "https://www.netflix.com", browser: chromium }
  - { id: media,     title: "Local media",icon: video_library, kind: command, command: ["mpv", "--fs", "/home/pi/Videos"] }
  - { id: moonlight, title: "Moonlight",  icon: cast,          kind: command, command: ["moonlight-qt"] }
```

```yaml
# ~/.config/pitv/actions.yaml
actions:
  - { id: update-ytdlp, title: "Update yt-dlp",  icon: sync,     command: ["pitvctl", "ytdlp-update"], output: toast, timeout_s: 120 }
  - { id: terminal,     title: "Terminal on TV", icon: terminal, command: ["lxterminal"] }
```

Icons use **Material Symbols** names. The launcher renderer and the Android app use them directly. The iOS app maps them to SF Symbols through a table in `PiTVKit`, falling back to a generic symbol. An optional per-entry `icon_ios` field overrides the mapping.

## 4. Key flows

### 4.1 Pairing (UC-08)

```mermaid
sequenceDiagram
  participant A as App
  participant H as Hub
  participant T as TV (overlay)
  A->>H: GET /api/v1/info
  A->>H: POST /api/v1/pair/start {device_name, platform}
  H->>T: show 6-digit code (120 s)
  H-->>A: {pairing_id, expires_in}
  A->>H: POST /api/v1/pair/confirm {pairing_id, code}
  H->>H: create token, store SHA-256 hash
  H->>T: toast "Paired: Kuba's iPhone"
  H-->>A: {device_id, token}
  A->>A: save token in secure store (shared with extension)
```

### 4.2 Share → play (UC-01)

```mermaid
sequenceDiagram
  participant S as Share extension
  participant H as Hub
  participant C as CEC
  participant P as mpv
  S->>H: POST /api/v1/play {url, mode}
  H->>H: normalize + classify URL
  alt TV off / other input and wake_on_play
    H->>C: wake + make active source
  end
  H->>P: spawn mpv (force-window=immediate, OSD "Loading…")
  H-->>S: 202 {result: "starting"}
  P->>P: ytdl_hook → yt-dlp (+Deno) → streams
  P-->>H: IPC property events (media-title, time-pos…)
  H-->>H: broadcast evt playback to app(s)
  P-->>H: process exit at end of queue
  H-->>H: playback idle; launcher/browser visible again
```

**Choosing what the link opens in (E13-S10, ADR-022).** Before the share sheet shows its buttons it asks `GET /api/v1/play/options`. The hub runs the link through the URL router (§5.1) and `matching_app()`: an installed, visible `apps.yaml` entry whose `open_urls` prefix matches the normalized link. If there is one, `Open in <app>` is the first option; Play now, Add to queue and Open in browser always follow. The phones show the list as it comes (2 s budget, then the classic three).

With `mode: app` the flow is different: the hub pauses mpv if it plays (like Home does), spawns `command + url_args` of the entry with the link in place of `{url}` (a link for a running app goes through a second short-lived process that hands it to the first and exits, so the process backend's one-process-per-name rule does not swallow it), shows "Opening in YouTube…", and answers `202 {result: "opened_in_app"}` at once. A watcher takes the text down when the app's window is in front, or after 20 s (or a quick failing exit) shows an error toast on the TV and sends `evt toast` to the clients. From then on the app plays on its own. Anything that starts mpv, the phone's Play for the paused mpv and Home all pause the app's MPRIS session first, so only one player makes sound.

### 4.3 Home / Desktop

- **Home:** if mpv is running, `home_behavior` decides: `pause` (the default, OQ-05) pauses video and leaves mpv alive behind the launcher, with the position kept; `PlaybackService` remembers that Home caused the pause, so the phone's play or toggle (or sending new media) unpauses and focuses the mpv window again, and `home_pause_timeout_min` (30) stops it for good if nobody comes back. Audio-only media (no selected, non-cover-art video track) keeps playing. `stop` ends playback; `background` leaves it playing. Minimize the focused non-launcher window. Focus the launcher and make it full-screen. Done in ≤1 s (NFR-PERF-07).
- **Desktop:** minimize the launcher and any full-screen app windows, leaving the normal Pi OS desktop.
- The hub tracks the foreground app through `WindowBackend.focused_app_id()` (the cheap form of `focused()`: one `wlrctl` process when nothing changed, a scan only when the focus moved) and the volume through `AudioBackend.volume()` (the default output is looked up every 10 s, not on every read). Both are polled only while a client is connected, and at a pace that follows what the clients do (`activity.py`, E15-S11 follow-up for NFR-PERF-05): every 0.5 s (foreground) and 1 s (volume) for 20 s after any client command, pointer motion, connection or foreground change, and every 3 s and 8 s while the clients only sit connected. The first action after a quiet spell wakes the pollers at once, so the phone still sees fresh state. It publishes `evt foreground` and `evt volume`.

### 4.4 Trackpad stream

The phone accelerates and coalesces touch deltas and sends `{"t":"m","dx":…,"dy":…}` at 60–120 Hz. The hub sums deltas per 8 ms tick and emits `REL_X/REL_Y`, carrying fractional remainders. Scroll uses high-resolution wheel events (`REL_WHEEL_HI_RES`, 120 units per notch). When a connection closes, held buttons and keys are released (FR-INPUT-08).

## 5. Playback design

**One `state.playback`, three players** (`services/playback.py`): the video of an app while that app is in front and its media session has a video (§5.7), else a page video while the browser is in front (§5.6), else mpv.

### 5.1 URL routing

1. Extract the first `https?://` URL from shared text and trim trailing punctuation.
2. Normalize:
   - `youtu.be/ID` and `youtube.com/shorts/ID` become `youtube.com/watch?v=ID`, keeping `t=`.
   - `m.youtube.com` becomes `www.youtube.com`.
   - Strip `si`, `feature`, `pp` and `utm_*`.
3. Classify:
   - **direct media** (extension mp4/webm/mkv/m3u8/mp3/m4a) → mpv
   - **yt-dlp supported**: the first in-process `yt_dlp` extractor whose `suitable(url)` is true, excluding `Generic` → mpv
   - **else** → browser
4. Apply the mode: `auto` (classification decides), `now`, `queue`, `browser` or `app`. `now`/`queue` with a non-playable URL returns error `unsupported_url`. `app` first re-routes the text with `playlist_behavior: whole_playlist` (the app plays playlists itself) and looks for an app that opens the result (`matching_app`, §4.2); with none, it behaves like `auto`. `start` becomes `t=` on the link when it has none.

### 5.2 Format selection

Default (`max_height` H = min(config, TV output height)), one line per `/`-separated clause:

```
bv*[height<=H][vcodec^=avc1][protocol^=m3u8]+ba[protocol^=m3u8]
bv*[height<=H][vcodec^=avc1]+ba[acodec^=mp4a]
bv*[height<=H][vcodec~='^vp0?9'][protocol^=m3u8]+ba[protocol^=m3u8]
bv*[height<=H][vcodec~='^vp0?9']+ba
bv*[height<=H][vcodec^=av01][protocol^=m3u8]+ba[protocol^=m3u8]
bv*[height<=H][vcodec^=av01]+ba
bv*[height<=H]+ba
b[height<=H]
b
```

Generated from `codec_preference` and `prefer_hls` and passed as `--ytdl-format`. With `prefer_hls: false` the `[protocol^=m3u8]` clauses are left out; the hub's last retry after a refused stream also flips it (ADR-020). Pass `--script-opts=ytdl_hook-ytdl_path=<uv tool path to yt-dlp>` so mpv uses the auto-updated yt-dlp.

### 5.3 mpv configuration (template `pi/mpv/`)

- `mpv.conf`: `fs=yes`, `force-window=immediate`, `keep-open=no`, `idle=no`, `stop-screensaver=yes`, large OSD fonts for 10-foot viewing, `osd-on-seek=msg-bar`, cache tuned for streaming, `hwdec=auto-safe` (HEVC). The final values come from the E04-S01 spike.
- `input.conf` (FR-INPUT-02): `LEFT seek -10`, `RIGHT seek 10`, `ENTER cycle pause`, `ESC quit`, `UP show-progress`, `DOWN show-progress`, `SPACE cycle pause`. Keep defaults for the rest.
- Scripts: SponsorBlock (minimal Lua variant preferred; chosen in E04-S11). Optionally `mpris` for media keys.

### 5.4 Metadata

- Title: YouTube oEmbed (`https://www.youtube.com/oembed?url=…&format=json`). This returns the title and thumbnail fast, with no second yt-dlp run. Otherwise mpv's `media-title`.
- Position, duration, pause, speed and live state: mpv `observe_property` on `time-pos`, `duration`, `pause`, `speed`, `media-title`, `playlist`, `eof-reached` and `demuxer-via-network`.
- Throttle position broadcasts to 1 Hz. Send other changes immediately.

### 5.5 Failure handling

- Detect extraction errors from mpv `log-message` events (ytdl_hook) and the exit status.
- On the first failure for a URL, run `ytdlp-update` (at most once per 6 h) and retry. On the second failure, show an error overlay and emit an error to the sender.

### 5.6 Page video (E13-S11, ADR-023)

A video in a web page stays in the browser; the phone controls it there.

```
<video> in any frame ── content.js ──port── background.js ──native messaging── pitv-page-host ──admin socket── hub
                        (+ adapters.js)     (one video: the visible tab)        /api/v1/bridge/page
```

- `content.js` follows the frame's media events (no polling, no DOM observer) and carries out a fixed list of operations. `adapters.js` reads and clicks a player's own Voice, Quality, Subtitles, Season and Episode menus; a player without an adapter gets play, pause, seek, speed, Full screen and `<track>` subtitles. Full screen is the content script's Fill (the video covers the window) plus F11 from the hub (the window covers the TV). Subtitle settings are `::cue` styles and, for height and delay, changes to each cue.
- `background.js` picks the playing (else last played) video of the focused window's visible tab (`select.js`) and keeps one native port.
- In the hub, `page_bridge` holds the report and sends operations; `page_player` turns it into `state.playback` (`player: "page"`) while the browser is in front. `PlaybackService` sends each `playback` op to whichever player that is, and pauses the page video before mpv starts or resumes and on Home.
- "Fill" is CSS only: the video's frame chain is stretched over the window (a script cannot ask for full-screen without a click). F11 does the rest.

### 5.7 The YouTube app's video (E13-S12, ADR-024)

`services/app_player.py` reads the media session of the link-opening app once a second, only while that app is in front and a client is connected. A command from a phone looks at the foreground and the session again first, so it works for HTTP clients too.

- **Session:** the MPRIS player whose program is the entry's `command[0]`. It has a video when its status is not `Stopped` and it has a title and artwork: between two videos VacuumTube shows the page's own title, "YouTube on TV", with no artwork. The last video stays for up to 4 s over that moment. Sessions are listed at most every 3 s while there is none.
- **Whose numbers (seen on the Pi, 2026-12-30):** position and length are used only for a video first seen below 5 s, or one the hub opened with a link (it looks for that one itself, with or without a client). After next or autoplay VacuumTube reports both shifted by an unknown amount, so they are left out and there is no seek. A length of exactly 50400 s is a live stream: `live`, no position, no seek.
- **Seeking** is `SetPosition` only, also for relative seeks. The app's `Seek` answers success, does not move and pauses the video.
- **Controls:** `seek` (`CanSeek`, a length and a track id), `next`, `previous` (the session's own), `subtitles` and `speed_step` (the keys in `player_keys`, sent through the virtual keyboard, only while the app is in front with a video). The phone never names a key.
- **Artwork:** Chromium gives a `file://` path. The hub reads it only if it is a small PNG or JPEG of its own user under `/tmp` or `$XDG_RUNTIME_DIR`, and serves it at `GET /api/v1/artwork/{id}` with the usual auth.
- Titles and addresses are never logged.

## 6. Input design

- Two uinput devices: **"Pi TV Keyboard"** (full keyboard key set) and **"Pi TV Pointer"** (REL_X/Y, BTN_LEFT/RIGHT/MIDDLE, REL_WHEEL/HWHEEL + hi-res).
- Text goes through `wtype` (virtual-keyboard protocol). It uploads a custom keymap, so any Unicode character types correctly whatever the keyboard layout. Strings longer than 4 KB are rejected.
- Named remote keys map to evdev codes in one table (`services/input.py`). `home`/`desktop` are not keys; they call `WindowService`.
- `playpause`: if mpv is running, send IPC `cycle pause`; otherwise emit `KEY_PLAYPAUSE`.
- Pointer acceleration happens on the phone. The hub applies only `pointer_scale`. If libinput adds its own acceleration to the virtual pointer, the installer sets a flat profile for that device in labwc's `rc.xml`, if supported (verified in spike E05-S01).

## 7. Window management on labwc

labwc has no IPC socket and no D-Bus control. It speaks only Wayland and wlr protocols.

- **Primary:** `wlrctl toplevel list|focus|minimize|close app_id:<id>` over `wlr-foreign-toplevel-management`. This is the same protocol the Pi OS taskbar uses.
- **Fallback:** labwc keybinds in a marked block of `~/.config/labwc/rc.xml`, bound to unusual combos (e.g. `Super+Ctrl+Alt+H` for show launcher) that the hub triggers through the uinput keyboard.
- Window identifiers (Wayland `app_id`):
  - launcher: set via `SDL_VIDEO_WAYLAND_WMCLASS=pitv-launcher` when starting Flex Launcher
  - mpv: `mpv`
  - Brave: `brave-browser`
  - Chromium: `chromium`
  - others: recorded in the E06-S01 spike.

## 8. Security model

- LAN-only source-IP filter (FR-SEC-05), applied to HTTP and WebSocket upgrades.
- Pairing code shown on the TV only. Tokens are 32 random bytes, base64url. The hub stores the SHA-256 hash.
- Every request after pairing carries `Authorization: Bearer <token>`.
- The local CLI uses `admin.token` over the Unix socket `hub.sock`, which is never exposed on the network.
- The page bridge (ADR-023) exists only on the admin socket. The admin token stays in the page host; the extension never sees it, acts only on messages from itself, and runs a fixed list of operations (no code is sent to it). The hub logs a page video's host, never its address or title.
- No generic exec endpoint. Actions run from argv lists in `actions.yaml`. `shell:` strings are allowed only when the user writes them in config.
- Log redaction: tokens, pairing codes and Authorization headers are never logged.
- v1 transport is plain HTTP/WS (documented risk). E14 adds TLS with the certificate fingerprint pinned at pairing.
- **Browser sessions (E15-S03):**
  - `pair/confirm` with `session: cookie` puts the device token in `pitv_session` (`HttpOnly; SameSite=Strict; Path=/api/v1; Max-Age=1 year`, `Secure` with TLS) and keeps it out of the response body. Page scripts therefore never hold the token: an XSS bug cannot read or leak it, and it never reaches `localStorage`, a URL or a log.
  - The WebSocket upgrade carries the cookie by itself, so the client needs no `?token=` fallback.
  - Cookies are attached by the browser, so every cookie request must show it comes from the hub's own page: its `Origin` must equal `<scheme>://<Host>` (required for WebSocket upgrades and anything but GET/HEAD; for GET/HEAD it may be absent because browsers omit it on same-origin GETs). That blocks cross-site WebSocket hijacking and CSRF, next to `SameSite=Strict` and the lack of CORS headers. A DNS-rebinding page gets no cookie at all, because the cookie belongs to the `pitv.local` host name.
  - An `Authorization` header always wins over the cookie. The cookie works only on the LAN port, only with `web.enabled: true`, and never on the admin socket. Logout needs a valid session; revoking the device closes its WebSocket with `4401` like any other revocation.
  - Cookies are not scoped by port or scheme (checked on the phones in E15-S01): any other service on `pitv.local` would receive the cookie for the same path. That is acceptable in the household trust model (§7 of the requirements); a `__Host-` prefix needs `Secure`, so it waits for TLS.
  - `Cookie`/`Set-Cookie` headers and `pitv_session=…` are scrubbed by the log redaction like `Authorization`, and the hub's own loggers never emit them.
- **Browser client (ADR-015):** `GET /` and `GET /app/*` are the only unauthenticated routes besides `/info` and pairing, and they serve static files only.
  - The source-IP filter still applies, and the admin socket never serves them.
  - Every page response carries a CSP (`default-src 'none'`, scripts and styles from `'self'` only, no inline code), `nosniff` and `Referrer-Policy: no-referrer`.
  - Only files under `web.root` with a known type are served: no dot files, no `..`, and no symlink that leaves the root.

## 9. Mobile app architecture

Both apps use the same layering:

1. **UI:** screens per feature
2. **State:** view models
3. **Core library:** hub client, discovery, secure store, protocol models
4. **Platform services**

The share target links only the core library, plus a small sheet UI.

```
ios/
  project.yml                 # XcodeGen spec: targets PiTV (app) + PiTVShare (extension)
  Config/                     # Signing.example.xcconfig (copy to Signing.xcconfig, git-ignored)
  PiTVKit/                    # Swift package
    Sources/PiTVKit/
      Protocol/               # Codable models (mirror api-protocol.md)
      Client/                 # HubClient, HubTransport (URLSessionWebSocketTask), PointerCoalescer
      Discovery/              # NWBrowser wrapper, manual add
      Storage/                # SecureStore (Keychain access group), SharedPrefs (App Group)
      Util/                   # URL extraction, icon mapping (Material → SF Symbols)
    Tests/PiTVKitTests/       # fixture round-trip, client with fake transport
  PiTV/                       # App target
    App/  Features/{Connect,Remote,Trackpad,Apps,Actions,Settings}/  DesignSystem/
  PiTVShare/                  # Share Extension target (SwiftUI sheet using PiTVKit)
  PiTVUITests/

android/
  settings.gradle.kts  build.gradle.kts  gradle/libs.versions.toml
  core/src/main/kotlin/…/
    protocol/                 # @Serializable models
    client/                   # HubClient, HubTransport (OkHttp), PointerCoalescer
    discovery/                # NsdManager wrapper, manual add
    storage/                  # SecureStore (Keystore + DataStore), prefs
    util/                     # URL extraction
  core/src/test/              # fixture round-trip (srcDir ../protocol/fixtures), client tests
  app/src/main/kotlin/…/
    MainActivity.kt  ShareActivity.kt
    ui/{connect,remote,trackpad,apps,actions,settings}/  ui/theme/
  app/src/androidTest/        # Compose UI tests
```

- **One connection per hub** while in the foreground. Ping every 5 s; the hub closes after 15 s of silence.
- **Reconnect** with backoff from 250 ms up to 2 s.
- **Pointer channel** is fire-and-forget, coalesced at 120 Hz. Commands use ids and wait for acks (timeout 3 s).
- **iOS Info.plist** (app and extension as needed; see E11-S01):
  - `NSLocalNetworkUsageDescription`
  - `NSBonjourServices = [_pitv._tcp]`
  - `NSAppTransportSecurity.NSAllowsLocalNetworking = true`
  - an App Group + Keychain access group shared by app and extension
- **Android manifest:**
  - `INTERNET`, `ACCESS_NETWORK_STATE`, `CHANGE_WIFI_MULTICAST_STATE`
  - `ShareActivity` with an `ACTION_SEND` `text/plain` intent filter
  - `usesCleartextTraffic` limited to the LAN through a network security config. Note that its domain rules can't express IP ranges, so document the chosen approach in E09-S04's notes.

### 9.1 Browser client (E15, ADR-015)

A secondary client next to the two native apps, for guests and phones without the app. The hub serves it; there is no extra process, build step or Node/npm on the Pi.

```
web/
  deno.json                 # tasks: check (deno check + lint + fmt --check), test (deno test)
  app/                      # served as it is at /app/*; index.html also at /
    index.html  main.js  app.css  manifest.webmanifest  icons/  core/*.js
  tests/                    # deno tests for the pure modules (protocol parsing, gestures, …)
```

- Plain ES2022 modules with JSDoc types (`// @ts-check`), no framework, no runtime dependency, no inline script or style. Dev loop: edit a file under `web/app/`, reload the page (the hub re-reads changed files; `tools/run-fake-hub.sh` prints the URL).
- First load stays ≤150 KB compressed (FR-WCL-10), checked by `hub/tests/test_web_client.py`.
- `app/core/` is the client library (E15-S04), no DOM:
  - `protocol.js`: types and tolerant parsers for every message in `api-protocol.md`, plus the builders for outgoing frames and request bodies. The parsers drop the confirm response's `token`.
  - `http.js`: `HubHttp` (same-origin `fetch`, cookie credentials, `HubError`) and nothing that touches a token.
  - `client.js`: `HubClient` (hello, acks with a 3 s timeout, ping every 5 s, a pointer channel coalesced to ≤120 Hz, reconnect with 250 ms → 2 s backoff, `resume()` on visible, pageshow and online). A browser WebSocket cannot see the HTTP status of a refused upgrade, so a connection that never opened is followed by an HTTP probe that tells "not paired" or "forbidden" (stop) from "hub down" (retry).
  - `store.js`: a small observable store plus the reducers for `hello` and events.
- `app/ui/` is the DOM layer (E15-S05, S06), kept thin: `dom.js` (an element builder; no `innerHTML` anywhere, so hub and user text can never become markup), `svg.js` (inline icons), `press.js` (a press fires on pointer-down for the lowest latency, repeats while held where asked, still works from the keyboard, and can leave focus in a text field so the phone keyboard stays open), `pairing-view.js` (draws a `PairingFlow`), `shell.js` (the One-remote frame: status pill, Settings, "On the TV", slots for the control surface / Back-Home-Desktop and transport rows / volume, a toast, and the Apps / Actions / TV & audio dock that opens `<dialog>` sheets), `remote.js` (D-pad, touch or trackpad surface, Back/Home/Desktop/Keyboard, transport, volume), `trackpad.js` (Pointer Events into the gesture machine, with click and scroll buttons), `keyboard.js` (the Live and Compose keyboard sheet with the special keys), `apps.js` (the Apps grid with running dots and Close), `actions.js` (the Actions sheet and a controller that outlives it, so a result arrives after the sheet is closed), `tv.js` (the TV & audio sheet), `settings.js` (this TV and forgetting it, paired devices, input and haptics, how links play, system), `confirm.js` (the "are you sure?" dialog), `send.js` (the paste box and buttons, used by the Send link sheet and the `/send` page) and `send-page.js` (the page a handed-over link opens: the link as text, never played on arrival), `glyph.js` (the hub-drawn launcher glyphs), `player.js` (the Now Playing and Queue sheets) and `app.js` (the controller). While the TV cannot be reached the controls are `inert` and dimmed.
- Pure logic with no DOM lives in `app/core/` so it is tested with Deno: `remote.js` (what each button sends; Play/Pause drives the player when media is loaded, else the media key), `actions.js` (grouping, run tracking, what a finished run means), `links.js` (finding the link in pasted or shared text, the play request, which buttons "Send a link" shows and in which order from the hub's `play/options`, the bookmarklet and the address routes),  `swipe.js` (touch surface: swipe = arrow, tap = OK, hold repeats), `repeat.js` (press-and-hold), `keymap.js` (hardware-keyboard shortcuts), `position.js` (scrubber interpolation between the 1 Hz events), `gestures.js` (the trackpad gesture machine, the same as the native apps': move, tap, two-finger tap, two-finger scroll, hold-then-drag), `pointer.js` (acceleration and scroll maths shared with the native apps, and the gesture-to-hub glue), `inertia.js` (optional scroll momentum), `typing.js` (Live typing: the change of a field becomes Backspaces plus text, counted in graphemes, run strictly in order and paced under 50 commands/s), `special-keys.js`, `wakelock.js` (keep the screen on while the trackpad is showing, where the API exists), `prefs.js` and `haptics.js` (the only use of `localStorage`, for non-secret preferences, and `navigator.vibrate` where it exists), `boot.js` (blocked, pairing or remote, from `/info` and one authenticated probe), `pairing.js` (the pairing state machine: name → code → done, wrong codes with attempts left, expiry, lockout countdown), `device-name.js` (the default name, e.g. "iPhone · Safari"), `view-model.js` (labels and countdown text).
- The client starts only for a paired browser. A browser that gets 401 on the first probe, or whose session ends (4401, `device_revoked`, 401), is sent to the pairing screen; the pairing screen never assumes an earlier cookie, so a Home Screen window pairs by itself.
- The Trackpad and Keyboard (S07), Apps, Actions and Settings (S08) and sending a link (S09) plug into the shell's `slots` and `registerSheet()`.
- Deno runs the checks: `cd web && deno task check && deno task test` (`brew install deno` on the Mac; the Pi already has it in `~/.deno/bin`).

## 10. Observability

- **Logs:** structured logs (logfmt) to stdout, captured by journald.
  - A request id is attached to each command.
  - Latency (receive → backend done) is logged at debug level.
  - A per-minute summary at info level: p50/p95 command latency and pointer rate.
- **Diagnostics:** `pitvctl doctor` (see E02-S08) and `pitvctl status`.
- **Screenshots:** `GET /api/v1/debug/screenshot` returns a `grim` capture, only when `debug.screenshots: true`. The dev scripts use SSH instead (E03-S04).

## 11. References

- yt-dlp external JS runtime (Deno) requirement: https://github.com/yt-dlp/yt-dlp/issues/15012 · https://github.com/yt-dlp/yt-dlp/wiki/EJS
- mpv JSON IPC: https://mpv.io/manual/stable/#json-ipc
- Flex Launcher: https://github.com/complexlogic/flex-launcher · config: https://github.com/complexlogic/flex-launcher/blob/master/docs/configuration.md · Linux setup: https://complexlogic.github.io/flex-launcher/setup_linux
- labwc on Raspberry Pi OS: https://www.raspberrypi.com/news/a-new-release-of-raspberry-pi-os/
- KDE Connect remote input not supported outside KWin on Wayland: https://bugs.kde.org/show_bug.cgi?id=508079
- Remote Touchpad (uinput approach reference): https://github.com/Unrud/remote-touchpad
- UxPlay: https://github.com/FDH2/UxPlay
- scrcpy: https://github.com/Genymobile/scrcpy
- cec-ctl: https://manpages.debian.org/unstable/v4l-utils/cec-ctl.1.en.html
- Brave on Linux (arm64): https://brave.com/linux/
- Chrome arm64 on Pi 5 (Widevine): https://www.cnx-software.com/2026/08/17/google-chrome-is-now-available-for-arm-linux-we-tested-it-on-a-raspberry-pi-5/
- Steam Link on Pi 5: https://www.raspberrypi.com/news/valves-steam-link-on-raspberry-pi/
- VacuumTube: https://github.com/shy1132/VacuumTube
- yt-cast-receiver (backlog): https://github.com/patrickkfkan/yt-cast-receiver
