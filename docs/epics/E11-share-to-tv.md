# E11 — Share to TV

**Milestone:** M2 · **Depends on:** E09-S04 (hub client), E09-S07 (shared secure store), E04-S05 (play endpoint) · **Status:** Awaiting verification (iOS code done; Android and all `[phone]` checks pending)
**Requirements:** FR-SHARE-01…04, FR-PLAY-09, NFR-REL-02

## Goal

"Send to Pi TV" appears in the system share sheet on both platforms. One or two taps from Brave (or any app) plays the video on the TV, without leaving the source app.

## Stories

### E11-S01 — Spike: iOS share extension constraints

Platform status: iOS ☐

Acceptance criteria:

- [ ] The minimal `PiTVShare` extension target, linked against `PiTVKit`, reads the token from the shared Keychain access group that the main app wrote. `[phone]`
- [ ] Local network access from the extension is verified: does it trigger its own Local Network prompt, does it need its own `NSLocalNetworkUsageDescription`/`NSBonjourServices`, and can it reach `http://pitv.local:8765` and a raw IP? `[phone]`
- [ ] Recorded what Brave, Safari, Chrome and the YouTube app hand to the extension (URL item vs plain text vs both). `[phone]`
- [ ] Findings appended to ADR-006.

### E11-S02 — iOS Share Extension

Platform status: iOS ☐

Acceptance criteria:

- [ ] `PiTVShare` reuses `PiTVKit` (secure store, HTTP client, URL extraction); there is no duplicated networking code. Activation rules accept web URLs and plain text (max 1 item). The extension extracts the first http(s) URL. `[phone]`
- [ ] SwiftUI sheet:
  - hub name (picker if several are paired; default last used)
  - three buttons: Play now / Add to queue / Open in browser
  - "Always use this" toggle, which enables one-tap mode next time
  - `[phone]`
- [ ] POSTs `/api/v1/play` with Bearer token and `source: "share-ios"`. Shows ✓ and auto-dismisses ≤1 s after a 202. The source app (e.g. Brave) stays in front (FR-SHARE-02). `[phone]`
- [ ] Error handling: unreachable hub → one mDNS re-resolve, then retries up to 10 s, then a clear error with Retry. 401 → "Re-pair in the app". `[phone]`
- [ ] Works from Brave, Safari, Chrome and the YouTube app (manual checklist `testing.md` §5.3). `[phone]`

### E11-S03 — Android share target

Platform status: Android ☐

Acceptance criteria:

- [ ] `ShareActivity` (Kotlin + Compose, translucent dialog theme) reuses `:core` (secure store, HTTP client, URL extraction) and is registered for `ACTION_SEND` with `text/plain`. Label "Send to Pi TV", app icon. `[phone]`
- [ ] Same UI choices and flow as iOS (hub picker, three modes, remembered default with one-tap mode). Reads the token from the shared secure store and posts with `source: "share-android"`. `[phone]`
- [ ] Shows a toast on success and finishes immediately. The source app stays visible. Same retry/error behavior as iOS. `[phone]`
- [ ] Works from Brave, Chrome and the YouTube app. `[phone]`

### E11-S04 — Could: Android sharing shortcut

Platform status: Android ☐

Acceptance criteria:

- [ ] Publishes a sharing shortcut so "Pi TV" appears in the share sheet's direct-share row for the last used hub. `[phone]`

## Implementation notes

_(append here)_

- **2026-12-08 · E11-S02 iOS (code, unverified on a phone).** `PiTVKit/Share/ShareService.swift` (`ShareURL.extract`, `ShareService.send` with 10 s retry budget, one mDNS re-resolve hook, 401 -> re-pair, hub rejection without retry) with 7 tests, and the `PiTVShare` SwiftUI sheet (hub name/picker, Play now / Add to queue / Open in browser, "Always use this" one-tap mode, auto-dismiss 0.7 s after success). The extension Info.plist has its own `NSLocalNetworkUsageDescription`/`NSBonjourServices`, the App Group and the Keychain group. Builds with zero warnings; `swift test` 34 tests pass.
  - Every acceptance criterion in this epic is `[phone]`, so none is ticked. Owner steps: set `ios/Config/Signing.xcconfig`, install on the iPhone, share from Brave/Safari/Chrome/YouTube (`testing.md` §5.3), and record in ADR-006 what each app hands over (S01 spike) and whether the extension triggers its own Local Network prompt.
  - Not started: Android `ShareActivity` and sharing shortcut (needs the Android toolchain).

- **2026-12-08 · E11-S03 Android (code, unverified on a phone).** `:core` `ShareUrl`/`ShareService` (same retry policy as iOS: network errors retried for 10 s with one re-resolve hook, 401 -> re-pair, rejection not retried; 6 JVM tests) and `ShareActivity` in `:app` (translucent dialog theme, `ACTION_SEND text/plain`, label "Send to Pi TV", Play now / Add to queue / Open in browser, toast and finish on success, `source: "share-android"`). Builds. Not done: hub picker for several hubs, remembered default/one-tap mode, mDNS re-resolve wiring, sharing shortcut (S04). All `[phone]` boxes stay unticked.

- **2026-12-08 · Android one-tap share.** `ShareActivity` has "Always use this" (stored in `SecureStore.shareMode`); next share sends immediately with that mode. Settings has "Ask every time when sharing" to reset. Haptic click on remote keys (`SecureStore.haptics`, default on; no toggle UI yet). Builds, ktlint/lint clean; unverified on a phone. Hub picker for several hubs is still not implemented (the app stores one hub).

- **2026-12-08 · E11-S04 (code).** `res/xml/shortcuts.xml` declares a share target for `ShareActivity`; `SecureStore.saveHub` pushes a long-lived dynamic sharing shortcut (category `tv.pitv.app.category.SEND_TO_HUB`) for the last paired hub so it can appear in the direct-share row. Builds, ktlint clean. Unverified: whether the row shows it on a real device and whether tapping it needs extra extras for the activity. Box stays open (`[phone]`).

- **2026-12-08 · Android hub picker.** `SecureStore` now keeps every paired hub (most recently used first); the share dialog shows hub chips when more than one is paired and remembers the last used. The main app still shows one hub at a time (the last paired). Builds, ktlint/lint clean; unverified on a phone.
