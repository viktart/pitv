# Owner TODO: things that need you

Claude Code adds items here while working autonomously and leaves them for when you are available. Newest at the bottom of each section. Tick or delete items when done.

## Blocking device work (nothing on the Pi can be verified until these are done)

- [x] (done 2026-12-08, `ssh pitv` works, Trixie 13.8, first `deploy --full` ran) **Pi not reachable from this Mac.** `ssh pitv` does not resolve and `~/.ssh/config` has no `Host pitv` block. Flash/boot the Pi per `pi/README.md`, then run `tools/setup-ssh.sh` (once it exists, E03-S01) and `tools/deploy.sh --full`. Until then every `[device]` criterion stays unchecked and its epic is marked *Awaiting verification*.
- [ ] **sudo password for the first install.** `pi/install.sh` asks for it once, interactively. Run `tools/deploy.sh --full` yourself from a terminal (Claude cannot type it).

## Decisions / answers needed (docs/requirements.md §9)

- [ ] OQ-01: phone models/OS and which platform first. Claude is assuming the default (**iOS first**, then Android).
- [ ] OQ-03: paid Apple developer account or free (weekly reinstall)? Affects E09 distribution only.
- [ ] OQ-02, OQ-04…OQ-07: TV/CEC model, local-media source, Home behaviour (default: stop), Bluetooth audio, streaming services. Defaults are used until you answer.
- [x] **ADR-015 (web client, E15):** accepted 2026-12-11.
- [ ] OQ-08 (full rights or a guest role for web sessions) and OQ-09 (web client on by default): defaults (full rights, on) are used until you answer.
- [x] E15-S01 closed by your sign-off on 2026-12-11. Touch, keyboard, Home Screen and TLS were never measured; they come back as `[phone]` checks in E15-S07 and S10.

- [ ] **E15-S11, Playwright and WebKit (needs your OK to download):** the browser UI tests drive the Chrome already on this Mac over its DevTools port (`hub/tests/web_ui/`, no download), so they cover Chromium behaviour only. iPhone Safari (WebKit) is covered only by the phone checks below. If you approve it, Claude will add Playwright as the dev group `web-e2e` (`uv add --group web-e2e playwright`, then `playwright install webkit chromium`, roughly 300 MB in `~/Library/Caches/ms-playwright`) and swap the small driver `tests/web_ui/cdp.py` for it; the tests themselves stay as they are. Say "approve Playwright" or "stay with Chrome only".
- [ ] **E15-S10, go or no-go on the installable, offline, wake-lock web app:** it needs HTTPS that the phones trust, and the spike never established that (the iPhone loaded the https test page but nobody noted whether the certificate was trusted or the warning was bypassed). Facts: the hub's certificate has only a common name and no subject-alternative-name, so no browser can trust it by name; a trusted one needs a new certificate with `pitv.local` and the IP in it, installed on each phone (iPhone: a profile plus Settings → General → About → Certificate Trust Settings; Android: Settings → Security → Install a certificate), and turning TLS on makes every native app pair again (`pitvctl tls on`, user guide). What you would get: the screen stays on while the remote is open, an offline shell, and on Android a share-sheet entry "Pi TV". What you keep without it: Add to Home Screen, the bookmark and the Shortcut for sending links, everything else. Claude recommends **no-go for now** (close S10 as Won't, recorded in ADR-015) unless keep-screen-on or the Android share entry matters to you. Tell Claude which.

## Housekeeping notices

- [x] The stale root copy of `E09-mobile-foundation.md` was removed (the live one is `docs/epics/E09-mobile-foundation.md`).
- [ ] `git init` was run in the repo by Claude (README step 1) and work is committed locally, per story. Nothing is pushed anywhere.
- [ ] `uv` was installed from PyPI into `~/.local/share/pitv-dev-tools/venv` (a `brew install uv` started compiling cmake from source and was cancelled). Install `uv` your preferred way and delete that folder if you like.

## Needs your approval

- [ ] **E03-S08 `.claude/settings.json`**: Claude was not allowed to write its own permission rules. Please create `.claude/settings.json` (or run `/permissions`) with: allow `Bash(tools/*.sh:*)`, `Bash(tools/wsclient.py:*)`, `Bash(uv run:*)`, `Bash(uv sync:*)`, `Bash(xcodegen:*)`, `Bash(xcodebuild:*)`, `Bash(swift test:*)`, `Bash(./gradlew:*)`, `Bash(ssh pitv:*)`; ask for `Bash(*sudo*)`, `Bash(*reboot*)`, `Bash(*shutdown*)`, `Bash(*rm -rf*)`, `Bash(*/boot/firmware*)`. Then add one line about it to CLAUDE.md.

## Verify when convenient (Mac, no Pi needed)

- [ ] Install Deno on the Mac for the web client checks: `brew install deno` (E15). Until then Claude runs `deno task check`/`test` on the Pi.
- [ ] Open `http://pitv.local:8765/` on both phones: it should show "Pi TV · hub 0.1.0 · API 1" (E15-S02, optional).

- [ ] Run `tools/run-fake-hub.sh` (without `--no-advertise`) and `dns-sd -B _pitv._tcp` in another terminal; "Pi TV" should be listed (E02-S06/E03-S05).

## E15 web client: phone checks (collected while Claude worked on without you)

Open `http://pitv.local:8765/` on the phone (the Pi must run the latest `tools/deploy.sh`). Tick what works, note what does not. Claude has verified all of this only in a desktop browser against a fake hub.

- [ ] **S04 reconnect:** with the remote open and connected, lock the phone for a minute (or switch Wi-Fi off and on). Back on the page, "Connected" returns within about 2 seconds without reloading.
- [ ] **S05 Home Screen:** Safari: Share → Add to Home Screen; Chrome: menu → Add to Home screen. Name "Pi TV", the TV icon, opens without browser bars. Report whether it needs pairing again (a Home Screen app may not share the browser's cookie).
- [ ] **S06 feel:** D-pad, volume and seek buttons answer without lag; the phone vibrates on press where the browser allows (Android Chrome yes, iPhone Safari no).
- [ ] **S07 trackpad:** the Trackpad surface moves the pointer, taps click, two fingers scroll, hold-then-move drags, and the page does not scroll, zoom or go back while you use it. Use it for two minutes and watch for stutter.
- [ ] **S07 typing:** *Live* and *Compose* keyboard type "zażółć gęślą jaźń" and an emoji into Brave on the TV. Keep-screen-on only works over HTTPS (so not before S10).
- [ ] **S09 bookmark:** Settings → *Send the page you are on…*, copy the code, make the bookmark as the steps say (Safari iPhone, Chrome Android), then open it on a YouTube page: the remote opens with that video's link ready and nothing plays until you tap. Tell me if Safari or Chrome refuses the address.
- [ ] **S12 QR code:** run the *Show web remote QR* action (or `ssh pitv pitvctl web qr`), point the iPhone camera and the Android camera at the TV: each should offer to open `http://pitv.local:8765/`. Also check it is readable from the sofa (the code is about 560 px square on a 1080p TV).
- [ ] **NFR-PERF-05 with a web client:** pair a throwaway device once with `tools/wsclient.py pair`, then on the Pi `python3 tools/perf/idle.py --clients 1` (10 minutes). Without clients Claude already measured 0.67 % CPU and 59.8 MB.
- [ ] **S09 Shortcut (iPhone):** make the share-sheet Shortcut from `docs/user-guide.md` ("Send a link from the browser"), share a YouTube page to it. The remote page opens with the link; *Play now* plays it. Tell me the exact action names if they differ from the guide.

## Toolchains (for the mobile apps)

- [x] Android toolchain: found Android Studio (JBR JDK 25), SDK in `~/Library/Android/sdk` and Gradle 9.9.3. Build with `JAVA_HOME="/Applications/Android Studio.app/Contents/jbr/Contents/Home" ./gradlew :core:test`. No system `java` exists, so export JAVA_HOME first.
- [ ] iOS: `xcodegen` and Xcode are installed; signing team/bundle id still need `ios/Config/Signing.xcconfig` (copy from `Signing.example.xcconfig` once it exists).

## iPhone verification (when you have the phone)

1. `cp ios/Config/Signing.example.xcconfig ios/Config/Signing.xcconfig`, fill in team and bundle prefix, `cd ios && xcodegen generate`, open `PiTV.xcodeproj`, run on the iPhone.
2. Start `tools/run-fake-hub.sh`; the hub should appear under "Pi TV on your network" (grant Local Network). Pair with the code from the hub terminal.
3. Check Remote, Trackpad, Apps, Actions against the fake hub (`E10`); then share a YouTube link from Brave/Safari (`E11`, `testing.md` §5.3).

## Status snapshot (2026-12-08)

Done on the Mac, verified by tests: hub (368 pytest tests, ruff, mypy --strict), PiTVKit (34 `swift test` tests), iOS app builds and its unit tests pass on the simulator, `tools/test-mobile-contract.sh` passes (iOS client <-> fake hub).

Not started (needs the Pi, a phone or a toolchain I don't have):
- E13 (Brave, DRM spike, VacuumTube, Steam Link, Moonlight installer steps) and E14 (hardening, perf measurements, uninstall check, user guide): all `[device]`/`[manual]`.
- Android: `:core` protocol/client done (JVM tests); still to do: AGP `:app` with Compose UI, NsdManager discovery, Keystore storage, ShareActivity.
- All spikes: E04-S01, E05-S01, E06-S01/S07 (pitv-overlay), E07-S02, E12-S01.
- Remaining hub gaps: launcher supervision (E06-S04), overlay helper (E06-S07), journal-following AirPlay awareness (E12-S03), icon PNG generation (E06-S03), display mode (E07-S07 Could).
- iOS gaps: Settings screen (E10-S07), two-finger gestures, UI tests (E10-S09), App Intents (E10-S10 Could).

## Installer extras to run yourself

- Moonlight: follow the official Raspberry Pi instructions for `moonlight-qt` once (its setup script pipes to a root shell, so I did not automate it).
- After `tools/deploy.sh --full`, check `pitctl`/`pitvctl doctor` for the new `brave`, `mirroring`, `streaming` steps; some packages (uxplay, scrcpy, steamlink) may not exist in Trixie's default repos.

## Android on a device (ready when you are)

- The emulator `Medium_Phone_API_37.0` either exits at startup or, with `-gpu off`, stays `offline` in adb for 15+ minutes on this Mac (logs `tmp/emu.log`, `tmp/emu2.log`; probably no hardware acceleration), so the Android app has never run. A physical phone showed up in `adb devices`; I did not install anything on it.
- To try the app: `tools/run-fake-hub.sh` in one terminal, then `cd android && ./gradlew :app:installDebug` (JAVA_HOME as above), open "Pi TV", pick the hub (or type this Mac's LAN IP), pair with the code printed by the fake hub.

## Status snapshot 2 (2026-12-08, end of autonomous run)

Verified on the Mac: hub 384 pytest tests, ruff, mypy --strict; `pi/tests/run.sh` 18 pass; PiTVKit 35 tests; iOS unit tests and 3 XCUITests against the fake hub (`tools/test-ui.sh`); Android `:core` JVM tests, ktlint, Android Lint, `:app:assembleDebug`.

Left, and why it needs you or the Pi:
- Every spike (E04-S01, E05-S01, E06-S01, E06-S07, E07-S02, E12-S01) and most of E13/E14: they measure or install things on the Pi.
- All `[device]`, `[phone]` and `[manual]` checkboxes, the E14 sign-off, OQ-01..07 decisions.
- Android app never ran (emulator crashes here; a phone is on adb but I did not touch it).
- Small remaining code items: Android two-finger scroll, hub picker, sharing shortcut (E11-S04), Android UI/unit tests, iOS D-pad swipe mode, `pip-audit`, outbound-traffic review (E14-S01).

## First install on the real Pi (2026-12-08)

- `tools/deploy.sh --full` ran clean on Raspberry Pi 5 / Trixie 13.8 after one fix: `scrcpy` is not in Trixie, so it (and `uxplay`/`adb`) moved out of the required `packages` list; the optional `mirroring` step warns instead. Android mirroring needs scrcpy installed another way (E12).
- `doctor`: all OK except CEC (TV did not answer: enable HDMI-CEC on the TV), launcher/overlay not running (E06 spikes), uxplay inactive (toggled by the hub).
- yt-dlp warned about Deno on PATH during install; `doctor` shows `ytdlp.js_runtime: deno-2.9.8`, so it works.
- `pitvctl` is not on PATH for non-interactive `ssh pitv pitvctl ...`; use `cd ~/pitv/hub && ~/.local/bin/uv run pitvctl ...` until fixed.
- Moonlight is still yours to install (see Installer extras).

- **CEC skipped (2026-12-08):** the owner's TV (Philips-style menu, no EasyLink/CEC option found) does not support HDMI-CEC. E07-S02 and the CEC checks are N/A; power/input control stays manual. The `cec.device` doctor warning is expected.

- **Flex Launcher 2.2** was installed on the Pi from its GitHub .deb (`sudo apt-get install /tmp/flex-launcher.deb`); remove with `sudo apt remove flex-launcher`. The installer does not install it yet (E06 follow-up). `sudo` on the Pi is not passwordless: it only worked earlier through a cached login from the Pi's own terminal.
- **Steam Link first run (E13-S04):** on the Pi, run `steamlink` once in a terminal and type your sudo password when it asks to install its udev rules (the tile otherwise stops at that prompt). Then try the tile with a Steam PC on the network.
