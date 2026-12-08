# Changelog

Hub, apps and protocol follow semantic versioning. The phone ↔ hub protocol has its own integer version (`api`, currently 1; see `docs/api-protocol.md`).

## Unreleased (heading to 1.0.0)

- Hub: playback (mpv + yt-dlp), input (uinput), apps/windows, audio/CEC, quick actions, mirroring commands, launcher supervision.
- iOS: pairing, remote, trackpad, apps/actions, settings, share extension.
- Android: `:core` protocol client, pairing, remote tabs, share target.
- Pi: idempotent installer and uninstaller.

Nothing here has been verified on a real Pi or phone yet; v1.0.0 is cut after the owner signs off `docs/testing.md` §5.
