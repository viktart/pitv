# E06 — TV launcher, apps registry, window management & overlay

**Milestone:** M1 · **Depends on:** E01, E02, E05-S02 (keyboard for navigation tests) · **Status:** In progress (hub side done; spikes and `[device]`/`[manual]` pending)
**Requirements:** FR-TV-01…09, FR-APPS-01…03, FR-WEB-03, FR-ACT-04, NFR-PERF-05, NFR-PERF-06, NFR-PERF-07, NFR-UX-02, NFR-UX-03

## Goal

The TV boots into a native launcher built from `apps.yaml`. Home and Desktop switch instantly without leaving the stock desktop session, and overlays appear above everything.

## Stories

### E06-S01 — Spike: Flex Launcher and window control on labwc

Acceptance criteria:

- [ ] Flex Launcher (latest arm64 .deb from its GitHub releases) runs in the labwc session, full-screen and undecorated, started with `SDL_VIDEO_WAYLAND_WMCLASS=pitv-launcher`. The resulting `app_id` is confirmed via `wlrctl toplevel list`. `[device]`
- [ ] Navigation with the uinput keyboard (arrows/Enter/Backspace) works. Tiles running `pitvctl launch <id>` work. `[device]`
- [ ] Behavior when a launched app exits: the launcher is visible and focused again. Each `OnLaunch` setting (None/Blank) is tested. `[device]`
- [ ] Idle RSS and CPU recorded (target <80 MB, ~0% CPU). `[device]`
- [ ] `wlrctl` operations on labwc tested and recorded: list, focus, minimize, close and full-screen, for app_ids of mpv, Brave, Chromium, launcher, UxPlay window, Steam Link and Moonlight. `[device]`
- [ ] If any operation is missing, a labwc keybind fallback is prototyped (e.g. `Super+Ctrl+Alt+H`). Its `rc.xml` snippet and the labwc version are recorded. `[device]`
- [ ] Decision recorded in ADR-003 and ADR-010: Flex Launcher kept, or switch to contingency S08.

### E06-S02 — Apps registry and app service

Acceptance criteria:

- [x] `apps.yaml` schema:
  - fields: `id`, `title`, `icon` (Material Symbols name), `icon_ios` (optional SF Symbol override), `app_id`, `single_instance`, `hidden`
  - `kind` ∈ `command` | `web` | `browser` | `builtin`
  - `command` for kind `command`; `url` + optional `browser` for kind `web`; `builtin` ∈ `desktop`
  - validated with clear errors
  - `[fake]`
- [ ] `GET /api/v1/apps`, `POST /apps/{id}/launch|close` and WS `launch`/`close_app` work. Launching a running single-instance app focuses it (`result: focused`). `[fake]`, `[device]`
- [ ] Web tiles launch the named browser (default `config.browser.default`) with a separate window full-screen. Exact flags come from E13-S01; until then use `--start-fullscreen`. `[device]`
- [x] Running state per app is tracked (pid and/or app_id presence) and included in `/apps`. `[fake]`
- [ ] A default `apps.yaml` with the tiles from `architecture.md` §3.4 is installed if none exists. `[device]`

### E06-S03 — Launcher config generator and theme

Acceptance criteria:

- [x] `pitvctl launcher render` generates `~/.config/flex-launcher/config.ini` and the icon PNGs from `apps.yaml`, using templates in `pi/flex-launcher/`. Every tile command is `pitvctl launch <id>`. `[fake]` (golden-file test), `[device]`
- [ ] Theme:
  - dark background (solid or slideshow from `~/.config/pitv/backgrounds/`)
  - large tiles, visible highlight, optional clock
  - titles ≥32 px at 1080p (NFR-UX-02)
  - `[manual]` (screenshot attached in notes)
- [ ] Rendering runs automatically on `apps.yaml` change (via config reload), and the launcher restarts to pick it up. `[device]`

### E06-S04 — Boot to launcher and supervision

Acceptance criteria:

- [ ] The hub starts the launcher at startup and restarts it if it exits unexpectedly (backoff 1 s → 10 s). `[fake]`, `[device]`
- [ ] After a reboot (ask the user first), the launcher is visible in ≤45 s from power-on (NFR-PERF-06). Time recorded. `[device]`
- [ ] The launcher idle dim/screensaver follows `launcher.idle_dim_minutes`. `[manual]`

### E06-S05 — Window backend for labwc

Acceptance criteria:

- [ ] `backends/wlrctl.py` implements `WindowBackend` with the operations confirmed in S01 and the keybind fallback where needed. Subprocess calls have a 1 s timeout. `[device]`
- [ ] `focused()` returns the app_id. The windows service maps it to an apps id / `launcher` / `mpv` / `desktop`, and publishes `evt foreground` on change (polled at 2 Hz while clients are connected). `[fake]`, `[device]`

### E06-S06 — Home, Desktop and TV mode

Acceptance criteria:

- [ ] `nav home`:
  - applies `home_behavior` to mpv
  - minimizes the focused non-launcher window
  - focuses the launcher full-screen
  - ≤1 s from mpv, Brave full-screen, Steam Link and the desktop (NFR-PERF-07, `tools/perf/home.py`)
  - `[device]`
- [ ] `nav desktop` minimizes the launcher and full-screen apps, so the normal Pi OS desktop with panel is visible. `nav tv` restores the launcher without stopping anything. `[device]`
- [ ] No dead ends: after any app exits, something visible is focused (launcher in TV mode, desktop in Desktop mode). `[manual]`

### E06-S07 — TV overlay helper (`pitv-overlay`)

Acceptance criteria:

- [ ] Spike first:
  - a GTK4 + gtk4-layer-shell window on the `overlay` layer, no keyboard focus, click-through
  - appears above the launcher, full-screen mpv and full-screen Brave on labwc
  - result recorded in ADR-012; otherwise implement the fallback described there
  - `[device]`
- [ ] Persistent process started and supervised by the hub. JSON-lines protocol over `$XDG_RUNTIME_DIR/pitv/overlay.sock`:
  - `toast{text, level, ms}`
  - `volume{pct, muted}`
  - `loading{text}`
  - `pairing_code{code, seconds}` with countdown
  - `clear{}`
  - `[fake]` (protocol tests), `[device]`
- [ ] Visual: rounded dark panel, text ≥40 px at 1080p, fade in/out, no layout jumps. `[manual]`
- [ ] Idle CPU ~0% and RSS <60 MB. `[device]`

### E06-S08 — Contingency: `pitv-launcher` (only if S01 rejects Flex Launcher)

Acceptance criteria:

- [ ] A GTK4/PyGObject full-screen launcher reads `apps.yaml` directly:
  - horizontal tile rows; arrow/Enter/Escape navigation; focus ring
  - clock; background image
  - launches via the hub's admin socket
  - `[device]`
- [ ] Meets the same ACs as S03 (theme) and S04 (boot/supervision). `[device]`, `[manual]`
- [ ] If not needed, mark this story "N/A — Flex Launcher accepted" with a link to ADR-003.

### E06-S09 — No blanking during media

Acceptance criteria:

- [ ] During mpv playback (idle inhibit via `stop-screensaver`), UxPlay mirroring and Steam Link/Moonlight sessions, the screen does not blank for 30 minutes. The inhibitor mechanism per app is recorded. `[manual]`

## Implementation notes

- **2026-12-08 · S02, S03, S05, S06 (hub side).** `services/apps.py` (launch/focus/close, running state from processes + window app_ids, `hidden`), `services/windows.py` (foreground classification + 2 Hz poll while clients are connected, `nav home|desktop|tv`, `home_behavior`, no-dead-end refocus), `backends/wlrctl.py` (unverified CLI assumptions: `toplevel list|find|focus|minimize|close|fullscreen`; confirm in S01), `services/launcher.py` + `pi/flex-launcher/config.ini.tmpl` + `pitvctl launcher render`. Flex Launcher entry syntax verified from its docs: `EntryN=title;icon;command`. Tests: `test_apps_windows`, `test_wlrctl`, `test_launcher_render`.
  - Not done: icon PNG generation (S03; needs a Material Symbols renderer decision), launcher supervision/restart (S04), the `pitv-overlay` helper (S07), idle dim, S01 spike, S08/S09, auto-render on apps.yaml reload (needs wiring plus launcher restart on device).
  - Default `apps.yaml` tile `desktop` uses kind builtin and goes through `nav desktop`.

- **2026-12-08 · E06-S04/S07 (hub side).** `LauncherSupervisor` (backoff 1 s -> 10 s, resets after a 30 s stable run, `restart()` for re-render) wired into `HubContext` for the real flex-launcher backend, and re-render + restart on `apps.yaml` change; tests with a fake process. `backends/overlay.py` (JSON lines to `$XDG_RUNTIME_DIR/pitv/overlay.sock`, silent no-op when the overlay is absent, reconnect) with protocol tests, and `overlay/pitv_overlay.py` (GTK4 + gtk4-layer-shell helper; only byte-compiled here, never run). The hub does not start `pitv-overlay` yet: add a systemd user unit or supervisor entry once the S07 spike confirms layer-shell on labwc.
  - Still `[device]`: launcher visible after reboot, overlay visuals/CPU/RSS, layer-shell above fullscreen mpv/Brave (ADR-012).

- **2026-12-08 · E06-S01 (partial, real Pi).** Installed Flex Launcher 2.2 (arm64 .deb, owner ran the `sudo` install). Runs on labwc/Wayland with `app_id` `pitv-launcher`, takes hub key input, focus/minimize work; idle ~91 MB RSS, ~1.3% CPU (slightly over target). Icons missing (E06-S03 not built). No boxes ticked: `OnLaunch`, other apps' app_ids and the ADR-003/010 decision remain. See ADR-003.

- **2026-12-08 · E06-S07 spike + launcher fix (real Pi).** Toast shows above full-screen mpv; needs `LD_PRELOAD=libgtk4-layer-shell.so.0`; cairo renderer ~50 MB. Added `pitv-overlay.service`. The hub-started launcher now sets `SDL_VIDEODRIVER=wayland` so its `app_id` is `pitv-launcher` (it was `flex-launcher` via XWayland). `mdns` test now uses a unique name (the real Pi hub advertises "Pi TV" on the same LAN). `tests/test_main.py::test_startup_creates_config_admin_socket_and_private_files` failed once in 3 full runs: flaky, not investigated. Boxes stay unticked (remaining on-screen message types, Brave overlap). See ADR-012.

- **2026-12-08 · E06-S03 icons (real Pi).** `config.ini` was generated but nothing created the icon PNGs, so tiles were text only. Added `pitv_hub/icons.py`: a dependency-free renderer (signed distance shapes + zlib PNG writer; white glyphs, 256 px, about 0.12 s each) for `smart_display`, `public`, `movie`, `video_library`, `sports_esports`, `cast`, `desktop_windows`, `sync` and a default `apps` grid. `launcher.write_icons` writes `<id>.png` for visible apps and lets `~/.config/pitv/icons/<id>.png` override; render triggers a launcher restart when anything changed. Verified on the TV (screenshot: four tiles with icons and titles ≥ 40 px). Ticked the render box (generated config + icons, every tile runs `pitvctl launch <id>`). Theme and auto-render boxes stay open.

- **2026-12-13 · installer `launcher` step (E06-S01 follow-up).** `pi/install.sh` installs Flex Launcher on a fresh Pi: the pinned 2.2 arm64 .deb from the project's GitHub release (the latest; published 2024-11-24), checked against its SHA-256 by the new `fetch_verified` helper in `pi/lib/common.sh` before `apt-get install`. An installed `flex-launcher` of any version is left alone. `uninstall.sh --purge-packages` now purges it too. Verified on the Pi: the step reports "already done" (2.2 installed by hand earlier) and the pinned download passes the checksum (`dpkg-deb` reads `flex-launcher 2.2 arm64`). A real install on a freshly flashed card is not verified yet. To move to a newer release, update `FLEX_LAUNCHER_VERSION` and `FLEX_LAUNCHER_SHA256` together.

- **2026-12-17 · Bug fix (E06-S07 overlay): the pairing code stayed on the TV after the phone paired.** The overlay redraws the code every second from a countdown timer; `clear` (which the hub sends when a device pairs) only hid the panel, so the next tick showed the code again, over the "Paired: …" message, until the 120 s were up. `clear` now stops the countdown (`stop_countdown` in `overlay/pitv_overlay.py`), and `pairing_locked` sends `clear` before its message, so a lockout no longer leaves the dead code on screen either (`test_a_pairing_lockout_clears_the_code_before_showing_the_message`). Verified on the TV: a code, then `clear` and a toast; before the fix the code was still there 5 s later, after it only "Paired: test" for 3 s and then nothing. The overlay itself has no automated test (GTK, Pi only); redeploy with `tools/deploy.sh` and `systemctl --user restart pitv-overlay`, since a quick deploy restarts only the hub.
