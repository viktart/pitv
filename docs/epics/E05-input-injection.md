# E05 — Input injection (keys, pointer, text)

**Milestone:** M1 · **Depends on:** E01 (uinput access), E02 · **Status:** Todo
**Requirements:** FR-INPUT-01…05, FR-INPUT-08, NFR-PERF-01, NFR-PERF-02

## Goal

The hub types, clicks, scrolls and moves the pointer in the default labwc Wayland session with low latency, including arbitrary Unicode text. There is no X11 and no permission prompt.

## Stories

### E05-S01 — Spike: input on labwc

Acceptance criteria:

- [ ] A python-evdev uinput keyboard and relative pointer appear in `libinput list-devices` and control the desktop, Brave and mpv. `[device]`
- [ ] `wtype "zażółć gęślą jaźń 😀"` types correctly into Brave's address bar and a terminal, with no layout dependence. Results recorded per app. `[device]`
- [ ] Measured uinput emit → visible effect latency (high-speed phone video or timestamped `libinput debug-events`). `[device]`
- [ ] Determined whether libinput applies acceleration to the virtual pointer, and whether labwc `rc.xml` can set a flat profile for that device by name. Snippet recorded. `[device]`
- [ ] Findings recorded under ADR-005. Status changed to Accepted or the decision revised.

### E05-S02 — Virtual keyboard device

Acceptance criteria:

- [ ] `backends/uinput.py` creates "Pi TV Keyboard" with the full key set and supports `key(code, tap|down|up)` and combos (modifiers pressed in order, released in reverse). `[fake]` (fake backend records sequence), `[device]`
- [ ] Named key table in `services/input.py` covers every key name in the `key` command (api-protocol §3.4), with unit tests. `[fake]`
- [ ] Held keys are tracked per connection. `release_all(connection)` runs on disconnect and when a held key gets no keepalive for 10 s (FR-INPUT-08). `[fake]`

### E05-S03 — Virtual pointer device

Acceptance criteria:

- [ ] "Pi TV Pointer" exposes REL_X/REL_Y, BTN_LEFT/RIGHT/MIDDLE, REL_WHEEL/REL_HWHEEL and REL_WHEEL_HI_RES/REL_HWHEEL_HI_RES. `[device]`
- [ ] `m` messages: deltas are summed per 8 ms tick, multiplied by `input.pointer_scale`, and emitted as integers with fractional remainders carried per connection. `[fake]`
- [ ] `s` messages emit hi-res wheel events (notches × 120 × `scroll_scale`) plus legacy REL_WHEEL when a full notch accumulates. `[fake]`
- [ ] `b` messages: click = down+up; double = two clicks 80 ms apart; down/up for drags. A button event flushes pending motion first. `[fake]`
- [ ] Smooth scrolling works in Brave and a terminal. `[manual]`

### E05-S04 — Unicode text

Acceptance criteria:

- [ ] `backends/wtype.py` types text via `wtype -- <text>` (argv, no shell). Empty strings are a no-op. Strings >4096 bytes are rejected with `invalid_args`. `[fake]`
- [ ] Fallback if `wtype` exits non-zero: `wl-copy` + Ctrl+V. The fallback is logged at warn. `[device]`
- [ ] FR-INPUT-04 text "zażółć gęślą jaźń" arrives exactly in Brave's address bar via the `text` command. `[device]`

### E05-S05 — Remote key semantics

Acceptance criteria:

- [ ] `ok` → Enter, `back` → Escape, `menu` → the configured context key (default: `Shift+F10` or none), D-pad → arrows. `[fake]`
- [ ] `playpause`: if mpv is running, IPC `cycle pause`; otherwise KEY_PLAYPAUSE. `[fake]`
- [ ] `home`/`desktop` are not keys. They are `nav` commands handled by E06. A `key` command with those names returns `invalid_args`, pointing to `nav`. `[fake]`

### E05-S06 — Pointer channel performance

Acceptance criteria:

- [ ] Hub receive → uinput emit ≤5 ms p95 with `tools/wsclient.py pointer-test --hz 120` for 2 minutes on the Pi (NFR-PERF-02 hub share). The coalescing ratio is logged. `[device]`
- [ ] Per-connection limits (250 msg/s for m/s, 50 cmd/s) are enforced without errors to the client for m/s and with `locked` for commands. `[fake]`

### E05-S07 — Safety

Acceptance criteria:

- [ ] Fuzz test: random sequences of down/up/disconnect never leave a key or button pressed after `release_all` (checked against the fake's state). `[fake]`
- [ ] When the hub stops, it releases everything and destroys the virtual devices cleanly. `[device]`

## Implementation notes

_(append here)_
