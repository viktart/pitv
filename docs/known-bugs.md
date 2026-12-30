# Known bugs

Bugs that were found and deliberately left unfixed because they are not important right now (owner, 2026-12-15). Nothing here
blocks a story. When one is fixed, add a regression test, then delete its entry. (Deferred checks are in
`docs/check-later.md`; things waiting on the owner are in `docs/owner-todo.md`.)

## Keyboard (found 2026-12-15 by reading the code and probing the hub and each client's diff logic; not tried on a phone or the Pi)

### KB-1: Long Compose text is silently lost on iOS and Android

- **Where:** `ios/PiTV/Layout/Components/Keyboard.swift` (Compose "Send" calls `model.typeText`), `AppModel.typeText` on both
  platforms.
- **What happens:** `typeText` sends the whole string as one `text` command. The hub rejects more than 4096 bytes
  (`TextArgs`, `WtypeBackend.MAX_BYTES`), which is about 2050 Polish letters (2 bytes each). The field is cleared
  straight after Send. iOS ignores the error (`_ = await send(...)`); Android shows an error notice, but the text is gone on
  both.
- **Web is fine:** Compose goes through `TypingQueue`, which chunks.
- **Fix idea:** send Compose text through the same chunking as Live typing (`LiveTyping.chunks`), and keep the text in the
  field if a chunk fails.

### KB-2: Android Live typing sends too many Backspaces after emoji and combining marks

- **Where:** `LiveTyping.edit` in `android/app/src/main/kotlin/tv/pitv/app/layout/LayoutLogic.kt` counts code points. iOS and
  the web client count grapheme clusters.
- **Measured** (Backspaces to delete the text after a common `a`): flag 🇵🇱 Android 2, iOS/web 1; 👍🏽 2 vs 1; 👨‍💻 3 vs 1;
  e + combining accent 2 vs 1.
- **Effect, confirmed on the Pi (2026-12-15, E17 `t13_knownBug…`, GTK 4 text field on the TV):** typing "ab👍🏽" and
  deleting the emoji left "a" on the TV, so Android deletes one character too many. Breaks the
  same-behaviour-on-both-platforms rule. The E17 test passes once this is fixed.
- **Fix idea:** use `java.text.BreakIterator` (or ICU) for grapheme clusters on Android, and add the same cases to the
  shared parity tests on iOS, Android and web.

### KB-3: A 500-character chunk can exceed 4096 bytes

- **Where:** `LiveTyping.chunks` (iOS, Android) and `chunks` in `web/app/core/typing.js`, all with `size = 500`.
- **What happens:** ordinary and Polish text fits, but 500 family emoji (👨‍👩‍👧‍👦, 25 bytes each) are 12,500 bytes in one chunk
  and the hub rejects it.
- **Fix idea:** chunk by UTF-8 bytes (for example 3000 per chunk), never splitting a cluster.

## Browser extension (found 2026-12-23 on the Pi)

### KB-E1: a change to the extension's `background.js` does not reach Brave

- **Where:** `pi/native-host/extension/background.js`, loaded with `--load-extension`.
- **What happens:** Brave keeps the service worker's script cached. After a deploy and a browser restart the old one still ran,
  also with a higher version in `manifest.json` (the version it reports is the new one, so it looks updated). Content scripts
  (`content.js`, `adapters.js`) are read fresh.
- **Workaround used:** point `background.service_worker` at a new file name that imports `background.js`, restart Brave once,
  then put the manifest back and restart again.
- **Fix idea:** have the worker compare a build constant with `chrome.runtime.getManifest().version` at start and call
  `chrome.runtime.reload()` once, after checking on the Pi that a reload does drop the cache.

### Risks to check on the Pi (not confirmed bugs)

- `WtypeBackend.split_runs` splits a ZWJ emoji such as 👨‍💻 into paste 👨, type U+200D, paste 💻. If Brave drops a lone
  U+200D typed by `wtype`, the result is two separate emoji. Try it in Brave's address bar.
- Android `LiveTypingField` diffs against the `text` captured at the last recomposition. If an IME delivers two
  `onValueChange` calls in one frame, typed text could be duplicated. Needs the emulator or a phone to confirm.

## Performance (found 2026-12-30 on the Pi)

### KB-P1: The hub is over its idle CPU budget while the YouTube app is open

- **Where:** not found yet. It is not the app's output (`AsyncioProcessBackend` sends it to `/dev/null`) and not the session
  reads of E13-S12.
- **Measured** (`idle.py --clients 1 --admin`, percent of one core; target under 1, NFR-PERF-05): freshly restarted, no app
  0.87; app paused in front 1.17 (build before E13-S12) and 1.23 (with it); app open behind the launcher 1.38. E13-S10
  measured 0.98 in the paused state on 2026-12-20.
- **Effect:** none seen. Memory is fine (66 MB of 100).
- **Next step:** profile the hub with the app open (`py-spy` needs sudo on the Pi), starting with the foreground poll
  (`wlrctl`) and the audio poll (`wpctl`), which both start processes.

