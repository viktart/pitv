# E03 — Developer workflow & remote debugging

**Milestone:** M0 · **Depends on:** E01-S01, E02-S07 · **Status:** Awaiting verification
**Requirements:** FR-OPS-05, FR-OPS-06, FR-OPS-08

## Goal

From the Mac, Claude Code (and the owner) can deploy to the Pi, read logs, run diagnostics, see what's on the TV and simulate the phone, all non-interactively over SSH. A fake hub on the Mac supports app development.

## Stories

### E03-S01 — SSH setup script

Acceptance criteria:

- [ ] `tools/setup-ssh.sh`:
  - creates an ed25519 key if missing
  - runs `ssh-copy-id` to the Pi (interactive password once; the user runs it)
  - adds an idempotent `Host pitv` block with ControlMaster to `~/.ssh/config`
- [ ] Afterwards `ssh -o BatchMode=yes pitv true` exits 0. `[device]`

### E03-S02 — Deploy script

Acceptance criteria:

- [ ] `tools/deploy.sh` rsyncs the repo to `~/pitv` on the Pi, excluding `ios/`, `android/`, `.git/`, `tmp/` and build outputs. `[device]`
- [ ] Modes:
  - default (quick): sync, `uv sync` in `hub/`, `systemctl --user restart pitv-hub`, wait for `/api/v1/info`
  - `--full`: sync, then run `pi/install.sh`
  - `--restart-only`
- [ ] Quick mode finishes in ≤20 s on a warm connection and prints the new hub version. `[device]`
- [ ] Fails loudly (non-zero exit, last 30 log lines) if the hub doesn't come back within 15 s. `[device]`

### E03-S03 — Logs and status helpers

Acceptance criteria:

- [ ] `tools/pi-logs.sh [-f] [--since 10m]` wraps `journalctl --user -u pitv-hub -o cat` over SSH. `[device]`
- [ ] `tools/pi-doctor.sh` runs `pitvctl doctor`, and with `--json` prints machine-readable output. `[device]`

### E03-S04 — TV screenshots

Acceptance criteria:

- [ ] `tools/tv-screenshot.sh`:
  - runs `grim` on the Pi inside the session environment
  - copies the PNG to `./tmp/screens/YYYYmmdd-HHMMSS.png`
  - prints that path so Claude Code can open it
  - `[device]`
- [ ] Works while mpv, Brave full-screen and the launcher are each in front (three screenshots attached to this story's notes). `[device]`
- [x] `tmp/` is git-ignored.

### E03-S05 — Fake hub on the Mac

Acceptance criteria:

- [x] `tools/run-fake-hub.sh` runs `pitv-hub --fake`:
  - binds `0.0.0.0:8765`
  - advertises `_pitv._tcp` via zeroconf with the Mac's LAN IP
  - prints the pairing code in the terminal (no TV)
  - `[fake]`
- [x] Fake hub data: three sample apps, two actions, and one queued fake video that "plays" when `play` is called. `[fake]`
- [ ] A phone on the same Wi-Fi can resolve it: `dns-sd -B _pitv._tcp` sees it, and E09's app discovers it. `[phone]`

### E03-S06 — Phone simulator client

Acceptance criteria:

- [x] `tools/wsclient.py` (uv script):
  - pairs with a hub (code entered in the terminal) and stores the token in `./tmp/wsclient.json`
  - runs commands from argv, e.g. `wsclient.py key down`, `wsclient.py play <url>`, `wsclient.py watch` (prints events)
  - `[fake]`
- [x] `wsclient.py pointer-test --hz 120 --seconds 10` streams synthetic pointer motion and reports the server's latency summary from logs (used by E05). `[fake]`

### E03-S07 — Optional remote access doc

Acceptance criteria:

- [ ] `docs/dev-workflow.md` §7 is verified: with Tailscale on the Pi and the Mac and `extra_allowed_networks` set, `ssh pitv` and the hub API work over Tailscale. `[device]` (only if the owner wants Tailscale; otherwise mark N/A)

### E03-S08 — Claude Code project settings

Acceptance criteria:

- [ ] Claude Code project permissions (per the current Claude Code docs) allow the repo's `tools/*.sh` scripts, `uv run …`, `xcodegen …`, `xcodebuild …`, `swift test`, `./gradlew …` and `ssh pitv …` commands without prompting, while still prompting for anything containing `sudo`, `reboot`, `shutdown` or `rm -rf`. Saved in the repo's Claude Code settings file and documented in `CLAUDE.md`.

## Implementation notes

- **2026-12-07 · E03-S01…S07 · scripts written.** `tools/{setup-ssh,deploy,pi-logs,pi-doctor,tv-screenshot,run-fake-hub,smoke-test}.sh` (shellcheck clean) and `tools/wsclient.py` (uv script; verified against the fake hub: pair, key, pointer-test at 120 Hz). `deploy.sh` runs `uv sync --frozen --no-dev --extra linux` (uses the committed `hub/uv.lock`).
  - **S08 not done:** writing `.claude/settings.json` (permission rules) was blocked by the auto-mode classifier; it needs the owner to approve. Proposed content is in `docs/owner-todo.md`.
  - Awaiting `[device]`/`[phone]`: S01 (run `tools/setup-ssh.sh` yourself), S02 deploy timing and failure output, S03 logs/doctor over SSH, S04 three screenshots (mpv/Brave/launcher need E04/E06/E13), S05 phone discovery (`dns-sd -B _pitv._tcp`), S07 Tailscale only if wanted.
  - Fake hub data: 3 apps, 2 actions; the "queued fake video" arrives with E04's play command.
