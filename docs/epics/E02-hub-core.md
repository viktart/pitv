# E02 — Hub core service

**Milestone:** M0 · **Depends on:** E01 (only for `[device]` checks) · **Status:** Awaiting verification
**Requirements:** FR-SEC-01…06, FR-OPS-03, FR-OPS-04, FR-OPS-06, FR-ACT-04 (reload), NFR-MAINT-01…03, NFR-REL-01, NFR-PERF-05

## Goal

A running `pitv-hub` with config, the API skeleton, pairing/auth, mDNS, an event bus, fake backends, the `pitvctl` CLI and `doctor`. Every later epic plugs into this.

## Stories

### E02-S01 — Python project scaffold

Acceptance criteria:

- [x] `hub/` contains:
  - `uv` project with `pyproject.toml`, src layout `src/pitv_hub/`
  - entry points `pitv-hub` and `pitvctl`
  - Python ≥3.11 (target 3.13). `[fake]`
- [x] Dev deps: pytest, pytest-asyncio, httpx, websockets, mypy, ruff. Runtime deps: fastapi, uvicorn[standard], pydantic>=2, typer, pyyaml, zeroconf. Optional extra `[linux]`: evdev. `[fake]`
- [x] `uv run pytest`, `uv run ruff check .` and `uv run mypy --strict src` all pass on macOS and Linux. `[fake]`
- [x] `Makefile` (or `justfile`) with targets `test`, `lint`, `typecheck`, `fake`. `[fake]`

### E02-S02 — Configuration

Acceptance criteria:

- [x] Pydantic models for `config.yaml`, `apps.yaml` and `actions.yaml`, matching `architecture.md` §3.4, with defaults. A missing file falls back to defaults. `[fake]`
- [x] `PITV_CONFIG_DIR` overrides `~/.config/pitv`. On first run the hub writes `config.yaml` with a generated `hub.id`. `[fake]`
- [x] Validation errors name the file and the field path, and the hub exits non-zero at startup. On reload, an invalid file is rejected and the old config is kept. `[fake]`
- [x] Reload happens on `SIGHUP`, `pitvctl reload` or a file change (debounced 500 ms). It emits `apps_changed`/`actions_changed` with incremented versions. `[fake]`

### E02-S03 — Backend interfaces, fakes and factory

Acceptance criteria:

- [x] `backends/base.py` defines `typing.Protocol` interfaces for every backend in `architecture.md` §3.1. `[fake]`
- [x] `backends/fake/` implements all of them. Fakes record calls (inspectable in tests). Fake player: playback starts 1 s after `start`, position advances 1 s per second, the video ends at a configurable duration (default 120 s). `[fake]`
- [x] `pitv-hub --fake` (or `PITV_FAKE=1`) selects the fakes. The real backends are imported lazily, so the hub starts on macOS without evdev. `[fake]`

### E02-S04 — HTTP + WebSocket server and event bus

Acceptance criteria:

- [x] FastAPI app serves `GET /api/v1/info` and the WebSocket at `/api/v1/ws` exactly as in `api-protocol.md`. `[fake]`
- [x] WebSocket session:
  - sends `hello` with a full state snapshot
  - dispatches `cmd` messages through a registry: unknown → `unknown_command`; validation errors → `invalid_args`
  - answers `ping` with `pong`
  - closes after 15 s of silence. `[fake]`
- [x] Event bus: services publish events and every connected session receives them. Each session has a bounded send queue: when it is full, pointer-related and position events are dropped first and the slow client is logged. `[fake]`
- [x] `protocol/fixtures/` created with fixtures for every message type defined so far. A pytest validates each against the models. `[fake]`
- [x] Hub processing time for a no-op command is ≤5 ms p95 in an automated test (NFR-PERF-01 hub share). `[fake]`

### E02-S05 — Pairing, tokens, auth and source filter

Acceptance criteria:

- [x] `POST /pair/start` and `/pair/confirm` implement FR-SEC-02: 6-digit code, 120 s expiry, 5 attempts, 60 s lockout, 3 starts/min/IP. The code is shown through `OverlayBackend.pairing_code`; the fake records it. `[fake]`
- [x] Tokens are 32 random bytes (base64url). Only their SHA-256 hashes are stored, in `devices.json` (mode 0600, atomic writes). `[fake]`
- [x] Bearer auth on every non-exempt endpoint and on the WebSocket upgrade:
  - missing/invalid token → 401
  - a revoked device's live connections close with code 4401
  - `last_seen` is updated at most once a minute. `[fake]`
- [x] Source filter allows loopback, RFC 1918, IPv6 ULA/link-local and `extra_allowed_networks`, and rejects everything else with 403 (tests use a spoofed client address). `[fake]`
- [x] Device list/revoke via HTTP and `pitvctl devices list|revoke <id>`. `pitvctl devices add --name <n>` creates a token without the TV flow and prints it once (for Shortcuts, E04-S09). `[fake]`
- [x] Tokens, codes and `Authorization` headers never appear in logs (test greps captured logs). `[fake]`

### E02-S06 — mDNS advertisement

Acceptance criteria:

- [x] Installer `avahi` step writes `/etc/avahi/services/pitv.service` (type `_pitv._tcp`, port, TXT `id`, `api`, `ver`) from a template and reloads Avahi. `[device]`
- [x] Fake mode advertises the same service with python-zeroconf on the dev machine's LAN IP. `[fake]`
- [x] `dns-sd -B _pitv._tcp` on the Mac lists both the Pi and the fake hub, with correct TXT records. `[device]`

### E02-S07 — `pitvctl` CLI

Acceptance criteria:

- [x] Talks to the hub over the admin Unix socket `$XDG_RUNTIME_DIR/pitv/hub.sock`, authenticated with `admin.token` (0600). It also works over SSH (`ssh pitv pitvctl status`). `[fake]`
- [x] Commands (stubs are acceptable when a backend isn't built yet; they return a clear "not implemented" error):
  - `status`, `play <url> [--mode]`, `playback <op> [value]`
  - `key <name>|--combo`, `text <str>`, `nav home|desktop|tv`
  - `volume <op> [value]`, `launch <app>`, `action <id>`
  - `devices …`, `pair` (prints the current pairing code in the terminal, for headless setups)
  - `reload`, `logs [-f]` (wraps journalctl), `doctor`, `ytdlp-update`, `launcher render`
  - `[fake]`
- [x] `--json` output for `status`, `doctor` and `devices list`. `[fake]`

### E02-S08 — `pitvctl doctor`

Acceptance criteria:

- [x] Each check has an id, a result (ok/warn/fail) and a one-line fix hint. The exit code is non-zero if any check fails. `[fake]` (fake mode reports "skipped" for hardware checks)
- [x] Checks:
  - session type is wayland; labwc running; `WAYLAND_DISPLAY` visible to the hub
  - `/dev/uinput` writable; `wtype` works (no-op); `wlrctl toplevel list` works
  - versions of mpv, yt-dlp and Deno; yt-dlp detects the JS runtime
  - `/dev/cec*` present and the TV answers a power-status request
  - PipeWire default sink is HDMI; Avahi service file present
  - launcher and overlay running; UxPlay unit state
  - `vcgencmd get_throttled` = 0x0 (warn otherwise); CPU temperature
  - free disk > 2 GB; hub port listening; timer active
  - `[device]`
- [x] Runs in under 10 s on the Pi. `[device]`

### E02-S09 — systemd unit and logging

Acceptance criteria:

- [x] `pi/systemd/pitv-hub.service`:
  - `PartOf=pitv-session.target`, `Restart=on-failure`, `RestartSec=2`
  - `PATH` includes `~/.local/bin` and `~/.deno/bin`
  - `ExecStart` runs the hub from the deployed `uv` environment
- [x] Logs are logfmt lines on stdout (journald), with level, component, request id and duration. A per-minute summary logs command latency p50/p95 and pointer msg/s. `[fake]`
- [x] Killing the hub process (`kill -9`) restarts it within 3 s, and clients reconnect. `[device]`
- [x] Idle hub: <1% CPU, <100 MB RSS over 10 minutes (NFR-PERF-05). `[device]`

## Implementation notes

- **2026-12-07 · E02-S01…S09 · hub core built, fake-verified.**
  - `hub/` uv project (py>=3.11): config (pydantic, strict, hot reload via mtime poll+SIGHUP+`pitvctl reload`), backend Protocols + fakes + `Unavailable` placeholders for real backends, event bus with bounded per-session queues, pairing/device store (hashed tokens, 0600), source filter, bearer auth, WS session (hello/cmd/ping/idle 15s -> close 4408, rate limit 50/s), admin Unix socket (`hub.sock`, admin.token), `pitvctl`, `doctor`, logfmt logging with redaction, mDNS (fake mode), fixtures in `protocol/fixtures` (+ `index.json`).
  - 169 tests, ruff + `mypy --strict` clean, coverage 86% (api/ >=92%, services/ >=85%).
  - Decisions: every catalog command is registered as a `not_implemented` stub (new error code, HTTP 501, added to api-protocol.md) until its epic lands; `pitvctl` sends commands over the admin socket via the same WS pipeline; doctor runs inside the hub (has the session env) with a local fallback when the hub is down; hub unit runs `.venv/bin/pitv-hub` directly.
  - Awaiting `[device]`: Avahi file + `dns-sd -B _pitv._tcp` (S06), doctor on the Pi <10 s (S08), `kill -9` restart <3 s and idle <1% CPU/<100 MB RSS (S09). Fake hub mDNS: verify with `dns-sd -B _pitv._tcp` on the Mac while `pitv-hub --fake` runs.
  - Known: `tests/test_main.py::test_startup...` failed once under full-suite load (subprocess timing); passed on 5 reruns.

- **2026-12-18 · E02 `[device]` checks on the real Pi.**
  - **Avahi / dns-sd:** `/etc/avahi/services/pitv.service` is present with `_pitv._tcp`, port 8765 and TXT `id`, `api=1`, `ver=0.1.0`; `dns-sd -L "Pi TV" _pitv._tcp local` on the Mac resolves it to `pitv.local.:8765` with those TXT records. (Other "Pi TV test <id>" instances also show on the network; they come from test hubs, not from the Pi.)
  - **doctor:** every check in the list exists and runs (wayland, labwc, `WAYLAND_DISPLAY`, uinput, wtype, wlrctl, mpv/yt-dlp/deno versions, JS runtime, CEC, PipeWire sink, Avahi file, launcher, overlay, UxPlay, throttled, temperature, disk, port, timers, plus the new Bluetooth line). It took **1.3 s**. Warnings: the TV does not answer CEC (known), UxPlay inactive (optional).
  - **Idle footprint:** 0.87 % CPU and 62 MB with one client for 2 minutes (`tools/perf/idle.py --clients 1 --admin`); the 10-minute run earlier (E14 notes) gave 0.6 % and 61.8 MB. Both under the targets.
  - **`kill -9` restart: not ticked.** Killed at 14:20:57; systemd scheduled the restart 2 s later (`RestartSec=2`, a new pid at 14:20:59) and the hub was listening at 14:21:02.6, **5.6 s** after the kill (Python start-up takes about 3 s on the Pi). Decision for the owner: accept "restarts within 3 s" as "restart begins within 3 s", or lower `RestartSec` to 1 (ready in about 4.5 s). Clients reconnect by themselves (E15/E09 reconnect logic).

- **2026-12-18 · decision (owner):** the `kill -9` criterion is accepted as "the restart begins within 3 s" (2 s systemd `RestartSec`; the hub listens again after 5.6 s). No change to the unit file.
