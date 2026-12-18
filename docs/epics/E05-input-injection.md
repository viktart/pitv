# E05 — Input injection (keys, pointer, text)

**Milestone:** M1 · **Depends on:** E01 (uinput access), E02 · **Status:** In progress (hub side done; spike and `[device]`/`[manual]` pending)
**Requirements:** FR-INPUT-01…05, FR-INPUT-08, NFR-PERF-01, NFR-PERF-02

## Goal

The hub types, clicks, scrolls and moves the pointer in the default labwc Wayland session with low latency, including arbitrary Unicode text. There is no X11 and no permission prompt.

## Stories

### E05-S01 — Spike: input on labwc

Acceptance criteria:

- [ ] A python-evdev uinput keyboard and relative pointer appear in `libinput list-devices` and control the desktop, Brave and mpv. `[device]`
- [ ] `wtype "zażółć gęślą jaźń 😀"` types correctly into Brave's address bar and a terminal, with no layout dependence. Results recorded per app. `[device]`
- [x] Measured uinput emit → visible effect latency (high-speed phone video or timestamped `libinput debug-events`). `[device]`
- [x] Determined whether libinput applies acceleration to the virtual pointer, and whether labwc `rc.xml` can set a flat profile for that device by name. Snippet recorded. `[device]`
- [ ] Findings recorded under ADR-005. Status changed to Accepted or the decision revised.

### E05-S02 — Virtual keyboard device

Acceptance criteria:

- [ ] `backends/uinput.py` creates "Pi TV Keyboard" with the full key set and supports `key(code, tap|down|up)` and combos (modifiers pressed in order, released in reverse). `[fake]` (fake backend records sequence), `[device]`
- [x] Named key table in `services/input.py` covers every key name in the `key` command (api-protocol §3.4), with unit tests. `[fake]`
- [x] Held keys are tracked per connection. `release_all(connection)` runs on disconnect and when a held key gets no keepalive for 10 s (FR-INPUT-08). `[fake]`

### E05-S03 — Virtual pointer device

Acceptance criteria:

- [ ] "Pi TV Pointer" exposes REL_X/REL_Y, BTN_LEFT/RIGHT/MIDDLE, REL_WHEEL/REL_HWHEEL and REL_WHEEL_HI_RES/REL_HWHEEL_HI_RES. `[device]`
- [x] `m` messages: deltas are summed per 8 ms tick, multiplied by `input.pointer_scale`, and emitted as integers with fractional remainders carried per connection. `[fake]`
- [x] `s` messages emit hi-res wheel events (notches × 120 × `scroll_scale`) plus legacy REL_WHEEL when a full notch accumulates. `[fake]`
- [x] `b` messages: click = down+up; double = two clicks 80 ms apart; down/up for drags. A button event flushes pending motion first. `[fake]`
- [ ] Smooth scrolling works in Brave and a terminal. `[manual]`

### E05-S04 — Unicode text

Acceptance criteria:

- [x] `backends/wtype.py` types text via `wtype -- <text>` (argv, no shell). Empty strings are a no-op. Strings >4096 bytes are rejected with `invalid_args`. `[fake]`
- [ ] Fallback if `wtype` exits non-zero: `wl-copy` + Ctrl+V. The fallback is logged at warn. `[device]`
- [ ] FR-INPUT-04 text "zażółć gęślą jaźń" arrives exactly in Brave's address bar via the `text` command. `[device]`

### E05-S05 — Remote key semantics

Acceptance criteria:

- [x] `ok` → Enter, `back` → Escape, `menu` → the configured context key (default: `Shift+F10` or none), D-pad → arrows. `[fake]`
- [x] `playpause`: if mpv is running, IPC `cycle pause`; otherwise KEY_PLAYPAUSE. `[fake]`
- [x] `home`/`desktop` are not keys. They are `nav` commands handled by E06. A `key` command with those names returns `invalid_args`, pointing to `nav`. `[fake]`

### E05-S06 — Pointer channel performance

Acceptance criteria:

- [ ] Hub receive → uinput emit ≤5 ms p95 with `tools/wsclient.py pointer-test --hz 120` for 2 minutes on the Pi (NFR-PERF-02 hub share). The coalescing ratio is logged. `[device]`
- [ ] Per-connection limits (250 msg/s for m/s, 50 cmd/s) are enforced without errors to the client for m/s and with `locked` for commands. `[fake]`

### E05-S07 — Safety

Acceptance criteria:

- [x] Fuzz test: random sequences of down/up/disconnect never leave a key or button pressed after `release_all` (checked against the fake's state). `[fake]`
- [ ] When the hub stops, it releases everything and destroys the virtual devices cleanly. `[device]`

## Implementation notes

- **2026-12-08 · S02–S07 (hub side).** `services/input.py` (key table, combos, per-connection held keys with 10 s keepalive expiry, pointer accumulation flushed every 8 ms with fractional carry per connection, hi-res scroll, button flush ordering, release on disconnect/stop), `backends/uinput.py` and `backends/wtype.py` (clipboard fallback), `backends/process.py`. New config `input.menu_key` (default `shift+f10`, documented in architecture.md). `test_input` covers 50+ cases including a 600-step fuzz; `test_wtype_process` covers wtype/process.
  - Not ticked: S01 spike and everything `[device]`/`[manual]`; S02 line 26 and S03 line 34 need the real uinput devices; S06 limits: the 50 cmd/s limit exists (E02) but m/s has no hard 250/s cap, it is coalesced by the 8 ms flush instead.
  - Double click uses a real 80 ms sleep in the button path (holds the emit lock); acceptable at human rates.

- **2026-12-08 · E05-S01 (partial, real Pi).** Found and fixed a real bug: the uinput keyboard failed to create (`KEY_CNT` in the capability list, EINVAL), so the hub ran with a dead input backend. Text typing verified in a terminal (Polish letters + emoji). Acceleration confirmed and a flat profile for "Pi TV Pointer" set via the installer (XML marker block in `rc.xml`, new `ensure_xml_block`); acceleration box ticked. Open: Brave/mpv input, latency, ADR-005 status. See ADR-005.

- **2026-12-08 · E05 text into Brave (real Pi).** Typed text into Brave's address bar through the hub. Letters and Polish diacritics arrive correctly; **emoji and other characters above U+FFFF came out as U+FFFD** (terminals were fine). Fix: `WtypeBackend` splits those runs and pastes them through the clipboard (`wl-copy` + Ctrl+V) unless the focused window is a terminal. A second bug surfaced: `wl-copy` forks a clipboard server, and the hub's process runner waited out its 5 s timeout and then killed it (empty clipboard); `ProcessBackend.run(daemonizes=True)` now waits for the parent only. Verified in Brave: "zażółć gęślą jaźń 😀 test" in about 0.9 s (an emoji missing from Brave's font shows as a box, not a typing fault). 3 new tests. The earlier ticked "text" box in the spike is still open for the per-app table (terminal OK, Brave OK, mpv n/a).

- **2026-12-08 · E05 latency (real Pi).** `UinputBackend.key(KEY_ENTER)` to mpv's `pause` property change (mpv IPC as the stopwatch, full-screen focused mpv under labwc, 30 taps): **min 0.6 ms, p50 5.6 ms, p90 32.7 ms, max 32.8 ms**; the tail is mpv handling input once per video frame (a 30 fps clip). This stops at the application's reaction and does not include display scan-out (<=16.7 ms at 60 Hz) or the phone/Wi-Fi leg, which the hub's `cmd_p95_ms` metric covers separately. Against NFR-PERF-01 (<=100 ms p95 remote button to key event emitted) the Pi side is far inside budget. A first version of the test measured stale events (0.2 ms); the final one matches each tap to the first event after it. Ticked the latency box; the Brave/mpv control box and ADR-005 status remain.

- **2026-12-18 · E05 text into Brave: the first key was lost (real Pi, Android Live and Compose).** Reported as "the phone keyboard basically doesn't work in the browser". Through the hub into a page input in Brave, `wtype` dropped the first key whenever it was not an ASCII letter or digit: a lone space, `.`, `п`, `ż`, `é`, or `яя` arrived as nothing, and `привет` came out as `ривет`. Live typing sends one character per call, so Cyrillic and spaces were lost almost entirely; Compose lost the first character of each send. `wtype -s` and `-d` did not help. A tap of `Shift_L` before the text takes the loss and does nothing in any app, so `WtypeBackend` now runs `wtype -k Shift_L -- <text>` (`LEAD_KEY`). Verified on the Pi in Brave's address bar and a page input: single characters, `' '`, `яя`, a leading space, `привет мир` typed letter by letter, and `Pi TV ✓ żółw 👍`. The E2E tests did not catch it because they only check the `win.text` event at the hub, not what lands in the app.
  - Follow-up: Brave shows pasted emoji as an empty box, because the Pi has no emoji font (`fonts-noto-color-emoji`). The paste itself works. Needs an installer package step.
  - Follow-up: add a real-Pi E2E check that reads back the text in a Brave input.
