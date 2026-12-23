# E08 — Quick actions

**Milestone:** M3 · **Depends on:** E02 · **Status:** Done (hub side tested; `[device]` checks verified on the real Pi 2026-12-18)
**Requirements:** FR-ACT-01…04, FR-SEC-06, NFR-SEC-01

## Goal

The owner defines commands in `actions.yaml`, and any paired phone can run them safely inside the desktop session, seeing the results.

## Stories

### E08-S01 — Actions schema

Acceptance criteria:

- [x] Fields:
  - `id`, `title`, `icon`, `group` (optional)
  - `command` (argv list) **or** `shell` (string, run with `bash -lc`; allowed but flagged in docs)
  - `confirm` (bool), `timeout_s` (default 30, max 3600)
  - `output` ∈ `none` | `toast` | `sheet`
  - `cwd`, `env` (map)
  - `[fake]`
- [x] Validation rejects missing/duplicate ids, both or neither of `command`/`shell`, and unknown fields. Errors name the field path. `[fake]`
- [x] `pi/config/actions.example.yaml` has commented examples: update yt-dlp, terminal on TV, restart browser, connect Bluetooth headphones (script stub), run a user script from `~/bin`. `[fake]`

### E08-S02 — Action runner

Acceptance criteria:

- [x] Runs as the desktop user with the session environment (`WAYLAND_DISPLAY` etc. from the hub's environment) plus the action's `env`. GUI commands open on the TV (FR-ACT-03). `[device]`
- [x] Concurrency: one run per action id at a time; a second request returns `busy`. At most 4 runs in total. `[fake]`
- [x] Timeout kills the process group (SIGTERM, then SIGKILL after 3 s). `action_cancel` does the same. `[fake]`
- [x] Captures the last 16 KB of combined stdout/stderr and sends `evt action_finished` with exit code, duration and output tail (≤4 KB) when output ≠ none. `[fake]`
- [x] `toast` output mode also shows the first line of output (or "Done"/"Failed (code)") on the TV overlay. `[device]`
- [x] HTTP `POST /actions/{id}/run` and WS `action` behave identically. Actions with `confirm: true` require `confirm: true` in the request, otherwise `invalid_args`. `[fake]`

### E08-S03 — Built-in actions

Acceptance criteria:

- [x] Built-ins appear in the actions list with ids prefixed `sys.`:
  - `sys.update-ytdlp`
  - `sys.restart-hub` (confirm)
  - `sys.reboot` (confirm)
  - `sys.shutdown` (confirm)
  - `sys.airplay-toggle`
  - `sys.tv-off`
- [x] They can be hidden through `config.yaml` (`actions.hide_builtins: [...]`). `[fake]`

### E08-S04 — Hot reload

Acceptance criteria:

- [x] Editing `actions.yaml` on the Pi updates `/actions` within 2 s and emits `actions_changed`. An invalid edit keeps the previous list and logs the error. `[fake]`, `[device]`

## Implementation notes

- **2026-12-08 · S01–S03 (hub side).** `services/actions.py` (runner, `sys.*` built-ins, busy/4-run limit, cancel, `action_finished`, toast). `ProcessBackend.run` gained `cwd`, runs in its own process group and kills it (SIGTERM, SIGKILL after 3 s) on timeout or cancellation (tested with a real child). Action `output` mode renamed `tail` -> `sheet` to match the epic, `cwd`/`env` added to the schema; `pi/config/actions.example.yaml` validated against the schema.
  - Timeout reports exit code 124, cancel -15. `shell:` runs as `bash -lc`.
  - Not ticked: hot-reload line (E02 covers the config part; the `[device]` half remains), real device checks (GUI action opens on the TV, toast text), S01 line 16 note `hidden` is not part of actions.

- **2026-12-08 · E08 on the real Pi.** `pitvctl action terminal` opens lxterminal; `update-ytdlp` first failed with exit 127 because `pitvctl` was not on the hub's PATH, which also affects the launcher tiles (their command is `pitvctl launch <id>`). New installer step `cli` links `~/.local/bin/pitvctl` (and `/usr/local/bin/pitvctl` with sudo, so `ssh pitv pitvctl ...` works); the user link is in place on the Pi. After that `update-ytdlp` exits 0 in 1.3 s, and pressing OK on the Browser tile in the launcher (remote keys) launches Brave. Also fixed: `state.volume` and `foreground` were stale in the first snapshot of a connection (polled only while a client is subscribed); the hub now refreshes them before sending hello and `/state`. Not tested: `confirm` actions from a phone, output sheets, restart-brave.

- **2026-12-18 · E08 `[device]` checks on the real Pi.** With a temporary `~/.config/pitv/actions.yaml` (removed afterwards; the Pi had none): `pitvctl action t-gui` (`lxterminal --title=pitv-e08-test`) opened a terminal window on the TV (TV screenshot checked: the window over the launcher; `wlrctl` lists it), so a GUI command inherits the session environment (FR-ACT-03); closed it afterwards. `t-toast` (`output: toast`) put the first line of output, "hello from the action", on the TV overlay (screenshot). Hot reload: writing the file produced `config reloaded ... actions_changed=True` within about 1 s, an invalid YAML edit was logged as "config reload rejected, keeping previous configuration" and the previous action still ran, and deleting the file reloaded again. Screenshots deleted.

- **2026-12-23 · "Restart browser" removed (owner).** It only ran `pkill -f brave`, so nothing started again. It is gone from the default actions and the example file; "Close" in the apps' header does the closing now. A Pi that already has its own `actions.yaml` keeps what is in it. The real-Pi E2E confirm test uses an `e2e-confirm` action that `tools/test-e2e.sh` adds for the run.
