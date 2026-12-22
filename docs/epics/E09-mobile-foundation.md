# E09 — Mobile app foundation (native iOS + Android)

**Milestone:** M2 · **Depends on:** E02 (API), E03-S05 (fake hub) · **Status:** In progress (iOS PiTVKit protocol layer only)
**Requirements:** FR-APP-01…05, FR-SEC-03, NFR-COMP-02, NFR-REL-02, NFR-MAINT-01, NFR-MAINT-03

## Goal

Two native apps: **iOS in Swift/SwiftUI** and **Android in Kotlin/Jetpack Compose**. They share behavior and the protocol, not code (ADR-006). Each platform has:

- a **core layer**: protocol models, hub client, discovery, secure store. The share target reuses it (E11).
- the app shell, discovery and pairing UI, and robust connection handling.

## Platform tracking

Mobile stories (E09–E11) are tracked per platform. Unmarked acceptance criteria apply to **both** platforms; criteria marked **[iOS]** or **[Android]** apply to one. Under each story heading, keep a status line like `Platform status: iOS ☐ · Android ☐`, and tick each platform separately.

Build the **lead platform** (OQ-01, default iOS) through E09–E11 first (milestone M2a), then the second platform (M2b).

## Stories

### E09-S01 — iOS project scaffold

Platform status: iOS ☑

Acceptance criteria:

- [x] **[iOS]** `ios/project.yml` (XcodeGen) generates `PiTV.xcodeproj` with:
  - the `PiTV` app target (iOS 17.0)
  - the `PiTVShare` Share Extension target (body comes in E11)
  - a local Swift package `ios/PiTVKit`, used by both targets

  The generated `.xcodeproj` is git-ignored. `make ios-project` (or `xcodegen generate`) recreates it. `[fake]`
- [x] **[iOS]** `PiTVKit` declares platforms iOS 17 and macOS 14, so `swift test` runs on the Mac without a simulator. `[fake]`
- [x] **[iOS]** Bundle id prefix and development team come from `ios/Config/Signing.xcconfig`. That file is git-ignored and created from `Signing.example.xcconfig`. App and extension share one App Group and one Keychain access group via entitlements. `[fake]`
- [x] **[iOS]** SwiftUI app with the Observation framework (`@Observable`). Dark theme tokens (colors, spacing, typography) in one file. SwiftLint config added. `[fake]`
- [x] **[iOS]** Builds with zero warnings. `swift test` in `PiTVKit` and `xcodebuild test` on an available simulator (pick one from `xcrun simctl list devices available`) both pass. `[fake]`

### E09-S02 — Android project scaffold

Platform status: Android ☐

Acceptance criteria:

- [ ] **[Android]** `android/` is a Gradle (Kotlin DSL) project with a version catalog and two modules:
  - `:core`: Android library. Code that doesn't need Android stays in plain Kotlin, tested with JVM unit tests.
  - `:app`: Jetpack Compose UI and `ShareActivity`.

  Kotlin 2.x, minSdk 29, target the latest stable SDK. `[fake]`
- [ ] **[Android]** Libraries: Compose BOM + Material 3 (dark theme), Navigation Compose, AndroidX Lifecycle/ViewModel, kotlinx.coroutines, kotlinx.serialization, OkHttp, DataStore. `[fake]`
- [ ] **[Android]** `applicationId` is set in `gradle.properties` (default `com.example.pitv`). `[fake]`
- [ ] **[Android]** ktlint and Android Lint are clean. `./gradlew test lint assembleDebug` passes. The app runs on an emulator. `[fake]`

### E09-S03 — Protocol models

Platform status: iOS ☐ · Android ☐

Acceptance criteria:

- [ ] Models cover every message in `api-protocol.md`. **[iOS]** `Codable` structs/enums in `PiTVKit`. **[Android]** `@Serializable` classes in `:core`. `[fake]`
- [ ] Unit tests decode every file in `protocol/fixtures/` and re-encode it. Known fields must round-trip equal, and unknown fields are ignored without error. `[fake]`
- [ ] Tests read the fixtures straight from the repo's `protocol/fixtures/` folder, never from copies:
  - **[iOS]** package test resources point at that folder, through a symlink or a build step
  - **[Android]** test resources `srcDir` points at `../protocol/fixtures`
  - `[fake]`

### E09-S04 — Hub client

Platform status: iOS ☐ · Android ☐

Acceptance criteria:

- [ ] The WebSocket sits behind a `HubTransport` abstraction:
  - **[iOS]** `URLSessionWebSocketTask`
  - **[Android]** OkHttp `WebSocket`
  - a fake transport for unit tests
  - `[fake]`
- [ ] `HubClient` behaves the same on both platforms:
  - handles `hello` and exposes typed event streams (**[iOS]** `AsyncStream`; **[Android]** `Flow`)
  - `send(cmd)` returns the ack, with a 3 s timeout
  - pings every 5 s
  - has a pointer channel that coalesces to ≤120 Hz
  - provides HTTP helpers with Bearer auth
  - `[fake]`
- [ ] While in the foreground it reconnects with backoff from 250 ms up to 2 s. Pending commands fail with "disconnected" and are never replayed (NFR-REL-02). `[fake]`
- [x] Compatibility check against `/info` (`api`, `min_client_api`) shows an "Update the app" or "Update the hub" screen when they're incompatible. `[fake]`
- [ ] Contract smoke test: `tools/test-mobile-contract.sh` starts the fake hub, then runs a client test that pairs (code taken from `pitvctl pair` on the fake hub), connects, sends `play` and receives `evt playback`. `[fake]`

### E09-S05 — Discovery

Platform status: iOS ☐ · Android ☐

Acceptance criteria:

- [ ] **[iOS]** `NWBrowser` (Network framework) browses `_pitv._tcp` with TXT records and resolves endpoints. `[phone]`
- [ ] **[iOS]** Info.plist has `NSLocalNetworkUsageDescription`, `NSBonjourServices: [_pitv._tcp]` and ATS `NSAllowsLocalNetworking: true`. If Local Network permission is denied, the app explains how to enable it in Settings. `[phone]`
- [ ] **[Android]** `NsdManager` discovers and resolves services, using `registerServiceInfoCallback` on API 34+ and `resolveService` below that. The app takes a multicast lock only while discovering. `[phone]`
- [ ] Hubs are listed by name and deduplicated by TXT `id`, showing IP and version. Manual add by `host[:port]` is validated through `/info`. `[fake]`
- [ ] Both the fake hub on the Mac and the real Pi are discovered within 3 s. `[phone]`

### E09-S06 — Pairing flow

Platform status: iOS ☐ · Android ☐

Acceptance criteria:

- [ ] Choose a hub → `pair/start` (device name from the OS, editable) → enter the 6-digit code in large digits with OTP-style input → `pair/confirm`. `[fake]`
- [ ] Handles three states: invalid code (shows attempts left), expired (restart button) and locked (countdown). `[fake]`
- [ ] On success, the token and hub record are stored with the secure store (S07) and the app opens the Remote tab. `[phone]`

### E09-S07 — Secure store shared with the share target

Platform status: iOS ☐ · Android ☐

Acceptance criteria:

- [ ] **[iOS]** `PiTVKit.SecureStore` keeps tokens in the Keychain under the shared access group (`kSecAttrAccessibleAfterFirstUnlock`). Non-secret prefs (hub list, last hub, default share mode) go in App Group `UserDefaults`. The `PiTVShare` extension reads them (verified in E11-S01). `[phone]`
- [ ] **[Android]** `:core` `SecureStore` encrypts tokens with an AES-GCM key held in the Android Keystore and saves them in DataStore. Non-secret prefs go in plain DataStore. `ShareActivity` in the same app reads both. `[phone]`
- [ ] Tokens never appear in logs. **[iOS]** `os.Logger` interpolations use `privacy: .private`. **[Android]** no `Log` call takes a token (lint rule or code-review checklist item). `[fake]`

### E09-S08 — Connection management UX

Platform status: iOS ☐ · Android ☐

Acceptance criteria:

- [ ] On launch the app connects to the last used hub automatically. A status pill shows Connected, Reconnecting… or Offline, and the app bar has a hub switcher. `[fake]`
- [ ] Reconnects within 2 s after app resume, and within 2 s after the network returns from airplane mode (NFR-REL-02). `[phone]`
- [ ] If `device_revoked` names this device, or the socket closes with code 4401, the app clears the token and opens pairing with an explanation. `[fake]`

### E09-S09 — App shell and navigation

Platform status: iOS ☐ · Android ☐

Acceptance criteria:

- [ ] Tabs: Remote · Trackpad · Apps · Actions, with Settings behind a gear icon. **[iOS]** `TabView` + `NavigationStack`. **[Android]** Material 3 `NavigationBar` + Navigation Compose. The placeholder screens show the connection state. `[fake]`
- [ ] Tap targets are at least 44 pt (iOS) / 48 dp (Android). At the largest accessibility text size, the shell screens don't truncate or overlap. **[iOS]** checked with a UI test or preview snapshot. **[Android]** checked with a Compose UI test at font scale 2.0. `[fake]`

### E09-S10 — Build and install docs

Platform status: iOS ☐ · Android ☐

Acceptance criteria:

- [ ] **[iOS]** `ios/README.md` covers:
  - Mac prerequisites: Xcode, XcodeGen, SwiftLint
  - generating the project and setting signing
  - installing with free provisioning (expires after 7 days; at most 3 apps, and the extension counts with its app) or a paid account
- [ ] **[Android]** `android/README.md` covers:
  - prerequisites: Android Studio or SDK command-line tools, JDK
  - `./gradlew installDebug` or `assembleRelease` + `adb install`
  - signing a release APK with a local keystore kept outside the repo
- [ ] The app is installed on the owner's iPhone and Android phone. `[phone]`

## Implementation notes

- **2026-12-08 · E09-S03 (iOS only, partial).** `ios/PiTVKit` Swift package (iOS 17 / macOS 14, swift-tools 6.0): `Protocol/{JSONValue,Models,WebSocket}.swift` and `FixtureTests` that decode all 48 files of `protocol/fixtures/` from the repo folder and re-encode them (null == absent, lenient files only decoded; a mutation check confirmed the test fails on a wrong key). `swift test` passes (6 tests). Unknown event names and message types decode to `.unknown`.
  - S03 stays unticked until the Kotlin `:core` models exist (criteria cover both platforms). The new `unavailable` error code and `resume_from`/`sheet` additions are in the hub and docs; fixtures for them are still to add.
  - Not started: S01 (XcodeGen project, app target), S04 HubClient, S05 discovery, S06+ UI. Android toolchain: no `gradle` on this Mac, so S02 is blocked until the owner installs Android Studio / Gradle.
- **2026-12-08 · E09-S04 (iOS only, partial).** `Client/Transport.swift` (`HubTransport`/`HubConnection`, `URLSessionTransport`, `FakeTransport` + `FakeHubServer`), `Client/HubClient.swift` (actor: hello, `events()`/`states()` AsyncStreams, `send` with 3 s ack timeout, ping every 5 s, pointer coalescing at 8 ms, reconnect backoff 250 ms to 2 s, pending commands fail with `disconnected` and are never replayed, 4401/`device_revoked` mark `.revoked` and stop reconnecting), `Client/HubHTTP.swift` (Bearer helpers, error mapping, `Compatibility.check`). 20 `swift test` tests pass, no build warnings.
  - Not done: `tools/test-mobile-contract.sh` (contract smoke against the fake hub), the "Update the app/hub" screen (UI), Android side. S04 stays unticked (criteria cover both platforms).
- **2026-12-08 · E09-S04 contract test (iOS).** `tools/test-mobile-contract.sh` starts the fake hub (own temp dirs, port 18765), pairs with the code from `pitvctl pair`, connects `HubClient` over a real WebSocket, sends `play` over HTTP and receives `evt playback`. Passes in about 0.5 s; the Swift test only runs when `PITV_CONTRACT_HOST` is set, so plain `swift test` skips it.
- **2026-12-08 · E09-S05/S07 (iOS core, partial).** `Storage/SecureStore.swift` (`KeychainTokenStore` with optional access group and `AfterFirstUnlock`, `InMemoryTokenStore`, `PrefsStore` on an App Group suite, `HubRecord`) and `Discovery/Discovery.swift` (`HubDiscovery` over `NWBrowser` with TXT `id`/`ver`, `HubListing.dedupe/parseManual/probe`). 27 `swift test` tests pass (Keychain round trip works on macOS). Not verified: real Bonjour on the LAN and Local Network permission (`[phone]`); the Info.plist keys come with the app target (S01).
- **2026-12-08 · E09-S01 iOS scaffold (+ onboarding UI).** `ios/project.yml` (XcodeGen: PiTV app, PiTVShare extension stub, PiTVTests, local package PiTVKit), `Config/{Base,Signing.example}.xcconfig` (builds unsigned by default), entitlements for App Group + Keychain group, Info.plist keys (`NSLocalNetworkUsageDescription`, `NSBonjourServices`, ATS local networking), `Theme.swift` tokens, `AppModel` (@Observable: discovery, pairing states invalid/expired/locked, connect, revoked handling), onboarding + pairing views, tab shell placeholders with status pill. `xcodebuild test` on iPhone 17 Pro (iOS 26.5) passes with zero compiler warnings (the `appintentsmetadata` lines are Xcode tooling notes). Screenshot `tmp/screens/ios-onboarding.png` shows the onboarding screen.
  - SwiftLint not installed here, so `.swiftlint.yml` is untested. Tab contents (Remote, Trackpad, Apps, Actions), Settings, auto-connect UX checks and the S06 pairing flow against the fake hub in the UI are not done; S01 line about `make ios-project` is satisfied by `xcodegen generate`.

- **2026-12-08 · Android `:core` started (E09-S02/S03/S04 partial).** Toolchain found: Android Studio's bundled JDK (`JAVA_HOME=/Applications/Android Studio.app/Contents/jbr/Contents/Home`) plus the cached Gradle 9.9.3; `cd android && ./gradlew :core:test`. `:core` is currently a plain Kotlin/JVM module (version catalog, kotlinx.serialization, coroutines, OkHttp 5): `Models.kt`/`Messages.kt` cover the protocol, `HubClient.kt` (hello, ack correlation, ping, 8 ms pointer coalescing, backoff reconnect, 401 stop) over an injectable `HubTransport`, `OkHttpHub.kt` (WebSocket transport and `HubHttp`). Tests: all shared fixtures decode by kind and round-trip, plus 5 client tests with a fake transport. Not done: converting `:core` to an Android library (AGP, `:app`), `NsdManager` discovery, Keystore/DataStore storage, the Compose app, ktlint/lint, emulator run.

- **2026-12-08 · Android `:app` skeleton.** AGP 9.5.3 + Compose BOM; `./gradlew :app:assembleDebug` produces an APK (applicationId from `pitvApplicationId` in gradle.properties, default `com.example.pitv`). `MainActivity` has a placeholder D-pad `RemoteScreen` that connects through `:core`'s `HubClient` (no pairing UI, discovery, storage, ktlint or lint yet; no emulator run). Next: pairing screen, Keystore token store, NsdManager discovery, then the E10 screens.

- **2026-12-08 · Android pairing and secure storage.** `SecureStore` (hub in SharedPreferences, token AES-GCM encrypted with an Android Keystore key), `AppModel` (manual hub address -> `/info` -> pair start/confirm -> connect; 401 forgets the hub), `PairScreen` and a working D-pad `RemoteScreen` (48-56 dp targets). Builds. Unverified: no emulator/phone run, no NsdManager discovery (address typed by hand, default `pitv.local`), not yet shared with a share activity (needs the same store across the `ShareActivity`, which lives in the same app so SharedPreferences are shared).

- **2026-12-08 · Android discovery + lint.** `Discovery.kt`: `NsdManager` discovery of `_pitv._tcp` (TXT `id`), multicast lock held only while collected, hubs listed on the pairing screen (uses the deprecated-but-universal `resolveService`; `registerServiceInfoCallback` for API 34+ still to do). `./gradlew :app:lintDebug :core:test` finishes without errors (Android Lint only; ktlint not configured yet). Still unverified on a device.

- **2026-12-08 · ktlint.** Added the ktlint Gradle plugin (`.editorconfig`: 160 columns, function/property naming rules off for Compose); sources were auto-formatted and `./gradlew ktlintCheck test :app:assembleDebug` is clean. Lint (`:app:lintDebug`) was clean earlier.

- **2026-12-08 · Android app unit tests.** `SavedHub.encode/parse` extracted and covered by 3 JVM tests in `:app` (`./gradlew :app:testDebugUnitTest`). UI/Keystore code is untested until a device or emulator is available.

- **2026-12-22 · E09-S04 "Update the app / Update the hub" screen (iOS and Android).** The rule is `Compatibility` (`PiTVKit`, `:core`): `min_client_api` above the app's 1 means update the app, `api` below 1 means update the hub. It is checked before pairing and on every connection, because the hub only refuses an old client at pairing and may be updated later. The screen offers *Try again* and, when paired, *Forget this TV*. Tests: `CompatibilityTest` (Kotlin), `UpdateScreenUiTest` (emulator) and `UpdateScreenUITests` (simulator), each with a few lines of stand-in hub inside the test. The share extension and `ShareActivity` show the hub's own error instead.

