# Pi TV

A living-room media and computer hub on a Raspberry Pi 5, controlled by native phone apps: Swift/SwiftUI on iOS, Kotlin/Jetpack Compose on Android. It feels like an Apple TV from the couch and is still a full Linux desktop when you need one.

**Status:** specification ready, implementation not started.

## What it does

- Boots to a dark, couch-friendly TV launcher (native, no browser).
- **Send to Pi TV** from any app's share sheet (e.g. Brave). The Pi fetches the video itself and plays it full-screen in mpv at TV resolution, ad-free, with SponsorBlock.
- The phone app is a remote (D-pad, play/pause, ±10 s, speed, volume, Now Playing), a trackpad and Unicode keyboard, and a system controller (quick actions, audio output, TV power via HDMI-CEC, reboot).
- One tap drops to the normal Raspberry Pi OS desktop. One tap brings TV mode back.
- AirPlay mirroring for iPhone, scrcpy mirroring for Android, Steam Link and Moonlight tiles.

## Documents

| File | Contents |
|---|---|
| [CLAUDE.md](CLAUDE.md) | Instructions for Claude Code: constraints, workflow, commands, guardrails |
| [docs/requirements.md](docs/requirements.md) | Functional and non-functional requirements with IDs, scope, open questions |
| [docs/architecture.md](docs/architecture.md) | Components, file layout, config schema, flows, design details |
| [docs/api-protocol.md](docs/api-protocol.md) | HTTP + WebSocket contract between phone and Pi |
| [docs/decisions.md](docs/decisions.md) | Architecture decision records (some pending spikes) |
| [docs/dev-workflow.md](docs/dev-workflow.md) | Mac → Pi development, deploy, logs, screenshots, iOS/Android installs |
| [docs/testing.md](docs/testing.md) | Test levels, verification tags, smoke/perf tests, manual checklists |
| [docs/epics/README.md](docs/epics/README.md) | 14 epics across milestones M0–M4, dependencies, status, Definition of Done |

## Getting started with Claude Code

1. Put this folder in a git repository on your Mac: `git init && git add . && git commit -m "Spec"`.
2. Prepare the Pi (`docs/dev-workflow.md` §2). SSH key login to `pitv` must work.
3. Open a terminal in the repo and start Claude Code.
4. A good first prompt:
   > Read CLAUDE.md and the docs it lists. Then start E01. Work one story at a time, and stop after each story with a summary of what I should verify.
5. Before starting on the phone apps (E09+), answer the open questions in `docs/requirements.md` §9, especially which platform to build first (OQ-01).
