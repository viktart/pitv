# Pi TV — Development workflow (Mac → Pi)

All code is written on the Mac. Pi-side code is deployed over SSH. The native iOS app is built with Xcode, and the native Android app with Gradle and the Android SDK. Epic E03 implements the scripts referenced here.

## 1. One-time setup on the Mac

| Tool | Purpose |
|---|---|
| Homebrew | Package manager |
| `uv` | Python toolchain for the hub (`brew install uv`) |
| Xcode + XcodeGen + SwiftLint (`brew install xcodegen swiftlint`) | iOS app (Swift/SwiftUI) |
| Android Studio or SDK command-line tools + JDK 17+ + `adb` | Android app (Kotlin/Compose) |
| `rsync`, `jq`, `websocat` (optional) | Deploy and protocol poking |

## 2. One-time setup on the Pi

1. Flash **Raspberry Pi OS (64-bit) with desktop** using Raspberry Pi Imager. In the customization settings:
   - hostname `pitv`
   - your user
   - Wi-Fi
   - **enable SSH with your public key**
2. Boot it on the TV and finish the first-run wizard.
3. From the Mac, run `tools/setup-ssh.sh`. It:
   - creates `~/.ssh/id_ed25519` if missing
   - copies it to the Pi
   - adds this to `~/.ssh/config`:

     ```
     Host pitv
       HostName pitv.local
       User <your user>
       ControlMaster auto
       ControlPath ~/.ssh/cm-%r@%h:%p
       ControlPersist 10m
     ```

4. Check: `ssh pitv true` must succeed without a password prompt. Claude Code can't type passwords.
5. Run the installer the first time: `tools/deploy.sh --full`. This rsyncs the repo to `~/pitv` and runs `pi/install.sh`, which asks for your sudo password once, interactively.

## 3. Daily loop

| Task | Command |
|---|---|
| Run hub tests locally | `cd hub && uv run pytest` |
| Lint / type-check | `uv run ruff check . && uv run mypy src` |
| Fake hub on the Mac (for the app) | `tools/run-fake-hub.sh` (binds the LAN IP, advertises `_pitv._tcp`) |
| Deploy code to Pi + restart hub | `tools/deploy.sh` (quick: sync + `uv sync` + restart, ~10–20 s) |
| Re-run installer steps | `tools/deploy.sh --full` or `ssh pitv '~/pitv/pi/install.sh --only <step>'` |
| Follow hub logs | `tools/pi-logs.sh` |
| Diagnostics | `ssh pitv pitvctl doctor` (or `--json`) |
| See the TV | `tools/tv-screenshot.sh` → prints `./tmp/screens/<timestamp>.png` |
| Simulate the phone | `ssh pitv pitvctl key down` · `pitvctl play <url>` · `tools/wsclient.py` |
| Smoke test on device | `tools/smoke-test.sh` |
| iOS: generate project / test core / run | `cd ios && xcodegen generate` · `cd ios/PiTVKit && swift test` · Xcode ▶ on your iPhone (or `xcodebuild … -destination 'id=<udid>'`) |
| Android: lint, test, install | `cd android && ./gradlew ktlintCheck lint test` · `./gradlew installDebug` |

## 4. Guardrails for Claude Code

- **Non-interactive SSH only.** Use `ssh pitv '<command>'`. Never start interactive programs (editors, `top`).
- **Ask the user before:**
  - any `sudo` on the Pi outside `pi/install.sh`
  - reboot or shutdown
  - editing `/boot/firmware/*`
  - deleting files outside `~/pitv` and `~/.config/pitv`
  - changing network settings
- **Templates, not live edits.** Never hand-edit generated files on the Pi (Flex Launcher config, units, mpv config). Change the template in the repo and redeploy.
- **Check state before claiming a fix.** Read `pitvctl doctor --json` and the logs.
- **Visual changes need evidence.** Take a TV screenshot and look at it before calling a visual change done.
- **Commit per story.** Message format: `E06-S03: generate Flex Launcher config from apps.yaml`.

## 5. iOS install options

| Option | Lasts | Notes |
|---|---|---|
| Free Apple ID ("Personal Team") via Xcode | 7 days, max 3 sideloaded apps | Re-run from Xcode weekly. The share extension shares the same team and limits |
| Paid Apple Developer Program | 1 year | Also enables TestFlight |

Both need the iPhone in Developer Mode and the developer profile trusted under Settings → General → VPN & Device Management.

> **No `java` on the PATH?** On a Mac with only Android Studio, Gradle fails with "Unable to locate a Java Runtime". Point it at Studio's bundled JDK: `export JAVA_HOME="/Applications/Android Studio.app/Contents/jbr/Contents/Home" ANDROID_HOME="$HOME/Library/Android/sdk"`.
>
> **`connected*AndroidTest` runs on every attached device**, including your own phone. Set `ANDROID_SERIAL=emulator-5554` (or install and run `adb -s <serial> shell am instrument ...` yourself) so tests never touch a real device.

## 6. Android install

- Debug: `cd android && ./gradlew installDebug` with the phone connected (USB or Wireless debugging).
- Release: `./gradlew assembleRelease` (signed with a local keystore kept outside the repo, configured in `~/.gradle/gradle.properties`), then `adb install -r app/build/outputs/apk/release/app-release.apk`.

## 7. Optional: away from home

- Install Tailscale on the Pi and the Mac (and phones if wanted).
- Add `100.64.0.0/10` to `hub.extra_allowed_networks`.
- Point `~/.ssh/config` at the Pi's Tailscale name.

## 8. Optional: debugging from the Claude app

If this project's chat is opened in the Claude desktop app on the Mac with a folder added, Claude can run commands on the Mac, including `ssh pitv …`, once SSH key login works. Claude Code in the Mac's terminal is the main tool for longer sessions.
