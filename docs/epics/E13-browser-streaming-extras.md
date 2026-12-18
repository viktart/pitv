# E13 — Browser, DRM, streaming apps & extras

**Milestone:** M3 · **Depends on:** E06 · **Status:** Todo
**Requirements:** FR-WEB-01…04, FR-STREAM-01…03, FR-PLAY-16, FR-TV-02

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

