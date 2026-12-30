# Pi TV user guide

> Draft written before the first device run. Items marked *(unverified)* have only been tested against fakes.

## Setup summary

1. On the Pi (Raspberry Pi OS 64-bit desktop, labwc), run `pi/install.sh` (it asks for the sudo password once). Re-running is safe.
2. Reboot. The Pi starts the hub and the TV launcher.
3. Install the Pi TV app on your phone (iOS or Android, see `ios/README.md` and `android/`), open it, pick your TV and enter the code shown on the TV.

## Daily use

- **Send a video:** in Brave, Safari or YouTube choose Share → *Send to Pi TV* → Play now / Add to queue / Open in browser. The video plays in mpv at TV resolution.
- **Open a YouTube link in the YouTube app:** for a YouTube link the first button is *Open in YouTube*. It opens that video in the YouTube TV app on the TV (your account, subscriptions and history, and YouTube's own "Up next"). Sign in to the YouTube app once, on the TV, with the phone's remote (the Pi keeps the sign-in). Good to know: the app shows YouTube's ads, and YouTube picks the quality (measured: 720p60, with 2 to 4 % of frames dropped on the Pi; use *Play now* for the smoothest picture). Only one player makes sound: opening a link in the app pauses a video playing through *Play now* (the phone's play button brings it back and pauses the app), *Play now* pauses the app, and *Home* pauses it. Back leaves the video, and on YouTube's home screen a few more presses close the app. *Always use this* can be set to the YouTube app (Settings → When you share a link); other links then play as usual.
- **Control a video in the YouTube app:** while the app is in front and plays a video, the phone shows a strip next to the D-pad: title, seek bar, −10 s, play/pause, +10 s, next, subtitles, and slower/faster. Tap the title for the full player (artwork, channel, previous). The lock-screen card shows it too. **The seek bar and −10/+10 are there for a link you sent and for a video you saw from its start.** When the YouTube app moves on to another video by itself (next, autoplay, or a pick from its own lists), it reports wrong times, so the phone leaves them out; send the link again to get them back. A live stream shows LIVE. Subtitles and speed are the app's own shortcuts: the phone cannot tell whether subtitles are on, so look at the TV. If subtitles were already on when the app started, the first press does nothing. Choosing a subtitle language, audio track or quality is done on the TV with the D-pad.
- **A video in a web page** (a film site with its own player): start it on the TV in Brave, by the page's play button. The phone then shows it as playing, marked *In browser*, with play/pause, seek and speed. When the player has them, *Subtitles*, *Audio* and *Quality* menus appear, and for a series *Season* and *Episode* (audio, quality, season and episode only for players Pi TV knows). *Full screen* makes the video fill the TV. With subtitles there are also *Subtitle settings*: size, height, delay, a box behind the text and yellow text; the TV remembers them, except the delay. They work on videos in the TV player too. It works in the Brave that Pi TV starts (the Browser tile or a shared link). A Brave opened from the desktop menu does not load the extension: close it and start it from the TV home screen. If the phone says the browser needs a tap first, click the video once with the trackpad. Menus for your own videos in the TV player (subtitles, audio) appear the same way. A link played with *Play now* (mpv) is still the smoothest picture: use it when the video can be shared. *(unverified on real film pages)*
- **Remote:** D-pad, play/pause, seek, volume, Back and Home. What is playing sits in a mini player (tap it for the full player, speed, volume and queue). The **✕** at the top closes whatever is in front on the TV (an app, the browser, the video).
- **Trackpad and keyboard:** one finger moves the pointer, tap clicks, two fingers scroll, tap with two fingers to right-click, hold then move to drag; the scroll buttons keep scrolling while you hold them. The keyboard types to the TV as you type (Live) or sends what you wrote (Compose), with Esc, Tab, arrows, Ctrl+L and friends one tap away.
- **Layouts:** the app has four layouts to try (One remote, Adaptive, Control center, Adaptive center) plus the original tabs. Switch in Settings → Layout, or long-press the app icon on the Home Screen and pick one. *Adaptive center* follows the TV like Adaptive and keeps apps, quick actions, TV power, keyboard, trackpad, play/pause and volume in the same place on every screen; *Controls* opens the rest (input, sound output, AirPlay, all actions, system).
- **Siri and Shortcuts (iPhone):** "Play or pause Pi TV", "Pi TV home", "Send a link to Pi TV" and "Change Pi TV layout" are available in the Shortcuts app and to Siri.
- **Shortcuts on Android:** Settings → Home screen shortcuts pins a one-tap Play/Pause or Pi TV home icon. Automation apps and Assistant routines can call the same actions (`tv.pitv.app.action.PLAY_PAUSE`, `HOME`, `SEND_URL`, `SET_LAYOUT`).
- **Let the TV or soundbar handle volume (HDMI-CEC):** set `volume_target: cec` under `tv:` in `~/.config/pitv/config.yaml` and restart Pi TV. Volume up, down and mute then act like the TV's own remote; the volume slider still sets the Pi's level. Needs a TV or soundbar with HDMI-CEC. *(unverified on a device)*
- **Volume keys on Android:** while the app is open and connected, the phone's volume buttons change the TV's volume in steps of 5. Turn this off in Settings → Remote → *Phone volume keys control the TV*.
- **Playback notification on Android:** while something plays, a notification with back 10 s, play/pause and forward 10 s stays in the shade and on the lock screen, even after you leave the app. Swipe it away to hide it until the next video; turn it off in Settings → Remote → *Playback notification*. Android 13+ asks for notification permission the first time. It appears once the app has been opened while a video plays.
- **Home / Desktop:** Home returns to the launcher; Desktop shows the normal Linux desktop (the Pi is a full computer). If a video is playing, Home **pauses** it and keeps your place: press play on the phone (or send something new) and it comes back to the front where you left off. After 30 minutes paused it is stopped for good. Music keeps playing when you press Home. Prefer the old behaviour? In `~/.config/pitv/config.yaml` under `playback:` set `home_behavior: stop` (Home ends the video) or `background` (it keeps playing behind the launcher), and `home_pause_timeout_min: 0` to never stop a paused video.
- **Apps and Actions:** tiles launch apps; quick actions (restart a browser, update yt-dlp, …) are defined in `~/.config/pitv/actions.yaml`.
- **Mirroring:** iPhone: Control Center → Screen Mirroring → *Pi TV*. Android: Mirror this phone in the app (needs Android 11+ and Wireless debugging). *(unverified)*

## Turning the TV on and off

How Pi TV reaches your TV depends on the TV and the phone:

- **TV with HDMI-CEC** (most TVs; some call it Anynet+, Bravia Sync, Simplink): the TV tile and the Input tile work from every phone and browser.
- **TV without HDMI-CEC, Android phone with an infrared emitter** (many Xiaomi, Redmi, POCO, Honor and Huawei phones): open Settings → TV, audio & mirroring → *Set up infrared control*. The app starts on your TV's brand (the Pi reads it from the TV), you point the phone at the TV and tap *Send power*, and answer whether the TV reacted. If not, it tries the next code. The choice is saved on the Pi, so your other Android phones with an emitter work without setting up again. The TV tile then reads *Infrared* and sends Power (infrared is one-way, so it cannot show whether the TV is on).
- **If no brand code works:** use *Enter a code* and paste the Pronto hex code for the TV's power key (many manuals and code lists print them), or use the TV's own remote.
- **iPhones and browsers cannot send infrared.** Without HDMI-CEC they show no TV buttons, and Settings says why.

## Lock screen: what is playing and the volume

While something plays on the TV, the phone's lock screen shows a card with the title, a progress bar and buttons: back 10 s, play/pause, forward 10 s, volume down and volume up (on Android, volume down is first and volume up last). Tap the card to open the app.

- **Android:** it is the playback notification. With the notification showing, the phone's volume keys change the TV's volume (also on the lock screen and with the screen off), and the phone's own volume does not move. Turn it off in Settings → Remote → *Show playback notification*.
- **iPhone:** it is a Live Activity. The app starts it when you open it while something plays, and updates it while the app has run recently. iPhones cannot learn about a pause made with the TV's own remote until you press one of the card's buttons or open the app, so after about 5 minutes the card greys out and says so. Pressing any button makes it current again. Turn it off in Settings → Remote → *Show on lock screen*. The iPhone's volume keys cannot control the TV.

## Live lock-screen card on the iPhone (optional Apple push)

Normally the iPhone's lock-screen card updates only while the app has run recently. If you turned on Apple push on the Pi (README, "Optional: live iPhone lock-screen updates"), the card is always current: it follows pauses made with the TV's own remote, the queue, and stopping, and it appears by itself when something starts playing. In the app, Settings → Remote → *Live lock-screen updates (Apple push)* turns it on or off for this phone; it is shown only when your Pi and your build of the app support it. Apple then sees the phone's push token, the app id and what the card shows (title and progress; `pitvctl push enable --no-titles` hides the title).

## Bluetooth speakers and headphones

1. Put the speaker or headphones in pairing mode (usually a long press on its Bluetooth button).
2. In the app: Settings → TV, audio & mirroring → Bluetooth → *Scan for speakers*. The device shows up within about 15 seconds. Only audio devices are listed.
3. Tap *Pair*. The speaker connects and appears under *Audio output*. It reconnects by itself later when you switch it on.
4. Under the device's menu: *Disconnect* (keeps the pairing), *Connect*, or *Forget* (removes it; it must be paired again).

If a device will not pair: check it is in pairing mode (many stop after a minute), move it closer to the Pi, and try again. Devices that ask for a PIN or passkey cannot be paired from the app. Pair them once from the Pi's desktop (Bluetooth settings) instead.

**Sound settings** (same screen): the *volume ceiling* stops the volume buttons going past a level you choose; the *start volume* is set whenever the Pi starts; each audio output remembers its own volume, so switching from HDMI to a speaker does not blast it; the *audio delay* makes the picture wait for a Bluetooth speaker (Bluetooth sound arrives a little late). Play the test sound, then move the delay until what you hear matches what you see. The delay is per output, and it is applied when a video starts and when you change output.

## Using Pi TV from a phone browser (no app)

The hub also serves a remote that runs in any phone browser, for a guest, a phone without the app, or a quick try. It is a smaller twin of the app: D-pad, touch and trackpad surfaces, keyboard, playback, volume, Apps, Actions, TV & audio, Settings and *Send a link*. It never replaces an app feature. *(unverified on phones)*

1. On a phone on the same Wi-Fi open `http://pitv.local:8765/` (or `http://<the Pi's address>:8765/`). To get the address onto a phone without typing it, run the action *Show web remote QR* (Actions in the app or in the browser remote, or `pitvctl web qr`): the TV shows a QR code for 60 seconds, with the address under it. Point the phone's camera at it. The code holds the address only; the phone still has to pair with the code the TV shows.
2. Tap *Show the code on the TV*, then type the 6-digit code from the TV. The browser stays paired (a cookie), so next time it opens straight on the remote. Remove it any time under Settings → Paired devices, or with *Forget this TV*.
3. Optional: *Add to Home Screen* (Safari: Share → Add to Home Screen; Chrome: menu → Add to Home screen) for an icon that opens without browser bars.

### What the browser remote cannot do

| | Native app | Browser remote |
|---|---|---|
| Find the TV by itself | yes (Bonjour / NSD) | no: type `pitv.local:8765` or the Pi's address, or bookmark it |
| Send to Pi TV from the share sheet | yes, stays in the app you shared from | no: the *Send link* box, a bookmark or an iPhone Shortcut (these open the remote and leave the app you were in) |
| Siri, Shortcuts actions, Android home-screen shortcuts | yes | no |
| Phone volume keys control the TV, playback notification | Android app | no: a web page cannot read the volume keys or post notifications |
| Mirror the phone to the TV | yes | no |
| Stay connected with the screen off | reconnects at once on wake | same: the page sleeps with the phone and reconnects within about 2 seconds when you come back |
| Haptic feedback on button presses | iPhone and Android | Android Chrome only (Safari has no vibration) |
| Keep the screen on while the remote is open | yes | no: a browser only allows it over trusted HTTPS, which the hub does not offer (decided 2026-12-12) |
| Encrypted connection with a pinned certificate | optional (`pitvctl tls on`) | not yet: plain `http` on your home network, like the apps without TLS |
| Pairing survives | until you remove it | until you remove it, or the browser's site data is cleared |

If something here matters to you, use the app; the browser remote is the guest and no-install option.

### Send a link from the browser

- **Paste:** the dock's *Send link* opens a box. Paste a link, or text that contains one, then choose *Play now*, *Add to queue* or *Open in browser*. Your default (Settings → Links you send) is the highlighted button.
- **Bookmark:** Settings → *Send the page you are on, from your browser* shows a small piece of code. Copy it, then in Safari (iPhone) bookmark any page, open Bookmarks → Edit, tap that bookmark, name it "Send to Pi TV" and paste the code as its address. In Chrome (Android) bookmark any page, edit the bookmark and paste the code into its URL. On a video page, open the bookmark: the remote opens with that page's link ready. *(unverified on phones)*
- **iPhone Shortcut for the share sheet:** in the Shortcuts app make a shortcut that shows in the Share Sheet, accepts URLs, and does one thing: **Open URLs** with `http://pitv.local:8765/send#` followed by the *Shortcut Input* variable (no other action is needed; the link goes after the `#` exactly as it is, so it needs no encoding; `/send?url=<the link, URL-encoded>` works too). The Shortcut holds no password or token: the browser you opened it in is the one that is paired. If it is not paired yet, the page asks for the code first and then returns to the link. Unlike the app's *Send to Pi TV*, it leaves the app you shared from. *(unverified)*
- **Safety:** a link that opens `/send` only *shows* the link and three buttons. Nothing plays until you tap one, so another web page cannot make your TV play anything by linking to it.

## Pairing a new phone

Open the app → pick the TV → enter the 6-digit code shown on the TV (expires after 2 minutes; 5 wrong tries lock pairing for 60 s). Revoke phones under Settings → Paired devices.

## Known limits

- Netflix and similar are about 720p in Linux browsers; DRM apps show black when mirrored.
- The Pi 5 decodes only HEVC in hardware; YouTube H.264/VP9/AV1 is decoded on the CPU, so 1080p H.264 is the default.
- YouTube changes break yt-dlp regularly. The hub updates it daily and retries once after an update; if it still fails, run the *Update yt-dlp* action.
- LAN only: the phone must be on the same Wi-Fi as the Pi.

## Troubleshooting

- `ssh pitv pitvctl doctor` prints a check list (hub, mpv, yt-dlp, uinput, Wi-Fi, …); fix the first red line first.
- Logs: `tools/pi-logs.sh -f` from the Mac, or `journalctl --user-unit pitv-hub`.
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
