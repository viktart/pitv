# Pi TV

A living-room media and computer hub on a Raspberry Pi 5, controlled by native phone apps: Swift/SwiftUI on iOS, Kotlin/Jetpack Compose on Android. It feels like an Apple TV from the couch and is still a full Linux desktop when you need one.

**Status: work in progress, not released.** The hub, the installer and both phone apps are implemented and covered by tests that run on a Mac against a fake hub. Parts have run on a real Raspberry Pi 5 (Raspberry Pi OS Trixie, labwc): playback settings, the virtual keyboard and pointer, the launcher and the overlay. The phone apps have not yet been tried against the real Pi, and several features (AirPlay mirroring, Brave, Steam Link, Moonlight, soak and performance runs) are unverified on hardware. The spec in [docs/](docs/) is the source of truth, and [docs/epics/README.md](docs/epics/README.md) tracks what is done. Expect rough edges.

## What it does

- Boots to a dark, couch-friendly TV launcher (Flex Launcher, no browser).
- **Send to Pi TV** from any app's share sheet. The Pi fetches the video itself (yt-dlp) and plays it full-screen in mpv at TV resolution, with SponsorBlock.
- The phone app is a remote (D-pad, play/pause, seek, speed, volume, Now Playing), a trackpad and Unicode keyboard, and a system controller (quick actions, audio output, reboot; TV power via HDMI-CEC on TVs that support it).
- One tap drops to the normal Raspberry Pi OS desktop, and one tap brings TV mode back.
- AirPlay mirroring for iPhone, scrcpy mirroring for Android, Steam Link and Moonlight tiles.
- LAN only: no cloud, accounts or telemetry. Only entries in `apps.yaml` and `actions.yaml` can be run from the network.

## Repository layout

| Path | Contents |
|---|---|
| `hub/` | Python hub service (`pitv-hub`) and the `pitvctl` CLI (uv project) |
| `overlay/` | GTK4 layer-shell on-screen overlay helper |
| `pi/` | Installer, systemd units, labwc, mpv and launcher templates |
| `protocol/fixtures/` | JSON message fixtures shared by the Python, Swift and Kotlin tests |
| `ios/` | iOS app, share extension and the `PiTVKit` Swift package (XcodeGen project) |
| `android/` | Android app and the `:core` protocol module (Gradle) |
| `tools/` | Deploy, logs, screenshots, fake hub, test scripts |
| `docs/` | Requirements, architecture, protocol, decisions, epics, testing |

## Try it without a Pi

```bash
tools/run-fake-hub.sh                  # fake hub on this machine; the pairing code prints in the terminal
cd hub && uv run pytest                # hub tests
cd ios/PiTVKit && swift test           # iOS protocol layer tests
cd android && ./gradlew test           # Android tests
```

For the iOS app copy `ios/Config/Signing.example.xcconfig` to `ios/Config/Signing.xcconfig`, fill in your team and bundle prefix, then run `cd ios && xcodegen generate`.

## Install on a Raspberry Pi 5

Needs Raspberry Pi OS 64-bit desktop (Debian 13 Trixie) in its default labwc Wayland session. Set up SSH key login to a host alias `pitv` (`tools/setup-ssh.sh <user> <host>`), then run `tools/deploy.sh --full`. The installer is idempotent and edits user files only inside marker blocks. `scrcpy` is not packaged for Trixie, and Moonlight needs its own install step; see `docs/owner-todo.md` and the epics. Details: [docs/dev-workflow.md](docs/dev-workflow.md).

## Documents

| File | Contents |
|---|---|
| [CLAUDE.md](CLAUDE.md) | Instructions for Claude Code: constraints, workflow, commands, guardrails |
| [docs/requirements.md](docs/requirements.md) | Functional and non-functional requirements with IDs, scope, open questions |
| [docs/architecture.md](docs/architecture.md) | Components, file layout, config schema, flows, design details |
| [docs/api-protocol.md](docs/api-protocol.md) | HTTP + WebSocket contract between phone and Pi |
| [docs/decisions.md](docs/decisions.md) | Architecture decision records, including spike findings |
| [docs/dev-workflow.md](docs/dev-workflow.md) | Mac to Pi development, deploy, logs, screenshots, iOS/Android installs |
| [docs/testing.md](docs/testing.md) | Test levels, verification tags, smoke/perf tests, manual checklists |
| [docs/user-guide.md](docs/user-guide.md) | Setup, daily use, pairing, known limits, troubleshooting |
| [docs/epics/README.md](docs/epics/README.md) | Epics, milestones, dependencies and status |

Most of the code was written with [Claude Code](https://claude.com/claude-code) following this specification.

## License

MIT, see [LICENSE](LICENSE).
