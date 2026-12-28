# Pi TV — Requirements

Version 0.1 · Status: Draft for implementation · Owner: project author

This document says **what** the system must do. `architecture.md` says **how**. Every requirement has a stable ID that epics and stories reference. Keywords MUST / SHOULD / MAY follow RFC 2119. Priority uses MoSCoW: **Must**, **Should**, **Could**, **Won't (v1)**.

---

## 1. Vision

A single living-room media and computer hub. A Raspberry Pi 5 drives the TV, and a native iOS/Android app is the remote. It should feel as easy as an Apple TV from the couch but still be a full Linux desktop when you need one.

- Turning on the TV shows a clean, dark, couch-friendly launcher.
- Sharing a video link from the phone (e.g. from Brave) plays it on the TV in a native player at TV resolution. The phone is free right away.
- The phone is a remote (D-pad, playback, volume), a trackpad and keyboard, and a system controller (quick actions, power, audio output, TV power).
- One button drops to the normal Raspberry Pi OS desktop and one button returns to TV mode. No reboot, logout or session switch.

## 2. Scope

### 2.1 In scope (v1)

| Area | Summary |
|---|---|
| Pi TV experience | Boot to launcher, tiles, Home/Desktop switching, on-TV overlays |
| Video handoff | URL → mpv + yt-dlp, queue, now-playing state, SponsorBlock |
| Browser | Brave as default browser with persistent profile; per-tile browser for DRM sites |
| Remote input | D-pad/keys, trackpad, Unicode keyboard via virtual input devices on Wayland |
| System control | Volume, audio output, HDMI-CEC TV power/input, reboot/shutdown, status |
| Quick actions | User-defined commands runnable from the phone |
| Mirroring | AirPlay (UxPlay) for iPhone; scrcpy for Android |
| Game/PC streaming | Steam Link and Moonlight tiles |
| Mobile apps | Native iOS app (Swift/SwiftUI) and native Android app (Kotlin/Jetpack Compose), each with a share target |
| Web client | Secondary browser remote served by the hub, nothing to install (E15, ADR-015) |
| Ops | Installer, diagnostics, Mac → Pi development and remote debugging |

### 2.2 Release plan

| Milestone | Outcome |
|---|---|
| M0 Foundations | Pi set up reproducibly; hub skeleton with pairing, fake mode, CLI, diagnostics; Mac → Pi dev loop |
| M1 Couch MVP | Playback handoff, input injection, launcher, system controls. Usable through `pitvctl` and interim iOS Shortcuts / Android HTTP Shortcuts |
| M2 Phone app MVP | Native apps: discovery, pairing, remote, trackpad/keyboard, share-to-TV. M2a: lead platform (OQ-01, default iOS). M2b: second platform |
| M2c Web client | Browser remote served by the hub: pairing, remote, trackpad/keyboard, apps, actions, settings, send a link (E15) |
| M3 Power features | Quick actions, mirroring, browser/DRM, Steam Link, Moonlight |
| M4 Hardening | Security review, performance verification, uninstall, release docs |

## 3. Users and environment

- **Household users**: 1–4 people, each with an iPhone or Android phone, all on the same home network.
- **Owner/tinkerer**: also uses the desktop, runs scripts, develops on a Mac.
- **Hardware**: Raspberry Pi 5 (4 GB or 8 GB recommended) with active cooling. TV at 1080p or 4K over HDMI with HDMI-CEC. Ethernet or 5 GHz Wi-Fi.
- **OS**: Raspberry Pi OS 64-bit desktop (Debian 13 "Trixie" based) in its **default labwc Wayland session**.

## 4. Use cases

| ID | Use case | Main flow |
|---|---|---|
| UC-01 | Send a video from the phone | In Brave (or YouTube, Safari, Chrome) tap Share → "Send to Pi TV" → TV wakes if needed, shows "Loading…", plays full-screen. Phone can lock. |
| UC-02 | Control playback from the couch | Open app → Remote: play/pause, ±10 s, speed 1.25×, volume, scrub on the Now Playing card. Video ends → previous screen returns. |
| UC-03 | Launch something from the TV | D-pad on the launcher → choose tile (YouTube TV, Netflix, Steam Link…) → app opens. Home returns to the launcher. |
| UC-04 | Browse the web | Launch Browser tile → switch app to Trackpad → move, click, scroll, type with the phone keyboard (including Polish diacritics). |
| UC-05 | Desktop / tinkering | Tap Desktop → normal Pi OS desktop. Run a quick action ("Terminal on TV", a script). Tap Home → back to TV mode. |
| UC-06 | Game / PC streaming | Launch Moonlight or Steam Link tile → stream from PC → exit → launcher. |
| UC-07 | Mirror the phone | iPhone: Control Center → Screen Mirroring → "Pi TV". Android: app → Mirroring → guided pairing → scrcpy full-screen. |
| UC-08 | First-time pairing | App discovers "Pi TV" → TV shows a 6-digit code → user types it → paired. |

## 5. Functional requirements

### 5.1 TV experience — FR-TV

| ID | Requirement | Priority | Epic |
|---|---|---|---|
| FR-TV-01 | On power-up the Pi MUST auto-login to the desktop and show the full-screen TV launcher without user interaction. | Must | E01, E06 |
| FR-TV-02 | The launcher MUST be a native (non-browser), dark-themed, 10-foot UI with large tiles for the entries in the apps registry (FR-APPS-01). | Must | E06 |
| FR-TV-03 | The launcher MUST be fully navigable with arrow keys, Enter and Back/Escape. It SHOULD also support a gamepad. | Must | E06 |
| FR-TV-04 | "Home" MUST bring the launcher to the front from any state within 1 s. Active video MUST be paused (the default, keeping its place), stopped, or kept playing in the background according to configuration; audio-only media keeps playing. | Must | E06 |
| FR-TV-05 | "Desktop" MUST hide the launcher and full-screen apps to reveal the standard Raspberry Pi OS desktop without logout, reboot or session switch. "Home" MUST restore TV mode. | Must | E06 |
| FR-TV-06 | When a launched app or the video player exits, the previously visible app or the launcher MUST be visible. There MUST be no empty-desktop dead end while in TV mode. | Must | E06, E04 |
| FR-TV-07 | The TV MUST be able to show a pairing code on screen, whatever app is in front. | Must | E06 |
| FR-TV-08 | The TV SHOULD show short overlays (toasts) for volume level, "Loading…", errors and "Received from <device>". | Should | E06 |
| FR-TV-09 | Screen blanking MUST NOT happen during video playback, mirroring or streaming. The launcher MAY dim after a configurable idle time. | Must | E01, E06 |

### 5.2 Video handoff and playback — FR-PLAY

| ID | Requirement | Priority | Epic |
|---|---|---|---|
| FR-PLAY-01 | The hub MUST accept a URL from a paired client and play it full-screen in mpv on the TV. | Must | E04 |
| FR-PLAY-02 | Supported sources MUST include YouTube (watch, youtu.be, Shorts, live, music.youtube.com, playlists). Sources SHOULD include any site supported by yt-dlp and direct media URLs (mp4, webm, m3u8, mp3). | Must | E04 |
| FR-PLAY-03 | URLs mpv cannot play MUST open in the Pi's default browser, unless the sender chose a play-only mode. | Must | E04 |
| FR-PLAY-04 | Quality MUST default to the best stream not taller than the TV output and not above 1080p, preferring H.264 (avc1), then VP9, then AV1. The height cap and codec order MUST be configurable. | Must | E04 |
| FR-PLAY-05 | Playback MUST meet NFR-PERF-04 (smooth 1080p at 1.0× and 1.25×). | Must | E04 |
| FR-PLAY-06 | When playback ends or is stopped, the player MUST exit and the previous screen MUST be visible. | Must | E04 |
| FR-PLAY-07 | Remote playback control MUST include: play/pause, seek ± step (default 10 s), seek to position, stop, speed (presets 1.0/1.25/1.5/2.0 and custom 0.25–3.0 with pitch correction). | Must | E04 |
| FR-PLAY-08 | The hub MUST publish now-playing state to clients: title, URL, thumbnail URL (when available), position, duration, paused, speed, live flag and queue. Updates MUST be ≥1 Hz while playing and immediate on change. | Must | E04 |
| FR-PLAY-09 | Sharing while something plays SHOULD offer "Play now" (replace) or "Add to queue". The default mode MUST be configurable. | Should | E04, E11 |
| FR-PLAY-10 | Sponsored segments SHOULD be skipped automatically via SponsorBlock, with configurable categories and an on/off setting. | Should | E04 |
| FR-PLAY-11 | The TV MUST show a loading indicator within 500 ms of receiving a URL and a readable error if extraction fails. The error MUST also be reported to the sender. | Must | E04 |
| FR-PLAY-12 | yt-dlp MUST update automatically at least daily. On an extraction failure the hub SHOULD update yt-dlp once and retry. | Must | E01, E04 |
| FR-PLAY-13 | Subtitle on/off and audio-track selection MAY be offered. *(Amended 2026-12-21, owner: when offered, as menus that list the tracks, the same as FR-PLAY-18.)* *(Amended 2026-12-23, owner: with subtitles, the phone can also set their size, height, delay, background and color, and the hub remembers all but the delay.)* | Could | E04, E13 |
| FR-PLAY-14 | Playback position MAY be remembered per URL and offered as resume. | Could | E04 |
| FR-PLAY-15 | When a URL arrives while the TV is off or on another input, the hub SHOULD wake the TV and switch it to the Pi via HDMI-CEC. | Should | E04, E07 |
| FR-PLAY-16 | A "Play on TV player" action for video links inside the Pi's browser MAY hand them to mpv. | Could | E13 |
| FR-PLAY-17 | A YouTube video or playlist link SHOULD be able to open in the YouTube TV app on the Pi (VacuumTube) when the user picks "Open in YouTube" (play mode `app`). It opens full-screen at that video, and mpv and the app never play sound at the same time. Which links an app opens is declared in `apps.yaml`. mpv stays the player for `auto`, `now` and `queue` (ADR-002, ADR-022). *(Added 2026-12-20, owner.)* | Should | E13 |
| FR-PLAY-18 | When a video plays in a web page in the Pi's default browser and the browser is in front, the phone's Now Playing SHOULD show and control it like an mpv video: title, position, play/pause, seek and speed, plus Subtitles, Audio (voice-over) and Quality menus when the page's player offers them, Season and Episode menus for a series, the subtitle settings of FR-PLAY-13, and a Full screen switch that fills the whole TV. Only the bundled extension's fixed operations run in the page, through a bridge that is reachable only on the hub's local admin socket. No DevTools port is opened, and no code from the network runs (ADR-023, FR-SEC-06). *(Added 2026-12-21, owner. Amended 2026-12-23, owner: season and episode apart from audio; Full screen instead of Fill screen.)* | Should | E13 |
| FR-PLAY-19 | While a video is open in the YouTube TV app and the app is in front, the phone's Now Playing SHOULD show it (title, channel, position, duration) and control it: play/pause, seek, next, previous, subtitles on/off and speed steps. Only controls that work are shown, and state the hub cannot read is not shown (ADR-024). *(Added 2026-12-28, owner.)* | Should | E13 |
| FR-PLAY-20 | For a video in the YouTube TV app, the phone MAY offer the Subtitles, Audio and Quality menus and the speed presets of FR-PLAY-18. No DevTools port is opened, and only the hub's own fixed operations run in the app. This needs the owner's approval of ADR-025 after its spike. *(Added 2026-12-28, owner.)* | Could | E13 |

### 5.3 Browser — FR-WEB

| ID | Requirement | Priority | Epic |
|---|---|---|---|
| FR-WEB-01 | Brave MUST be the Pi's default browser, with built-in ad blocking and a persistent profile (extensions, logins). | Must | E13 |
| FR-WEB-02 | Web tiles MUST open their URL full-screen. The user MUST be able to leave full-screen (F11) and use the full browser with trackpad/keyboard. | Must | E13 |
| FR-WEB-03 | Each web tile MUST be able to name its browser (e.g. a DRM-capable Chromium/Chrome for streaming services). | Must | E06, E13 |
| FR-WEB-04 | A YouTube TV-style tile (e.g. VacuumTube or youtube.com/tv) SHOULD be available. | Should | E13 |

### 5.4 Remote input — FR-INPUT

| ID | Requirement | Priority | Epic |
|---|---|---|---|
| FR-INPUT-01 | The app MUST send D-pad (up/down/left/right), OK, Back, Menu and Play/Pause to the focused app as key events. | Must | E05, E10 |
| FR-INPUT-02 | In the video player the D-pad MUST behave like Apple TV: Left/Right seek ± step, OK play/pause, Back stop and return, Up/Down show progress/OSD. | Must | E04, E05 |
| FR-INPUT-03 | Trackpad mode MUST support: one-finger relative pointer movement with acceleration, tap = left click, two-finger tap = right click, two-finger drag = smooth vertical/horizontal scroll, press-and-hold then move = drag. | Must | E05, E10 |
| FR-INPUT-04 | Keyboard mode MUST type any Unicode text from the phone keyboard (including Polish diacritics such as "zażółć gęślą jaźń") plus special keys and shortcuts: Enter, Backspace, Tab, Esc, arrows, Ctrl+L, Ctrl+T, Ctrl+W, Alt+Left, F11. | Must | E05, E10 |
| FR-INPUT-05 | Input injection MUST work in the default labwc Wayland session without switching to X11 and without per-session permission prompts. | Must | E05 |
| FR-INPUT-06 | Pointer sensitivity, scroll speed and natural scrolling SHOULD be adjustable in the app. | Should | E10 |
| FR-INPUT-07 | The TV's own remote (HDMI-CEC) MAY navigate the launcher and control playback. | Could | E07 |
| FR-INPUT-08 | Held keys and buttons MUST be released automatically when the controlling client disconnects. | Must | E05 |
| FR-INPUT-09 | While a seekable video plays in mpv, a horizontal drag on the D-pad touch surface SHOULD scrub the playback position continuously, like the Apple TV remote or a phone's video scrubber: the TV shows the target time while the finger moves and the seek happens when it lifts. A swipe MUST NOT be turned into Left/Right key taps (±10 s) in this case. Like the Siri Remote's ring, a tap near the left or right edge of the surface SHOULD seek back or forward 10 s, like the transport buttons; a tap in the middle stays OK (play/pause). The D-pad buttons and the ±10 s transport buttons are unchanged. | Should | E10, E15 |
| FR-INPUT-10 | The scroll up and down buttons MUST keep scrolling while held, and a keyboard opened in the app MUST be closable from the app. *(Added 2026-12-23, owner.)* | Must | E10 |

### 5.5 Share to TV — FR-SHARE

| ID | Requirement | Priority | Epic |
|---|---|---|---|
| FR-SHARE-01 | The app MUST provide a share target "Send to Pi TV": an iOS Share Extension and an Android share intent. It MUST accept URLs and text containing URLs from any app, including Brave, Safari, Chrome and YouTube. | Must | E11 |
| FR-SHARE-02 | Sharing MUST NOT leave the source app. It MUST confirm success or failure within 2 s (excluding hub-side extraction). | Must | E11 |
| FR-SHARE-03 | The share UI SHOULD offer Play now / Add to queue / Open in browser, with a remembered default that allows one-tap sending. For a link that an app on the Pi opens (FR-PLAY-17, e.g. YouTube), "Open in <app>" SHOULD be offered too and listed **first**. The order comes from the hub, so the iOS, Android and web clients match. *(Amended 2026-12-20, owner.)* | Should | E11, E13 |
| FR-SHARE-04 | With several paired hubs, the share UI SHOULD let the user pick one (default: last used). | Should | E11 |
| FR-SHARE-05 | Before the app exists, an interim path MUST be documented and working: an iOS Shortcut and Android "HTTP Shortcuts" calling the hub's play endpoint. | Must | E04 |

### 5.6 System controls — FR-CTRL

| ID | Requirement | Priority | Epic |
|---|---|---|---|
| FR-CTRL-01 | The app MUST set, step and mute the Pi's default audio output volume, also from the full player screen. *(Amended 2026-12-23, owner.)* | Must | E07, E10 |
| FR-CTRL-02 | On Android, hardware volume buttons SHOULD control Pi volume while the app is in the foreground. | Should | E10 |
| FR-CTRL-03 | The audio output (HDMI, Bluetooth, analog) SHOULD be selectable from the app. | Should | E07, E10 |
| FR-CTRL-04 | TV power on/standby and "switch TV to the Pi input" SHOULD be available via HDMI-CEC. | Should | E07 |
| FR-CTRL-05 | Reboot, shutdown and restart-hub MUST be available from the app, with confirmation. | Must | E07, E10 |
| FR-CTRL-06 | A status view SHOULD show hub version, IP, Wi-Fi signal, CPU temperature, load, memory, disk free, throttling flags and yt-dlp/mpv versions. | Should | E07, E10 |
| FR-CTRL-07 | The display mode MAY be switched (e.g. 1080p60 / 2160p60). | Could | E07 |
| FR-CTRL-08 | Volume MAY target the TV/AVR via HDMI-CEC instead of the Pi's software volume. | Could | E07 |
| FR-CTRL-09 | When the TV does not answer HDMI-CEC, the Android app SHOULD control TV power (and the input key where the TV's codes have one) through the phone's infrared emitter, using an offline, bundled code set for common TV brands (or a Pronto code the user enters) chosen in a short setup that starts on the brand read from the TV's EDID. The choice MUST be stored on the hub, so every infrared phone paired with it can use it without repeating the setup. This is a hardware exception to FR-APP-01: iOS phones and browsers have no infrared, so they do without it. | Should | E10 |
| FR-CTRL-10 | Each client MUST pick the TV control method per phone: HDMI-CEC through the hub when the hub reports it, else the phone's infrared when it has an emitter and a set-up code set, else none. With no method, TV power and input controls MUST be hidden from the everyday screens and Settings MUST say in one line why. | Must | E10, E15 |
| FR-CTRL-11 | The app SHOULD be able to scan for, pair, connect, disconnect and forget Bluetooth audio devices on the Pi, without a keyboard or mouse on the TV. A scan MUST be short-lived and offered only to authenticated clients (FR-SEC-01). | Should | E16 |
| FR-CTRL-12 | The app SHOULD offer audio settings: a start-up volume, a volume ceiling, a remembered volume per output, and an audio delay per output (for Bluetooth latency). | Should | E16 |

### 5.7 Apps registry and quick actions — FR-APPS, FR-ACT

| ID | Requirement | Priority | Epic |
|---|---|---|---|
| FR-APPS-01 | A single apps registry (`apps.yaml`) MUST define the launcher tiles and the phone's Apps screen. Each entry has an id, title, icon, launch command or URL + browser, window identifier and single-instance flag. | Must | E06 |
| FR-APPS-02 | Launching an already running single-instance app MUST focus it instead of starting a second copy. | Must | E06 |
| FR-APPS-03 | The app SHOULD be able to close a running app, and to close whatever is in front on the TV (an app, the browser, a terminal, the video) from any screen. The launcher is never closed. *(Amended 2026-12-23, owner.)* | Should | E06, E10 |
| FR-ACT-01 | Quick actions MUST be defined in `actions.yaml`: id, title, icon, command (argv list preferred), optional confirmation, timeout and output mode. | Must | E08 |
| FR-ACT-02 | The app MUST list and run actions and show the exit status. When configured it MUST show the output tail. | Must | E08, E10 |
| FR-ACT-03 | Actions MUST run as the desktop user inside the graphical session environment so they can start GUI apps. | Must | E08 |
| FR-ACT-04 | Changes to `apps.yaml`, `actions.yaml` and `config.yaml` SHOULD apply without reboot and be pushed to connected clients. | Should | E02, E06, E08 |

### 5.8 Mirroring — FR-MIRROR

| ID | Requirement | Priority | Epic |
|---|---|---|---|
| FR-MIRROR-01 | iPhone/iPad/Mac screen mirroring MUST work via AirPlay (UxPlay), with the Pi advertised under a configurable name (default "Pi TV"). | Must | E12 |
| FR-MIRROR-02 | The AirPlay receiver SHOULD be switchable on/off from the app (default on). | Should | E12 |
| FR-MIRROR-03 | Mirrored content MUST appear full-screen and letterboxed, with audio. | Must | E12 |
| FR-MIRROR-04 | Android mirroring SHOULD work via scrcpy over Wireless debugging, started from the app, with a guided pairing flow (pairing code + port). | Should | E12 |
| FR-MIRROR-05 | When mirroring starts, video playback SHOULD pause. When it ends, the previous screen MUST be visible. | Should | E12 |
| FR-MIRROR-06 | AirPlay video from the iOS YouTube app (UxPlay HLS mode) MAY be enabled. | Could | E12 |

### 5.9 Game/PC streaming — FR-STREAM

| ID | Requirement | Priority | Epic |
|---|---|---|---|
| FR-STREAM-01 | A Steam Link tile SHOULD be available, returning to the launcher on exit. | Should | E13 |
| FR-STREAM-02 | A Moonlight tile SHOULD be available, using HEVC hardware decoding. | Should | E13 |
| FR-STREAM-03 | A retro games tile (an EmulationStation-style frontend over RetroArch, like Batocera but as an app on Pi OS) MAY be available, opt-in at install time, playable with a gamepad and browsable with the phone D-pad. The user supplies ROMs and BIOS files. | Could | E13 |

### 5.10 Mobile app — FR-APP

| ID | Requirement | Priority | Epic |
|---|---|---|---|
| FR-APP-01 | Two native apps MUST be built: iOS 17+ in Swift/SwiftUI and Android 10+ (API 29) in Kotlin/Jetpack Compose. Cross-platform UI frameworks (Flutter, React Native, etc.) MUST NOT be used. Both apps MUST offer the same features and follow the same protocol. The secondary browser client of §5.13 is not one of these apps (ADR-015). | Must | E09 |
| FR-APP-02 | The app MUST discover hubs on the LAN via mDNS (`_pitv._tcp`), with manual host:port entry as fallback. | Must | E09 |
| FR-APP-03 | The app MUST pair via a code shown on the TV and remember multiple hubs. | Must | E09 |
| FR-APP-04 | The app MUST keep a live connection while in the foreground. It MUST reconnect automatically within 2 s of network recovery or app resume and show connection status. | Must | E09 |
| FR-APP-05 | The app MUST have screens for Remote (with Now Playing), Trackpad/Keyboard, Apps, Actions and Settings. | Must | E09, E10 |
| FR-APP-06 | Buttons SHOULD give haptic feedback (toggleable). | Should | E10 |
| FR-APP-07 | The app SHOULD be dark-first and support large text and VoiceOver/TalkBack labels. | Should | E10 |
| FR-APP-08 | The app MAY keep the phone screen awake in Trackpad mode. | Could | E10 |
| FR-APP-09 | Android MAY show a media-style notification with playback controls while media plays. | Could | E10 |
| FR-APP-10 | iOS MAY expose Shortcuts/Siri actions: Send URL, Play/Pause, Home. | Could | E10 |
| FR-APP-11 | Home-screen widgets are not part of v1. (A playback Live Activity was moved into scope by FR-APP-12, owner, 2026-12-13.) | Won't | — |
| FR-APP-12 | While the hub plays something, both apps SHOULD show it on the phone's lock screen with title, progress, play/pause, ±10 s and Pi volume −/+, and keep it until playback ends. The phone MUST NOT play audio of its own to get there (no silent-audio trick) unless ADR-016's spike shows there is no other way and the owner agrees. Android: the media notification of FR-APP-09 with a remote-playback media session, so the phone's volume keys control the Pi's volume. Its buttons are volume −, back 10 s, play/pause, forward 10 s and volume +, on Android 12 and older as the notification's own and on 13 and newer as the session's; there is no "next" button. iOS: a Live Activity, updated without push (LAN-only); FR-APP-13 adds opt-in push. | Should | E10 |
| FR-APP-13 | With a paid Apple developer account, the owner MAY turn on Apple push for the iOS lock-screen card with `pitvctl push enable`. It is off by default. Once on, the hub MUST push every playback change to each iPhone's card and MAY start the card when playback begins (push-to-start, iOS 17.2+). Turning it off MUST delete the key and every push token. The README MUST say it is off by default, what leaves the network, and how to turn it on and off. | Could | E10 |

### 5.11 Security — FR-SEC

| ID | Requirement | Priority | Epic |
|---|---|---|---|
| FR-SEC-01 | Every endpoint except `GET /api/v1/info` and the two pairing endpoints MUST require a valid device token. | Must | E02 |
| FR-SEC-02 | Pairing MUST require a 6-digit code shown only on the TV, valid for 120 s, with at most 5 attempts followed by a 60 s lockout. | Must | E02 |
| FR-SEC-03 | Tokens MUST be ≥128-bit random. The Pi MUST store only their hashes (file mode 0600). The phone MUST keep them in the platform secure store, shared with the share extension. | Must | E02, E09 |
| FR-SEC-04 | Paired devices MUST be listable and revocable from `pitvctl`. They SHOULD also be revocable from the app. | Must | E02, E10 |
| FR-SEC-05 | The hub MUST reject requests from non-local source addresses (outside private IPv4, IPv6 ULA/link-local and loopback) unless a network is explicitly allowed (e.g. Tailscale `100.64.0.0/10`). | Must | E02 |
| FR-SEC-06 | No endpoint may execute arbitrary commands. Only registry apps and configured actions can run. | Must | E02, E08 |
| FR-SEC-07 | v1 MAY use plain HTTP/WebSocket on the LAN (documented risk). TLS with a certificate pinned at pairing SHOULD follow. | Should | E14 |

### 5.12 Operations and development — FR-OPS

| ID | Requirement | Priority | Epic |
|---|---|---|---|
| FR-OPS-01 | One idempotent install script MUST set up the Pi from a fresh Raspberry Pi OS desktop install. | Must | E01 |
| FR-OPS-02 | An uninstall script SHOULD revert the installer's changes. | Should | E14 |
| FR-OPS-03 | `pitvctl doctor` MUST check dependencies, permissions and session state. It MUST print actionable fixes and offer `--json` output. | Must | E02 |
| FR-OPS-04 | Logs MUST go to journald. `pitvctl logs [-f]` MUST show them. | Must | E02 |
| FR-OPS-05 | Development and debugging MUST be possible from a Mac over SSH: deploy, log tail, diagnostics and TV screenshots. | Must | E03 |
| FR-OPS-06 | The hub MUST run in a fake mode on macOS/Linux without Pi hardware, for app development and tests. | Must | E02, E03 |
| FR-OPS-07 | `pitvctl self-update` MAY update from git with rollback. | Could | E14 |
| FR-OPS-08 | Access from outside the home network via Tailscale MAY be documented (user-managed). | Could | E03 |

### 5.13 Web client — FR-WCL

Added with ADR-015 (accepted 2026-12-11). "Must" means required for E15 to be Done; the client as a whole is a Should.

| ID | Requirement | Priority | Epic |
|---|---|---|---|
| FR-WCL-01 | The hub SHOULD serve a browser client for phones at `/` on its LAN port, as static files from its own origin: no CDN, no third-party requests except now-playing thumbnails, and no Node/npm on the Pi. It MUST NOT replace the native apps (ADR-006). `web.enabled` MUST be able to turn it off. | Should | E15 |
| FR-WCL-02 | The web client MUST work in Safari on iOS 17+ and in Chrome and Brave on Android 10+. Desktop and tablet browsers SHOULD work (best effort). | Must | E15 |
| FR-WCL-03 | The web client MUST pair with the code shown on the TV (FR-SEC-02 rules unchanged). The token MUST be held in an HttpOnly, SameSite=Strict cookie and MUST NOT be readable by page scripts or appear in URLs, `localStorage` or logs. | Must | E15 |
| FR-WCL-04 | Cookie-authenticated WebSocket upgrades, cookie pairing and every request that changes state (anything but GET/HEAD) MUST carry an `Origin` equal to the hub's own origin. GET/HEAD MAY omit it (browsers do not send it on same-origin GETs) but a different one MUST be rejected. The hub MUST reject violations with `403 forbidden_source`. | Must | E15 |
| FR-WCL-05 | The web client MUST offer Remote with Now Playing and queue, Trackpad and Keyboard, Apps, Actions and Settings, behaving as in E10 wherever the browser allows. E15 lists the exceptions. | Must | E15 |
| FR-WCL-06 | The web client MUST reconnect within 2 s after the page becomes visible again or the network returns, and MUST NOT replay commands issued while disconnected (NFR-REL-02). | Must | E15 |
| FR-WCL-07 | The web client MUST let the user send a link (paste field and a `/send?url=` page). A page opened from a link MUST NOT start playback without a user tap. | Must | E15 |
| FR-WCL-08 | The web client SHOULD support Add to Home Screen with its own name and icon. With trusted TLS it SHOULD be installable, with an offline shell and (Android) a Web Share Target. | Should | E15 |
| FR-WCL-09 | The TV MAY show a QR code with the web client address on request. | Could | E15 |
| FR-WCL-10 | First load MUST be ≤150 KB compressed. Runtime third-party code needs the owner's approval. With web clients connected, the hub MUST stay within NFR-PERF-05. | Must | E15 |
| FR-WCL-11 | The web client SHOULD be dark-first, honor browser text zoom and reduced motion, and give every control an accessible name (VoiceOver, TalkBack). | Should | E15 |

## 6. Non-functional requirements

| ID | Requirement |
|---|---|
| NFR-PERF-01 | Remote button → key event emitted on the Pi: ≤100 ms p95 end-to-end on 5 GHz Wi-Fi. Hub processing ≤5 ms p95. |
| NFR-PERF-02 | Trackpad: ≥60 pointer updates/s, ≤50 ms p95 added latency, no visible stutter. |
| NFR-PERF-03 | Share → first video frame for YouTube 1080p: ≤5 s p50, ≤8 s p90 on a ≥50 Mbps connection. |
| NFR-PERF-04 | ≤1% dropped frames (decoder + output) over a 60 s sample for 1080p30 and 1080p60 H.264 at 1.0× and 1.25×, Pi 5 at stock clocks with active cooling. |
| NFR-PERF-05 | Idle footprint: hub <1% average CPU and <100 MB RSS. Launcher <80 MB RSS. |
| NFR-PERF-06 | Power-on → launcher visible: ≤45 s. |
| NFR-PERF-07 | Home action → launcher in front: ≤1 s. |
| NFR-REL-01 | The hub auto-restarts on crash (systemd) and survives child-process crashes (mpv, UxPlay, scrcpy) without restarting. |
| NFR-REL-02 | App reconnect ≤2 s after network recovery or resume. Commands issued while disconnected are not replayed later. Share requests retry for up to 10 s with user feedback. |
| NFR-REL-03 | 7 days of continuous uptime without >20% memory growth or latency degradation. |
| NFR-SEC-01 | Secrets stored with 0600 permissions. Tokens never logged. Dependencies pinned via lockfiles. Commands run with argv lists, never through string-built shells, unless the user's own action config explicitly uses `shell:`. |
| NFR-PRIV-01 | No cloud services, accounts, analytics or telemetry. Outbound traffic only to content the user requested and to package/update sources. One exception, off by default (ADR-017): after the owner runs `pitvctl push enable`, the hub sends iOS Live Activity updates to Apple's push service (FR-APP-13). |
| NFR-COMP-01 | Raspberry Pi 5 (4/8 GB recommended, 2 GB best-effort). Raspberry Pi OS 64-bit Trixie desktop, default labwc session. TVs at 1080p and 2160p, 60 Hz. |
| NFR-COMP-02 | iOS 17+ (iPhone). Android 10+ (API 29); Android mirroring needs Android 11+. Web client (FR-WCL-02): Safari on iOS 17+, Chrome and Brave on Android 10+. |
| NFR-COMP-03 | Hub fake mode runs on macOS 14+ (Intel and Apple Silicon) and Linux x86-64. |
| NFR-MAINT-01 | Python: mypy `--strict` clean, ruff clean, ≥80% line coverage for `services/` and `api/`. iOS: zero build warnings, SwiftLint clean, ≥70% line coverage for `PiTVKit`, UI tests for main screens. Android: ktlint and Android Lint clean, ≥70% line coverage for `:core`, Compose UI tests for main screens. Shell: shellcheck clean. |
| NFR-MAINT-02 | Every OS/hardware interaction sits behind a backend interface with a fake implementation. |
| NFR-MAINT-03 | The protocol is versioned. The app shows a clear "update hub/app" message when API versions are incompatible. Shared JSON fixtures keep Python, Swift and Kotlin in sync. |
| NFR-UX-01 | Remote usable one-handed. Tap targets ≥44×44 pt (iOS) / ≥48×48 dp (Android). D-pad ≥1/3 of screen width. Each app follows its platform's conventions (SwiftUI/HIG on iOS, Material 3 on Android). |
| NFR-UX-02 | TV text readable from 3 m: launcher titles ≥32 px at 1080p; overlays ≥40 px. |
| NFR-UX-03 | No TV dead ends: Home always recovers within 1 s. |
| NFR-I18N-01 | English UI first, with strings externalized for later localization (e.g. Polish). Text input supports full Unicode. |

## 7. Constraints and assumptions

- **Stay on the default session.** The Pi stays in the default labwc Wayland session. Nothing may require X11 or another desktop (ADR-001). This rules out KDE Connect's remote input, which doesn't work on non-KWin Wayland compositors.
- **Hardware decoding.** The Pi 5 decodes only HEVC in hardware. YouTube H.264/VP9/AV1 is decoded in software, so 1080p H.264 is the default for smoothness.
- **yt-dlp.** It needs an external JavaScript runtime (Deno) and the `yt-dlp-ejs` component for YouTube. YouTube changes break it periodically, hence automatic updates.
- **DRM.** Netflix and similar services limit Linux browsers to about 720p. DRM apps black out mirrored video. DRM support in Brave on arm64 is unverified (spike in E13).
- **iOS distribution.** Builds need a Mac with Xcode. Free provisioning expires after 7 days (max 3 apps). A paid developer account extends that to 1 year. App Store distribution is out of scope.
- **iOS local network.** iOS requires Local Network permission and Bonjour service declarations. Plain HTTP to LAN hosts needs `NSAllowsLocalNetworking`.
- **Trust model.** Single trusted household LAN. All paired devices are trusted equally.

## 8. Out of scope (v1)

- Remote access outside the LAN beyond optional, user-managed Tailscale.
- Multiple user profiles or per-user permissions.
- Google Cast (Chromecast) receiver. YouTube "cast button" receiver (yt-cast-receiver) is backlog.
- App Store / Play Store distribution.
- HDR output, voice control, home-screen widgets. (A playback Live Activity is in scope: FR-APP-12.)
- Local media library management. The "Local media" tile is a placeholder until OQ-04 is answered.

## 9. Open questions

| ID | Question | Affects |
|---|---|---|
| OQ-01 | Exact phone models and OS versions? Which platform is built first (default iOS)? | FR-APP-01 minimums, M2a/M2b order **Answered by the owner 2026-12-13: iOS first, then Android.** |
| OQ-02 | TV model and resolution; does its CEC implementation respond to wake/active-source? | FR-CTRL-04, FR-PLAY-15 **Answered by the owner 2026-12-13: the model is unknown and no HDMI-CEC was detected on the Pi (`cec=False`); the product supports both cases (FR-CTRL-10: TV controls are hidden or disabled when CEC is absent).** |
| OQ-03 | Paid Apple developer account (1-year installs) or free (weekly reinstall)? | E09 distribution **Answered by the owner 2026-12-13: paid account.** |
| OQ-04 | Local media source: USB drive, SMB/NAS, Jellyfin? Player: mpv, Kodi, Jellyfin Media Player? | E13-S06 **Answered by the owner 2026-12-13: a USB drive, played in mpv (no Kodi, no Jellyfin, no NAS).** |
| OQ-05 | Should Home stop video or keep it playing in the background? Default: stop. **Answered by the owner 2026-12-13: pause** (video pauses behind the launcher and resumes from the phone; stopped for good after 30 minutes; music keeps playing). | FR-TV-04 |
| OQ-06 | Is Bluetooth audio (headphones/soundbar) needed? | FR-CTRL-03 **Answered by the owner 2026-12-13: yes, and the app's audio output picker already covers it. Checked on the Pi: Bluetooth is active and a paired speaker is listed as an output. Pairing a new Bluetooth device is done once in the Pi's desktop Bluetooth settings, not from the phone.** |
| OQ-07 | Which streaming services matter most (for the DRM spike)? | E13-S02 **Answered by the owner 2026-12-13: none used now; an installable catalog is parked in `docs/maybe-someday.md`.** |
| OQ-08 | Should web client sessions have full rights, or a guest role without Actions, power controls and device revocation? Default: full rights, like every paired device (§7). A guest role is a protocol change. **Answered by the owner 2026-12-13: full rights.** | FR-WCL-05, E15 |
| OQ-09 | Should the web client be on by default? Default: yes (`web.enabled: true`). Pairing still needs the code on the TV. **Answered by the owner 2026-12-13: on by default.** | FR-WCL-01, E15-S02 |

## 10. Glossary

| Term | Meaning |
|---|---|
| Hub | `pitv-hub`, the always-on Python service on the Pi that the app talks to |
| `pitvctl` | Command-line client for the hub, used on the Pi, over SSH and by launcher tiles |
| Launcher | The full-screen TV home screen (Flex Launcher or the contingency `pitv-launcher`) |
| Overlay | Small on-TV notification layer drawn above all windows (`pitv-overlay`) |
| Handoff | Sending a URL from the phone so the Pi fetches and plays it itself |
| Mirroring | Copying the phone's screen to the TV (AirPlay/scrcpy) |
| Tile / app | Entry in `apps.yaml` |
| Action | Entry in `actions.yaml` |
| Fake mode | Hub running with simulated backends, without Pi hardware |
| Web client | The browser remote the hub serves at `/` (E15), a secondary client next to the native apps |
