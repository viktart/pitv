# E11 — Share to TV

**Milestone:** M2 · **Depends on:** E09-S04 (hub client), E09-S07 (shared secure store), E04-S05 (play endpoint) · **Status:** Todo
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
