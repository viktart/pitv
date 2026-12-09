# Pi TV user guide

> Draft written before the first device run. Items marked *(unverified)* have only been tested against fakes.

## Setup summary

1. On the Pi (Raspberry Pi OS 64-bit desktop, labwc), run `pi/install.sh` (it asks for the sudo password once). Re-running is safe.
2. Reboot. The Pi starts the hub and the TV launcher.
3. Install the Pi TV app on your phone (iOS or Android, see `ios/README.md` and `android/`), open it, pick your TV and enter the code shown on the TV.

## Daily use

- **Send a video:** in Brave, Safari or YouTube choose Share → *Send to Pi TV* → Play now / Add to queue / Open in browser. The video plays in mpv at TV resolution.
- **Remote:** D-pad, play/pause, seek, volume, Back and Home. What is playing sits in a mini player (tap it for the full player, speed and queue).
- **Trackpad and keyboard:** one finger moves the pointer, tap clicks, two fingers scroll, tap with two fingers to right-click, hold then move to drag. The keyboard types to the TV as you type (Live) or sends what you wrote (Compose), with Esc, Tab, arrows, Ctrl+L and friends one tap away.
- **Layouts:** the app has three layouts to try (One remote, Adaptive, Control center) plus the original tabs. Switch in Settings → Layout, or long-press the app icon on the Home Screen and pick one.
- **Siri and Shortcuts (iPhone):** "Play or pause Pi TV", "Pi TV home", "Send a link to Pi TV" and "Change Pi TV layout" are available in the Shortcuts app and to Siri.
- **Shortcuts on Android:** Settings → Home screen shortcuts pins a one-tap Play/Pause or Pi TV home icon. Automation apps and Assistant routines can call the same actions (`tv.pitv.app.action.PLAY_PAUSE`, `HOME`, `SEND_URL`, `SET_LAYOUT`).
- **Volume keys on Android:** while the app is open and connected, the phone's volume buttons change the TV's volume in steps of 5. Turn this off in Settings → Remote → *Phone volume keys control the TV*.
- **Playback notification on Android:** while something plays, a notification with back 10 s, play/pause and forward 10 s stays in the shade and on the lock screen, even after you leave the app. Swipe it away to hide it until the next video; turn it off in Settings → Remote → *Playback notification*. Android 13+ asks for notification permission the first time. It appears once the app has been opened while a video plays.
- **Home / Desktop:** Home returns to the launcher; Desktop shows the normal Linux desktop (the Pi is a full computer).
- **Apps and Actions:** tiles launch apps; quick actions (restart a browser, update yt-dlp, …) are defined in `~/.config/pitv/actions.yaml`.
- **Mirroring:** iPhone: Control Center → Screen Mirroring → *Pi TV*. Android: Mirror this phone in the app (needs Android 11+ and Wireless debugging). *(unverified)*

## Pairing a new phone

Open the app → pick the TV → enter the 6-digit code shown on the TV (expires after 2 minutes; 5 wrong tries lock pairing for 60 s). Revoke phones under Settings → Paired devices.

## Known limits

- Netflix and similar are about 720p in Linux browsers; DRM apps show black when mirrored.
- The Pi 5 decodes only HEVC in hardware; YouTube H.264/VP9/AV1 is decoded on the CPU, so 1080p H.264 is the default.
- YouTube changes break yt-dlp regularly. The hub updates it daily and retries once after an update; if it still fails, run the *Update yt-dlp* action.
- LAN only: the phone must be on the same Wi-Fi as the Pi.

## Troubleshooting

- `ssh pitv pitvctl doctor` prints a check list (hub, mpv, yt-dlp, uinput, Wi-Fi, …); fix the first red line first.
- Logs: `tools/pi-logs.sh -f` from the Mac, or `journalctl --user -u pitv-hub`.
- Phone can't find the TV: check both are on the same network and Local Network permission is granted (iOS); type the Pi's IP in the pairing screen.
- No pointer or keys: `doctor` must show uinput OK and your user in the `input` group (log out/in or reboot after the first install).

## Removing Pi TV

`pi/uninstall.sh` removes units, marker blocks, udev/modules/Avahi files and asks before deleting `~/.config/pitv`. Add `--purge-packages` to remove optional packages, then reboot.

## Optional: encrypted connection (TLS)

By default the phone talks to the hub over plain `http`/`ws` on your home network. If you want an encrypted, pinned connection:

1. Both phone apps must be the build that supports pinning (iOS and Android from this release).
2. On the Pi, run `pitvctl tls on` (it sets `tls: true` under `hub:` in `~/.config/pitv/config.yaml`, keeping your comments; `pitvctl tls off|status` also exist), then `systemctl --user restart pitv-hub`. The hub creates a self-signed certificate in its state directory on first start.
3. **Re-pair every phone.** Existing pairings use plain http and stop connecting once TLS is on. Revoke the old device (`pitvctl devices`) and pair again; the app remembers the certificate fingerprint it saw at pairing and refuses any other certificate.
4. To go back, remove `tls: true`, restart, and re-pair.

The certificate is never trusted by name, only by fingerprint, so a changed or replaced certificate (for example after deleting `hub-cert.pem`) also requires re-pairing. The Mac `tools/` scripts and `pitvctl` talk to the local admin socket and are unaffected. Not yet verified on a real Pi or phone.
