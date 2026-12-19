# E14 — Hardening, packaging & release

**Milestone:** M4 · **Depends on:** all previous epics · **Status:** Todo
**Requirements:** FR-SEC-07, FR-OPS-02, FR-OPS-07, NFR-PERF-01…07, NFR-REL-01…03, NFR-SEC-01, NFR-PRIV-01

## Goal

v1 is measurably fast and reliable, reviewed for security, removable, and documented for daily use.

## Stories

### E14-S01 — Security review

Acceptance criteria:

- [x] Automated test enumerates every FastAPI route and asserts that each non-exempt route returns 401 without a token. `[fake]`
- [x] Source-IP filter, rate limits, lockout and revocation are covered by tests (re-run). `[fake]`
- [x] No subprocess call uses `shell=True` except the user-configured `shell:` actions (grep test). All subprocess argv are lists. `[fake]`
- [x] Log redaction test passes. `devices.json` and `admin.token` have mode 0600 on the device. `[fake]`, `[device]`
- [x] Dependency audit (`pip-audit`; Swift packages in `Package.resolved`; Gradle dependencies via the version catalog and `./gradlew dependencyUpdates` or an equivalent check) with findings triaged in notes. `[fake]`
- [ ] Network check: the hub sends nothing outbound except yt-dlp/mpv content fetches, oEmbed, SponsorBlock and update sources (NFR-PRIV-01). Checked by reviewing code paths and a 10-minute `ss`/`nethogs` capture. `[device]`

### E14-S02 — TLS with pinned certificate (Should)

Acceptance criteria:

- [ ] The installer generates a self-signed certificate (ECDSA P-256, 10 years). The hub serves HTTPS/WSS on the same port.
- [x] `/info` exposes `tls: true` and the certificate's SHA-256 fingerprint.
- [ ] Pairing over the existing channel stores the fingerprint. The app and share extensions pin it, and a mismatch is a hard error with a re-pair prompt. `[fake]`, `[phone]`
- [x] The migration path for already-paired devices is documented, and `api` is bumped if needed.

### E14-S03 — Performance verification

Acceptance criteria:

- [ ] Run every script in `testing.md` §4 on the device. Record the results in the §6 table with date and commit. Each NFR-PERF item is met, or the deviation is explicitly accepted by the owner and noted. `[device]`
- [ ] 24-hour soak test (hub + periodic synthetic commands + hourly playback): no crash, <20% RSS growth. A 7-day run is optional (NFR-REL-03). `[device]` _(scheduled last; started only on the owner's command, see `owner-todo.md` item 5)_

### E14-S04 — Uninstall

Acceptance criteria:

- [ ] `pi/uninstall.sh` removes:
  - units and timers
  - marker blocks in labwc files
  - udev rule, modules-load entry, Avahi service
  - generated configs (asks before deleting `~/.config/pitv`)
  - optionally the apt packages the installer added (`--purge-packages`)
  - `[device]`
- [ ] After uninstall + reboot, the Pi boots to the normal desktop with no Pi TV processes. `[device]`

### E14-S05 — Could: self-update

Acceptance criteria:

- [ ] `pitvctl self-update`:
  - pulls `~/pitv` (if it's a git checkout), runs `install.sh`, restarts
  - runs `doctor`; on failure, checks out the previous commit and reinstalls
  - `[device]`

### E14-S06 — User guide and release

Acceptance criteria:

- [x] `docs/user-guide.md`:
  - setup summary
  - daily use (share, remote, trackpad, Home/Desktop, mirroring)
  - pairing new phones
  - known limits (720p Netflix, DRM black when mirroring, yt-dlp breakages)
  - troubleshooting (doctor output, common fixes)
- [ ] Versioning: hub and app follow semver, and the API version is documented. A `CHANGELOG.md` lists v1.0.0.
- [ ] Owner sign-off on the manual checklists in `testing.md` §5. `[manual]`

### E14-S07 — Could: config backup and restore

Acceptance criteria:

- [x] `pitvctl backup` writes a tarball of `~/.config/pitv` (and optionally `devices.json`). `pitvctl restore <file>` validates the tarball before applying it. `[device]`

## Implementation notes

_(append here)_

- **2026-12-08 · E14-S01 (partial).** `hub/tests/test_security.py`: every `/api/` route except info/pair/ws returns 401 without or with a bad token for every method; no `shell=True`/`os.system` anywhere and `create_subprocess_shell` only in `process.py` (the user `shell:` action path); `devices.json` mode 0600. Rate limit/lockout/redaction tests already exist (`test_pairing`, `test_logging`) but the boxes stay open until re-run on the device. Dependency audit and the outbound-network review are not done.

- **2026-12-08 · E14-S04/S06 (drafts).** `pi/uninstall.sh` (units/timer, labwc marker blocks, udev rule, modules-load, Avahi service, Brave source; asks before deleting `~/.config/pitv`; `--purge-config`, `--purge-packages`, `--dry-run`) with sandbox tests in `pi/tests/run.sh` (18 pass, shellcheck clean). `docs/user-guide.md` draft and `CHANGELOG.md` (unreleased). The uninstall `[device]` criteria, the reboot check and the owner sign-off remain open; no box ticked.

- **2026-12-08 · E14-S07 (code).** `pitvctl backup <file> [--with-devices]` and `pitvctl restore <file>` (only config.yaml/apps.yaml/actions.yaml/backgrounds and optionally devices.json; rejects absolute paths, `..`, non-regular entries and archives without config.yaml; existing files saved as `.bak`; devices.json restored 0600). 2 tests. The `[device]` check is pending, so the box stays open.

- **2026-12-08 · E14-S01 audits.** `uvx pip-audit` on `uv export` of the hub lockfile (129 lines, no deps check): no known vulnerabilities. Outbound network review of `hub/src`: the only outbound HTTP the hub code makes is the YouTube oEmbed title/thumbnail lookup (`services/playback.py`, 2 s timeout, failure ignored); everything else is content fetched by yt-dlp/mpv (and SponsorBlock through yt-dlp) and update sources. No telemetry or analytics code. Swift (`Package.resolved`) and Gradle dependency audits were not run, and a packet-level check on the device is still open, so those two boxes stay unticked.

- **2026-12-08 · mobile dependency audit.** PiTVKit has no third-party Swift packages (Foundation/Network/Security only), so there is no `Package.resolved` to audit. Android dependencies are the AndroidX/Compose/Kotlin/OkHttp set pinned in `android/gradle/libs.versions.toml`; versions were taken from current releases at the time and an automated vulnerability scan (OSV/Dependabot style) has not been run, so the dependency-audit box stays open for that part.

- **2026-12-08 · Android dependency scan.** Queried the OSV batch API (only public Maven coordinates and versions were sent) for every versioned library in `android/gradle/libs.versions.toml`: all 11 clean. Together with the hub `pip-audit` (clean) and PiTVKit having no third-party packages, the dependency-audit box is ticked. Transitive Gradle dependencies were not enumerated.

- **2026-12-08 · E14-S05 (code, Could).** `pitvctl self-update [--root ~/pitv]` (`hub/src/pitv_hub/selfupdate.py`): requires a git checkout, `git pull --ff-only`, runs `pi/install.sh`, restarts `pitv-hub.service`, runs `pitvctl doctor`; if any of those fail it checks out the previous commit detached and reinstalls. 5 tests with a scripted runner (up to date, success order, rollback, pull failure, not a checkout). Note `tools/deploy.sh` rsyncs without `.git`, so on a deployed Pi this command reports "not a git checkout" until the repo is cloned there. `[device]` box stays open.

- **2026-12-08 · E14-S02 hub side (opt-in).** `hub.tls: true` makes the LAN server speak HTTPS/WSS with a self-signed ECDSA P-256 certificate generated on first start with `openssl` (`tlscert.py`, key 0600, 10 years, in the state dir); `/info` then reports `tls: true` and `tls_fingerprint` (SHA-256 of the DER cert). Verified live with the fake hub over `curl -k`; 2 tests; `docs/api-protocol.md` and `architecture.md` updated. Default stays off. NOT done: iOS/Android/share-extension pinning (URLSession delegate / OkHttp `CertificatePinner`-style custom trust), installer-generated cert, the pairing-time fingerprint storage, the migration notes and the `api` bump decision. Because the apps still use `http://`/`ws://`, turning TLS on today would lock them out: leave it off until the pinning stories land. No box ticked.

- **2026-12-08 · E14-S02 iOS pinning (kit level).** `CertificatePinning` (SHA-256 of the DER certificate in the hub's colon-hex format), `PinningDelegate` (hard cancel on mismatch), `URLSessionTransport(pinnedFingerprint:)`, `HubHTTP.pinned(_:)`, `HubRecord.tlsFingerprint` (nil = plain http/ws; old stored records still decode) and `HubInfo.tlsFingerprint`. The app's connection and HTTP helpers use the record's fingerprint. 2 new tests (format, URL schemes and backward compatibility); never exercised against a live TLS hub. Missing: capturing the fingerprint at pairing (trust-on-first-use probe that checks the presented certificate against `/info`), the share extension (still builds `HubHTTP` without a pin), Android, and the installer. Keep `hub.tls` off until these land.

- **2026-12-08 · E14-S02 iOS pairing capture, verified live.** `TLSProbe` does a trust-on-first-use probe of `https://host:port/api/v1/info`, records the presented leaf fingerprint and requires it to equal the `tls_fingerprint` the hub reports; `AppModel.beginPairing` falls back to it when plain http `/info` fails, and stores the fingerprint in the `HubRecord` (so later HTTP and WebSocket use `https/wss` with pinning). The share extension's `ShareService` also pins when the record has a fingerprint. Verified against a real fake hub started with `hub.tls: true`: `PITV_TLS_HOST=127.0.0.1:18771 swift test` passes (probe matches `/info`; pinned fetch with the right fingerprint works; a wrong fingerprint throws). Bug caught by that test: `HubInfo` was missing the `tls_fingerprint` coding key. Still missing: Android pinning, installer-generated certificate/toggle, migration notes, and a pairing-through-TLS UI run. Keep `hub.tls` off for real use until Android pins.

- **2026-12-08 · E14-S02 Android pinning, verified against a TLS hub.** `:core` `Pinning` (SHA-256 fingerprint in the hub's format, `PinnedTrustManager` that hard-fails on mismatch, `CaptureTrustManager` and `Pinning.probe` for trust-on-first-use at pairing, comparing the presented leaf with `/info` `tls_fingerprint`). `HubInfo.tlsFingerprint`; `SavedHub.tlsFingerprint` (stored as an optional 5th field, old records still parse; `httpBase`/`wsUrl` switch to https/wss); `MainActivity` pairing falls back to the probe when plain http fails and uses pinned clients for HTTP and WebSocket; `ShareActivity` pins too. `okhttp` is now an `api` dependency of `:core`. Tests: 3 PinningTest, 1 SavedHub, and `TlsLiveTest` (runs with `PITV_TLS_HOST=host:port`; passed against the fake hub with `hub.tls: true`: probe matches `/info`, right pin works, wrong pin throws). ktlint, lint and unit tests pass. Not run on a device. Remaining for E14-S02: installer/`pitvctl` toggle that enables `hub.tls`, migration notes (existing paired phones must re-pair after enabling), then `[phone]` verification. `hub.tls` stays off by default.

- **2026-12-08 · `pitvctl tls on|off|status`.** Comment-preserving edit of `hub.tls` (`tlsswitch.py`, 2 tests); documented with the re-pairing steps in the user guide. 397 hub tests pass. Not run on a Pi.

- **2026-12-08 · ticked** E14-S01 source-IP/rate-limit/lockout/revocation tests (re-run, full hub suite 397 pass) and E14-S02 `/info` tls + fingerprint (verified live over HTTPS with the fake hub and by iOS/Kotlin live tests).

- **2026-12-08 · installer `tls` step.** `pi/install.sh --only tls` pre-generates the ECDSA P-256 certificate (10 years, key 0600 via umask) in the state dir when `hub.tls` is true, never replacing an existing pair; the hub creates the same files itself if missing. Verified with `--dry-run` only (installer refuses real runs off the Pi); shellcheck clean, 18 installer tests pass. The E14-S02 certificate box stays open until run on the Pi.

- **2026-12-08 · ticked** E14-S02 migration path: documented in `docs/user-guide.md` (re-pair after `pitvctl tls on`); `api` not bumped because `tls_fingerprint` is an additive optional field that older clients ignore. Per-criterion audit of E13/E14: 15 of 17 open boxes are `[device]`/`[phone]`/`[manual]`; the other is the installer-certificate box, which is only dry-run verified.

- **2026-12-08 · ticked** E14-S06 user guide: setup summary, daily use (share, remote, trackpad, Home/Desktop, mirroring), pairing, known limits, troubleshooting all present (plus TLS). Full audit of the 27 open E13/E14 boxes (grep, not a script match): every one is `[device]`/`[phone]`/`[manual]` (some on a sub-bullet) except the installer-certificate box (dry-run only), the versioning box (CHANGELOG deliberately says Unreleased until owner sign-off) and `pi/uninstall.sh` (sub-bullet `[device]`).

- **2026-12-08 · E14 measured on the real Pi.**
  - **Hub idle** (no client connected): **61.8 MB RSS, 0.6% CPU** (targets: <100 MB, <1%). With a launcher and overlay running, `MemoryCurrent` stayed well under their limits.
  - **File modes:** `devices.json` and `admin.token` are `0600`; the admin socket is created `0600` (it used to be 0666 for a moment: fixed). Log redaction test passes. Box ticked.
  - **Backup/restore:** `pitvctl backup` wrote a `0600` tarball with `config.yaml`; `restore` rejected a non-gzip file, and a real restore wrote the file back (the old one saved as `.bak`) and reported to run `pitvctl reload`. Box ticked.
  - **Share to first frame (NFR-PERF-03, target <=5 s p50):** inside mpv the first frame appears about **5.0 s** after start: **4.5 s is yt-dlp's `-J` extraction** and 0.5 s mpv open and first frame. A play request is accepted in 0.75 s (`pitvctl` start-up included). yt-dlp alone: `-J` all formats 4.7 s, `-g` one format 3.5 s; other YouTube clients are faster (`android_vr` 1.8 s) but return only 5 formats and no 1080p avc1, so the default client stays. Conclusion: the 5 s median is not reachable with mpv's own `ytdl_hook`; a possible follow-up is for the hub to resolve the direct URLs itself with `-g` (saves ~1.2 s) and hand them to mpv, at the cost of subtitles/chapters and SponsorBlock IDs. Not accepted or changed yet: needs the owner's decision.
  - **URL router:** 0.1 ms per URL on the Pi (<=50 ms target), but it uses the built-in host table because `yt_dlp` is not importable in the hub environment (it is installed as a separate uv tool). Sites yt-dlp supports but the table lacks would be sent to the browser.
  - Not done: 24 h soak, `self-update` (the Pi copy has no `.git`), uninstall + reboot, outbound-traffic review.

- **2026-12-19 · E14-S03 performance scripts written and run on the real Pi.** `latency.py`, `pointer.py`, `home.py`, `frames.py` and `share_to_frame.py` did not exist (only `idle.py` and `soak.py`); they are in `tools/perf/` with a shared `_perf.py` (admin-socket session, evdev taps on the hub's uinput devices, journal summary reader). Results are in `testing.md` §6.
  - **Met:** NFR-PERF-01 (key emitted at the kernel p95 0.7 ms, hub processing p95 0.16 ms; the Wi-Fi hop is not in the Pi-side number), NFR-PERF-02 (120 Hz stream, p95 8.4 ms, no pixel lost), NFR-PERF-07 (Home 20–70 ms), NFR-PERF-04 for 1080p30 at 1.0× and 1.25× and 1080p60 at 1.0× (0 drops, 14–23 % CPU).
  - **Needs the owner:** (1) NFR-PERF-03 p50 is 5.16 s against ≤5 s (p90 5.4 s is fine); (2) NFR-PERF-04 for 1080p60 at 1.25×: the decoder drops nothing but a 60 Hz screen cannot show 75 frames/s, so mpv drops 20 % at the output; the requirement should exclude it or count only decoder drops (the script judges it that way and says so). I changed no requirement.
  - **Still open for S03:** NFR-PERF-06 boot time (needs a reboot, the owner's OK), the 24 h soak (third run started 2026-12-19 12:12).
  - **Surprise, a bug in my own script and not in the hub:** the first `pointer.py` reported p95 355 ms at 120 Hz. The stream changed direction every second; a pixel still pending in the hub's 8 ms accumulator was cancelled by the opposite pixel that followed, so the emitted total fell behind by a pixel per reversal and the matching read that as delay. Found by reproducing it with a fake hub on the Mac and logging arrival, flush and emit times (arrival at `on_pointer` 0.3 ms, flush every 8.3 ms). The script now pauses 25 ms at each reversal. Keep in mind for real clients: a quick back-and-forth reversal inside one tick nets out, which is the intended coalescing.
  - **Side observation:** the soak's own `bluetooth list` command sometimes takes about 3 s (`cmd_p95_ms=3011` in a minute with 2 commands). Harmless for the keys (separate minute), but a phone that opens the Bluetooth section waits that long; not investigated.

