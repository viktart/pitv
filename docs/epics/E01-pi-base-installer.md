# E01 — Pi base system & installer

**Milestone:** M0 · **Depends on:** — · **Status:** Awaiting verification
**Requirements:** FR-OPS-01, FR-TV-01 (auto-login part), FR-TV-09, FR-PLAY-12, FR-INPUT-05 (permissions), NFR-COMP-01

## Goal

A fresh Raspberry Pi OS desktop install becomes a Pi TV base system with one idempotent command. Later epics add steps to the same installer.

## Out of scope

Hub code (E02), launcher config (E06), mpv config (E04), browsers and streaming apps (E13).

## Stories

### E01-S01 — Base OS checklist

As the owner, I want a short, exact checklist for preparing the SD card/SSD so that every install starts the same way.

Acceptance criteria:

- [x] `pi/README.md` documents:
  - Raspberry Pi Imager settings: 64-bit desktop image, hostname `pitv`, user, Wi-Fi, SSH with public key
  - first boot
  - Desktop Autologin (`raspi-config` → System → Boot/Auto Login)
  - how to confirm the session `[manual]`
- [ ] On the device, `echo $XDG_SESSION_TYPE` in a desktop terminal prints `wayland` and `pgrep -x labwc` succeeds `[device]`.
- [x] Recommended hardware listed: Pi 5 4/8 GB, active cooler, Ethernet or 5 GHz Wi-Fi.

### E01-S02 — Installer skeleton (`pi/install.sh`)

As the owner, I want one script I can re-run safely so that setup and updates are reproducible.

Acceptance criteria:

- [x] Bash with `set -euo pipefail` and shellcheck clean `[fake]`.
- [ ] Runs as the desktop user. It calls `sudo` only inside clearly named steps, and asks for the password once at the start if any such step will run.
- [x] Organized as named steps (`packages`, `uinput`, `session`, `display`, `ytdlp`, `avahi`, `units`, …) with flags:
  - `--only <step[,step]>`
  - `--skip <step>`
  - `--dry-run`: prints planned changes, changes nothing
  - `--dev`: use the current repo checkout path
- [ ] Idempotent: a second run reports every step as "already done" and changes nothing (checked by comparing file hashes/package lists before and after) `[device]`.
- [x] Edits to user files (`~/.config/labwc/autostart`, `rc.xml`) go inside marker blocks `# >>> pitv >>>` … `# <<< pitv <<<`, so uninstall (E14) can remove them.
- [x] Logs to `~/.local/state/pitv/install.log` with timestamps.

### E01-S03 — System packages and toolchain

As the hub, I need my runtime dependencies installed so that playback, input, CEC and mirroring work.

Acceptance criteria:

- [ ] `packages` step installs with apt: `mpv wtype wlrctl v4l-utils grim wl-clipboard jq curl uxplay scrcpy adb libnotify-bin gir1.2-gtk-4.0 python3-gi`. It also installs gtk4-layer-shell packages (exact names verified on Trixie and recorded here). It tolerates packages already present. `[device]`
- [ ] `uv` installed for the user (official installer) and on `PATH` for systemd user units. `[device]`
- [ ] Deno installed to `~/.deno/bin` (official installer) and on `PATH` for user units. `[device]`
- [ ] `ytdlp` step: `uv tool install "yt-dlp[default]"` (includes yt-dlp-ejs). Then `yt-dlp --verbose --simulate <TEST_URL>` shows Deno detected as JS runtime and no "No supported JavaScript runtime" warning. `[device]`
- [ ] Missing packages make the step fail with a clear message naming the package. `[device]`

### E01-S04 — uinput access without root

As the hub, I need to create virtual input devices as the desktop user (FR-INPUT-05).

Acceptance criteria:

- [ ] `uinput` step:
  - writes `/etc/udev/rules.d/99-pitv-uinput.rules` (`KERNEL=="uinput", GROUP="input", MODE="0660", OPTIONS+="static_node=uinput"`)
  - writes `/etc/modules-load.d/pitv.conf` (`uinput`)
  - adds the user to group `input`
  - reloads udev. `[device]`
- [ ] After a reboot (ask the user first), `python3 -c "open('/dev/uinput','wb')"` succeeds as the desktop user. `[device]`

### E01-S05 — Session integration (systemd user units start with the desktop)

As the hub, I need to start inside the graphical session so that I can launch GUI apps.

Acceptance criteria:

- [x] `session` step appends a marked block to `~/.config/labwc/autostart` that:
  1. runs `dbus-update-activation-environment --systemd WAYLAND_DISPLAY XDG_CURRENT_DESKTOP XDG_SESSION_TYPE`
  2. runs `systemctl --user start pitv-session.target`
- [x] `units` step installs `pi/systemd/pitv-session.target` (more units are added by later epics) and runs `systemctl --user daemon-reload`.
- [ ] After a reboot, `systemctl --user is-active pitv-session.target` prints `active`, and `systemctl --user show-environment` contains `WAYLAND_DISPLAY`. `[device]`

### E01-S06 — Display, audio and power defaults

As the viewer, I want no screen blanking and sound on the TV by default.

Acceptance criteria:

- [ ] `display` step disables screen blanking non-interactively (`raspi-config nonint` equivalent). The command used is recorded here. `[device]`
- [ ] The default PipeWire sink is the active HDMI output: `wpctl status` shows it starred, confirmed after reboot. `[device]`
- [x] Nothing in `/boot/firmware/` changes unless a later story documents why.

### E01-S07 — yt-dlp auto-update timer

As the viewer, I want YouTube to keep working after YouTube changes (FR-PLAY-12).

Acceptance criteria:

- [x] `pi/systemd/pitv-ytdlp-update.service` + `.timer`: daily with a randomized delay, also runs 5 minutes after boot.
- [x] Runs `uv tool upgrade yt-dlp` allowing pre-releases (yt-dlp publishes nightlies to PyPI as pre-releases; the exact `uv` flag is verified and recorded here). Also runs `deno upgrade` weekly.
- [ ] `systemctl --user list-timers` shows the timer. A manual `systemctl --user start pitv-ytdlp-update` exits 0 and logs the old → new version. `[device]`

## Technical notes

- Keep every step a function in `pi/install.sh`. Shared helpers go in `pi/lib/common.sh`: logging, marker-block editing, `need_sudo`, `apt_install_if_missing`.
- Avahi service file (`avahi` step) belongs to E02-S06 but lives in this installer.
- Never `apt upgrade` the whole system from the installer.

## Awaiting verification (needs the Pi; owner action in `docs/owner-todo.md`)

Everything below is implemented and checked offline (shellcheck, `pi/tests/run.sh`, `--dry-run` on the Mac). It has **not** run on a Pi yet.

1. `tools/deploy.sh --full` (E03-S02) or `ssh -t pitv '~/pitv/pi/install.sh'`; enter the sudo password once.
2. Run it a second time: every step must print `already done` (S02 idempotence; compare `dpkg -l` and `find ~/.config ~/.local/state/pitv -type f | xargs cksum` before/after).
3. S01: in a desktop terminal `echo $XDG_SESSION_TYPE` prints `wayland`; `pgrep -x labwc` succeeds.
4. S03: `dpkg -l | grep -E 'wlrctl|gir1.2-gtk4layershell'`, `uv --version`, `deno --version`, `yt-dlp -v 2>&1 | grep 'JS runtimes'` shows `deno-…`. Package names were checked against packages.debian.org/trixie on 2026-12-07, but not against the Pi's apt sources.
5. S04/S05 (needs a reboot; ask the owner): `python3 -c "open('/dev/uinput','wb')"` works; `systemctl --user is-active pitv-session.target` prints `active`; `systemctl --user show-environment | grep WAYLAND_DISPLAY`.
6. S06: screen does not blank (raspi-config's `do_blanking` behaviour on Trixie/labwc is unverified, see notes); `wpctl status` shows the HDMI sink starred.
7. S07: `systemctl --user list-timers | grep pitv-ytdlp`; `systemctl --user start pitv-ytdlp-update` exits 0 and the journal shows `yt-dlp: old -> new`.

## Implementation notes

- **2026-12-07 · E01-S01…S07 · installer written, offline-verified.**
  - Added `pi/install.sh` (steps `config packages uv deno ytdlp uinput session units display audio avahi`; flags `--only --skip --dry-run --dev --list`), `pi/lib/common.sh` (marker blocks, `ensure_file`, templates, sudo-once, apt helpers; bash 3.2 compatible so it is testable on the Mac), `pi/lib/ytdlp-update.sh`, `pi/systemd/{pitv-session.target,pitv-hub.service,pitv-ytdlp-update.service,.timer}`, `pi/udev/*`, `pi/avahi/pitv.service.in`, `pi/labwc/autostart.block`, `pi/README.md`.
  - `pi/tests/run.sh` (14 checks): marker-block add/update/remove/idempotence, template rendering, user-level steps run twice leave every file byte-identical, `--dry-run` writes nothing.
  - **Package names verified** on packages.debian.org/trixie: all of `mpv wtype wlrctl v4l-utils grim wl-clipboard jq curl uxplay scrcpy adb libnotify-bin gir1.2-gtk-4.0 python3-gi` exist. Layer-shell packages are **`gir1.2-gtk4layershell-1.0`** (1.0.4-2) and **`libgtk4-layer-shell0`** (dev: `libgtk4-layer-shell-dev`). Also installed: `python3-yaml avahi-daemon pipewire-bin wireplumber`.
  - **yt-dlp pre-release flag (verified with uv 0.13.13):** a `>=…dev0` specifier does *not* enable nightlies. `uv tool install --prerelease-package yt-dlp=allow "yt-dlp[default]"` does, stores it in the tool receipt (`prerelease-package = { yt-dlp = "allow" }`), and a plain `uv tool upgrade yt-dlp` then follows nightlies. `yt-dlp -v` prints `JS runtimes: none` without Deno, so the installer greps for `js runtimes:.*deno`.
  - Hub unit runs `@PITV_ROOT@/hub/.venv/bin/pitv-hub` directly (no `uv run` wrapper, lighter). `tools/deploy.sh` must therefore run `uv sync --frozen --no-dev --extra linux` in `hub/` (E03-S02).
  - The `config` step seeds `~/.config/pitv/config.yaml` with only `hub.id/name/port` so the Avahi TXT `id` is stable before the hub's first run; the hub fills in the rest (E02-S02).
  - `display`: uses `raspi-config nonint do_blanking 1` (1 = disable blanking). **Unverified** that this works under labwc on Trixie; if the screen still blanks, add an explicit idle-inhibit/DPMS setting in a later story and record it here.
  - `audio`: parses `wpctl status`; fragile by nature, best effort, warns instead of failing.
  - Follow-ups: later epics add steps (`mpv`, `launcher`, `overlay`, `browser`, …) to `STEPS`; E14 adds `uninstall.sh` using `remove_block`.

- **2026-12-13 · `hub` and `launcher` steps.** `pi/install.sh` now builds the hub's Python environment itself (`hub` step after `ytdlp`, before `cli`): `uv sync --frozen --no-dev --extra linux` in `${PITV_ROOT}/hub`, skipped when `uv sync --check` says it is already in sync (also in a dry run, since `--check` changes nothing). Before this only `tools/deploy.sh` created the environment, so running `install.sh` from a clone on the Pi left a hub that could not start; it fails with a clear message when `hub/pyproject.toml` is missing. `deploy.sh` still syncs after quick deploys. The `launcher` step installs Flex Launcher (see E06 notes). The offline tests cover `fetch_verified` (match, mismatch, failed download), the dry-run plan and the step order; `pi/README.md`'s step table now lists every step. Verified on the Pi: `--only hub` and a full `--dry-run` report both steps as already done.
