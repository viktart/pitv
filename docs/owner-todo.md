# Owner TODO: things that need you

## START HERE: 2026-12-28, YouTube app controls (E13-S12) are built, not yet on the Pi

1. **Tell Claude when the TV is free** (nobody watching, about 20 minutes, someone able to look at it). Claude then runs the rest of the spike (seek, next, previous, and the `C`/`A`/`D`/`P` keys, during a video, an ad, a live stream, a Short and on the home screen), deploys the hub and checks it with `wsclient.py`. A deploy closes the YouTube app.
2. **Put the new apps on your phones** after that: Android `./gradlew :app:installDebug`; iPhone from Xcode (`cd ios && xcodegen generate`).
3. **Check** (`testing.md` 5.3): the strip, the full player, the lock-screen card and Android notification, VoiceOver/TalkBack on the new buttons. `tools/test-e2e.sh --ios --only test06c_YouTubeAppControls`, `tools/test-e2e.sh --android --only t09c_youTubeAppControls`, `tools/test-e2e.sh --guided --only youtube-app-controls`.
4. **Use it for an evening** and say whether the strip is in the right place.

## Earlier: 2026-12-22, page video (E13-S11) is built

Checked on the Pi with the test page, not on a real film page or a phone. In order:

1. **Put the new apps on your phones** (the Pi already has the new hub): Android `./gradlew :app:installDebug`; iPhone from Xcode (`cd ios && xcodegen generate`).
2. **Close Brave on the Pi once** and remove any hand-loaded "Pi TV" extension in `brave://extensions`. Start Brave from the Pi TV tile: a Brave opened from the desktop menu has no extension.
3. **Film page** (`testing.md` 5.2): start a video, then from iPhone, Android and the web remote try play/pause, seek, speed, Subtitles, Audio, Quality, Fill screen plus F11. Also the lock-screen card, the Android playback notification, and "Play page on TV" in Brave's right-click menu.
4. **The three players of the example site** (E13-S11 part A, first box): needs you to pass the site's check.
5. **Decision: autoplay flag.** Recommended: do not add it (click the page's play button once).
6. **End-to-end tests on your phones** (the Android one passed on the emulator against the Pi on 2026-12-23; no phone has run it): `tools/test-e2e.sh --ios --only test11b_PageVideoTrackMenus`, `tools/test-e2e.sh --android --only t14b_pageVideoTrackMenus`, and `tools/test-e2e.sh --guided --only page-video-menus`. Close Brave on the Pi first.
7. **Known bugs KB-1 to KB-3** stay parked as you decided (`known-bugs.md`); say if you want them fixed.

Also built on 2026-12-22, nothing for you to do unless you want to: the "Update the app / Update the hub" screen in both apps (E09-S04), and `tv.volume_target: cec` (E07-S08), which is untested on a device because your TV has no CEC.

## Earlier: everything that needs you, from the autonomous run of 2026-12-18

Claude built and tested everything it could without you (details in each epic's *Implementation notes*). What is left needs your hands, a phone, a device, an account or a decision. Sections below, in the order I would do them:

1. ~~**Decisions**~~ done 2026-12-18: `kill -9` restart time accepted as is; Apple push stays off for now.
2. **Deploy once with the latest build** (the Pi is already on the latest hub): Android `./gradlew installDebug`; iPhone from Xcode (`cd ios && xcodegen generate`; a new App ID `...app.liveactivity` is registered on the first build).
3. **Phone checks** (phones in hand, about 30 minutes): scrubbing (E10-S11 / E15-S13), infrared (E10-S12, Android only), lock-screen card (E10-S13), Bluetooth and sound screens (E16). The checklists are the four sections titled "checks for you".
4. **A Bluetooth device in pairing mode** (E16 spike, `testing.md` §5.6) and **your TV model / which infrared code worked** (E10-S12).
5. **The 24-hour soak: a task that waits for your command.** Claude starts it only when you say so (owner, 2026-12-19), and only at the very end of development: the hub restarts often until then, and a restart ends a run.
   - [ ] **Soak run (E14-S03, NFR-REL-03).** On your command Claude starts, ON the Pi: `nohup ~/pitv/hub/.venv/bin/python ~/pitv/tools/perf/soak.py --hours 24 --out ~/soak-final > ~/soak-final.log 2>&1 &`, then nobody deploys or restarts the hub for 24 h. Result: `ssh pitv cat soak-final/summary.txt soak-final/events.log soak-final/remote-addresses.txt` (PASS = no crash, RSS growth under 20 %); `remote-addresses.txt` is also the E14-S01 outbound-network review.
   - Before it: **check the Pi's power supply and plug.** Two power losses ended the first two runs (2026-12-18, cause unknown: the journal is volatile). A persistent journal would show the next one (`sudo mkdir -p /var/log/journal && sudo systemd-tmpfiles --create --prefix /var/log/journal && sudo systemd-journald restart`; needs your OK).
   - Earlier data: `~/soak-20261218-interrupted-by-reboot`, `~/soak-20261218b-power-loss`, `~/soak-20261219-stopped-for-deploy` (RSS 62 MB at the start, 74 MB after 2 h with perf tests in between).
5b. ~~**YouTube failures**~~ fixed and deployed 2026-12-19 (ADR-020). The bgutil PO token provider was tried and does not help; the trial files were removed from the Pi on your OK. NFR-PERF-03: p50 2.38 s, p90 9.5 s (target 8 s), your call.
   - **Later on 2026-12-19: YouTube now plays as HLS** (ADR-020, amended): in a headless test on the Pi, 17 of 17 HLS plays worked, against 2 of 5 direct streams, and 2× speed no longer stalls. It starts about 1.4 s slower. `playback.prefer_hls: false` in `config.yaml` switches it off.
   - [x] **Decision: mpv 0.42 or newer?** You chose to try it (2026-12-19): E04-S13, ADR-021.
   - [x] **Run once on the Pi:** `mpv-deps` (done by you, 2026-12-19). mpv 0.42 is built in `~/.local/opt/mpv` and checked headless (ADR-021).
   - [x] **TV checks for mpv 0.42** (2026-12-19): picture, OSD, remote keys, dropped frames (pass) and share-to-first-frame (p50 2.93 s, p90 3.13 s) are fine; the hub now uses 0.42.
   - [x] **`libva-dev` + rebuild** (2026-12-20): you ran `mpv-deps` again; Claude rebuilt mpv and confirmed `hwdec-current=drm` for HEVC (zero-copy, same as 0.40). E04-S13 is done; ADR-021 is Accepted.
6. **Things only you can approve** (Pi shutdown, sudo, Apple account): E14 uninstall + reboot test, `pitvctl self-update` (the Pi copy has no `.git`), Apple push (optional), E13 installs that need `sudo` (see its notes), the manual sign-off in `docs/testing.md` §5.
7. ~~**When the TV is free**~~ done 2026-12-19 (the five perf scripts did not exist; I wrote and ran them, results in `docs/testing.md` §6 and the E14 notes). Two **decisions for you** came out of it: NFR-PERF-03 is 5.16 s p50 against 5 s (accept, or let the hub resolve the stream URLs itself, about 1.2 s faster), and NFR-PERF-04 for 1080p60 at 1.25× cannot be met on a 60 Hz screen (change the requirement to count only decoder drops). Still open: boot time (needs a reboot). `tools/smoke-test.sh` with `PITV_TEST_URL` was not re-run.


Claude Code adds items here while working autonomously and leaves them for when you are available. Newest at the bottom of each section. Tick or delete items when done.

## Blocking device work (nothing on the Pi can be verified until these are done)

- [x] (done 2026-12-08, `ssh pitv` works, Trixie 13.8, first `deploy --full` ran) **Pi not reachable from this Mac.** `ssh pitv` does not resolve and `~/.ssh/config` has no `Host pitv` block. Flash/boot the Pi per `pi/README.md`, then run `tools/setup-ssh.sh` (once it exists, E03-S01) and `tools/deploy.sh --full`. Until then every `[device]` criterion stays unchecked and its epic is marked *Awaiting verification*.
- [x] **sudo password for the first install.** `pi/install.sh` asks for it once, interactively. Run `tools/deploy.sh --full` yourself from a terminal (Claude cannot type it). (done: the units and the hub run on the Pi, installed before 2026-12-12)

## Decisions / answers needed (docs/requirements.md §9)

- [x] OQ-01: iOS first, then Android (your answer, 2026-12-13); matches what was assumed.
- [x] OQ-03: paid Apple Developer account (your answer, 2026-12-13): installs last a year instead of 7 days, and TestFlight is available for E09 distribution.
- [x] OQ-02: TV model unknown; no HDMI-CEC detected (`cec=False` on the Pi). Both cases are supported (your answer, 2026-12-13).
- [x] OQ-04: local media comes from a USB drive and plays in mpv (your answer, 2026-12-13).
- [x] OQ-05: Home pauses video and keeps the place (your answer, 2026-12-13); built, tested and checked on the TV. Resume from the phone brings it back; 30-minute auto-stop; music keeps playing.
- [x] OQ-06: Bluetooth audio is covered by the app's output picker (your answer, 2026-12-13). Pairing new devices from the app and audio settings are a new epic, E16 (added at your request, 2026-12-13); its first story is a spike that needs you to put your speaker or headphones into pairing mode. Bluetooth is running on the Pi and a paired speaker already shows up as an output; new devices are paired once in the Pi's desktop Bluetooth settings.
- [x] OQ-07: no streaming services in use now (your answer, 2026-12-13). Installing them from the app is parked in `docs/maybe-someday.md`. E13-S02 can still run the public Widevine test streams without any account.
- [x] **ADR-015 (web client, E15):** accepted 2026-12-11.
- [x] OQ-08: web sessions have full rights, like every paired device (your answer, 2026-12-13).
- [x] OQ-09: the web client stays on by default (your answer, 2026-12-13).
- [x] E15-S01 closed by your sign-off on 2026-12-11. Touch, keyboard, Home Screen and TLS were never measured; they come back as `[phone]` checks in E15-S07 and S10.
- [x] **E15-S11, Playwright and WebKit:** approved 2026-12-12 and installed (968 MB in `~/Library/Caches/ms-playwright`, more than the ~300 MB I estimated; delete it with `rm -rf ~/Library/Caches/ms-playwright` if you need the space, the browser tests then skip with a note).
- [x] **E15-S10:** no-go (your answer, 2026-12-12). Closed as Won't in the epic and ADR-015.

Deferred checks that block nothing are in `docs/check-later.md`; parked ideas are in `docs/maybe-someday.md`.

## Housekeeping notices

- [x] The stale root copy of `E09-mobile-foundation.md` was removed (the live one is `docs/epics/E09-mobile-foundation.md`).
- [x] `git init` was run in the repo by Claude (README step 1) and work is committed locally, per story. Nothing is pushed anywhere. (acknowledged)
- [x] `uv` lives in `~/.local/share/pitv-dev-tools/venv` and stays as it is (owner, 2026-12-13): it runs `uv add` and `uv sync` for the hub.

## Needs your approval

- [x] **E03-S08 `.claude/settings.json`**: declined by the owner on 2026-12-13. No permission rules are added; commands keep asking according to the current permission mode, and the "ask first" list stays an instruction in CLAUDE.md.

## Verify when convenient (Mac, no Pi needed)

- [x] Deno on the Mac: installed 2026-12-13 with your approval, from Deno's official release (`~/.deno/bin/deno`, 2.9.9; `brew install deno` tried to build Python from source, so it was stopped). `tools/test-web.sh` now runs everything here; remove with `rm -rf ~/.deno`.
- [x] Open `http://pitv.local:8765/` on both phones (covered by your sign-off of the S04–S12 phone checks, 2026-12-13).

- [x] Run `tools/run-fake-hub.sh` (without `--no-advertise`) and `dns-sd -B _pitv._tcp` in another terminal; "Pi TV" should be listed (E02-S06/E03-S05). Checked 2026-12-13 with `dns-sd -B _pitv._tcp` from the Mac: the Pi's real hub "Pi TV" is listed. Something on this network also advertises changing "Pi TV test <id>" instances; it is not a process on this Mac (probably another machine or a simulator running tests), so ignore it unless it keeps appearing.

## E15 web client: phone checks (collected while Claude worked on without you)

Open `http://pitv.local:8765/` on the phone (the Pi must run the latest `tools/deploy.sh`). Tick what works, note what does not. Claude has verified all of this only in a desktop browser against a fake hub.

- [x] **S04 reconnect:** with the remote open and connected, lock the phone for a minute (or switch Wi-Fi off and on). Back on the page, "Connected" returns within about 2 seconds without reloading. _(signed off by you, 2026-12-13)_
- [x] **S05 Home Screen:** Safari: Share → Add to Home Screen; Chrome: menu → Add to Home screen. Name "Pi TV", the TV icon, opens without browser bars. Report whether it needs pairing again (a Home Screen app may not share the browser's cookie). _(signed off by you, 2026-12-13)_
- [x] **S06 feel:** D-pad, volume and seek buttons answer without lag; the phone vibrates on press where the browser allows (Android Chrome yes, iPhone Safari no). _(signed off by you, 2026-12-13)_
- [x] **S07 trackpad:** the Trackpad surface moves the pointer, taps click, two fingers scroll, hold-then-move drags, and the page does not scroll, zoom or go back while you use it. Use it for two minutes and watch for stutter. _(signed off by you, 2026-12-13)_
- [x] **S07 typing:** *Live* and *Compose* keyboard type "zażółć gęślą jaźń" and an emoji into Brave on the TV. Keep-screen-on is not offered (it needs trusted HTTPS; S10 was closed as Won't). _(signed off by you, 2026-12-13)_
- [x] **S09 bookmark:** Settings → *Send the page you are on…*, copy the code, make the bookmark as the steps say (Safari iPhone, Chrome Android), then open it on a YouTube page: the remote opens with that video's link ready and nothing plays until you tap. Tell me if Safari or Chrome refuses the address. _(signed off by you, 2026-12-13)_
- [x] **S12 QR code:** run the *Show web remote QR* action (or `ssh pitv pitvctl web qr`), point the iPhone camera and the Android camera at the TV: each should offer to open `http://pitv.local:8765/`. Also check it is readable from the sofa (the code is about 560 px square on a 1080p TV). _(signed off by you, 2026-12-13)_
- [x] **NFR-PERF-05 with a connected client:** done 2026-12-13 with your approval (throwaway device created and revoked; the list is as before). It failed at first (3.8 % CPU); the hub's polling was the cause and is fixed: 0.80 % CPU and 61 MB with one session for 10 minutes. One visible effect for you to know about: with a phone connected but untouched, changes made on the TV itself reach the phone after up to 3 s (volume from outside: 8 s) instead of 0.5 s (1 s). Say if you want the quiet intervals shorter (`QUIET_POLL_S` in `hub/src/pitv_hub/services/windows.py` and `audio.py`), at some CPU cost.
- [x] **S09 Shortcut (iPhone):** make the share-sheet Shortcut from `docs/user-guide.md` ("Send a link from the browser"), share a YouTube page to it. The remote page opens with the link; *Play now* plays it. Tell me the exact action names if they differ from the guide. _(signed off by you, 2026-12-13)_

## Toolchains (for the mobile apps)

- [x] Android toolchain: found Android Studio (JBR JDK 25), SDK in `~/Library/Android/sdk` and Gradle 9.9.3. Build with `JAVA_HOME="/Applications/Android Studio.app/Contents/jbr/Contents/Home" ./gradlew :core:test`. No system `java` exists, so export JAVA_HOME first.
- [x] iOS signing: `ios/Config/Signing.xcconfig` already exists with your team and bundle prefix (checked 2026-12-13 without printing the values). It is git-ignored and was never committed; the tracked `Base.xcconfig` and `Signing.example.xcconfig` hold placeholders only. **The repo is public: never put a Team ID, bundle prefix, token or key in a tracked file.**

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

- **CEC skipped (2026-12-08):** the owner's TV (Philips-style menu, no EasyLink/CEC option found) does not support HDMI-CEC. E07-S02 and the CEC checks are N/A; power/input control stays manual until E10-S12 (TV power by the Android phone's infrared emitter). The `cec.device` doctor warning is expected.

- **Flex Launcher 2.2** was installed on the Pi from its GitHub .deb (`sudo apt-get install /tmp/flex-launcher.deb`); remove with `sudo apt remove flex-launcher`. The installer's `launcher` step now installs the same pinned .deb (SHA-256 checked) on a fresh Pi and keeps an existing install (2026-12-13). `sudo` on the Pi is not passwordless: it only worked earlier through a cached login from the Pi's own terminal.
- **Steam Link first run (E13-S04):** on the Pi, run `steamlink` once in a terminal and type your sudo password when it asks to install its udev rules (the tile otherwise stops at that prompt). Then try the tile with a Steam PC on the network.

## E10-S11 / E15-S13 scrubbing: checks for you (collected while Claude worked on without you)

Built and tested on the Mac (hub, iOS, Android, web). Deploy first (`tools/deploy.sh`), then with a 20-minute YouTube video and a local file playing on the TV:

- [ ] **iPhone and Android, Touch surface:** slide slowly: the TV shows `12:34 / 45:00 (+2:10)` with a bar and the picture follows. Lift: it continues within 1.5 s and lands within ±2 s of the time on the phone. Drag back to where you started and lift: nothing changes.
- [ ] **Edge taps:** three quick taps on the right quarter move +30 s (the phone flashes `+30`); a tap in the middle pauses and plays.
- [ ] **Back out of the player:** swipes are arrows again in the launcher.
- [ ] **Feel:** no accidental scrubs from taps, fine control near the target, a full jump takes at most three drags on a 2-hour video. Tell me if the gain is too high or low (`TouchRules.gain` in the three clients and `touch-surface-cases.json`).
- [ ] **Web (Safari and Chrome):** the same, plus no page scroll or back-swipe during a scrub.
- [ ] **VoiceOver / TalkBack:** the surface offers increment/decrement (iOS) or "Forward/Back 10 seconds" (Android) while a video plays.
- [ ] **Spike (Claude can run it once you OK a video on the TV):** keyframe-seek time on the Pi for a 1080p YouTube stream and a local file. If the median is over 400 ms, set `playback.scrub_preview: local` and note it in `decisions.md`.

## E10-S12 infrared: checks for you (collected while Claude worked on without you)

Built and tested on the Mac and the emulator. The app (Android, `./gradlew installDebug`) and the Pi (`tools/deploy.sh`) need the latest build.

- [ ] **Spike on your Android phone and TV:** Settings → TV, audio & mirroring → *Set up infrared control*. The Pi reads the TV's EDID as manufacturer `UPP`, name `MT25` (checked 2026-12-18; `pitvctl status --json` shows it), so setup will not start on a brand: it walks all sets from the beginning. If you know the real brand, tell me and I will map `UPP`. Tell me which code number turned the TV off (it says "Code n of N"), and I will mark that set verified and trim the table. If none works, tell me the TV model and I will add its code or you can paste a Pronto code.
- [ ] **Power tile at 3 m:** the TV tile sends Power from the couch, and still works with the hub stopped (`ssh pitv sudo systemctl stop pitv-hub` needs your OK, or just switch the phone to airplane mode plus Wi-Fi off and on).
- [ ] **iPhone and browser:** the TV tiles are gone and Settings says why.
- [ ] Log of `getCarrierFrequencies()` is not recorded by the app; if the TV ignores 38 kHz codes, tell me and I will add a small diagnostics line.

## E16 Bluetooth: checks for you (collected while Claude worked on without you)

Deployed to the Pi 2026-12-18 and checked there without touching your speaker: `pitvctl bluetooth list|scan`, `doctor`, idle footprint (0.87 % CPU, 62 MB). Needs your hands:

- [ ] **Spike E16-S01 on the real device:** put a speaker or headphones (not the Xiaomi that is already paired) in pairing mode, then `ssh pitv pitvctl bluetooth scan` and `pitvctl bluetooth pair <address>`: note how long the device takes to appear and whether it pairs. Then the checklist in `docs/testing.md` §5.6 (reconnect after switching off and on, after a Pi reboot, a device that asks for a PIN, the audio delay by ear). Tell me the results and I will fill ADR-019 and trim the failure texts.
- [ ] **Phones:** the Bluetooth and Sound sections in Settings → TV, audio & mirroring on the iPhone, the Android phone and the web page.
- [ ] The HDMI output on the Pi shows volume `0.00 MUTED` in `wpctl status` right now (seen 2026-12-18 while checking Bluetooth). It may be intended; check that the TV has sound.

## E10-S13 lock screen: checks for you (collected while Claude worked on without you)

- [ ] **iPhone:** build with Xcode (`cd ios && xcodegen generate`, run on the phone with your paid account; Xcode will register a new App ID for the extension, `...app.liveactivity`, and add it to the App Group). Play a YouTube video from the phone, lock it: the card shows. Press all five buttons from the lock screen: the TV reacts each time and the card is right within about 2 seconds. Pause with the TV's own remote: the card goes grey within 5 minutes. Note how long a button takes while locked (the spike question), and whether the Dynamic Island view is fine.
- [ ] **Android:** install the app, play a video, lock the phone: the card has Back 10 s, Play/Pause, Forward 10 s and two volume buttons (the custom actions may sit in the expanded view on some Android versions). The phone's volume keys change the TV's volume with the screen on the lock screen and with the screen off. Tell me which buttons show in the compact view on your phone.

## Decisions for you (collected while Claude worked on without you)

- [x] (decided 2026-12-18: accept as is) **E02-S09 `kill -9` restart time:** the hub is listening 5.6 s after it is killed (2 s systemd `RestartSec` + about 3 s Python start-up). The criterion says "within 3 s". Accept it as is, or should I set `RestartSec=1` (about 4.5 s)? Making Python start faster means lazy imports; not worth it unless you want it.

## E10-S14 Apple push (optional, only if you want it; collected while Claude worked on without you)

Everything is built and tested on the Mac with a fake Apple server; nothing is sent to Apple unless you do this. It needs your paid developer account.

- [ ] Follow README → "Optional: live iPhone lock-screen updates (Apple push)": create the APNs key, set `PITV_PUSH = YES` in `ios/Config/Signing.xcconfig`, rebuild the app, run `pitvctl push enable ...` on the Pi (I will not do this one for you: it puts your key on the Pi), open the app once, then `ssh pitv pitvctl push test`.
- [ ] The six device checks in E10-S14 (card appears within 5 s with the app force-quit; pause from the TV remote within 3 s; queue advances; stop; `push disable` leaves E10-S13 behaviour and no files; internet unplugged). Tell me what the card does on the first start, in particular whether Apple accepts the push-to-start without a banner (see the epic note about `alert`).
- [x] (decided 2026-12-18: not now, stays off) If you decide you do not want push at all: say so and I will leave it as is (it is off by default and adds only two dependencies that load when it is on).

## E13 and E14 leftovers that only you can do (collected while Claude worked on without you)

- [ ] **E13-S05 Moonlight:** run Moonlight's official Raspberry Pi install once (their script needs a root shell, so I did not automate it), then tell me and I will check the tile launches it; the 4K60 HEVC hardware-decode check needs your PC.
- [ ] **E13-S04 Steam Link:** run `steamlink` once in a terminal on the Pi and type your sudo password for its udev rules; then try the tile with a Steam PC.
- [ ] **E13-S09 retro games (Could, optional):** the opt-in installer step is built (`PITV_ESDE_URL=... PITV_ESDE_SHA256=... pi/install.sh --only retro-games`, needs sudo and the ES-DE arm64 AppImage URL and checksum from its release page). Say if you want it: we install it on the Pi together, test it on labwc with a gamepad, record the window app_id and then add the tile from `pi/config/apps.retro-games.example.yaml`.
- [ ] **E14-S04 uninstall and E14-S05 self-update:** the code and sandbox tests exist; running them on the real Pi means an uninstall plus a reboot (and the Pi has no `.git` for `self-update`). Tell me when you are happy for that, or do it yourself with `pi/uninstall.sh --dry-run` first.
- [ ] **E14-S06:** the version bump and tag `v1.0.0` (the changelog is ready) and your sign-off on `docs/testing.md` §5 once the phone checks are done.
- [ ] **E13-S07 "Play on TV player" from Brave (Could):** the manifest is installed on the Pi (2026-12-18). One step left for you: in Brave on the Pi, `brave://extensions` → Developer mode → Load unpacked → `~/pitv/pi/native-host/extension`, and tell me the extension id it shows (it should be `jjnnieedbmpnbjpceiehjeennhpgncom`; if not I correct the manifest). Then the context menu "Play on TV" sends the page to mpv.

- [ ] **E13-S11 spike, owner-side checks (the example film site is behind a Cloudflare check that blocks scripts):** Claude finished what a script can do (ADR-023 findings). What is left needs you in front of the TV, about 10 minutes: pass the site's check in the spike Brave, start the video in each of the three player tabs, and let Claude run the frame dump. Exact steps are in E13-S11 part A, first box. Also look at whether Player B's 1080p entry makes the picture sharper.
- [ ] **Check the 2026-12-23 changes on your phones.** Install the new iOS build (Android is already on your phone, and the Pi is deployed). Restart Brave if it was open. Then: hold a scroll button; open and hide the keyboard in the browser layout; volume and *Full screen* in the player; the close button in the header; on a series, *Season*, *Episode* and *Audio* in players 1 and 2; *Subtitle settings* in player 2; and on Android the five buttons of the playback notification.
- [ ] **E10-S15, try the *Adaptive center* layout.** Install the new builds, then Settings → Layout → *Adaptive center*. Open the launcher, a video, Brave and an app on the TV: the middle should change by itself and the rows below should stay put. Tell Claude what you miss or never use, and whether A, B and C can go.
- [ ] **E13-S11 player 1, subtitles and quality.** Its season, episode and voice-over work from the phone now. Its own subtitle and quality menus exist only while a video plays: on the TV, start a film in the first tab, open the gear, then *Subtitles*, leave it open and tell Claude.
- [x] **E13-S11 decision: autoplay flag.** Decided 2026-12-23: **not added** (owner). A page video is started by a click on the TV; the phone controls it from then on.
