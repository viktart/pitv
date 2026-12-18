# Changelog

Hub, apps and protocol follow semantic versioning. The phone ↔ hub protocol has its own integer version (`api`, currently 1; see `docs/api-protocol.md`).

## Unreleased (heading to 1.0.0)

- Hub: playback (mpv + yt-dlp), input (uinput), apps/windows, audio/CEC, quick actions, mirroring commands, launcher supervision.
- iOS: pairing, remote, trackpad, apps/actions, settings, share extension.
- Android: `:core` protocol client, pairing, remote tabs, share target.
- Pi: idempotent installer and uninstaller.
- Touch surface scrubs video like the Apple TV remote (hub `playback scrub`, iOS, Android, web); edge taps skip 10 s.
- TV power by infrared from an Android phone when the TV has no HDMI-CEC (code table, setup flow, choice stored on the hub); TV controls are hidden where nothing can reach the TV; `state.tv` carries `brand`, `model` and `ir`, and `cec_available` means the TV answered.
- Bluetooth speakers and headphones from the apps (scan, pair, connect, forget) and sound settings (volume ceiling, start volume, per-output volume and audio delay); `pitvctl bluetooth` and `pitvctl audio-settings`.
- Lock-screen card: Android remote-volume media session, iOS Live Activity with playback and volume buttons.
- Web client: scrubbing, Bluetooth and sound settings.

Nothing here has been verified on a real Pi or phone yet; v1.0.0 is cut after the owner signs off `docs/testing.md` §5.
