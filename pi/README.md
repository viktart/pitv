# Pi TV: preparing the Pi (E01-S01)

Do this once per SD card/SSD so that every install starts the same way. Everything after this is `tools/deploy.sh --full` from the Mac (see `docs/dev-workflow.md`).

## Recommended hardware

- Raspberry Pi 5, **4 GB or 8 GB** (2 GB is best-effort)
- **Active cooler** (the official one is fine). 1080p software decoding keeps the CPU busy
- Official 27 W USB-C power supply
- **Ethernet**, or 5 GHz Wi-Fi close to the router
- microSD (A2, 32 GB+) or, better, an NVMe/USB SSD
- Micro-HDMI → HDMI cable to a TV that supports **HDMI-CEC** (1080p or 2160p at 60 Hz)

## 1. Flash with Raspberry Pi Imager

1. Choose **Raspberry Pi OS (64-bit)**, the one *with desktop* (Debian 13 "Trixie"). Not Lite.
2. Open **Customisation** (⚙ / "Edit settings") and set:
   - Hostname: `pitv`
   - Username and password: your user (the hub runs as this user, never as root)
   - Wi-Fi (skip if you use Ethernet) and the locale/time zone
   - **Services → Enable SSH → Allow public-key authentication only**, paste your Mac's `~/.ssh/id_ed25519.pub` (or run `tools/setup-ssh.sh` later)
3. Write the card, put it in the Pi, connect the TV and power on.

## 2. First boot

1. Finish the first-run wizard on the TV (country, update check, etc.).
2. Optional but recommended: `sudo apt update && sudo apt full-upgrade` once, by hand. The installer never upgrades the system.
3. Enable **Desktop Autologin** (FR-TV-01). Either in the GUI (Raspberry Pi menu → Preferences → Raspberry Pi Configuration → System → Auto login) or from a terminal:

   ```bash
   sudo raspi-config nonint do_boot_behaviour B4    # B4 = Desktop autologin
   ```

   (`raspi-config` → System Options → Boot / Auto Login → *Desktop Autologin* does the same.)
4. Reboot once and check that it lands on the desktop without a login screen.

## 3. Confirm the session `[manual]`

Pi TV only supports Raspberry Pi OS's **default labwc Wayland session** (ADR-001). In a desktop terminal:

```bash
echo "$XDG_SESSION_TYPE"     # must print: wayland
pgrep -x labwc && echo labwc is running
echo "$WAYLAND_DISPLAY"      # usually: wayland-0
```

If `XDG_SESSION_TYPE` prints `x11`, switch back in `raspi-config` → Advanced Options → Wayland → *labwc*, then reboot. Do **not** install another desktop.

Over SSH those variables are empty. That is expected. To check from the Mac:

```bash
ssh pitv 'pgrep -x labwc && ls /run/user/$(id -u)/wayland-*'
```

## 4. Connect your Mac

```bash
tools/setup-ssh.sh            # one-time; asks for the Pi password once
ssh pitv true                 # must succeed without a prompt
tools/deploy.sh --full        # syncs the repo and runs pi/install.sh (asks for sudo once)
```

## What the installer changes

`pi/install.sh --list` shows the steps; `pi/install.sh --dry-run` prints the plan without changing anything.

| Step | Changes | Needs sudo |
|---|---|---|
| `config` | seeds `~/.config/pitv/config.yaml` with a stable hub id | no |
| `packages` | apt: mpv, wtype, wlrctl, v4l-utils, grim, wl-clipboard, jq, curl, libnotify-bin, gir1.2-gtk-4.0, python3-gi, gir1.2-gtk4layershell-1.0, libgtk4-layer-shell0, python3-yaml, avahi-daemon, pipewire-bin, wireplumber | yes |
| `launcher` | Flex Launcher 2.2 (the home screen) from its GitHub arm64 .deb, SHA-256 checked; an installed version is kept | yes |
| `uv`, `deno` | official installers into `~/.local/bin`, `~/.deno/bin` (no shell profile edits) | no |
| `ytdlp` | `uv tool install --prerelease-package yt-dlp=allow "yt-dlp[default]"` | no |
| `hub` | the hub's Python environment: `uv sync --frozen --no-dev --extra linux` in `~/pitv/hub` (or the checkout with `--dev`) | no |
| `uinput` | udev rule, `modules-load.d`, user added to group `input` | yes |
| `session` | marked blocks in `~/.config/labwc/autostart` (starts `pitv-session.target`) and `rc.xml` | no |
| `units` | user units from `pi/systemd/` into `~/.config/systemd/user/`, yt-dlp update timer | no |
| `cli` | `pitvctl` links in `~/.local/bin` and `/usr/local/bin` | yes |
| `mpv` | marked blocks in `~/.config/mpv/mpv.conf` and `input.conf` | no |
| `tls` | self-signed certificate, only when `hub.tls: true` | no |
| `display` | `raspi-config nonint do_blanking 1` (no screen blanking) | yes |
| `audio` | HDMI sink becomes the PipeWire default | no |
| `avahi` | `/etc/avahi/services/pitv.service` (`_pitv._tcp`) | yes |
| `brave` | Brave's apt repository and `brave-browser`, set as the default browser | yes |
| `mirroring` | apt: uxplay, scrcpy, adb when apt has them (scrcpy is not in Trixie; a warning, not a failure) | yes |
| `streaming` | apt: steamlink. Moonlight is not installed (warning with the official instructions) | yes |
| `vacuumtube` | VacuumTube arm64 .deb from its latest GitHub release | yes |

Not installed by any step: Moonlight (its official setup pipes a script to a root shell, so you run it once), scrcpy (not packaged for Trixie), and Chromium with Widevine for the DRM tiles (the Pi OS desktop image already has it). Steam Link asks for the sudo password on its first run to install its controller rules: run `steamlink` once in a terminal on the Pi. After the first install, reboot (or log out and in) so the `input` group applies.

Nothing in `/boot/firmware/` is touched. Logs go to `~/.local/state/pitv/install.log`.
