# E08 — Quick actions

**Milestone:** M3 · **Depends on:** E02 · **Status:** Todo
**Requirements:** FR-ACT-01…04, FR-SEC-06, NFR-SEC-01

## Goal

The owner defines commands in `actions.yaml`, and any paired phone can run them safely inside the desktop session, seeing the results.

## Stories

### E08-S01 — Actions schema

Acceptance criteria:

- [ ] Fields:
  - `id`, `title`, `icon`, `group` (optional)
  - `command` (argv list) **or** `shell` (string, run with `bash -lc`; allowed but flagged in docs)
  - `confirm` (bool), `timeout_s` (default 30, max 3600)
  - `output` ∈ `none` | `toast` | `sheet`
  - `cwd`, `env` (map)
  - `[fake]`
- [ ] Validation rejects missing/duplicate ids, both or neither of `command`/`shell`, and unknown fields. Errors name the field path. `[fake]`
- [ ] `pi/config/actions.example.yaml` has commented examples: update yt-dlp, terminal on TV, restart browser, connect Bluetooth headphones (script stub), run a user script from `~/bin`. `[fake]`

### E08-S02 — Action runner

Acceptance criteria:

- [ ] Runs as the desktop user with the session environment (`WAYLAND_DISPLAY` etc. from the hub's environment) plus the action's `env`. GUI commands open on the TV (FR-ACT-03). `[device]`
- [ ] Concurrency: one run per action id at a time; a second request returns `busy`. At most 4 runs in total. `[fake]`
- [ ] Timeout kills the process group (SIGTERM, then SIGKILL after 3 s). `action_cancel` does the same. `[fake]`
- [ ] Captures the last 16 KB of combined stdout/stderr and sends `evt action_finished` with exit code, duration and output tail (≤4 KB) when output ≠ none. `[fake]`
- [ ] `toast` output mode also shows the first line of output (or "Done"/"Failed (code)") on the TV overlay. `[device]`
- [ ] HTTP `POST /actions/{id}/run` and WS `action` behave identically. Actions with `confirm: true` require `confirm: true` in the request, otherwise `invalid_args`. `[fake]`

### E08-S03 — Built-in actions

Acceptance criteria:

- [ ] Built-ins appear in the actions list with ids prefixed `sys.`:
  - `sys.update-ytdlp`
  - `sys.restart-hub` (confirm)
  - `sys.reboot` (confirm)
  - `sys.shutdown` (confirm)
  - `sys.airplay-toggle`
  - `sys.tv-off`
- [ ] They can be hidden through `config.yaml` (`actions.hide_builtins: [...]`). `[fake]`

### E08-S04 — Hot reload

Acceptance criteria:

- [ ] Editing `actions.yaml` on the Pi updates `/actions` within 2 s and emits `actions_changed`. An invalid edit keeps the previous list and logs the error. `[fake]`, `[device]`

## Implementation notes

_(append here)_
