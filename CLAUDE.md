# CLAUDE.md — Pi TV

Pi TV turns a Raspberry Pi 5 on the TV into an Apple TV-like media hub that is still a full Linux desktop. A native iOS/Android app is the remote: D-pad, playback, trackpad/keyboard, quick actions and "Send to Pi TV" from the share sheet. Videos handed off from the phone play natively in mpv at TV resolution.

The repository currently holds the **specification only**. You will build it story by story.

## Read before coding

1. `docs/requirements.md`: what to build (FR-/NFR- IDs, priorities, open questions)
2. `docs/architecture.md`: components, file locations, flows, config schema
3. `docs/api-protocol.md`: the phone ↔ hub contract (keep code, fixtures and docs in sync)
4. `docs/decisions.md`: ADRs; spikes write their findings here
5. `docs/epics/README.md`: plan, status table, Definition of Done. Then the current epic file.
6. `docs/dev-workflow.md` and `docs/testing.md`: how to deploy, debug and verify

## Hard constraints (do not violate; ask the owner if one blocks you)

1. **Target:** Raspberry Pi 5 running Raspberry Pi OS 64-bit desktop (Debian 13 Trixie) in its **default labwc Wayland session**. Never switch to X11 or another desktop, and never add a dependency that needs one (ADR-001).
2. **Handed-off video plays in mpv + yt-dlp, never in a browser** (ADR-002). Default 1080p, avc1 → vp9 → av01. The one exception: when the user picks "Open in YouTube" (play mode `app`), a YouTube link opens in the YouTube TV app (VacuumTube) through its `apps.yaml` entry (ADR-022, E13-S10). It never happens without the user's choice.
3. **Phone apps are native, one per platform:** Swift/SwiftUI for iOS and Kotlin/Jetpack Compose for Android. No Flutter, React Native or other cross-platform UI framework, and no web UI as the *primary* remote (ADR-006). Both apps implement the same features and protocol. A *secondary* browser client served by the hub is allowed (E15, ADR-015): static files in `web/`, no build step, no Node/npm on the Pi, and it never replaces a native feature. It is the only web UI allowed.
4. **LAN-only.** No cloud services, accounts or telemetry (NFR-PRIV-01). The one owner-approved exception is opt-in Apple push for the iOS lock-screen card (ADR-017, E10-S14): off by default, turned on only with `pitvctl push enable`, and nothing else may use it.
5. **No arbitrary command execution from the network.** Only `apps.yaml` entries and `actions.yaml` actions run (FR-SEC-06).
6. **Keep the Pi light.** No browser or Electron in always-on components. Hub idle <1% CPU, <100 MB RSS.
7. **Hardware behind interfaces.** Every OS/hardware call goes through a backend with a fake, so everything is testable on the Mac (ADR-011).

## Public repository (read before every commit)

The repository is **public** (github.com/viktart/pitv): everything committed is readable by anyone, and git history is permanent. A secret that was committed once has to be treated as leaked, even if the next commit deletes it.

- **Never commit:** an Apple Team ID or the bundle prefix (they live in the git-ignored `ios/Config/Signing.xcconfig`; the tracked xcconfig files hold placeholders), device or admin tokens, pairing codes, session cookies, private keys, certificates or keystores (`hub-key.pem`, `*.p12`, `*.jks`, `*.mobileprovision`), `~/.config/pitv/` contents, `admin.token`, `devices.json`, SSH keys or `~/.ssh/config`, Wi-Fi names or passwords, passwords, API keys, `.env` files, or the owner's real email address.
- **Use placeholders in docs, fixtures and tests:** example addresses (`192.168.1.40`, `pitv.local`), made-up device ids and names, `example.com`. Real LAN addresses, phone models and device ids belong in `tmp/`, not in committed text. Do not paste secrets into commit messages, docs or issue text either.
- **Scratch stays in `tmp/`** (git-ignored): screenshots (they can show private content), measurement output, tokens used by tools (`tmp/wsclient.json`). Delete a token file when its device is revoked.
- **Before every commit** read `git status` and `git diff --cached` for anything above. Add files by explicit path, never `git add -A` or `git add .` on the whole tree.
- Commits use the owner's GitHub no-reply address; do not change the git identity.
- **If something sensitive got committed or staged:** stop, do not push, and tell the owner at once. Removing it from history, rotating the secret and the decision to force-push are the owner's.
- Pushing, opening pull requests or publishing anything is done only when the owner asks.

## Repository layout (target)

```
CLAUDE.md  README.md
docs/                 # specification (this is the source of truth)
hub/                  # Python package pitv_hub: pitv-hub service + pitvctl CLI (uv project)
overlay/              # pitv-overlay GTK4 layer-shell helper (may live inside hub/ as a module)
pi/                   # install.sh, uninstall.sh, lib/, systemd/, udev/, labwc/, mpv/, flex-launcher/, config/
protocol/fixtures/    # JSON message fixtures shared by Python, Swift and Kotlin tests
ios/                  # Native iOS app: XcodeGen project.yml, PiTVKit (Swift package), PiTV app, PiTVShare extension
android/              # Native Android app: Gradle, :core (protocol/client/discovery/storage), :app (Compose UI + ShareActivity)
web/                  # Secondary browser client served by the hub (E15): static ES modules in web/app, Deno checks and tests
tools/                # deploy.sh, setup-ssh.sh, pi-logs.sh, tv-screenshot.sh, run-fake-hub.sh, wsclient.py, smoke-test.sh, perf/
tmp/                  # git-ignored scratch (screenshots, local tokens)
```

## Stack and conventions

- **Hub:**
  - Python 3.13 (≥3.11), `uv`, FastAPI + uvicorn, pydantic v2, asyncio, Typer, python-evdev (Linux-only extra)
  - mypy `--strict`, ruff, pytest + pytest-asyncio
  - Logs are logfmt to stdout (journald). Never log tokens, pairing codes or Authorization headers.
  - Subprocesses take argv lists with explicit timeouts. No `shell=True` except user `shell:` actions.
- **Shell:** bash, `set -euo pipefail`, shellcheck clean, idempotent. System changes live **only** in `pi/install.sh` steps. Edits to user files go inside `# >>> pitv >>>` marker blocks.
- **iOS:**
  - Swift, SwiftUI, Observation, Swift concurrency, iOS 17+
  - `URLSessionWebSocketTask`, Network framework `NWBrowser`, Keychain access group + App Group
  - Project generated by XcodeGen from `ios/project.yml`: edit the YAML, never the `.pbxproj`
  - Shared logic lives in the `PiTVKit` Swift package (also builds for macOS, so `swift test` runs without a simulator)
  - SwiftLint; Swift Testing/XCTest; XCUITest
- **Android:**
  - Kotlin 2.x, Jetpack Compose + Material 3, Navigation Compose, ViewModel, coroutines/Flow, API 29+
  - kotlinx.serialization, OkHttp (HTTP + WebSocket), `NsdManager`, Keystore + DataStore
  - Shared logic lives in the `:core` module, used by `:app` and `ShareActivity`
  - ktlint + Android Lint; JUnit; Compose UI tests
- **Web (E15):**
  - Plain ES2022 modules with JSDoc types, no framework, no runtime dependencies, no build step
  - `deno check`, `deno lint`, `deno fmt --check` and `deno test`
  - Playwright (Python, in `hub/`) for browser UI tests
  - First load ≤150 KB compressed
  - No inline script or style (CSP)
  - The token lives only in an HttpOnly cookie; page scripts never see it
- **Parity:** implement each mobile story on both platforms with the same behavior. Build the lead platform first (OQ-01, default iOS), then port.
- **Protocol changes:** update `docs/api-protocol.md`, `protocol/fixtures/`, the pydantic models, the Swift models (`PiTVKit`), the Kotlin models (`:core`) and, once E15-S04 exists, the web client's parsers (`web/app/core/`) in the same commit.
- **Config:** YAML in `~/.config/pitv/`. Generated files (Flex Launcher config, units, mpv config) come from templates in `pi/`. Never hand-edit them on the Pi.

## Commands

These are created during E02/E03. Keep this list accurate as they appear.

| Purpose | Command |
|---|---|
| Hub tests / lint / types | `cd hub && uv run pytest` · `uv run ruff check .` · `uv run mypy --strict src` |
| Fake hub on the Mac | `tools/run-fake-hub.sh` (pairing code prints in that terminal) |
| Installer tests (offline) | `pi/tests/run.sh` · `shellcheck -x pi/install.sh pi/lib/*.sh tools/*.sh` |
| Deploy to Pi (quick / full) | `tools/deploy.sh` · `tools/deploy.sh --full` |
| Pi logs / doctor | `tools/pi-logs.sh -f` · `ssh pitv pitvctl doctor --json` |
| TV screenshot (then open the printed PNG) | `tools/tv-screenshot.sh` |
| Simulate the phone | `ssh pitv pitvctl key down` · `tools/wsclient.py play <url>` |
| Device smoke test | `tools/smoke-test.sh` |
| Real-device E2E (phones ↔ Pi ↔ TV, E17) | `tools/test-e2e.sh` (`--ios`, `--android`, `--android-emulator`, `--only <test>`, `--pairing`, `--guided`); report in `tmp/e2e/<run>/report.md`. iPhone unlocked, Pi idle |
| Mobile contract test (fake hub + iOS client) | `tools/test-mobile-contract.sh` |
| iOS UI tests against the fake hub | `tools/test-ui.sh` |
| Web client (E15) | `tools/test-web.sh` runs everything (`--pi` runs the Deno part on the Pi) · `cd web && deno task check && deno task test` (Deno 2: `brew install deno` on the Mac, or `~/.deno/bin/deno` on the Pi) · `tools/test-web-contract.sh` (fake hub + web client contract test) · `cd hub && PITV_WEB_UI=1 .venv/bin/python -m pytest tests/web_ui` (Playwright UI tests on WebKit and Chromium; needs `uv sync --group web-e2e` and `.venv/bin/playwright install webkit chromium` once; skipped without `PITV_WEB_UI=1`) · the hub serves it at `/` on port 8765, `tools/run-fake-hub.sh` prints the URL |
| Page video (E13-S11) | `cd pi/native-host/extension && deno task check && deno task test` · `cd hub && PITV_PAGE_VIDEO=1 .venv/bin/python -m pytest tests/page_video` (real extension in Playwright Chromium; needs `uv sync --group web-e2e`, `playwright install chromium`, ffmpeg) · `tools/fake-page-video.py` stands in for the extension against a fake hub · `pitvctl page status` / `page dump` |
| iOS | `cd ios && xcodegen generate` · `cd ios/PiTVKit && swift test` · `xcodebuild -project ios/PiTV.xcodeproj -scheme PiTV -destination 'platform=iOS Simulator,name=<available sim>' test` |
| Android | `cd android && ./gradlew ktlintCheck lint test` · `./gradlew installDebug` · UI tests on a real phone: see below |

## Android tests on a real phone

The phone is the owner's daily device. The app on it holds a real pairing.

- **Setup.**
  - adb is `~/Library/Android/sdk/platform-tools/adb`, which is not on PATH.
  - Gradle needs `JAVA_HOME="/Applications/Android Studio.app/Contents/jbr/Contents/Home"`.
  - The debug app id is `com.example.pitv` and the test package is `com.example.pitv.test`.
- **Never run `connectedAndroidTest` on the phone.** It uninstalls the app, and its pairing, after the run. Install with `ANDROID_SERIAL=<serial> ./gradlew :app:installDebug :app:installDebugAndroidTest` (this keeps the app's data). Then run the tests with `adb shell am instrument`. On Xiaomi phones, the owner taps **Install** on each "Install via USB" prompt.
- **Unit tests** need no phone: `./gradlew test`.
- **Real-Pi end-to-end** (tests in `tv.pitv.app.e2e`): use `tools/test-e2e.sh --android`, never a hand-made `am instrument` run.
- **UI tests against a fake hub** (`FeaturesUiTest`, `LayoutsUiTest`, `MediaNotificationTest`, `MirroringUiTest`, `TrackpadUiTest`). Without `pitvHost`/`pitvToken` they skip.
  1. Start an isolated fake hub in the background, with `W=tmp/android-uitest` (absolute path):
     `cd hub && PITV_CONFIG_DIR=$W/config PITV_STATE_DIR=$W/state PITV_RUNTIME_DIR=$W/run .venv/bin/pitv-hub --fake --port 18771 --no-advertise`
  2. Create a test device with the same three env vars: `.venv/bin/pitvctl devices add --name "Android UI test" > $W/device.txt`. The token is the last line. Never print it.
  3. Reach the hub over USB with `adb reverse tcp:18771 tcp:18771`. The phone then uses `127.0.0.1:18771`, with no Wi-Fi or firewall involved.
  4. Keep the phone awake and unlocked. `stay_on_while_plugged_in` does nothing when the phone reports no power (common over USB), so also save `adb shell settings get system screen_off_timeout` and set it to `1800000`. Save `adb shell settings get global stay_on_while_plugged_in`, then run `adb shell svc power stayon true`.
  5. On Xiaomi (MIUI), the system blocks instrumentation from opening the app. Logcat shows `MIUILOG- Permission Denied Activity`, and the first test hangs forever. Run `adb shell appops set com.example.pitv 10021 allow` and leave it allowed: this is a dev phone, so never revert it.
  6. Run the tests in the background (they take several minutes):
     `adb shell am instrument -w -r -e notPackage tv.pitv.app.e2e -e pitvHost 127.0.0.1:18771 -e pitvToken "$TOKEN" com.example.pitv.test/androidx.test.runner.AndroidJUnitRunner`
     For one class, use `-e class tv.pitv.app.LayoutsUiTest` instead of `-e notPackage ...`. The log ends with `OK (n tests)` or with `FAILURES!!!` plus stack traces.
  7. **Clean up, always, even after a failure:**
     - Set `stay_on_while_plugged_in` and `screen_off_timeout` back to the saved values (leave appop 10021 on `allow`).
     - Run `adb reverse --remove tcp:18771`.
     - Stop the fake hub and delete `$W/device.txt`.
     - Launch the app normally once: `adb shell monkey -p com.example.pitv -c android.intent.category.LAUNCHER 1`. Test launches move the owner's `pitv` preferences aside, and a normal start puts them back (`TestIsolation`). Check that `shared_prefs/pitv.uitest-backup.xml` is an empty `<map />` (`adb shell run-as com.example.pitv cat ...`). Never print `pitv.xml`, because it holds tokens.
- **API levels.** The minimum is API 29. The Gradle-managed emulator (`./gradlew atd36DebugAndroidTest`) is API 36, so tests that only run there can hide API 33+ calls. Guard them with `Build.VERSION.SDK_INT`, as `MediaNotificationTest` does for `POST_NOTIFICATIONS`.

## Working on the Pi (over SSH from the Mac)

- Host alias `pitv` (see `docs/dev-workflow.md`). Use non-interactive commands only: `ssh pitv '<cmd>'`. Never open editors, pagers or TUIs.
- **Ask the owner first** before:
  - `sudo` outside the installer
  - reboot or shutdown
  - editing `/boot/firmware/*`
  - deleting anything outside `~/pitv` and `~/.config/pitv`
  - network changes
  - pairing/revoking real devices
- The installer may ask for a sudo password interactively. Tell the owner to run it themselves if `sudo -n true` fails.
- For anything visual, take a TV screenshot and look at it before claiming success.

## How to work through the plan

1. Pick the next story from `docs/epics/README.md`, respecting dependencies. **Spike** stories go first in their epic.
2. Read the story's acceptance criteria and linked requirements. If something is ambiguous or conflicts with the docs, ask before building.
3. Implement with tests. Run lint, types and tests. Deploy and verify `[device]` criteria over SSH.
4. Tick the checkboxes you verified. For `[phone]`/`[manual]` criteria you can't verify, set the epic to **Awaiting verification** and list exact steps for the owner.
5. Append to the epic's *Implementation notes*: date, story, what changed, surprises, follow-ups. Spikes also update `docs/decisions.md`.
6. Commit with the story ID (e.g. `E04-S03: mpv IPC player backend`). Then stop and summarize for the owner: what's done, how to check it, what's next.

**Bugs.** When you find a bug, add a test for it in the same commit, one that fails without the fix. Put it at the level where the bug shows: a unit test if the logic is wrong, an E2E or device check if only the real app, phone or Pi shows it. If you can't automate it, say so in the epic's *Implementation notes* and list the manual check.

## Known facts and gotchas (from research; verify on the device when a story says so)

- Pi 5 hardware video decode is **HEVC only**. YouTube H.264/VP9/AV1 is decoded on the CPU, so 1080p H.264 is the smooth default.
- yt-dlp needs **Deno + yt-dlp-ejs** for YouTube (`uv tool install "yt-dlp[default]"`). YouTube changes break it regularly, hence the daily update timer and the retry-after-update logic.
- **labwc has no IPC or D-Bus control.** Use wlr protocols (`wlrctl`, `wtype`) or keybinds.
- **KDE Connect remote input does not work on labwc.** That's why the hub uses uinput.
- Flex Launcher supports Wayland, but its author recommends X11. Treat it as unproven until spike E06-S01.
- Netflix and similar services are about 720p in Linux browsers. DRM apps show black when mirrored. Brave arm64 DRM is unverified (E13-S02).
- iOS: free provisioning would expire every 7 days (max 3 apps), but the owner has a paid developer account (OQ-03), so builds last a year. Local Network permission and `NSBonjourServices` are required. Use ATS `NSAllowsLocalNetworking` for http on the LAN.
- `uinput` needs a udev rule plus membership in the `input` group. libinput may accelerate the virtual pointer (check in E05-S01).
- Brave caches the extension's service worker: a changed `background.js` needs the workaround in `docs/known-bugs.md` (KB-E1). Its content scripts update on a browser restart.
