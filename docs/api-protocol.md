# Pi TV — Hub API and Protocol (v1)

This is the contract between the hub and every client: the native iOS and Android apps, their share targets, `pitvctl` and test tools. Change it only together with:

- the pydantic models in `hub/src/pitv_hub/api/models.py`
- the JSON fixtures in `protocol/fixtures/`
- the Swift models in `ios/PiTVKit/Sources/PiTVKit/Protocol/`
- the Kotlin models in `android/core/src/main/kotlin/…/protocol/`

## 1. Basics

| Item | Value |
|---|---|
| Transport | HTTP/1.1 + WebSocket on the LAN. v1: plain `http://` / `ws://` (TLS planned, FR-SEC-07) |
| Default port | `8765` |
| Encoding | JSON, UTF-8. Unknown fields MUST be ignored by both sides |
| API version | Integer `api` = **1**. The hub supports clients with `api` in `[min_client_api, api]` |
| Auth | `Authorization: Bearer <token>` on every endpoint except `GET /api/v1/info`, `POST /api/v1/pair/start` and `POST /api/v1/pair/confirm`. Browsers use the `pitv_session` cookie instead (§1.3) |
| Source filter | Requests from non-local addresses get `403 forbidden_source` (FR-SEC-05) |
| Time units | Seconds (float) for media positions; milliseconds (int) for timestamps |

### 1.1 Discovery

- **mDNS service type:** `_pitv._tcp.local.`
- **Instance name:** hub name (e.g. "Pi TV").
- **TXT records:**

| Key | Example | Meaning |
|---|---|---|
| `id` | `5b6f0c2e-…` | Stable hub id |
| `api` | `1` | API version |
| `ver` | `0.3.0` | Hub version |

Clients identify a hub by `id`, not by IP. If the IP changes, they re-resolve.

### 1.2 Errors

HTTP errors and WebSocket acks use the same error object:

```json
{"error": {"code": "invalid_code", "message": "Wrong code", "details": {"attempts_left": 3}}}
```

| Code | HTTP | Meaning |
|---|---|---|
| `unauthorized` | 401 | Missing, invalid or revoked token |
| `forbidden_source` | 403 | Source address not allowed, or a cookie request without the hub's own `Origin` (`details.reason = "origin"`, §1.3) |
| `invalid_args` | 422 | Schema validation failed |
| `unknown_command` | 400 | WS command not recognized |
| `not_found` | 404 | App, action, device or queue item missing |
| `unsupported_url` | 422 | No URL found, or a play-only mode with a non-playable URL |
| `busy` | 409 | Conflicting operation in progress (e.g. same action already running) |
| `timeout` | 504 | Backend did not complete in time |
| `invalid_code` | 400 | Wrong pairing code |
| `expired` | 410 | Pairing session expired |
| `locked` | 429 | Too many attempts / rate limited. `details.retry_after_s` says how long to wait |
| `incompatible_api` | 426 | Client API outside the supported range |
| `not_implemented` | 501 | Command exists in the catalog but is not available in this hub version |
| `bluetooth_failed` | 502 | A Bluetooth step failed; `details.reason` says why (see `bluetooth`) |
| `unavailable` | 503 | The hardware or helper behind the command is missing right now (e.g. no HDMI-CEC device) |
| `internal` | 500 | Unexpected error (details logged on the hub) |

### 1.3 Browser sessions (cookie)

The browser client (E15, ADR-015) keeps its token in an `HttpOnly` cookie so page scripts never see it (not in `localStorage`, a URL or a log).

- **Set by pairing:** `POST /api/v1/pair/confirm` with `"session": "cookie"` answers with `Set-Cookie: pitv_session=<token>; HttpOnly; SameSite=Strict; Path=/api/v1; Max-Age=31536000` (plus `Secure` when `hub.tls` is on) and leaves `token` out of the JSON body. The cookie value is the same device token a native app would send as a Bearer token.
- **Accepted** on every authenticated HTTP route and on the WebSocket upgrade, but only when the request has **no** `Authorization` header (a Bearer header always decides; a bad one is `401` even with a valid cookie), only on the LAN port, and only while `web.enabled` is true. The admin socket never takes it.
- **Origin rule.** A browser attaches cookies on its own, so a cookie request must prove it comes from the hub's own page: its `Origin` header must equal `<scheme>://<Host>` of the request (scheme `http`/`https`, or `ws`/`wss` mapped to them; case-insensitive).

  | Request | No `Origin` | `Origin` = own origin | Any other `Origin` (incl. `null`) |
  |---|---|---|---|
  | `GET`/`HEAD` over HTTP | allowed (browsers do not send it on same-origin GETs) | allowed | `403 forbidden_source`, `details.reason = "origin"` |
  | `POST`, `DELETE`, … | `403` | allowed | `403` |
  | WebSocket upgrade | `403` (before the upgrade) | allowed | `403` |
  | `pair/confirm` with `"session": "cookie"` | `403` | allowed | `403` |

  The check runs before authentication and before a pairing attempt is spent. Bearer clients are not subject to it.
- **Logout:** `POST /api/v1/session/logout` (needs a valid session, like every route). It clears the cookie (`Max-Age=0`) and answers `204`. With `{"revoke": true}` it also revokes the device behind the session, so its WebSocket closes with `4401`. A revoked or stale cookie is simply `401` and is replaced by the next pairing.
- **Scope:** cookies are not scoped by port or scheme: any other service on the same host name receives `pitv_session` for the same path. See `architecture.md` §8.

## 2. HTTP endpoints

### `GET /api/v1/info` (no auth)

```json
{"id": "5b6f0c2e-…", "name": "Pi TV", "version": "0.3.0", "api": 1, "min_client_api": 1, "tls": false}
```

When the hub runs with `hub.tls: true` (opt-in, E14-S02), `tls` is `true` and an optional `tls_fingerprint` (colon-separated SHA-256 of the DER certificate) is added; clients that pin it must treat a mismatch as a hard error. Older clients ignore the extra field. The apps do not pin yet (see E14 notes).

```json
```

### `POST /api/v1/pair/start` (no auth)

Request:

```json
{"device_name": "Kuba's iPhone", "platform": "ios", "client_api": 1}
```

`platform` is one of `ios`, `android`, `web`, `cli`, `other` (default `other`).

Response `200`:

```json
{"pairing_id": "p_9f3c…", "expires_in": 120, "code_length": 6}
```

- Side effect: the TV shows the code (FR-TV-07).
- Rate limit: 3 per minute per source IP. Otherwise `429 locked`.
- A new start cancels any earlier pending pairing from the same IP.

### `POST /api/v1/pair/confirm` (no auth)

Request:

```json
{"pairing_id": "p_9f3c…", "code": "482913"}
```

Response `200`:

```json
{"device_id": "d_1a2b…", "token": "base64url-32-bytes", "hub": {"id": "…", "name": "Pi TV", "api": 1}}
```

With `"session": "cookie"` (browsers only) the request must carry the hub's own `Origin` (§1.3) and the response is the same without `token`; the token arrives in the `Set-Cookie` header instead:

```json
{"device_id": "d_1a2b…", "hub": {"id": "…", "name": "Pi TV", "api": 1}}
```

Native apps never send `session`; if a response lacks `token` they treat it as an error.

Errors:

- `403 forbidden_source` (`details.reason = "origin"`): cookie mode without the hub's own `Origin`
- `422 invalid_args`: cookie mode while `web.enabled` is false
- `400 invalid_code` with `attempts_left`
- `410 expired`
- `429 locked`: after 5 wrong codes there is a 60 s lockout. The TV hides the code and shows "Pairing locked".

### `GET /api/v1/state`

Returns the same snapshot as the WebSocket `hello.state` (§3.2).

### `POST /api/v1/play`

Used by share extensions and Shortcuts.

Request:

```json
{"url": "https://youtu.be/abc?si=x", "mode": "auto", "sponsorblock": null, "start": null, "source": "share-ios"}
```

| Field | Type | Notes |
|---|---|---|
| `url` | string | May be free text; the first http(s) URL is extracted |
| `mode` | `auto` \| `now` \| `queue` \| `browser` \| `app` | Default from config `default_share_mode` (never `app`). `app` opens the link in an app from `apps.yaml` instead of mpv (ADR-022) |
| `app` | string \| null | With `mode: "app"`: an `apps.yaml` id. null = the first installed app whose `open_urls` match |
| `sponsorblock` | bool \| null | null = config default |
| `start` | float \| null | Start position in seconds. With `mode: "app"` it is added to the link as `t=` when the link has none |
| `source` | string | Free label for logs/toasts (e.g. "share-android", "shortcut") |

Response `202`:

```json
{"result": "starting", "item_id": "q_77…", "normalized_url": "https://www.youtube.com/watch?v=abc"}
```

`result` is one of `starting`, `queued`, `opened_in_browser` or `opened_in_app`. With `opened_in_app` the response has `"app": "<id>"` and no `item_id`, and `normalized_url` is the link as it was handed to the app (with `t=` and, for playlists, `list=`).

`mode: "app"` rules:

- A link that no installed, visible app opens (`open_urls` is a list of URL prefixes in `apps.yaml`) behaves like `auto`, and `result` says what happened (`starting` or `opened_in_browser`). A remembered "always open in the YouTube app" therefore still works for other links.
- `422 invalid_args` when `app` is given but is not an app that opens links, is hidden, does not open this link or is not installed.
- Opening a link in the app pauses mpv (like Home does) and the app plays on its own; the hub shows and controls it as `player: "app"` while it is in front (see "Which player"). mpv and the app never play at once: Play now, the phone's Play for the paused mpv, and Home all pause the app.
- A client that does not know `app` or `opened_in_app` must not send or expect them: ask `GET /api/v1/play/options` first.

### `GET /api/v1/play/options?url=<text>`

The choices to offer for a link, in the order to show them (ADR-022). Starts nothing, uses no network and no yt-dlp. Same auth as `/play`. `url` may be free text; a text with no http(s) URL gives `422 unsupported_url`, a missing `url` `422 invalid_args`.

```json
{"normalized_url": "https://www.youtube.com/watch?v=abc", "kind": "ytdlp",
 "options": [{"mode": "app", "app": "youtube", "title": "YouTube"}, {"mode": "now"}, {"mode": "queue"}, {"mode": "browser"}]}
```

- `kind` is `media`, `ytdlp` or `browser` (what the router made of the link).
- For a link that an installed app opens, the first option is `{"mode": "app", "app": <id>, "title": <app title>}`. Otherwise `options` is exactly `now`, `queue`, `browser`.
- Clients show the options in the order given, label `app` as "Open in <title>" and skip a `mode` they do not know.
- Clients must not wait for this call: after 2 s, on an error or on `404` (an older hub) they show `now`, `queue` and `browser`. A remembered one-tap mode is sent at once without asking.

### Apps, actions, devices, system

| Method & path | Body | Response |
|---|---|---|
| `GET /api/v1/artwork/{id}` | — | The picture (`image/png` or `image/jpeg`) of the video in the YouTube app, at the path `state.playback.item.thumbnail` gives (E13-S12). Same auth as every route. `404` once a few newer pictures have taken its place |
| `GET /api/v1/bluetooth` | — | `BluetoothState` (§3.4) |
| `GET /api/v1/apps` | — | `{"apps": [App]}` |
| `POST /api/v1/apps/{id}/launch` | — | `202 {"result": "launched" \| "focused"}` |
| `POST /api/v1/apps/{id}/close` | — | `202 {}` |
| `GET /api/v1/actions` | — | `{"actions": [Action]}` |
| `POST /api/v1/actions/{id}/run` | `{"confirm": true}` if the action needs it | `202 {"run_id": "r_…"}`; result arrives as `evt action_finished` |
| `GET /api/v1/devices` | — | `{"devices": [{"id", "name", "platform", "paired_at", "last_seen", "is_self"}]}` |
| `POST /api/v1/session/logout` | `{"revoke": true}` optional | `204`; clears the `pitv_session` cookie, with `revoke` also revokes this device (§1.3) |
| `DELETE /api/v1/devices/{id}` | — | `204` |
| `GET /api/v1/system/status` | — | `SystemStatus` (§3.4) |
| `POST /api/v1/system/{op}` | `{"confirm": true}` | `202 {}`; `op` ∈ `reboot`, `shutdown`, `restart_hub` |
| `GET /api/v1/debug/screenshot` | — | `image/png`. Only if `debug.screenshots: true`, else `404` |
| `GET /api/v1/ws` | — | WebSocket upgrade (§3) |

`App`:

```json
{"id": "netflix", "title": "Netflix", "icon": "movie", "kind": "web", "running": false}
```

`Action`:

```json
{"id": "update-ytdlp", "title": "Update yt-dlp", "icon": "sync", "confirm": false, "output": "toast", "group": null}
```

### Web client files (not part of the API)

The browser client (E15, ADR-015) is served from the same port:

| Method & path | Auth | Response |
|---|---|---|
| `GET /` | none | `web/app/index.html` |
| `GET /send` | none | The same page as `/`. The client reads the link to confirm from `?url=`, then `?text=`, then `?title=`, or after the `#` (`/send#<link as it is>`); it shows the link and three buttons and sends nothing without a tap. Not on the admin socket |
| `GET /app/*` | none | Static file under `web.root` (`.html .js .mjs .css .json .webmanifest .svg .png .ico .txt` only) |
| `GET /app/glyphs/<name>.png` | none | The TV launcher's glyph for a Material-style icon name (`[a-z0-9_]{1,40}`), white on transparent, `?size=64\|128\|256` (default 128). Drawn by the hub and cached; unknown names get a generic glyph. Used by the Apps and Actions tiles |

- The source-IP filter applies. The admin socket never serves them. With `web.enabled: false`, or when the files are missing, both return `404 not_found` in the usual error envelope.
- Responses carry `ETag` (one per encoding), `Cache-Control: no-cache`, `Vary: Accept-Encoding`, gzip for text files over 256 bytes, and a CSP plus `X-Content-Type-Options: nosniff` and `Referrer-Policy: no-referrer`. `HEAD` and `If-None-Match` (304) work.
- These paths are not versioned with `api`. The page checks `/api/v1/info` itself and shows "Update the hub" or "Reload" when the ranges do not match.

## 3. WebSocket

### 3.1 Connection

- **URL:** `ws://<host>:8765/api/v1/ws`.
- **Auth:** `Authorization: Bearer <token>` header. Clients that cannot set headers MAY use `?token=`; the hub accepts it and logs a warning.
- **Keepalive:** the client sends `{"t":"ping","ts":<ms>}` every 5 s. The hub answers `{"t":"pong","ts":<echo>,"hub_ts":<ms>}`. The hub closes connections silent for 15 s (close code `4408`; `4401` = token revoked, `4429` = client too slow).
- **On close** (any reason): the hub releases all keys/buttons held by that connection.
- **Ordering:** messages on one connection are processed in order. Pointer messages may be coalesced but are never reordered with buttons. A button event flushes pending motion first.

### 3.2 Hub → client

First message after the upgrade:

```json
{"t": "hello", "hub": {"id": "…", "name": "Pi TV", "version": "0.3.0", "api": 1},
 "session": "s_…", "device_id": "d_…",
 "state": {
   "foreground": {"app": "launcher", "app_id": "pitv-launcher"},
   "playback": {"status": "idle", "item": null, "position": null, "duration": null,
                "paused": false, "speed": 1.0, "live": false, "queue": []},
   "volume": {"level": 45, "muted": false, "sink": {"id": "52", "name": "HDMI"}},
   "tv": {"power": "on", "active_source": true, "cec_available": true, "brand": "PHL", "model": "PHILIPS 55PUS", "ir": null},
   "mirroring": {"airplay": {"enabled": true, "active": false, "client": null},
                 "android": {"active": false, "device": null}},
   "apps_version": 3, "actions_version": 1
 }}
```

Events:

```json
{"t": "evt", "evt": "<name>", "data": {…}}
```

| Event | `data` |
|---|---|
| `playback` | Same shape as `state.playback`. `item` = `{"id","url","title","thumbnail","source"}`. `status` ∈ `idle`, `loading`, `playing`, `paused`, `error`. When `error`: `error` = `{"code","message"}`. `player`, `tracks` and `page`: see "Which player" below |
| `volume` | Same shape as `state.volume` |
| `foreground` | `{"app": "<apps id>" \| "launcher" \| "mpv" \| "desktop" \| "mirroring" \| "unknown", "app_id": "…"}` |
| `tv` | Same shape as `state.tv` |
| `mirroring` | Same shape as `state.mirroring` |
| `bluetooth` | `BluetoothState`: sent whenever the list or a scan changes (E16) |
| `audio_settings` | `AudioSettings`: sent whenever a phone changes them (E16) |
| `apps_changed` | `{"apps_version": n}`; client refetches `/apps` |
| `actions_changed` | `{"actions_version": n}`; client refetches `/actions` |
| `action_finished` | `{"run_id","id","exit_code","duration_ms","output_tail"}` (`output_tail` ≤ 4 KB, only if output mode ≠ none) |
| `toast` | `{"level": "info" \| "warn" \| "error", "message": "…"}` |
| `device_revoked` | `{"device_id"}`. If it is the connection's own device, the hub closes with code 4401 right after |

Position updates arrive as `playback` events at 1 Hz while playing.

**Which player, and its menus** (E13-S11, ADR-023; E13-S12, ADR-024). `state.playback` and `evt playback` gain optional fields:

- `player`: `"mpv"`, `"page"` or `"app"`; absent means `mpv`. `"page"` is a video in a web page, reported by the hub's browser extension. It is what "now playing" means only while the browser is in the foreground; otherwise the state describes mpv as before. A page video has `item.id` `"page"`, `item.source` `"browser"`, `item.url` the page's address, `queue` `[]`, and `status` `loading`, `playing` or `paused`.
  `"app"` is the video of an app that opens links (the YouTube app), read from its media session. It is what "now playing" means only while that app is in front and its session has a video. It has `item` = `{"id": "app", "url": "", "title", "thumbnail", "source": "app"}`, `queue` `[]`, `status` `playing` or `paused`, and `tracks`, `page` and `subtitle_style` `null`. `speed` is the rate the session reports while playing, else `1.0`; clients use it to advance the position and show no speed value or presets. `position` and `duration` are `null` when the hub cannot trust them: after the app went to another video by itself (next, autoplay, a pick in its own lists) its numbers count on from the old video. A YouTube live stream has `live` `true` and neither. In both cases `"seek"` is not in `controls`.
- `item.thumbnail` is an `http(s)` address, or a path on this hub that starts with `/api/v1/artwork/`. A client fetches a path from the hub it is paired with, with its token.
- `app_player` (only with `player: "app"`): `{"app": "<apps.yaml id>", "artist": "<channel>" | null, "controls": [...]}`. `controls` names what works for this video: `"seek"` (`seek`, `seek_to`, `scrub`), `"next"`, `"previous"`, `"subtitles"`, `"speed_step"`. Clients show only the listed controls and ignore names they do not know. Play and pause always work.
- `tracks`: `{"subtitles": [Track] | null, "audio": [Track] | null, "quality": [Track] | null, "season": [Track] | null, "episode": [Track] | null}` or `null`. `Track` = `{"id", "label", "lang", "selected"}`. `id` is opaque: a client only sends it back. `null` for a kind means that the player cannot tell or cannot switch it. At most 50 entries per kind, labels at most 80 characters. mpv fills `subtitles` and `audio`; the other three are always `null` for it. `season` and `episode` are the menus of a series in a web page.
- `page` (only with `player: "page"`): `{"origin": "<host of the frame with the video>", "top_host": "<host of the page>", "fill": false, "adapter": "<name>" | null}`.
- `subtitle_style`: `{"size": 100, "lift": 0, "background": "default" | "on" | "off", "yellow": false, "delay": 0.0}`, or `null` when the video has no subtitle tracks (clients hide the control). `size` is a percentage of the player's own size (50 to 250), `lift` is how many text lines the subtitles are raised (0 to 10), `delay` is in seconds (−60 to 60, positive shows them later). The hub remembers everything except `delay`, which belongs to one video, and applies it to both players. The defaults leave the player's own look alone.

Clients show a Subtitles menu when there is at least one subtitle track (with an "Off" entry), and Audio, Quality, Season or Episode when there are at least two.

### 3.3 Client → hub

**Commands** (acknowledged):

```json
{"t": "cmd", "id": 17, "cmd": "<name>", "args": {…}}
```

Success:

```json
{"t": "ack", "id": 17, "ok": true, "result": {…}}
```

Failure:

```json
{"t": "ack", "id": 17, "ok": false, "error": {"code": "…", "message": "…"}}
```

**High-rate input** (not acknowledged):

| Message | Meaning |
|---|---|
| `{"t":"m","dx":3.5,"dy":-1.25}` | Pointer move in pixels after client-side acceleration. The hub carries fractions |
| `{"t":"s","dx":0,"dy":-0.4}` | Scroll in wheel notches (1.0 = one notch; positive dy = content moves up). Hub emits hi-res wheel events (×120) |
| `{"t":"b","b":"left","a":"down"}` | Pointer button: `b` ∈ `left`, `right`, `middle`; `a` ∈ `down`, `up`, `click`, `double` |

Rate limits per connection:

- `m`/`s`: 250 msg/s. Excess is coalesced; no error.
- Commands: 50/s. Excess gets `locked`.

### 3.4 Command catalog

| `cmd` | `args` | `result` |
|---|---|---|
| `key` | `{"key": "up", "action": "tap"}` or `{"combo": "ctrl+l"}`. Named keys: `up down left right ok back menu playpause enter esc backspace tab space delete home_key end page_up page_down f1…f12`. `action` ∈ `tap` (default), `down`, `up` | `{}` |
| `text` | `{"text": "zażółć gęślą jaźń"}` (≤4096 bytes) | `{}` |
| `nav` | `{"to": "home" \| "desktop" \| "tv"}` | `{"foreground": "…"}` |
| `play` | Same as `POST /api/v1/play` body | Same as its response |
| `playback` | `{"op": "toggle" \| "play" \| "pause" \| "stop" \| "seek" \| "seek_to" \| "scrub" \| "speed" \| "next" \| "previous" \| "subtitles" \| "audio_track" \| "select_track" \| "fill" \| "subtitle_style" \| "speed_step", "value": …}`. `seek` value: relative seconds (default ± `seek_step_s`). `seek_to`: absolute seconds. `scrub`: see below. `speed`: 0.25–3.0. `select_track`, `fill` and `subtitle_style`: see below | `{}` |
| `queue` | `{"op": "list" \| "remove" \| "clear" \| "move", "item_id": "…", "index": 2}` | `{"queue": [Item]}` |
| `volume` | `{"op": "set" \| "step" \| "mute" \| "unmute" \| "toggle_mute", "value": 50}`. `step` value ± percent, default 5. With `tv.volume_target: cec` in the hub's config, `step` (one press, whatever its size) and the mute ops press the TV's buttons over HDMI-CEC, `level` and `muted` stay the Pi's, `set` still sets the Pi, and a TV that does not answer gives `unavailable` | `{"level", "muted"}` |
| `audio_output` | `{"op": "list" \| "set", "sink_id": "…"}` | `{"sinks": [{"id", "name", "default"}]}` |
| `launch` | `{"app": "netflix"}` | `{"result": "launched" \| "focused"}` |
| `close_app` | `{"app": "netflix"}`, or `{}` for whatever is in front on the TV (an app, the browser, a terminal; with mpv in front the video stops). The launcher is never closed: `invalid_args` with `details.reason` `nothing` | `{}` |
| `action` | `{"id": "update-ytdlp", "confirm": true}` | `{"run_id": "r_…"}` |
| `action_cancel` | `{"run_id": "r_…"}` | `{}` |
| `tv` | `{"op": "wake" \| "standby" \| "activate_input" \| "status" \| "ir_set" \| "ir_clear", …}`. `ir_set` takes `{"set_id": "philips-rc5", "table_version": 1}` or `{"pronto": {"power": "0000 006D …", "input": "…"}}` (see below) | `state.tv` |
| `push` | `{"op": "register" \| "unregister", "kind": "start" \| "update", "token": "<hex>", "env": "sandbox" \| "production", "activity_id": "…"}` from an iPhone (E10-S14; `activity_id` for `update` only). `register` while push is off answers `unavailable`. `status`, `reload`, `test` and `disable` are for `pitvctl` only (`forbidden` otherwise). This command exists only for the optional Apple push (ADR-017); no other feature may use it | `{}` or the status |
| `bluetooth` | `{"op": "list" \| "scan" \| "stop_scan" \| "pair" \| "connect" \| "disconnect" \| "forget", "address": "AA:BB:CC:DD:EE:01"}` (address only for the last four) | `BluetoothState` |
| `audio_settings` | `{"op": "get"}` `{"op": "test"}` plays a short tone through the current output (to judge `delay_ms` by ear), or `{"op": "set", "start_volume": 30, "clear_start_volume": true, "max_volume": 80, "output": "HDMI", "delay_ms": 150}`. Every field of `set` is optional; `output` defaults to the current output | `AudioSettings` |
| `mirror` | `{"op": "airplay_enable" \| "airplay_disable" \| "status"}` | `state.mirroring` |
| `mirror` | `{"op": "android_pair", "host": "192.168.1.23", "port": 37123, "code": "123456"}` | `{"paired": true}` |
| `mirror` | `{"op": "android_start", "host": "192.168.1.23", "port": 40111}` / `{"op": "android_stop"}` | `state.mirroring` |
| `system` | `{"op": "status"}` | `SystemStatus` |
| `system` | `{"op": "reboot" \| "shutdown" \| "restart_hub", "confirm": true}` | `{}` |

**`playback` ops `select_track`, `fill` and `subtitle_style`, and a page video** (E13-S11, optional: `api` is not bumped).

- `select_track`: `{"kind": "subtitles" | "audio" | "quality" | "season" | "episode", "id": "<Track.id>" | null}`. `null` is allowed only for subtitles and turns them off. Errors: `invalid_args` with `details.reason` `no_tracks` (that kind is `null` or empty) or `unknown_track`.
- `fill`: `true` or `false`, the apps' "Full screen". `true` stretches the page video over the browser window and puts the window in full screen (F11, unless it already is); `false` undoes both. `stop` leaves full screen only if this op entered it. `invalid_args` when mpv is the player, which is always full screen.
- `subtitle_style`: any of `{"size", "lift", "background", "yellow", "delay"}` (only those given change), or `{"reset": true}`. Errors: `invalid_args` with `details.reason` `no_tracks` when there are no subtitles, and without it for a value out of range or an empty object.
- With `player: "page"`, `toggle`, `play`, `pause`, `stop` (pause and fill off), `seek`, `seek_to`, `scrub` and `speed` act on the page video. `next` presses the player's own "next episode" and answers `not_implemented` when the page has none. `subtitles` and `audio_track` still cycle.
- Errors from the page: `unavailable` with `details.reason` `gone` (the video or the extension went away), `blocked_by_browser` (the browser wants a tap first; the hub also sends that connection a `toast`) or `unsupported`; `timeout` when the browser does not answer within 1.5 s.
- **One player at a time:** `play` (and anything else that starts or resumes mpv) pauses a playing page video first, and Home pauses it (unless `playback.home_behavior` is `background`).

**`playback` with a video in an app** (E13-S12, optional: `api` is not bumped).

- New ops: `previous`, and `speed_step` with `value` `"down"`, `"up"` or `"toggle"` (between normal speed and the last other one). With mpv or a page video both answer `not_implemented`.
- With `player: "app"`: `toggle`, `play`, `pause`, `seek`, `seek_to`, `scrub`, `next`, `previous`, `subtitles` (on/off) and `speed_step`. `stop` pauses and never closes the app. `speed`, `audio_track`, `select_track`, `subtitle_style` and `fill` answer `not_implemented`, and so does an op whose control is not listed.
- `subtitles` and `speed_step` press the app's own shortcuts (`player_keys` in `apps.yaml`). The hub cannot read what they did. The network names an operation, never a key.
- `unavailable` with `details.reason` `gone`: the app is still in front but the video it played has gone.
- `play` pauses mpv and a page video first (one player at a time).

**`playback` op `scrub`** (E10-S11, optional: `api` is not bumped). `value` is `{"phase": "begin" | "move" | "end" | "cancel", "position": <absolute seconds>}`. It lets the touch surface move through a video like the Apple TV remote:

- `begin` needs a loaded, seekable video (not `live`, `duration` known), otherwise `invalid_args`. The hub remembers the position and paused state, pauses, and shows an OSD line such as `12:34 / 45:00  (+2:10)` with a bar. A `begin` from another client takes over.
- `move` sets the target (clamped to 0 … duration − 1 s) and updates the OSD. The hub previews the frame with a keyframe seek, with at most one seek in flight and only the latest target sent next (`playback.scrub_preview` can restrict this to local files or turn it off). Clients send at most 30 `move`/s.
- `end` seeks exactly to `position` (or the last `move`) and restores the paused state. `cancel` seeks back to where the scrub began.
- A scrub that gets nothing for 3 s, or whose connection closes, ends by itself as `end` at the last target. Any other `playback` command settles a running scrub first. A `move` with no scrub running answers `invalid_args`.

**`state.tv` fields** (E10-S12): `power`, `active_source`, `cec_available`, and, optional (`null` when unknown), `brand` (the 3-letter EDID manufacturer ID of the connected display, such as `PHL`, `SAM`, `GSM` for LG, `SNY`; read from `/sys/class/drm`, with or without CEC), `model` (the EDID monitor name) and `ir` (`null`, or the infrared code set the owner picked on a phone: `{"set_id", "table_version"}` for a set bundled with the Android app, or `{"pronto": {"power": …, "power_on": …, "power_off": …, "input": …}}`). The hub refreshes `state.tv` at start-up and every 30 s while a client is connected.

`tv` op `ir_set` stores the choice in the hub's state directory (`tv-ir.json`, not a user config file) so every Android phone with an infrared emitter paired to this hub uses it. It validates the shape: `set_id` is 1–64 characters of `A-Za-z0-9_.-` with a `table_version` ≥ 1, or `pronto` has `power` (or both `power_on` and `power_off`) plus optionally `input`, each a Pronto hex string of at most 1 KB. Otherwise `invalid_args`. `ir_clear` removes it. Neither needs HDMI-CEC; the CEC ops still answer `unavailable` without it. The hub never sends infrared itself: only an Android phone can (ADR-018).

**`bluetooth`** (E16-S02). `BluetoothState` is `{"available": bool, "scanning": bool, "pairing": "<address>" | null, "devices": [{"address", "name", "audio", "paired", "connected", "trusted"}]}`. `available` means an adapter exists and is powered. Only audio devices (A2DP sink UUID, audio class of device or an audio icon) are listed, connected ones first, then paired, then new. `scan` runs at most 60 s and stops by itself when the last client disconnects; while it runs the hub publishes `bluetooth` events as devices turn up (nothing polls when nobody scans). `pair` stops the scan, pairs, trusts and connects; the new output shows up in `audio_output` within a few seconds. An `address` must come from the last list the hub produced (`not_found` otherwise); only one `pair`/`connect`/`disconnect`/`forget` runs at a time (`busy`). Failures are `bluetooth_failed` (HTTP 502) with `details.reason` ∈ `no_adapter`, `out_of_range`, `not_in_pairing_mode`, `refused` (the device wants a PIN or turned the pairing down), `busy`, `timeout`, `failed`, and a message fit to show.

**`audio_settings`** (E16-S03). `AudioSettings` is `{"start_volume": 0–100 | null, "max_volume": 30–150, "delay_ms": {"<output name>": -500…1000}, "volumes": {"<output name>": 0–100}}`. `max_volume` (default 100) caps `volume set` and `step`; lowering it lowers a louder volume. `start_volume` is applied once when the hub starts. `volumes` is what each output was last set to: when the default output changes (a speaker connects, or `audio_output set`), the new default gets its own volume back. `delay_ms` for the current output is sent to mpv as `audio-delay` when playback starts and when the output changes. The values live in the hub's state directory (`audio.json`).

**`push` in `/info` and `hello`** (E10-S14, optional): `"push": {"enabled": bool}`. `enabled` is true only after the owner ran `pitvctl push enable`; clients that do not know the field ignore it, so `api` is not bumped. The iPhone registers its tokens only when it is true.

`SystemStatus`:

```json
{"hub_version": "0.3.0", "uptime_s": 86400, "ips": ["192.168.1.40"], "wifi": {"ssid": "home", "signal_dbm": -55},
 "cpu_temp_c": 52.1, "load": [0.21, 0.30, 0.28], "mem": {"total_mb": 8048, "used_mb": 1210},
 "disk": {"free_gb": 41.2}, "throttled": "0x0",
 "versions": {"mpv": "0.40.0", "yt_dlp": "2026.11.30", "deno": "2.5.6"},
 "display": {"mode": "1920x1080@60"}}
```

## 4. Versioning rules

- Adding optional fields, events or commands does **not** bump `api`.
- Removing or renaming anything, or changing semantics, bumps `api` and `min_client_api` as needed.
- Clients MUST ignore unknown events and fields. On an unknown `cmd` the hub replies `unknown_command`.
- The app compares `api` from `/info` with its own supported range and shows "Update the app" or "Update the hub" (NFR-MAINT-03).

## 5. Shared fixtures

`protocol/fixtures/` holds one JSON file per message type: `hello.json`, `evt_playback_playing.json`, `cmd_key_up.json`, `ack_error_invalid_code.json`, and so on.

- Python tests validate each fixture against the pydantic models.
- Swift (`PiTVKit`) and Kotlin (`:core`) tests decode and re-encode each fixture.
- A fixture change that breaks any of the three fails the tests.
- `protocol/fixtures/bridge/` (section 6) is checked by the Python tests only; the phones never see those messages.

## 6. Page bridge (local only)

`GET /api/v1/bridge/page` is a WebSocket between the hub and the browser extension's native host (E13-S11). It is served **only on the admin Unix socket** and takes only the admin token. The LAN port answers `404` with any token. It is not part of the phone protocol and has no version negotiation: the host and the hub are installed together. One connection at a time: a newer one closes the older with code `4409`. Messages are JSON, at most 64 KB; anything else is dropped. Fixtures: `protocol/fixtures/bridge/`.

| Direction | Message |
|---|---|
| extension → hub | `{"t": "hello", "ext_version": "0.2.0", "browser": "Brave/1.87"}` |
| extension → hub | `{"t": "page_state", "state": PageVideo | null}`: on every change, the position at most once a second |
| hub → extension | `{"t": "page_cmd", "id": 5, "op": "play" \| "pause" \| "stop" \| "seek" \| "seek_to" \| "speed" \| "next" \| "select_track" \| "fill" \| "subtitle_style" \| "dump", "value": …}` |
| extension → hub | `{"t": "page_ack", "id": 5, "ok": true}` or `{"ok": false, "error": "unsupported" \| "blocked" \| "gone" \| "timeout"}`; `dump` adds `data` |

`PageVideo` = `{"tab", "frame", "top_url", "top_title", "origin", "media_title", "artwork", "status": "loading" | "playing" | "paused" | "ended", "position", "duration", "live", "speed", "muted", "tracks", "adapter", "fill", "subtitle_style"}`. `subtitle_style` is what the content script applies (`null` before it has any); the hub sends its remembered look to a video that has subtitles and another one, once per video. The hub cuts titles to 300 characters, takes artwork only from `http(s)` and bounds the track lists. A playing video that reports nothing for 10 s is dropped.

The admin API has `GET /api/v1/admin/page` (connection and video, for `pitvctl page status`) and `POST /api/v1/admin/page/dump`.
