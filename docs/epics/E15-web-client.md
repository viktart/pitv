# E15 — Web client for phones (browser remote served by the hub)

**Milestone:** M2c · **Depends on:** E02 (API, pairing), E03-S05 (fake hub), E04, E05, E06-S02, E07, E08 (the features it drives); S10 also needs E14-S02 (TLS) · **Status:** In progress (ADR-015 accepted 2026-12-11; S01–S03 and S08 done; S04–S07, S09 and S12 signed off by the owner on 2026-12-13; S11 awaits two phone checks; S10 closed as Won't)
**Requirements:** FR-WCL-01…11, FR-INPUT-01, FR-INPUT-03, FR-INPUT-04, FR-INPUT-06, FR-CTRL-01, FR-CTRL-03…06, FR-APPS-03, FR-ACT-02, FR-SEC-01…05, NFR-PERF-01, NFR-PERF-02, NFR-PERF-05, NFR-REL-02, NFR-PRIV-01, NFR-MAINT-03

## Goal

Open `http://pitv.local:8765/` (or the address the TV shows) in the phone's browser, type the code from the TV, and use Pi TV: the remote with Now Playing, trackpad and keyboard, Apps, Actions, Settings, and sending a link. Nothing to install: the hub serves the page itself.

The web client sits **next to** the native apps, not in place of them. ADR-006 stays; ADR-015 adds this client. It is for:

- guests and household members who won't install an app
- iPhones on free provisioning, where the native app expires every 7 days (OQ-03)
- tablets and laptops
- a fallback when a native app is out of date or broken

## Start here

ADR-015 is accepted and S01 is closed (the owner signed it off on 2026-12-11; see ADR-015 for what was and was not measured). The open questions it left are carried as risks: Home Screen cookie sharing (S05), touch and keyboard behavior on the real phones (S07, which has its own `[phone]` checks), and the TLS trust path (S10, optional). The owner questions OQ-08 (guest role) and OQ-09 (on by default) are still open and use their defaults (full rights, on); they don't block.

## What a browser can't do

Set expectations before building. "S01" marks a behavior the spike confirms on the owner's phones.

| Feature | Native apps | Web client over plain http (default) | Web client with trusted TLS (S10) |
|---|---|---|---|
| Find the hub | mDNS discovery | Typed address, bookmark or QR on the TV (S12) | Same |
| Token storage | Keychain / Keystore | HttpOnly session cookie, never visible to page scripts | Same, plus `Secure` |
| Share sheet | Share extension / `ShareActivity` | `/send` page, bookmarklet, iOS Shortcut that opens `/send` (S09) | Android: installed app as Web Share Target. iOS Safari: none |
| Haptics | Yes | Android Chrome/Brave only (`navigator.vibrate`); none on iOS | Same |
| Keep screen awake | Yes | No (Wake Lock needs a secure context) | Yes |
| Home-screen icon | App icon | Add to Home Screen (standalone window or tab: S01) | Installable app with an offline shell |
| Volume keys, lock-screen controls, Siri | Android / iOS extras | No | No |
| Connection while in the background | Android playback service | No: reconnects when the page is visible again | Same |

## Tech outline

ADR-015 holds the reasons.

- **Location:** `web/` at the repo root, a client like `ios/` and `android/`.
  - `web/app/`: the files the hub serves as they are
  - `web/tests/`: Deno tests
  - `web/deno.json`: tasks
- **No build step, no npm, no framework, no runtime dependencies.** ES2022 modules with JSDoc types (`// @ts-check`), checked with `deno check`, `deno lint` and `deno fmt --check`, unit-tested with `deno test`. Deno is already on the Pi for yt-dlp and is one binary on the Mac (`brew install deno`). Edit a file, reload the page.
- **Serving:** the hub serves `/` and `/app/*` on its LAN port (8765). They are unauthenticated static files behind the source-IP filter. The API stays at `/api/v1/*`.
- **Auth:** pairing ends in an HttpOnly, SameSite=Strict session cookie, so page scripts never see the token. A cookie-authenticated request must come from the hub's own `Origin`.
- **Protocol:** the same as the native apps. The client decodes the shared fixtures in its tests.

## Browser tracking

Like E09's platform status. Under each story heading keep `Browser status: iOS Safari ☐ · Android Chrome ☐` and tick each browser separately. Criteria that mention Brave are checked on Android with Chrome. `[fake]` criteria run in Playwright's WebKit and Chromium (S11).

## Story order

S01 → S02 → S03 → S04 → S05 → S06…S09 (any order) → S11. S10 starts only after S01 says go and E14-S02 is done. S12 can follow S02 at any time. S13 follows S06 and the hub part of E10-S11.

## Stories

### E15-S01 — Spike: browsers on the owner's phones

Browser status: iOS Safari ☑ · Android Chrome ☑ _(closed by the owner's sign-off on 2026-12-11; criteria without data are accepted as-is and carried as risks into S05, S07 and S10)_

Use a throwaway test page and server under `tmp/web-spike/` (git-ignored), running on the Mac or the Pi. Record each answer for iOS Safari, Android Chrome and Android Brave.

Acceptance criteria:

- [x] **Address.** Does `http://pitv.local:8765/` resolve? Record the fallback (the IP) and pick the canonical address that the TV, the QR code and the docs show. `[phone]` _(Done 2026-12-11: `pitv.local` opened on iOS Safari and Android Chrome. Canonical `http://pitv.local:8765/`, fallback `http://<IP>:8765/`; see ADR-015.)_
- [x] **WebSocket** from an `http://` page: it connects. After the phone is locked for 30 s, or the user switches apps, how fast does the page notice and reconnect? The target is ≤2 s after returning. `[phone]` _(Data: connects from an http page on both; Android survived a 48.5 s hidden spell and answered in 12 ms; page-show reconnects 26–104 ms. Not measured: iOS lock timing, airplane mode. Accepted by the owner.)_
- [x] **Touch.** Pointer Events on a `touch-action: none` element report two fingers. Record the measured event rate. Check that there is no page scroll, pinch zoom, double-tap zoom or Safari back-swipe on the surface, both in a browser tab and in home-screen mode. `[phone]` _(No data: no touch report was sent. Accepted by the owner; S07 must be verified on both phones in its own `[phone]` criteria and must not depend on `getCoalescedEvents`.)_
- [x] **Keyboard.** Which events (`beforeinput`, `input`, `composition*`) carry Polish diacritics (Polish layout and long-press), emoji, autocorrect and swipe typing? Test the iOS keyboard, Gboard, and Samsung Keyboard if available. Choose the strategy for S07. `[phone]` _(No event log was sent, only an Android ✓ verdict. Accepted by the owner; S07 builds Live mode on `input`-event diffs counted in graphemes plus Compose mode, and verifies on both phones.)_
- [x] **Session cookie** (HttpOnly, SameSite=Strict, set by a POST response):
  - is it sent on the WebSocket upgrade?
  - does it survive closing the browser and rebooting the phone?
  - does a home-screen web app share it with Safari/Chrome, or does it need its own pairing?
  - `[phone]`

  _(Data: `HttpOnly` held (`document.cookie` empty), the cookie rode on fetch and on the WebSocket upgrade on both phones, and it was still sent on fresh page loads 45 min (iPhone) and 70 min (Android) after login. Not measured: closing the browser, a reboot, Home Screen sharing. Accepted by the owner.)_
- [x] **Add to Home Screen** over plain http: does it open a standalone window or a browser tab? Are the name and icon taken from the manifest? `[phone]` _(Not run. Accepted by the owner; S05 must not assume a Home Screen window shares the browser's cookie, so a standalone window can pair on its own.)_
- [x] **TLS.** With `hub.tls` on: what does each browser show for the self-signed certificate? Does trusting a certificate installed on the phone make the page a secure context (service worker, Wake Lock, installable, Web Share Target on Android)? Decide go or no-go for S10. `[phone]` _(Partial: the iPhone loaded `https://pitv.local:8767` and got a secure context with service worker, Wake Lock and Share APIs; how the certificate was accepted, service-worker registration and Android were not recorded. Accepted by the owner; S10 starts with its own trust check and stays optional.)_
- [x] **Vibration.** Check `navigator.vibrate` on Android Chrome and Brave (expected: works) and on iOS Safari (expected: missing). `[phone]` _(Android yes, iOS no; Brave was not told apart from Chrome. Done.)_
- [x] Findings are appended to ADR-015 with the decisions they settle. Stories below are updated wherever a finding contradicts them. _(Done.)_

### E15-S02 — Hub serves the web client

Browser status: iOS Safari ☐ · Android Chrome ☐ _(no `[phone]` criteria: the page was loaded in the Mac's built-in browser and by `curl`; open `http://pitv.local:8765/` on both phones when convenient)_

Acceptance criteria:

- [x] `web/` exists and holds no `package.json`, no `node_modules` and no third-party code:
  - `app/index.html`, the modules and the CSS
  - `app/manifest.webmanifest`
  - `deno.json` with the tasks `check` (check + lint + fmt --check) and `test`
  - `[fake]`
- [x] The hub serves `web/app/` on the LAN channel:
  - `GET /` → `index.html`
  - `/app/*` → files with correct MIME types (`.js` as `text/javascript`, plus `.webmanifest`, `.svg` and `.png`), ETag, `Cache-Control: no-cache`, and gzip for text
  - path traversal is impossible (tested with `..` and encoded variants)
  - the source-IP filter applies and no auth is needed
  - nothing is served on the admin socket
  - `[fake]`
- [x] Every page response sends these headers:
  - CSP `default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data: https:; connect-src 'self' ws://<host> wss://<host>; manifest-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'`
  - `X-Content-Type-Options: nosniff`
  - `Referrer-Policy: no-referrer`

  `app/` has no inline script or style. `img-src https:` is there only for now-playing thumbnails. `[fake]`
- [x] Config:
  - `web.enabled`: default `true` (OQ-09)
  - `web.root`: default `web/app` of the deployed checkout

  When disabled, or when the files are missing, `/` and `/app/*` return 404. `pitvctl doctor` reports the client URL(s) and warns if `web.root` is missing. `[fake]`
- [x] First load (every file the page requests) is ≤150 KB compressed, checked by a test. With the web client enabled, hub idle RSS grows by ≤5 MB and there is no new Python dependency. `[fake]`, `[device]`
- [x] `tools/run-fake-hub.sh` prints `Web client: http://localhost:<port>/` and the LAN address for a phone. `tools/deploy.sh` copies `web/`. `[fake]`
- [x] Docs updated:
  - `architecture.md`: overview, components, a web client subsection in §9, file layout
  - `CLAUDE.md`: repository layout and commands
  - the config example
  - `[fake]`

### E15-S03 — Browser pairing and session cookie (protocol change)

Browser status: iOS Safari ☐ · Android Chrome ☐

Acceptance criteria:

- [x] `pair/start` accepts `platform: "web"`. `pair/confirm` accepts an optional `"session": "cookie"`. With it, the response:
  - sets `pitv_session=<token>; HttpOnly; SameSite=Strict; Path=/api/v1; Max-Age=31536000`, plus `Secure` when `hub.tls` is on
  - leaves `token` out of the JSON body

  Without the field nothing changes for native clients. `[fake]`
- [x] Every authenticated HTTP route and the WebSocket upgrade accept the cookie when there is no `Authorization` header. A cookie request must show it comes from the hub's own page: its `Origin` must equal the hub's own origin (scheme, host and port of the request). Required for WebSocket upgrades, cookie pairing and anything but GET/HEAD; GET/HEAD may omit it because browsers do not send `Origin` on same-origin GETs, but a different one is refused. Violations get `403 forbidden_source` with `details.reason = "origin"`. Bearer clients are unaffected. `[fake]` _(Changed from "every cookie request must carry an Origin": that would have broken same-origin GETs in browsers; FR-WCL-04 updated.)_
- [x] With `web.enabled: false` the hub refuses cookie authentication (a cookie alone never authenticates; bearer tokens still work). `[fake]`
- [x] `POST /api/v1/session/logout` clears the cookie. With `{"revoke": true}` it also revokes this device. It needs a valid session like every other route (FR-SEC-01); a stale cookie is inert and replaced by the next pairing. `[fake]`
- [x] A revoked device gets `401` or WebSocket close `4401`, as today. One hub can hold cookie sessions and native tokens for different devices at the same time. `[fake]`
- [x] `Cookie` and `Set-Cookie` headers are never logged (redaction test, as for `Authorization`). `[fake]`
- [x] Protocol update, all in the same commit:
  - `api-protocol.md`: §1 Auth, the pairing endpoints, the new endpoint, the Origin rule
  - fixtures: `pair_start_web.json`, `pair_confirm_cookie_request.json`, `pair_confirm_cookie_response.json`
  - pydantic models
  - Swift (`PiTVKit`) and Kotlin (`:core`) models: `token` becomes optional in the confirm response, and the native apps treat a missing token as an error

  `api` is not bumped (the change is additive). Python, Swift and Kotlin fixture tests pass. `[fake]`
- [x] `architecture.md` §8 describes the cookie, the Origin rule, and why the token stays out of page scripts. `[fake]`

### E15-S04 — Client core: protocol, connection and state

Browser status: iOS Safari ☑ · Android Chrome ☑ _(owner sign-off 2026-12-13: the owner said the phone checks are done; Claude did not run them and no results were reported)_

Acceptance criteria:

- [x] `web/app/core/` holds:
  - JSDoc protocol types that mirror `api-protocol.md`
  - `HubClient`
  - HTTP helpers using same-origin credentials
  - a small observable store for the `hello` snapshot plus events
  - `[fake]`
- [x] `HubClient` behaves like the native clients (E09-S04):
  - handles `hello` and exposes typed events
  - `send(cmd)` resolves with the ack or fails after 3 s
  - pings every 5 s
  - coalesces pointer messages to ≤120 Hz and flushes them before any button
  - reconnects with backoff from 250 ms up to 2 s
  - fails pending commands with "disconnected" and never replays them (NFR-REL-02)
  - `[fake]`
- [x] Reconnects at once on `visibilitychange` (visible), `pageshow` and `online`. It is connected again ≤2 s after the phone is unlocked or the network returns. `[fake]`, `[phone]` _(`[fake]` part done: resume pings a live socket and replaces it after 1.5 s of silence, a stuck attempt or a backoff wait reconnects at once. The `[phone]` part needs a paired phone, so it waits for S05: lock the phone for 30 s, unlock, and the page must be connected again within 2 s; same after airplane mode.)_
- [x] Version checks:
  - `/info` `api` and `min_client_api` incompatible → "Update the hub" screen
  - `hello.hub.version` differs from the version the page loaded with (the hub was updated) → a banner offers Reload
  - `[fake]`
- [x] `deno test` decodes every file in `protocol/fixtures/` through the client's parsers, reading them from the repo folder, never from copies. Unknown fields and events are ignored. `[fake]`
- [x] Contract test `tools/test-web-contract.sh`:
  - starts the fake hub
  - pairs with a cookie session (code from `pitvctl pair`)
  - connects `HubClient` through a Deno transport that sends the cookie and the Origin
  - sends `play` and receives `evt playback`
  - `[fake]`
- [x] The client never sends `?token=` and has no code path that reads or stores a token. `[fake]`

### E15-S05 — Shell, pairing and connection UX

Browser status: iOS Safari ☑ · Android Chrome ☑ _(owner sign-off 2026-12-13: the owner said the phone checks are done; Claude did not run them and no results were reported)_

Acceptance criteria:

- [x] First-run flow:
  1. the hub name from `/info`
  2. a device name: the default comes from the browser (e.g. "iPhone · Safari") and is editable
  3. `pair/start`
  4. a 6-digit input (`inputmode="numeric"`, `autocomplete="one-time-code"`)
  5. `pair/confirm` with a cookie session

  An invalid code shows the attempts left, an expired one offers Restart, and a lockout shows a countdown. `[fake]`
- [x] After pairing, the Remote opens. A status pill shows Connected, Reconnecting… or Offline. A revoked session (`4401`, `device_revoked` or `401`) goes back to pairing with an explanation. `[fake]`
- [x] One layout only, with no layout switcher on the web: the one the owner picks in the ADR-013 trial, and One remote until then. It is built from the same components as ADR-013 (D-pad, mini player, volume, trackpad, keyboard, apps, actions, power). `[fake]`
- [x] Look and layout:
  - dark theme tokens in one CSS file; system fonts
  - sizes in rem, so browser text zoom works; safe-area insets in home-screen mode; `prefers-reduced-motion` respected
  - buttons ≥48×48 CSS px with `touch-action: manipulation` (no double-tap zoom)
  - portrait phone first; landscape, tablet and desktop widths stay usable (centered column)
  - `[fake]`
- [x] `manifest.webmanifest` (name "Pi TV", dark theme color, `display: standalone`), an `apple-touch-icon` and a favicon. `[fake]`, `[phone]` _(`[fake]` part done: manifest, SVG favicon and PNG icons 180/192/512 exist and are served and tested. The `[phone]` part is open: Add to Home Screen on both phones must show the name "Pi TV" and the blue TV icon, and the window must open standalone. Per the S01 carry-over, also check that the Home Screen window asks for pairing if it does not share the browser's cookie.)_

### E15-S06 — Remote and Now Playing

Browser status: iOS Safari ☑ · Android Chrome ☑ _(owner sign-off 2026-12-13: the owner said the phone checks are done; Claude did not run them and no results were reported)_

Acceptance criteria:

- [x] Same behavior as E10-S01 and E10-S02:
  - D-pad as buttons, or as a touch surface (swipe = arrow, tap = OK)
  - Back · Home · Desktop
  - −10 s · Play/Pause · +10 s
  - speed chips
  - volume − · mute · +
  - a Now Playing card: thumbnail, title, scrubber (`seek_to` on release), elapsed/remaining time, live badge, Stop, queue count
  - a queue sheet with remove and clear
  - position interpolated between the 1 Hz events
  - `[fake]`
- [x] Haptic tap via `navigator.vibrate` where it exists (Android), with a toggle in Settings. Nothing happens on iOS. `[phone]` _(Built and tested: a press vibrates 10 ms when the API exists and the Settings switch is on; the switch only appears where the API exists and persists. Not felt on a phone yet.)_
- [x] With a hardware keyboard (tablet, laptop) and no text field focused:
  - arrows and Enter drive the D-pad
  - Escape or Backspace sends Back
  - Space sends Play/Pause
  - `[fake]`
- [x] Button → key emitted ≤100 ms p95 on 5 GHz Wi-Fi (NFR-PERF-01). `[device]`, `[phone]` _(Presses fire on pointer-down, with no 300 ms click delay. Not measured on a phone yet.)_

### E15-S07 — Trackpad and keyboard

Browser status: iOS Safari ☑ · Android Chrome ☑ _(owner sign-off 2026-12-13: the owner said the phone checks are done; Claude did not run them and no results were reported)_

Acceptance criteria:

- [x] The gesture state machine is a pure module (`core/gestures.js`), unit-tested with synthetic pointer sequences (FR-INPUT-03):
  - one-finger move
  - tap = left click
  - two-finger tap = right click
  - two-finger pan = scroll, with optional inertia
  - long-press then move = drag
  - `[fake]`
- [x] The surface (`touch-action: none`) feels right on both phones: no page scroll, zoom or back-swipe while using it. `[phone]` _(`touch-action: none`, `user-select: none`, `overscroll-behavior: none` and a ban on the context menu and Safari's `gesturestart` are in place; whether it feels right on the phones is the open check.)_
- [x] Settings for acceleration (sensitivity), natural scrolling and scroll speed (FR-INPUT-06). `m`/`s` messages go out at 60–120 Hz. A 2-minute session shows no stutter on the TV (NFR-PERF-02). `[fake]`, `[phone]`, `[manual]` _(Settings and the 9 ms coalescing (at most 111 messages a second, S04) are built and tested. Open: the 2-minute session on a phone with no stutter on the TV.)_
- [x] The keyboard button opens the phone keyboard through a hidden text field. Two modes:
  - **Live:** committed insertions are sent as `text`, deletions as `key backspace`, with composition and autocorrect handled as S01 decided
  - **Compose:** type, then Send

  The special keys row matches E10-S04. `[fake]`
- [x] "zażółć gęślą jaźń" and an emoji typed on each phone appear exactly in Brave on the TV. `[device]`, `[phone]` _(Open. In the built-in browser the exact string and an emoji went out as one `text` command in Live and in Compose.)_
- [x] When the Wake Lock API is available (secure context only, see S10), the trackpad keeps the screen awake. Otherwise the switch is hidden. `[phone]` _(Built: with the switch on and the trackpad showing the page requests a screen lock, leaving the trackpad releases it, coming back takes it again, a refusal is ignored, and the switch is hidden without the API. Not felt on a phone.)_

### E15-S08 — Apps, Actions and Settings

Browser status: iOS Safari ☐ · Android Chrome ☐

Acceptance criteria:

- [x] Apps grid from `/apps` with running indicators:
  - tap launches
  - long-press or a ⋯ button offers Close
  - refreshes on `apps_changed`, after launch/close, and on `foreground` changes
  - `[fake]`
- [x] Icons: the hub serves `GET /app/glyphs/<name>.png` (`?size=64|128|256`; not under `/app/icons/`, which holds the page's own static icons), rendered and cached by `icons.py`. These are the TV launcher's glyphs, with a generic fallback for unknown names. No icon font is shipped. `[fake]`
- [x] Actions:
  - grouped by `group`
  - a confirmation for `confirm: true`
  - a spinner while running
  - `action_finished` → a toast, or a sheet with the monospace output tail and the exit code
  - `[fake]`
- [x] Settings:
  - **This TV:** name, version, "Forget this TV" (logout + revoke), paired devices with revoke (FR-SEC-04)
  - **Input:** D-pad mode, sensitivity, scroll speed, natural scroll, haptics, keep awake
  - **Playback:** default send mode, SponsorBlock default
  - **TV and audio:** output picker, TV on/standby/input, AirPlay toggle
  - **System:** status, Restart hub / Reboot / Shut down with confirmation, about
  - `[fake]`
- [ ] TV controls follow FR-CTRL-10 (E10-S12): a browser has no infrared, so when `cec_available` is false the TV on/standby/input buttons are hidden instead of greyed out, and Settings → TV and audio shows the one-line reason. `[fake]`
- [x] Preferences live in `localStorage` and never hold secrets. If the browser clears them (Safari may after 7 days without a visit), the defaults apply and the session cookie is unaffected. `[fake]`

### E15-S09 — Send a link from the browser

Browser status: iOS Safari ☑ · Android Chrome ☑ _(owner sign-off 2026-12-13: the owner said the phone checks are done; Claude did not run them and no results were reported)_

Acceptance criteria:

- [x] A "Send a link" field: paste a URL or text → Play now / Add to queue / Open in browser → `POST /api/v1/play` with `source: "web"`. The result and any errors (`unsupported_url`, offline) appear as toasts. `[fake]`
- [x] `/send?url=…` (or `text=…`) opens a page with the extracted link and the three buttons, the remembered default highlighted. Any site can link to this page, so **it never plays without a tap**. If the browser isn't paired, it pairs first and then returns to the page. `[fake]`
- [x] Settings shows a "Send to Pi TV" bookmarklet that opens `/send` with the current page, plus steps for adding it to Safari and Chrome bookmarks. It works from a YouTube page in each browser. `[phone]`
- [x] The user guide describes an iOS Shortcut for the share sheet that only *opens* `http://<hub>/send?url=<Shortcut Input>`. The Shortcut holds no token: the browser's session does the auth. Unlike the native share extension, it leaves the source app. `[phone]`

### E15-S10 — Should: installable app over trusted TLS (only if S01 says go) — WON'T (closed 2026-12-12)

Browser status: iOS Safari ☐ · Android Chrome ☐

Acceptance criteria:

- [ ] The user guide documents the trust path found in S01: how to put the hub's certificate on an iPhone and on an Android phone, and how to remove it. The native apps' certificate pinning still works afterwards (their live TLS tests pass). `[fake]`, `[phone]`
- [ ] Over https the page is a secure context:
  - a service worker caches the app shell, so with the Pi off the page shows "Can't reach Pi TV" instead of a browser error
  - Wake Lock works
  - `[phone]`
- [ ] Android Chrome offers Install, and the installed app appears in the share sheet as "Pi TV" (Web Share Target).
  - The share target's `action` is a POST under `/api/v1/`, so the cookie (`Path=/api/v1`) is sent with it.
  - A share POST that carries the session cookie may play in the remembered mode in one tap.
  - A request without the cookie (e.g. a cross-site form post) gets the confirm page.
  - `[fake]`, `[phone]`
- [x] If S01 says no-go, close this story as Won't and record the reason in ADR-015. The owner said no-go on 2026-12-12; the reason is recorded in ADR-015. The other three criteria are not built.

### E15-S11 — Tests, accessibility and docs

Browser status: iOS Safari ☐ · Android Chrome ☐

Acceptance criteria:

- [x] `tools/test-web.sh` runs:
  - `deno task check` and `deno task test`
  - the contract test
  - browser UI tests with Playwright for Python (dev group `web-e2e` in `hub/`) against the fake hub, with WebKit (iPhone) and Chromium (Pixel) emulation
  The UI tests cover the pairing states, remote commands, trackpad gestures (synthetic touches → `m`/`s`/`b`), keyboard Live and Compose, apps, actions, settings, the offline and reconnecting banner, `/send` requiring a tap, and revocation. `[fake]`
- [x] Every control has an accessible name (checked by a UI test over Chrome's accessibility tree on every screen and sheet). `[fake]`
- [ ] VoiceOver (Safari) and TalkBack (Chrome) can drive the Remote. `[phone]` _(deferred by the owner 2026-12-13: tracked in `docs/check-later.md`)_
- [x] `tools/perf/idle.py` exists (CPU % and peak RSS of the hub over a window, optionally with idle browser-like sessions held open) and the load-time check is automated (loaded in under 1 s in headless Chrome against a local hub). `[fake]`
- [x] With one web client connected for 10 minutes, hub idle CPU and RSS stay within NFR-PERF-05: `idle.py --clients 1 --admin` on the Pi `[device]`. Measured 2026-12-13 after a fix to the hub's polling (see the notes): **0.80 % CPU, 61.0 MB peak RSS.**
- [ ] The page is interactive ≤1 s after opening it on the LAN, on both phones `[phone]` _(deferred by the owner 2026-12-13: tracked in `docs/check-later.md`)_
- [x] Docs updated:
  - `testing.md`: test levels, and a §5.5 web checklist for Safari, Chrome and Brave
  - `user-guide.md`: "Use Pi TV from a browser", with the limits table
  - `CLAUDE.md`: commands table
  - `[fake]`

### E15-S12 — Could: web client QR code on the TV

Browser status: iOS Safari ☑ · Android Chrome ☑ _(owner sign-off 2026-12-13: the owner said the phone checks are done; Claude did not run them and no results were reported)_

Acceptance criteria:

- [x] `pitvctl web qr` and a built-in action `sys.web-qr` (hyphen, like the other built-in ids) show a QR code of the canonical web client address on the TV for 60 s through the overlay, via a new `OverlayBackend.qr(text, seconds)` with a fake. The QR code holds the address only, never a code or a token. `[fake]`, `[manual]`
- [x] QR encoding uses no heavy dependency: a small pure-Python encoder or `segno`, decided in this story and noted below. `[fake]`
- [x] Each phone's camera opens the web client from the QR code. `[phone]`

### E15-S13 — Touch surface scrubs video (parity with E10-S11)

Browser status: iOS Safari ☐ · Android Chrome ☐

Depends on E10-S11's hub and protocol part.

Acceptance criteria:

- [x] `web/app/core/swipe.js` switches to scrub mode under the same rule and gesture table as E10-S11 (seekable video in mpv in front: horizontal drag scrubs, lift seeks, drag back to cancel, tap in the left/right quarter = `seek ∓10`, tap in the middle = OK, vertical = Up/Down; elsewhere unchanged), with the gain curve and tap zones in a pure module (`scrub.js`) tested in Deno against the same cases as the native apps. `[fake]`
- [x] The surface shows the target time and the change while scrubbing, and flashes `−10` / `+10` (adding up) on edge taps; `navigator.vibrate` ticks where it exists. `[fake]`
- [x] Playwright (WebKit and Chromium): a drag on the surface while the fake hub plays a seekable item sends one `begin`, ≤30 `move`/s and one `end` whose position the fake player receives; a tap on the right edge sends `seek +10` and one in the middle `playpause`; with the launcher in front the same drag sends arrows and an edge tap sends OK. `[fake]`
- [ ] Feels right in Safari and Chrome on the phones, with no page scroll or back-swipe during a scrub. `[phone]`

## Implementation notes

- **2026-12-11 · E15-S01 spike prepared; waiting for the phone checks.** Nothing is ticked: every S01 criterion is `[phone]`.
  - The throwaway test lives in `tmp/web-spike/` (git-ignored) and runs **on the Pi** from `~/pitv/tmp/web-spike/` (copied with rsync; remove that folder when S01 is done). `run.sh` starts `server.py` (FastAPI on the hub's venv) on **http 8766** and **https 8767** (self-signed ECDSA cert, 365 days, with SANs for `localhost`, `pitv.local` and the Pi's two LAN IPs; `basicConstraints CA:TRUE` so phones can trust it as an anchor), and `index.html`, one page with a section per criterion. The server appends everything the phones report to `results.jsonl` next to it (read it with `ssh pitv cat ~/pitv/tmp/web-spike/results.jsonl`), so nobody has to copy results by hand.
  - What the page measures:
    - environment, display mode and which APIs exist
    - WebSocket: cookie and `Origin` seen on the upgrade, RTT, and the time from "page visible again" to the first pong on the old or a new socket
    - touch: pointer counts, pointermove and coalesced rates, `pointercancel`, scroll or zoom or back-swipe leaks, gesture classification, and the rate the server receives
    - keyboard: every `keydown`/`beforeinput`/`input`/`composition*` event, plus a simulated "Live mode" that turns each `input` into backspaces (counted in graphemes) and text and checks the mirror against the field
    - the session cookie (HttpOnly, SameSite=Strict, `Path=/api/v1`, set by a POST) over fetch and the upgrade, its persistence, and a `localStorage` marker for comparison
    - Add to Home Screen, service worker, Wake Lock, Web Share Target (the share POST goes to `/api/v1/…` so the cookie rides along) and vibration
  - Checked in the built-in browser (Pixel emulation): page loads, WebSocket connects, the cookie is `HttpOnly` (hidden from `document.cookie`) and arrives on the next upgrade, the touch counters classify a synthetic drag and two-finger tap, typing "zażółć 😀" then Backspace gives one grapheme backspace and a MATCH. LAN IP, `.local` name and https answer from the Mac with the firewall off.
  - **Address:** `pitv.local` resolves from the Mac to two addresses (192.168.1.128 and .131, so Wi-Fi and Ethernet both advertise) and the spike answers on `http://pitv.local:8766/` and `https://pitv.local:8767/`. Earlier in the session the Mac could not resolve `pitv.local` at all (a transient mDNS gap), which is itself a reason to keep the IP fallback and the QR code (S12). The hub's own port 8765 is unchanged and the hub stayed active.
  - **IPv6 observation (to compare with the phones):** `pitv.local` also advertises two IPv6 link-local addresses and the Mac's resolver lists them first, but the spike (and the hub on 8765) bind IPv4 only (`0.0.0.0`). `curl` falls back to IPv4 at once; a Python `websockets` client did not and timed out until I used the IP. Browsers use Happy Eyeballs, so phones should be fine; section 1 asks whether `pitv.local` opens slowly.
  - **2026-12-11 · first phone round (iPhone Safari, Android Chrome).** The owner reported that everything seemed to work. The reports show: address ✓ (ticked), WebSocket from http ✓, HttpOnly cookie ✓ on fetch and upgrade on both, Android survived 48.5 s hidden with a 12 ms pong, vibration ✓ on Android and absent on iOS. Not sent, so unanswered: touch (no touch report), keyboard event log (only an Android ✓ verdict), Home Screen, cookie persistence after close/reboot, iOS lock timing, airplane mode, and the TLS trust path (the iPhone loaded the https page but nothing says how). Details and the open list are in ADR-015. The other criteria stay unticked.
  - **Risk to confirm for S10 / E14-S02:** the hub's TLS certificate (`tlscert.py`) has only `CN=pitv` (no subjectAltName) and is valid for 10 years. Chrome ignores the CN, and Apple limits certificates trusted through a user-installed root to 825 days, so trusted TLS will probably need a certificate with SANs (`pitv.local`, the LAN IP) and a shorter life. The spike's certificate has both, so it can show whether trust works at all; checking the hub's own certificate would be a second test.
- **2026-12-11 · E15-S02 done.** The hub serves a minimal web client.
  - **Code:** `hub/src/pitv_hub/api/webclient.py` (new), registered for the LAN channel only in `http.py`. `GET /` and `GET /app/*` read files from `web.root` (default `web/app` of the checkout, found with the new `paths.repo_root()`). Files are cached by mtime and size, so edit-and-reload works with no restart. Served with one ETag per encoding, `no-cache`, gzip for text over 256 bytes, `HEAD`, 304, and the CSP/nosniff/no-referrer headers. The CSP's `connect-src` names the request's own host for ws/wss only if it looks like a plain host[:port]. Config `web: {enabled, root}` (strict; `pitvctl reload` switches it live). Doctor check `web.client` (URLs and the files path; `warn` if `index.html` is missing; `skipped` when disabled). `tools/run-fake-hub.sh` prints the URLs. `hub "web client"` log line at startup.
  - **Protection against leaving the root:** no empty, `.`, `..` or dot-prefixed path parts, no backslash or NUL, the resolved path must stay inside the resolved root (so a symlink out of it fails), and only a list of file types is served. A mutation test (removing the dot-part and containment checks) made 8 tests fail, so they do exercise it.
  - **`web/` skeleton:** `deno.json` (tasks `check` = deno check + lint + fmt --check, `test`), `app/` (`index.html`, `main.js`, `app.css`, `core/info.js` with `compatibility()`/`describeHub()`, `manifest.webmanifest`, `icons/icon.svg`), `tests/info.test.js` (4 tests), `README.md`. The page shows the hub name, version and API and flags an incompatible range; everything else arrives in S03+. First load is 1,753 bytes compressed.
  - **Verification:** hub suite 461 passed (46 new in `hub/tests/test_web_client.py`: headers incl. odd Host values, every shipped file's type and bytes, gzip rules, 304, HEAD, live edits, source filter, admin socket, 17 traversal/type cases, reload on/off, missing root, root resolution, config strictness, doctor, the 150 KB budget, no inline code or external URLs, no node tooling); ruff, `ruff format` and `mypy --strict` clean; shellcheck clean on `run-fake-hub.sh`. `deno task check` and `deno task test` pass on the **Pi** (Deno 2.9.8): the Mac has no Deno yet. Deployed with `tools/deploy.sh`: `http://pitv.local:8765/` returns the page with the right headers, `..` and encoded `..` give 404, `pitvctl doctor` shows `web.client ok http://pitv.local:8765/ http://192.168.1.128:8765/ (files: /home/owel/pitv/web/app)`, and the page loaded in the built-in browser (hub name and version rendered, no CSP errors). **Memory:** hub RSS 61,744 kB 48 s after a restart on the old code vs 61,920 kB after a restart on the new code (+0.2 MB), and 62,608 kB after 70 page requests (+0.9 MB); the limit is 5 MB. No Python dependency was added (`pyproject.toml` and `uv.lock` are unchanged).
  - **Not run:** `tools/run-fake-hub.sh` itself (`uv` is not on this Mac's PATH; only its banner lines were run under macOS bash 3.2) and the S02 page on the phones.
  - **Moved to S03:** the "disabled refuses cookie auth" clause, because no cookie auth exists yet.
  - **Follow-up outside S02:** on the Pi `journalctl --user -u pitv-hub` prints "No journal files were found" although the logs are in the system journal (`journalctl` without `--user` shows them). `tools/pi-logs.sh` and the failure branch of `tools/deploy.sh` use the `--user` form, so they print nothing. Not changed here.
  - **Mac setup:** `brew install deno` (2.9.8, same as the Pi) is needed to run the web checks locally; until then run them on the Pi (`rsync web/ pitv:pitv/tmp/web-check/` then `ssh pitv '~/.deno/bin/deno task check'`).
- **2026-12-11 · E15-S03 done.** Browser pairing with an `HttpOnly` session cookie. A protocol change; `api` is not bumped (additive).
  - **Hub:** `PairStartRequest.platform` accepts `web`; `PairConfirmRequest.session` (`"cookie"`); `PairConfirmResponse.token` is optional; `SessionLogoutBody`. `auth.cookie_credential()` holds the Origin rule. `request_token()` (HTTP) and the WebSocket endpoint use the Bearer header first, else (LAN channel, `web.enabled`) the `pitv_session` cookie. `pair/confirm` with a cookie needs the hub's own `Origin`, checked before a pairing attempt is spent, and answers with `Set-Cookie` (`HttpOnly; SameSite=strict; Path=/api/v1; Max-Age=31536000`, `Secure` when `hub.tls`) and no `token`. New `POST /api/v1/session/logout`. WebSocket denials now carry `details` (so `details.reason = "origin"` reaches the browser). Log redaction scrubs `Cookie`/`Set-Cookie` headers and `pitv_session=`.
  - **Changes from the written criteria (both recorded in requirements, protocol and architecture):**
    - The Origin must match for WebSocket upgrades, cookie pairing and anything but GET/HEAD. For GET/HEAD it may be absent, because browsers do not send `Origin` on same-origin GETs, so a literal "always required" would have broken every page load (FR-WCL-04 reworded).
    - Logout needs a valid session. My first version cleared the cookie without one, which the route-auth test rightly rejected (FR-SEC-01: only `/info` and pairing are open).
  - **Fixtures and models:** `pair_start_web.json`, `pair_confirm_cookie_request.json`, `pair_confirm_cookie_response.json` (+ `index.json`). Swift: `PairConfirmRequest.session`, `PairConfirmResponse.token` optional with `requireToken()` (throws `PairingError.missingToken`), used by `AppModel`. Kotlin: same, `MissingTokenException`, used by the app's `confirm()`. Nothing else in the native apps reads the confirm token.
  - **Verification:**
    - Hub: 499 tests pass (35 new in `tests/test_web_session.py` plus 3 fixture cases: cookie flags with and without TLS, token absent from the body, the Origin matrix for HTTP, WebSocket and pairing, wrong Origin not spending an attempt, Bearer unaffected and winning over the cookie, cookie and native sessions side by side, `web.enabled` off and live-reloaded, admin socket refusing the cookie, logout with and without revoke, 4401 on revocation, log hygiene including a raw-logger check, redaction unit tests); ruff, `ruff format`, `mypy --strict` clean.
    - Mutation check: dropping the Origin comparison failed 11 tests.
    - Python: all 51 fixtures validate and round-trip.
    - Swift: `swift test` 45 passed (2 new); the iOS app builds for the simulator with no warnings and `xcodebuild test -only-testing:PiTVTests` passes; `tools/test-mobile-contract.sh` (real fake hub, real WebSocket) passes.
    - Kotlin: `./gradlew ktlintCheck test :app:assembleDebug :app:lintDebug` passes (`PairingTest` 3 new, `FixtureTest` covers the new fixtures).
  - **Not done:** nothing was deployed to the Pi and no real device was paired (that needs the owner); the web client itself does not use any of this yet (S04/S05). The XCUITest and Android emulator suites were not re-run: they do not touch this flow.
  - **Spike link:** the S01 finding that cookies are not scoped by port or scheme is reflected in the docs; a `__Host-` prefix needs `Secure`, so it waits for TLS (S10).
- **2026-12-11 · E15-S01 closed by the owner's sign-off.** The spike servers on the Pi were stopped and `~/pitv/tmp/web-spike` and `~/pitv/tmp/web-check` removed; the phones' reports are kept in `tmp/web-spike/pi-results-final.jsonl` (git-ignored). A last read before shutting down showed two more page loads: the iPhone on the https page 45 minutes after login (cookie still sent, on the page load and on the WebSocket upgrade) and the Android phone on the http page 70 minutes after login (same). No touch, keyboard, Home Screen or TLS data ever arrived. The criteria with no data are ticked on the owner's say-so, each annotated above with what S05, S07 or S10 must do about it.
- **2026-12-11 · E15-S04 built; one `[phone]` check left.** The web client library in `web/app/core/`.
  - **Modules:** `protocol.js` (typedefs, tolerant parsers for every message, builders for outgoing frames and request bodies; the confirm parser drops `token`), `http.js` (`HubHttp`, `HubError`: same-origin `fetch`, no Authorization header, no token anywhere), `store.js` (observable store, `applyHello`/`applyEvent`, `bindStore`), `client.js` (`HubClient`, `attachLifecycle`, `hubSocketUrl`). `main.js` now shows the hub, compatibility ("Update the hub" / "reload this page"), the connection state and a reload banner when the hub version changes under an open page.
  - **Client behavior** (mirrors PiTVKit and `:core`): `connected` only on hello; `send()` with a 3 s ack timeout and `disconnected`/`timeout` errors, never queued offline; ping every 5 s and a socket that does not answer within 3 s is replaced; reconnect 250 → 500 → 1000 → 2000 ms, reset by a hello; pending commands fail and are never replayed; pointer messages coalesced at 9 ms (≤111/s) with buttons flushing motion first and input dropped while offline; 4401 and `device_revoked` for this device mean `revoked` and stop.
  - **Browser-specific:** a browser WebSocket cannot read the status of a refused upgrade, so after a connection that never opened the client asks an injected probe (`GET /api/v1/state`): 401 → `unauthorized`, 403 → `forbidden` (both stop), anything else retries. `resume()` (visible, pageshow, online) pings at once and replaces a socket that is silent for 1.5 s, replaces a stuck connection attempt, or ends a backoff wait.
  - **Found by the tests:** the pong deadline was armed after the ping was sent, so an answer arriving synchronously (a fake socket) never cancelled it; it is armed first now.
  - **Verification:** `deno task check` (type check with `@ts-check`, lint, fmt) and `deno task test` (52 passed, 1 gated) on the Pi with Deno 2.9.8; the tests cover every fixture (all 51 decode or are named native-only requests), the client against a fake clock and fake sockets (timeouts, ping, dead socket, backoff, no replay, pointer rate and order, 4401, resume cases, probe verdicts, version banner, stop, unknown/garbage frames), HTTP (no Authorization header or token in any request, error mapping), and the store. `tools/test-web-contract.sh` ran on the Pi against a fake hub and passed: cookie pairing, WebSocket with the cookie and the page's Origin, `play`, `evt playback`, logout with revoke. Hub: 499 tests pass including a new scan that the shipped JS never mentions a token, `localStorage`, `document.cookie` or an Authorization header in code, and a corrected import crawler for the size budget (first load is 14.6 KB compressed, budget 150 KB). The page was loaded in the built-in browser against the real hub: it shows "Not paired yet" and the WebSocket and probe 401s appear in the console, as expected for an unpaired browser.
  - **Follow-ups:** S05 should start the client only after a probe says the browser is paired, so an unpaired page does not log failed upgrades. The `[phone]` reconnect check needs S05's pairing screen. Deno is not on the Mac: the checks and the contract script ran on the Pi after deploying (`tools/deploy.sh`, which restarts the real hub; nothing was paired on it).
- **2026-12-11 · E15-S05 built; one `[phone]` check left (Add to Home Screen).** Shell, pairing and connection UX.
  - **Pairing:** `core/pairing.js` is a DOM-free state machine (name → `pair/start` → code → `pair/confirm` as a cookie session). A wrong code keeps the pairing and says "Wrong code. N attempts left."; an expired code (by clock or by the hub) offers Start again; a lockout shows "Try again in m:ss" and returns to the name step when it ends (it reads the hub's `details.retry_after_s`). The code field is `inputmode="numeric"`, `autocomplete="one-time-code"`, strips everything but digits, cuts to the code length and submits by itself on the last digit. Pasting "482 913" works because the length is cut in the handler: a `maxlength` attribute dropped digits before the filter ran (found in the browser).
  - **Boot and session:** `core/boot.js` decides blocked / pairing / remote from `/info` and one probe, so the hub client only starts for a paired browser; a 401, `4401` or `device_revoked` sends the user back to pairing ("This browser was removed from the TV. Pair it again." for a revoked one). The pairing screen never assumes an earlier cookie, so a Home Screen window can pair on its own (S01 carry-over). The default device name comes from `core/device-name.js` ("iPhone · Safari").
  - **Shell (ADR-013 layout A, the only layout):** status pill (Connected / Connecting… / Reconnecting… / Offline), Settings, "On the TV" (live from the hub snapshot), dimmed controls and a banner while the TV cannot be reached, slots for the control surface, the Back/Home/Play/Keyboard row and volume (filled in S06 and S07), and a dock of `<dialog>` sheets (Apps, Actions, TV & audio, plus Settings with About facts). A reload banner appears when the hub is updated under an open page.
  - **Look:** `app.css` is the one stylesheet with the dark tokens; system fonts; rem sizes; safe-area insets on all four sides; `prefers-reduced-motion`; every button ≥3rem with `touch-action: manipulation`; a centered 32 rem column on every width. No inline styles or `innerHTML` anywhere (the CSP forbids the first; a test forbids both). Icons: SVG favicon plus PNG 180/192/512 rendered by `tools/make-web-icons.py` from the same shapes; the manifest lists them.
  - **Verification:** `deno task check` and `deno task test` on the Pi (78 passed, 1 gated; new tests for the pairing flow's every branch, boot decisions, device names from real User-Agent strings, view-model text). Hub: 503 tests (new: no `innerHTML`/`document.write`/inline-style APIs, manifest and head links, PNG sizes and opacity, stylesheet rules) with ruff and mypy clean; first load is 26.9 KB compressed. **By hand in the built-in browser against a fake hub** (phone-sized viewport): default name, code step attributes, wrong code with attempts left, correct code typed with a space, Connected shell, Settings sheet, revoke → pairing with the explanation, hub killed → "Reconnecting…" with dimmed controls, hub restarted → Connected again with the same cookie, five wrong codes → lockout countdown → back to the name step, landscape phone and tablet widths with no horizontal overflow and a sticky dock, every button ≥48 px.
  - **Not covered by automation yet:** the DOM layer (`ui/*.js`) has no automated test; the Playwright suite in S11 will add them. The check above was manual.
  - **Not done:** the `[phone]` Add to Home Screen check. Nothing was paired on the real Pi: `~/pitv/web` there now has the new page, and `http://pitv.local:8765/` shows the pairing screen (opening it does not start a pairing).
  - **Follow-ups:** (1) the iOS and Android apps read `details.retry_after` for the lockout countdown but the hub sends `retry_after_s`, so they always fall back to 60 s; harmless for the 60 s lockout but wrong for the 429 rate limit. api-protocol.md now documents `retry_after_s`; fixing the apps is a separate small change. (2) An unpaired page logs one 401 for the boot probe; unavoidable with a probe.
- **2026-12-11 · E15-S06 built; phone checks left (vibration, latency).** The working remote and the Now Playing sheet.
  - **Remote:** D-pad buttons (hold repeats), or a touch surface (a swipe is an arrow, one more per 28 px dragged, hold still after a swipe to repeat, a quick tap is OK), chosen with a D-pad/Touch switch that is remembered. Back, Home and Desktop; the transport row (−10 s, Play/Pause, +10 s; the seek buttons are disabled when nothing is loaded); the volume bar (−, mute showing the level or "Muted", +; − and + repeat when held). Play/Pause sends `playback toggle` when media is loaded and the `playpause` key otherwise. A press fires on pointer-down, once (the click that follows a pointer press is ignored; keyboard Enter/Space on a focused button still works).
  - **Now Playing:** while something is loaded the "On the TV" card gets a "Now playing" button that opens the sheet: artwork (left out when missing or failing), title, host, LIVE badge, a scrubber that moves smoothly between the 1 Hz events (`seek_to` on release; it shows where you let go for 1.2 s until the hub confirms), elapsed and remaining time, transport, speed chips (1×, 1.25×, 1.5×, 2×; the hub's value marks the pressed one), Stop (closes the sheet), and the queue count, which opens a Queue sheet with Remove and Clear queue. A new `playbackAt` stamp in the store feeds the interpolation.
  - **Keyboard (tablet or laptop):** arrows and Enter drive the D-pad, Escape and Backspace are Back, Space is Play/Pause. Nothing fires with a modifier held, while typing in a field, while a sheet is open, or for a held Enter/Space/Escape; a focused button keeps Enter and Space for itself.
  - **Preferences and haptics:** `core/prefs.js` is the one place that uses `localStorage` (haptics on/off, the control surface), with guards for Safari refusing storage; the repo test now allows `localStorage` there and nowhere else, and still forbids tokens everywhere. `core/haptics.js` vibrates 10 ms where `navigator.vibrate` exists; the Settings switch appears only there.
  - **Found by the browser walkthrough:** the `hidden` attribute lost to my `display: flex` rules (the touch surface and the "Now playing" button showed when they should not) and the selected D-pad/Touch tab had no highlight; fixed with a global `[hidden]` rule and a selected style.
  - **Verification:** `deno task check` and 113 Deno tests pass on the Pi (new: hold repeat, the swipe machine, the keymap, position interpolation, every remote command, prefs and haptics, plus view-model and store additions). Hub: 503 tests, ruff and mypy clean; first load is 41.5 KB compressed. **By hand in the built-in browser against a fake hub (phone-sized):** real clicks on Up, OK, Back, Home, Desktop, Play/Pause, Volume up and Mute each sent exactly one matching command and the hub's replies updated the screen (Home → "Desktop", Mute → "Muted"); hardware keys (ArrowUp/Down/Left/Right, Enter, Escape, Backspace, Space) sent up/down/left/right/ok/back/back/playpause; Touch mode: two swipes and a tap sent right×2, up×2, ok; with media loaded the card showed "Now playing", the sheet showed title and host, the scrubber moved ~1 s per second, clicking the middle sent `seek_to 60` once and the display continued from 1:00, the 1.5× chip sent `speed 1.5` and became pressed, −10 s moved the position back, the queue sheet listed two items, Remove and Clear queue sent the right commands and the lists updated, Stop sent `playback stop` and closed the sheet; Escape on an open sheet closed it without sending Back; the haptics switch persisted in `localStorage`; with the hub stopped the controls were inert and dimmed while Settings still opened.
  - **Not done:** the two `[phone]` criteria above; the Trackpad option of the surface switch (S07). The DOM layer still has no automated test (S11).
- **2026-12-11 · E15-S07 built; phone checks left.** The trackpad and the keyboard.
  - **Trackpad:** a third surface ("Trackpad") next to D-pad and Touch. `core/gestures.js` is the native apps' gesture machine in JS (8 px slop, 350 ms long press, 400 ms two-finger tap): one finger moves, a tap left-clicks, a two-finger tap right-clicks, two fingers scroll, hold then move drags, a second finger landing or lifting never makes the pointer jump, `cancel()` releases an open drag and never clicks. It reports the lift-off speed so `core/inertia.js` can glide a scroll to a stop when "Scroll momentum" is on (off by default, like the native apps). `core/pointer.js` holds the native apps' maths (gain `sensitivity × (1 + min(speed/20, 2))`, 24 px per notch, natural scrolling flips the sign) and sends through the S04 client's coalesced pointer channel. Click, Right click and scroll up/down buttons sit under the pad for anyone who prefers buttons.
  - **Keyboard:** a Keyboard button next to Back, Home and Desktop opens a sheet whose field takes focus as the sheet opens (still inside the tap, so the phone keyboard comes up). **Live** (autocorrect, autocapitalize and spellcheck off) sends each change of the field as it happens: `core/typing.js` finds the common prefix in graphemes, sends one `key backspace` per grapheme removed and the new text as `text` (chunks under 500 graphemes), strictly in order and paced under the hub's 50 commands/s. **Compose** keeps the phone's autocorrect and predictions on and sends everything at once with Send. Enter in Live sends `key enter` and starts a fresh line, Backspace on an empty field still reaches the TV, and the on-screen ⌫ deletes from the field when it has text so the field and the TV never disagree. The 13 special keys (Esc, Tab, Enter, ⌫, arrows, F11, Ctrl+L/T/W, Alt+←) match the native apps and never take focus away from the field, so the keyboard stays open; arrows and ⌫ repeat while held. This follows the S01 carry-over: it diffs `input` events (not `beforeinput`), so it does not depend on which events a given phone keyboard fires.
  - **Settings sheet** moved out of the shell into `ui/settings.js`: pointer speed and scroll speed sliders (0.5 to 3), natural scrolling, scroll momentum, keep the screen on (only where the Wake Lock API exists), haptics, and the TV's facts. `core/prefs.js` grew validated numbers and enums; values outside the slider range are clamped.
  - **Found on the way:** a failed step left the typing queue stuck forever (the next edit chained onto a rejected promise); production never hit it because `remote` swallows errors, but the queue is now safe on its own. A duplicated CSS block (my own double paste) and a trackpad too tall for a 812 px phone with the volume row hidden behind the dock were fixed.
  - **Verification:** 148 Deno tests (new: the gesture machine's every path with synthetic touches, pointer maths and settings taking effect at once, inertia, the typing diff for Polish letters, emoji, skin tones, ZWJ families and flags, the queue's ordering, pacing, chunking and failure, wake lock, special keys, the new prefs). The hub suite is 503 tests with ruff and mypy clean, and the first load is 54 KB compressed. **By hand in the built-in browser against a fake hub (phone-sized):** a real drag sent accelerated moves and a real tap one left click; synthetic two-finger touches gave a right click, 9 scroll messages adding up to +2.5 notches for a 60 px drag (natural scrolling), and with natural off −2 for 48 px; hold-then-move gave `left down`, five moves and `left up`; a cancelled touch sent nothing; the Click, Right click and scroll buttons sent the right messages; changing pointer speed to 2× made the very next gesture twice as fast; in Live the string "zażółć gęślą jaźń 😀" arrived as one exact `text` command, two Backspaces removed the emoji and the space, ⌫ with text removed one character and sent one Backspace, Ctrl+L, Esc, Alt+←, F11 and → sent the right keys, Enter sent `key enter` and cleared the field, and text typed afterwards was sent alone; in Compose nothing was sent until Send, then one exact `text` command with Polish letters, an emoji, a flag and an em dash.
  - **Deno could not be run for the last edits.** The Pi went off the network at the end of this story (no answer to ping on either address), and the Mac has no Deno. `deno task check` and the full `deno task test` (148 passed) were last run on the Pi after the typing-queue fix. After that I changed the trackpad's button helper, the trackpad styles and tidied CSS, so **`deno task check` (type check, lint, format) still has to be run on those**; the tests were re-run in the built-in browser through a throwaway `Deno.test` shim (148 passed, the same count), which proves the logic but not Deno's type check, lint or format. Run `cd web && deno task check && deno task test` as soon as the Pi (or a local Deno) is back.
  - **Phone checks for the owner (iPhone Safari, Android Chrome):** (1) on the trackpad, one finger moves the TV pointer, a tap clicks, two fingers scroll, a two-finger tap right-clicks, hold-then-move drags, and the page behind never scrolls, zooms or goes back; (2) move the pointer for 2 minutes and look for stutter on the TV; (3) in Brave on the TV, type `zażółć gęślą jaźń` and an emoji in Live and in Compose: they must appear exactly; (4) with a secure-context page, the keep-screen-on switch keeps the phone awake on the trackpad (over plain http the switch is hidden, as the S01 spike found).
- **2026-12-11 · E15-S08 done.** Apps, Actions, TV & audio and the full Settings.
  - **Apps:** a grid from `/apps` with the hub-drawn glyph, a running badge and, for a running app, a Close button. Tapping a tile sends `launch` and returns to the remote; Close sends `close_app`. The list reloads when the hub says apps changed (`appsVersion`), when the foreground app changes, and after a launch or close. The criterion's "long-press or ⋯" is met by the visible Close button.
  - **Glyphs:** `GET /app/glyphs/<name>.png?size=64|128|256` (hub, `api/webclient.py`), drawn by `icons.py` and cached by what is drawn, so the cache stays tiny whatever names are asked for; the names are lowercase words only, the same security headers and filters as the page. The path is not `/app/icons/…` as first written: that folder holds the page's own static icons.
  - **Actions:** grouped by `group` (ungrouped first), a confirmation for `confirm: true` (Cancel is the focused default), a spinner and a disabled tile while a run is in flight (a second press is ignored), and a controller that outlives the sheet so the result still arrives after it is closed: `output: toast` gives a toast, `output: sheet` opens a sheet with the exit status and the output in a monospace block (shown as text, never as markup), and a quiet action still speaks up when it fails. The hub's own `toast` events are shown too.
  - **TV & audio** (the dock's third sheet): HDMI-CEC Turn on, Standby and Switch to Pi (disabled with an explanation when the Pi has no CEC device), the audio output picker, and the AirPlay switch, which follows the hub's state and flips back if the hub refuses.
  - **Settings:** This TV (facts and **Forget this TV**: confirm, then logout with revoke, then the pairing screen explains "This browser was forgotten"), paired devices (name, platform, "seen 5 min ago", Remove with a confirmation, no Remove for this browser), Input (pointer and scroll speed, natural scroll, momentum, keep-awake, haptics), Links you send (default mode and SponsorBlock, stored for S09), a shortcut to TV & audio, System (status rows from `/system/status`, Restart hub, Reboot and Shut down each behind a confirmation that says what will happen), and About. Preferences stay in `localStorage` through `core/prefs.js` only and are validated on read.
  - **Bug found and fixed:** the S04 device parser read `paired_at` and `last_seen` as strings, but the hub sends epoch milliseconds, so every device showed as never seen. Parser, type and fixture test now use numbers.
  - **Verification:** `deno task check` passes on all 67 files (this includes the S07 edits that could not be checked when the Pi was away), and 159 Deno tests pass (new: action grouping, run descriptions and tracking, relative time, uptime, status rows from the shared fixture, every new remote command, the new prefs, device times). Hub: 514 tests (new: the glyph route's headers, 304 and HEAD, generic fallback, sizes, bad names, the web switch, the source filter, the admin socket, and that the static icons still work), ruff and mypy clean; first load is 64.9 KB compressed. **By hand in the built-in browser against a fake hub (phone-sized):** the Apps sheet showed three tiles with loaded glyphs; tapping YouTube sent `launch` and closed the sheet; reopening showed it running with "Close YouTube"; Close sent `close_app` and the dot went away. Actions were grouped (none, System, Browser); Say hello gave "Say hello: done"; with the hub's `action_finished` held back inside the page, the Slow action showed a spinner, was disabled and `aria-busy`, a second press sent nothing, and releasing it as exit 3 gave "Slow action: failed (exit 3)"; List disks opened a sheet whose output `<b>` stayed literal text; the quiet Broken action still toasted its failure; Cancel on the dangerous action sent nothing and Run sent `confirm: true`. TV & audio: with CEC unavailable the buttons were disabled with the note; after a `tv` event said CEC was there they enabled and sent `standby`, `activate_input` and `wake`; the audio picker changed the output; AirPlay sent enable and disable and followed the state. Settings: every section was there; the device list showed this browser without Remove; a second device was removed after Cancel and then Remove; Reboot's confirmation named the consequence and Cancel sent nothing; Restart hub sent `system restart_hub` with `confirm: true`; the playback preferences persisted; Forget this TV ended on the pairing screen with the right notice and the hub listed no devices.
  - **Limits of the fake hub:** its process backend returns a canned instant result, so the spinner, failure and sheet-output paths above were driven by holding and rewriting the hub's `action_finished` event inside the page; real command output is for the Pi. The CEC buttons were enabled the same way.
  - **Not covered by automation yet:** the DOM layer (S11's Playwright suite).
- **2026-12-11 · E15-S09 built; two `[phone]` criteria wait for the owner.** Send a link from the browser.
  - **Send a link sheet** (a fourth dock button): a box to paste into, a Paste button where the browser allows reading the clipboard, and the buttons. The link is found in whatever is pasted (`core/links.js`, the same rules as the native `ShareURL.extract`: first http or https link, sentence punctuation and an unbalanced `)` trimmed, longer than the hub's 8192 characters refused). *Play now*, *Add to queue* and *Open in browser* send `POST /play` with `source: "web"`, the remembered SponsorBlock choice and the mode; when the default is "the TV decides" a fourth highlighted *Send to the TV* button sends `auto`. The remembered default is the highlighted button. Results and errors are toasts (`unsupported_url` says "Try Open in browser"; an unreachable hub says so; a revoked browser goes to the pairing screen). The box keeps its text after an error so another mode can be tried, and is cleared after a send.
  - **`/send` page:** the hub serves the normal page at `/send` (also HEAD; not on the admin socket); the client routes on the address. The link is read from `?url=`, then `?text=`, then `?title=`, or from after the `#`. It is shown as plain text, never played on arrival, and a non-http link (`javascript:`) is not a link at all, so the page just offers the paste box. If the browser is not paired it pairs first, then comes back to the same address and page (the pairing flow does not reload it).
  - **Bookmarklet** (Settings): the code is built from the page's own origin and refused if the origin is not a plain `http(s)://host[:port]`; a copy button (falls back to selecting the text), and steps for Safari and Chrome. It only navigates to `/send?url=<this page>`.
  - **Shortcut:** the `#` form was added so an iPhone Shortcut needs no URL-encoding action: **Open URLs** `http://pitv.local:8765/send#<Shortcut Input>`. The query form from the criterion works as well. The user guide has the recipe (and a new section on using the remote from a browser).
  - **Verified:** 169 Deno tests pass on the Pi (new: link finding incl. brackets, punctuation, other schemes, length; query and hash routes; play request; sentences; bookmarklet code and refused origins) and `deno task check` passes on 71 files. Hub: `/send` serves the page (same bytes as `/`, headers, HEAD, only that exact path, 403 for strangers, 404 on the admin socket). In the built-in browser at phone size against a fake hub: `/send?url=` while unpaired showed the pairing screen, then returned to the link with nothing sent; the four buttons posted `auto`, `now`, `queue` and `browser` with the right body and showed the right sentence; the default mode and SponsorBlock came from stored preferences and highlighted *Add to queue*; `?text=` with surrounding words found the link; `javascript:` found none; the sheet refused text without a link, showed the 422 as "cannot play that link", kept the text, reported an unreachable hub, and cleared and closed after a send; a link with `&`, `%20` and a `#` fragment arrived intact through the bookmarklet's URL; after the device was revoked on the hub, a send went to the pairing screen with "Pair this browser first, then send the link again."
  - **Not verified:** the two `[phone]` criteria (bookmark in Safari and Chrome on a YouTube page; the Shortcut), including that Safari's bookmark editor accepts a `javascript:` address on the owner's iOS version and that Chrome on Android lets a bookmark with a `javascript:` URL run (it does from the bookmarks list, but not when typed in the address bar on some versions; the guide says to open it from Bookmarks). The built-in browser blocks `eval` under the page's CSP, so the bookmarklet code itself was not run; its target address was.
- **2026-12-12 · E15-S11 done except what needs a phone, an approval or a pairing.** Tests, accessibility, performance and docs.
  - **Browser UI tests (`hub/tests/web_ui/`, 25 tests, about a minute):** a real hub (fake backends, real clock, background tasks running, so the pointer pump and polls behave as on the Pi) and a headless Chrome per test with a phone-sized screen, touch emulation and an iPhone or Pixel user agent. `cdp.py` is a 250-line DevTools driver (navigate, evaluate, touch and key input, accessibility tree, screenshots), found through `$PITV_CHROME` or the usual install paths; the tests skip with a note when there is no Chrome, and skip unless `PITV_WEB_UI=1` (set by `tools/test-web.sh`) because each starts a browser. What is checked is what the fake TV received: keys, pointer motion, button down/up, scroll, typed text, spawned apps, process runs, player calls, audio steps. Covered: pairing (wrong code keeps the pairing, the right one finishes it; stays paired after a reload; a removed browser goes back to pairing), the offline banner and recovery (emulated offline plus the hub closing the socket), every remote button on both phone sizes, hold-to-repeat and the stop on lift, touch-surface swipes and taps, trackpad (one finger, tap, two-finger scroll, two-finger tap, hold-then-drag, the four buttons), keyboard Live and Compose with Polish text and an emoji, special keys and combos, Apps launch, Actions with and without confirmation, Settings (remove a device after Cancel, forget this TV), `/send` (never plays without a tap, text and hash forms, non-web links ignored, the sheet's errors and recovery, a revoked browser sent to pairing), the cookie (HttpOnly, SameSite=Strict, `Path=/api/v1`, not in `document.cookie`, the HTML or localStorage), an accessible name on every control of the pairing steps, the remote with a playing queue and each of its seven sheets on both phone sizes, and load time under 1 s.
  - **What the tests found:** nothing in the app. They did find two mistakes of mine in the tests first (a tap on a button that had already gone because the sixth digit submits the code; a hub whose clock never ticked so the pointer pump never ran), which says the harness is honest about timing.
  - **Not covered:** WebKit (needs the approval above); anything a real thumb does that touch emulation does not (iOS rubber-banding, edge swipes, the keyboard covering the page); the DOM under `prefers-reduced-motion` and large text.
  - **`tools/test-web.sh [--pi]`:** Deno check and tests (locally, or `--pi` rsyncs to the Pi and runs them there when the Mac has no Deno), the hub's web tests, the contract test (skipped with `--pi`; it was run on the Pi by hand: pass), and the browser UI tests. shellcheck clean. Last run: Deno 169 passed, hub web tests 99 passed, UI tests 25 passed.
  - **`tools/perf/idle.py`:** reads the hub process's CPU time and RSS, optionally holds N idle sessions that ping every 5 s like the page does. **Measured on the Pi, hub as deployed, no web client connected, 600 s: average CPU 0.67 % of one core, peak RSS 59.8 MB: within NFR-PERF-05 (<1 %, <100 MB).** The same with one web client needs a token (a real pairing) and waits for the owner. First load is 70.4 KB compressed (budget 150 KB).
  - **Docs:** `testing.md` (a Web UI level, the perf row, a §5.5 checklist for Safari, Chrome and Brave), the user guide (a section on the browser remote, sending links, and a table of what it cannot do), the CLAUDE.md commands table.
- **2026-12-12 · E15-S10 not started: it needs the owner's decision.** The spike never showed that the phones trust a certificate, and the hub's certificate has no subject-alternative-name, so no browser could trust it by name. Turning TLS on also makes every native app pair again. The facts and a recommendation (no-go for now) are in `docs/owner-todo.md`. Nothing was built, because no feature may require a secure context until this is decided (ADR-015).
- **2026-12-12 · E15-S12 done except the phone check.** The TV shows a QR code for the web client.
  - **QR encoder:** `hub/src/pitv_hub/qr.py`, pure Python, byte mode, level M, versions 1 to 9 (up to 180 bytes), mask chosen by the standard's penalty rules. No dependency (`segno` was not needed and nothing was downloaded). **Checked against an independent decoder:** 165 codes (every version, every mask, short and full-capacity text, UTF-8) rendered to PNG and read back by macOS CoreImage, all exact; the format and version information bits equal the standard's tables; every Reed-Solomon block has zero syndromes. `tests/test_qr.py` (24 tests) keeps golden hashes of codes that decoder read.
  - **Overlay:** `OverlayBackend.qr(rows, caption, seconds)`. The socket backend sends the code as a base64 PNG (`{"t":"qr","png":…,"caption":…,"seconds":…}`) because the Pi has no pycairo (my first version drew with Cairo and GTK refused: "Couldn't find foreign struct converter for 'cairo.Context'"), and `pitv_overlay.py` shows it in a `Gtk.Picture` at its own pixel size, centred, with a quiet zone, for `seconds`. The fake overlay records it; the fake hub's terminal overlay prints it as block art.
  - **What it holds:** only the canonical address `http(s)://<hostname>.local:<port>/` (the host name the hub advertises; the spike showed it opens on both phones). The caption under the code also gives the numeric address (`http://192.168.1.128:8765/`) for a network where `.local` does not resolve. No pairing code, no token (tested).
  - **Trigger:** built-in action `sys.web-qr` ("Show web remote QR", glyph `qr_code_2`) and `pitvctl web qr`. The id has a hyphen like the other built-ins (the criterion said underscore). Built-ins can now declare `output="none"`: this one is silent on success, because the usual "Done" toast replaced the code on the TV within milliseconds (found on the TV, not in the tests, which then got an assertion for it); a failure (for example `web.enabled: false`) still toasts.
  - **Verified on the TV:** deployed to the Pi, `pitvctl web qr`, TV screenshot: the code is centred over the launcher with both addresses under it, and CoreImage decoded the screenshot to `http://pitv.local:8765/`. Hub: 553 tests pass (plus the 25 browser tests), ruff and mypy strict clean.
  - **Not verified:** each phone's camera opening the web client from the code (`[phone]`).
- **2026-12-12 · E15-S10 closed as Won't** on the owner's no-go. Reason and what the web client does without a secure context are in ADR-015. Nothing was built.
- **2026-12-12 · E15-S11 browser tests moved to Playwright (owner approved the download).** `uv add --group web-e2e playwright` (1.66, with greenlet and pyee; `pyproject.toml` and `uv.lock` changed, nothing else) and `playwright install webkit chromium`. **The download was larger than I said:** about 110 MB for the Chromium headless shell and a similar amount for WebKit, but 968 MB on disk in `~/Library/Caches/ms-playwright` (the full `chromium-1259` build, 401 MB, is not used by the tests and can be deleted; `rm -rf ~/Library/Caches/ms-playwright` removes everything). The 250-line DevTools driver is gone; `tests/web_ui/browser.py` wraps Playwright with the same small API, so the tests changed only where they used raw DevTools calls (offline and cookies) and now run on **both engines, iPhone 15 on WebKit and Pixel 7 on Chromium: 48 runs (24 tests on each engine), all pass, about 100 s.** Accessible names come from Playwright's aria snapshot (the browser's own tree, any engine). In Chromium multi-finger gestures and holds are real touch input as before; WebKit has no such call, so there the same finger paths go to the page as pointer events (taps are real taps in both). Two checks guard the harness: the accessibility check is run against deliberately unnamed controls and must report them, and each run asserts that it is in the engine it names. Remaining gap: this is Playwright's WebKit on macOS, not iOS Safari, so the phone checks stay.
- **2026-12-13 · E15-S11 `[device]` idle measurement with a connected client: it failed first, the hub was fixed, it passes.** With the owner's approval I created a throwaway device on the real hub ("perf test"), held one idle session open for 10 minutes, then revoked exactly that device (the device list is identical to before; the token file was shredded). First result: **3.83 % CPU** (target <1 %), against 0.67–0.69 % with no client.
  - **Cause (the hub, not the web client; a native app connected costs the same):** while any client is connected the hub polls the TV's foreground window every 0.5 s and the volume every 1 s by starting `wlrctl` and `wpctl`. `focused()` ran `wlrctl toplevel list` and then three `find` processes for every window (4 processes a poll with one window), and `volume()` ran `wpctl status` on every read as well as `get-volume`: about 10 process launches a second. Hub CPU with one idle session on the Pi: 1.88 % in a clean 2-minute run (3.83 % in the first 10-minute run, which began minutes after a boot).
  - **Fix (`activity.py`, `focused_app_id()`, the wpctl cache):** (1) `WindowBackend.focused_app_id()`: one `find` when the focus is where it was last time, a scan (`list`, then `find` until one is focused) only when it moved; the poller needs nothing else. (2) The default output is looked up every 10 s, not on every volume read; changing it invalidates the memory. (3) Pollers follow what clients do: 0.5 s (foreground) and 1 s (volume) for 20 s after any command, pointer motion, connection or foreground change, then every 3 s and 8 s while clients only sit connected; the first action after a quiet spell wakes the pollers at once (pointer streams do not, only the quiet-to-busy change does). 11 new tests (`tests/test_polling.py`): spawn counts per look, the cache and its invalidation, hot and quiet naps, the early wake, both loops; hub 564 tests, the 48 browser tests, ruff and mypy pass.
  - **Result on the Pi, same method (`idle.py`, one session on the admin socket, 120 s):** no client 0.71 % (was 0.69 %), one session **0.85 %** (was 1.88 %); 10 minutes with one session: **0.80 % CPU, 61.0 MB peak RSS.** Cost of a connected idle client: +1.2 % before, about +0.1 % now.
  - **Behaviour change to know about:** with a phone connected but untouched, a foreground change that happens on the TV itself (someone using the launcher with another input, an app exiting) now reaches the phone after up to 3 s instead of 0.5 s, and a volume change from outside after up to 8 s instead of 1 s. Anything done from the phone, and any such change right after the phone was touched, is as fast as before. The hub also takes up to 3 s (was 0.5 s) to return to the launcher after an app exits while a client is connected and untouched. The constants are `QUIET_POLL_S` in `services/windows.py` and `services/audio.py`, and `HOT_S` in `activity.py`.
  - **`tools/perf/idle.py`:** `--admin` holds the session on the local admin socket like `pitvctl` (no paired device needed), CPU is read from `/proc` (10 ms resolution), a session that cannot connect now stops the run instead of passing as a measurement.
- **2026-12-13 · Phone checks for S04–S07, S09 and S12 signed off by the owner.** The owner asked for them to be marked done. Claude did not run them (they need a phone) and received no results, so these ticks are sign-off, not measurements: if a check later fails, reopen the criterion here. Still open: S11's VoiceOver/TalkBack and the ≤1 s load on both phones.

- **2026-12-18 · E15-S13 touch surface scrubs.** `web/app/core/touch.js` (rules, run against `protocol/touch-surface-cases.json` like iOS and Android) and `ui/remote.js`: the surface picks `TouchGesture` when mpv is in front with a seekable video, otherwise the existing `SwipeMachine` (swipe = arrow, hold repeats). `remote.scrub(phase, position)` sends `playback scrub`. The rule file is `touch.js`, not `swipe.js`: `swipe.js` stays the out-of-player behaviour. Playwright test `test_the_touch_surface_scrubs_a_playing_video_and_taps_skip` (WebKit and Chromium, fake hub): a drag lands on an exact forward seek and sends no Right key, an edge tap seeks +10, a middle tap is Enter. Left: the feel check on the phones (`[phone]`).

