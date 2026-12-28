# Pi TV — Epics and plan

Work through the epics in milestone order and respect the dependencies. Each epic file has stories with acceptance criteria (checkboxes) and verification tags (`[fake]`, `[device]`, `[phone]`, `[manual]`, see `../testing.md`). **Spike** stories come first in their epic and record findings in `../decisions.md` before dependent stories start.

## Milestones and status

Update the Status column as work progresses: `Todo` · `In progress` · `Awaiting verification` · `Done`.

| Epic | Title | Milestone | Depends on | Status |
|---|---|---|---|---|
| [E01](E01-pi-base-installer.md) | Pi base system & installer | M0 | — | Awaiting verification |
| [E02](E02-hub-core.md) | Hub core service (API, pairing, fake mode, CLI, doctor) | M0 | E01 (device parts only) | Awaiting verification |
| [E03](E03-dev-workflow-debugging.md) | Developer workflow & remote debugging | M0 | E01-S01, E02-S07 | Awaiting verification |
| [E04](E04-playback-handoff.md) | Video handoff & playback | M1 | E01, E02 | In progress |
| [E05](E05-input-injection.md) | Input injection (keys, pointer, text) | M1 | E01, E02 | In progress |
| [E06](E06-launcher-windows-overlay.md) | TV launcher, apps registry, window management & overlay | M1 | E01, E02, E05-S02 | In progress |
| [E07](E07-system-controls.md) | System controls (volume, CEC, power, status) | M1 | E02, E06-S07 | In progress |
| [E08](E08-quick-actions.md) | Quick actions | M3 | E02 | Done |
| [E09](E09-mobile-foundation.md) | Native mobile foundation: iOS (SwiftUI) + Android (Compose); scaffold, discovery, pairing, connection | M2 | E02, E03-S05 | In progress |
| [E10](E10-mobile-remote-trackpad.md) | Mobile remote, now playing, trackpad & keyboard | M2 | E09, E04, E05, E06, E07 | Awaiting verification (S11 scrubbing, S12 infrared TV control and S13 lock-screen now playing built 2026-12-18, `[phone]` checks open; S14 opt-in Apple push built 2026-12-18, needs your key and iPhone) |
| [E11](E11-share-to-tv.md) | Share to TV (iOS extension, Android share target) | M2 | E09-S04, E09-S07, E04-S05 | Awaiting verification |
| [E12](E12-mirroring.md) | Screen mirroring (AirPlay, Android) | M3 | E02, E06 | In progress |
| [E13](E13-browser-streaming-extras.md) | Browser, DRM, streaming apps & extras | M3 | E06 | In progress (S10 "Open in YouTube" built and checked on the Pi 2026-12-20; `[phone]` checks open; S11 page-video control built 2026-12-22 and checked on the Pi with the test page; `[phone]` and film-page checks open; S12 YouTube app in Now Playing built with fakes 2026-12-28, its spike's on-device part, deploy and `[device]`/`[phone]` checks open; S13 YouTube app menus specified, not started, spike first, needs your approval of ADR-025; S01–S09 as before) |
| [E14](E14-hardening-release.md) | Hardening, packaging & release | M4 | all | In progress (24 h soak running on the Pi since 2026-12-18; uninstall, self-update, sign-off need the owner) |
| [E15](E15-web-client.md) | Web client for phones: browser remote served by the hub (secondary to the native apps) | M2c | E02, E03-S05, E04–E08; S10 also E14-S02 | In progress (S01–S03, S08, S11, S12 built; S04–S07, S09, S11, S12 await phone checks; S10 won't be built; S13 scrubbing built 2026-12-18, phone feel check open) |
| [E16](E16-bluetooth-audio-settings.md) | Bluetooth pairing and audio settings from the app (hub, iOS, Android, web) | M3 | E07-S01, E09, E10, E15 | Awaiting verification (built 2026-12-18; needs a Bluetooth device in pairing mode and the phones) |
| [E17](E17-real-device-e2e.md) | Real-device end-to-end tests: real apps on real phones against the real Pi, checked on the TV | M2 | E02, E04–E11 | Awaiting verification (built; Android suite passes on the emulator against the real Pi; iPhone and Android phone runs need the owner) |

Milestone exit criteria:

- **M0:** fresh Pi → `tools/deploy.sh --full` → `pitvctl doctor` all green; the fake hub on the Mac can be paired with `tools/wsclient.py`.
- **M1:** with no phone app, `pitvctl`/Shortcuts can play a shared YouTube URL smoothly, navigate the launcher, go Home/Desktop, and change volume; TV wakes via CEC.
- **M2a:** the lead-platform native app (OQ-01, default iOS) covers UC-01…UC-05 and UC-08.
- **M2b:** the second native app reaches the same coverage.
- **M2c:** the web client (ADR-015) covers UC-02…UC-05 and UC-08 in Safari (iOS) and Chrome (Android), and sends a link by paste or `/send` (UC-01 without the share sheet).
- **M3:** UC-06, UC-07, quick actions, DRM tiles.
- **M4:** NFRs measured and met (or deviations accepted by the owner); uninstall works; user guide written.

## Dependency graph

```mermaid
flowchart TD
  E01 --> E02 --> E03
  E02 --> E04 & E05 & E07 & E08
  E05 --> E06
  E06 --> E07
  E03 --> E09
  E02 --> E09
  E09 --> E10 & E11
  E04 & E05 & E06 & E07 --> E10
  E04 --> E11
  E06 --> E12 & E13
  E02 & E03 --> E15
  E04 & E05 & E06 & E07 & E08 --> E15
  E07 & E10 & E15 --> E16
  E10 & E11 & E12 & E13 & E08 & E15 & E16 --> E14
```

## Conventions

- **Story IDs** look like `E04-S03`. Commit messages start with the story ID.
- **Requirement links:** each story lists the FR/NFR IDs it satisfies. A story may not silently change a requirement. Propose the change and update `requirements.md` together with the code, noting it in the epic's implementation notes.
- **Mobile platforms:** E09–E11 stories carry a `Platform status: iOS ☐ · Android ☐` line. A story is Done only when every platform it lists is ticked. Build the lead platform through E09–E11 first (M2a), then the second (M2b).
- **Web client:** E15 stories carry a `Browser status: iOS Safari ☐ · Android Chrome ☐` line, ticked the same way.
- **Implementation notes:** each epic ends with a section that Claude Code appends to. Record the date, story, what changed, anything surprising, and follow-ups.

## Definition of Done (every story)

1. Code implemented with tests. Python: mypy `--strict`, ruff and pytest clean. iOS: zero build warnings, SwiftLint clean, `swift test` (PiTVKit) and `xcodebuild test` pass. Android: ktlint and Android Lint clean, `./gradlew test` passes. Web (E15): `deno task check` and `deno task test` pass. Shell: shellcheck clean.
2. All acceptance criteria checked, each verified per its tag. Device/phone/manual checks either done or listed under *Awaiting verification*.
3. Docs updated if behavior changed: `api-protocol.md` + fixtures for protocol changes, `architecture.md` for structure changes, `decisions.md` for decisions.
4. No secrets in code or logs. Generated files come from templates.
5. One commit (or a small series) per story, with the story ID in the message.
