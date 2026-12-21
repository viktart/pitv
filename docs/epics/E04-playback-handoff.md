# E04 — Video handoff & playback

**Milestone:** M1 · **Depends on:** E01, E02 · **Status:** In progress (hub side done; `[device]`/`[phone]`/`[manual]` pending)
**Requirements:** FR-PLAY-01…15, FR-INPUT-02, FR-TV-06, FR-SHARE-05, NFR-PERF-03, NFR-PERF-04

## Goal

A URL sent to the hub plays full-screen in mpv at TV resolution, smoothly, with remote control and live now-playing state. It returns to the previous screen when done.

## Stories

### E04-S01 — Spike: mpv/yt-dlp baseline on Pi 5

As the developer, I want measured settings before writing the player backend.

Acceptance criteria:

- [ ] Test matrix on the Pi with a 1080p30 and a 1080p60 YouTube video:
  - codecs avc1 / vp9 / av01
  - speeds 1.0× / 1.25×
  - VO `gpu-next` / `gpu` / `dmabuf-wayland`
- [ ] Recorded per cell:
  - `frame-drop-count` + `decoder-frame-drop-count` over 60 s
  - average CPU %
  - time from start to first frame
  - `[device]`
- [x] HEVC hardware decode verified on a local HEVC file; the working `hwdec` value is recorded. `[device]`
- [ ] Findings and the chosen `mpv.conf` values are written under ADR-002. The chosen config meets NFR-PERF-04 for avc1 1080p30/60 at 1.0× and 1.25×, or the gap is documented and agreed with the owner. `[device]`

### E04-S02 — mpv configuration package

Acceptance criteria:

- [x] `pi/mpv/mpv.conf`: values from S01, plus `fs`, `force-window=immediate`, `keep-open=no`, `stop-screensaver=yes`, a TV-sized OSD (font ≥40 px at 1080p), `osd-on-seek=msg-bar`. `[device]`
- [x] `pi/mpv/input.conf` implements FR-INPUT-02: Left/Right ±`seek_step_s`, Enter/Space toggle pause, Esc quit, Up/Down show progress. `[device]`
- [x] Installer `mpv` step copies these to `~/.config/mpv/`. `[device]`
- [ ] With the remote keys from E05, D-pad behavior in mpv matches FR-INPUT-02. `[manual]`

### E04-S03 — Player backend (mpv JSON IPC)

Acceptance criteria:

- [ ] `backends/mpv.py`:
  - spawns mpv with `--input-ipc-server=$XDG_RUNTIME_DIR/pitv/mpv.sock`, `--ytdl-format=<built string>` and `--script-opts=ytdl_hook-ytdl_path=<yt-dlp path>`
  - connects to the socket with retry
  - sends commands with `request_id` and awaits replies
  - `[fake]` (unit tests with a mock socket server), `[device]`
- [x] Observes `time-pos`, `duration`, `pause`, `speed`, `media-title`, `playlist`, `playlist-pos`, `eof-reached`, `demuxer-via-network` and `idle-active`. Subscribes to `log-message` at level `warn`. `[fake]`
- [x] Detects process exit (normal, error or crash) and emits `ended(reason)`. A crash never takes down the hub (NFR-REL-01). `[fake]`
- [x] The format string builder turns `max_height` + `codec_preference` + TV output height into the string in `architecture.md` §5.2 (unit tests cover each preference order). `[fake]`

### E04-S04 — URL router

Acceptance criteria:

- [x] Implements `architecture.md` §5.1. A fixture list of ≥30 URLs with expected normalized URL and class passes. It covers:
  - YouTube watch / youtu.be / Shorts / live / music / playlist / `&list=` with `playlist_behavior`
  - `t=` preservation and tracking parameter stripping
  - Vimeo
  - direct mp4/m3u8
  - text with a URL embedded in a sentence
  - a non-video article → browser
  - garbage → `unsupported_url`
  - `[fake]`
- [ ] Classification uses in-process `yt_dlp` extractors (excluding Generic) without any network access, in ≤50 ms per URL on the Pi. `[device]`

### E04-S05 — Play endpoint and command

Acceptance criteria:

- [x] `POST /api/v1/play` and WS `play` behave as in `api-protocol.md`, with modes auto/now/queue/browser and the default mode from config. `[fake]`
- [ ] The TV shows "Loading…" ≤500 ms after the request, via mpv's immediate window + OSD or `pitv-overlay`. `[device]`
- [ ] `browser` mode (and `auto` for non-playable URLs) opens the URL in the default browser from `config.browser`. `[device]`
- [ ] A toast "Received from <device name>" appears on the TV (if the overlay is available). `[device]`
- [ ] Share → first frame meets NFR-PERF-03 (`tools/perf/share_to_frame.py`). `[device]`

### E04-S06 — Now-playing state

Acceptance criteria:

- [ ] `evt playback` matches the protocol:
  - `status` transitions loading → playing ⇄ paused → idle, or error
  - position at 1 Hz while playing; other changes immediately
  - `[fake]`
- [x] Title and thumbnail come from YouTube oEmbed (one HTTP call, 2 s timeout, cached per URL), falling back to mpv `media-title`. `[fake]` (mock HTTP)
- [ ] Live streams report `live: true` and `duration: null`. `[device]`

### E04-S07 — Playback controls and queue

Acceptance criteria:

- [x] WS `playback` ops toggle/play/pause/stop/seek/seek_to/speed/next work. Speed is clamped to 0.25–3.0, and pitch correction stays on (mpv default scaletempo2). `[fake]`, `[device]`
- [ ] WS `queue` ops list/remove/clear/move map to the mpv playlist. "Add to queue" appends. When the last item ends, mpv exits and the previous window is visible (FR-PLAY-06, FR-TV-06). `[fake]`, `[device]`
- [ ] `nav home` with `home_behavior: stop` stops playback. With `background`, the video keeps playing behind the launcher with audio, and the phone can still control it. `[device]`

### E04-S08 — Errors and yt-dlp auto-repair

Acceptance criteria:

- [x] An extraction failure (detected from `log-message`/exit status) makes the hub run the yt-dlp update once (rate limit: once per 6 h) and retry the same URL once. `[fake]` (simulated failure)
- [ ] On a final failure:
  - the TV overlay shows a readable error for 5 s
  - `evt playback` has `status: error` with a code/message
  - an HTTP `/play` caller still got its 202; the error arrives as an event and a toast
  - `[fake]`, `[manual]`
- [ ] A network loss during playback shows mpv's buffering state and doesn't crash; status is reported as `loading`. `[device]`

### E04-S09 — Interim share path (no app yet)

As the owner, I want to share from Brave on my phones before the native app exists (FR-SHARE-05).

Acceptance criteria:

- [x] `docs/interim-share.md` gives step-by-step instructions:
  - **iOS Shortcut:** accepts URLs/text from the Share Sheet → Get Contents of URL (POST `http://pitv.local:8765/api/v1/play`, JSON body, `Authorization: Bearer <token>`) → Show Notification.
  - **Android HTTP Shortcuts:** "Send to Pi TV" share target with the same request.
  - Token from `pitvctl devices add --name "iPhone Shortcut"`.
  - Optional: remote-control shortcuts calling `pitvctl` commands, e.g. via KDE Connect "Run command" buttons for Home/Back/Play.
- [ ] Sharing from Brave on iOS and on Android plays on the TV. `[phone]`

### E04-S10 — Wake TV on play

Acceptance criteria:

- [ ] When `tv.wake_on_play` is true and CEC reports the TV off or another input active, play first wakes the TV and makes the Pi the active source (E07-S03), then starts playback. `[device]`
- [x] If CEC is unavailable, playback proceeds and a debug-level log notes it. `[fake]`

### E04-S11 — SponsorBlock

Acceptance criteria:

- [ ] A SponsorBlock mpv script is chosen (prefer a Lua + curl variant with no extra runtime), installed by the `mpv` step, and configured from `playback.sponsorblock`. The choice is recorded in ADR-002 notes. `[device]`
- [x] The per-request `sponsorblock` flag overrides the config default, passed via `--script-opts`. `[fake]`
- [ ] A video with known sponsor segments skips them and shows an OSD message "Skipped sponsor". `[manual]`

### E04-S12 — Could: subtitles, audio tracks, resume

Acceptance criteria:

- [ ] `playback` ops `subtitles` (cycle/off) and `audio_track` (next) work. `[device]` (E13-S11 part B adds track lists and `select_track` for mpv, the same menus as for page video. This box is checked together with that story's device check.)
- [ ] Optional resume: the position per normalized URL is stored on stop (if >60 s in and >60 s from the end) and offered via a `resume_from` field in `evt playback`. `[fake]`

### E04-S13 — Pi TV's own mpv 0.42 (owner request, 2026-12-19, ADR-021)

As the owner, I want direct YouTube streams to start fast and play at full speed, which Trixie's mpv 0.40 cannot do (ADR-020).

Acceptance criteria:

- [x] Opt-in installer steps `mpv-deps` (apt, sudo) and `mpv-build` (no sudo) build mpv v0.42.0 with libplacebo v7.387.0 from pinned commits into `~/.local/opt/mpv`, against the Raspberry Pi FFmpeg, without X11 and without `-rdynamic`; the system mpv stays; `pi/uninstall.sh` removes the build. `[fake]` (`pi/tests/run.sh`)
- [x] The hub uses `~/.local/opt/mpv/bin/mpv` when it exists (`PITV_MPV` overrides), passes `--curl-max-request-size` only to an mpv that lists it, keeps `ytdl_hook-all_formats=no`, and `pitvctl doctor` names the binary. `[fake]`
- [x] Built on the Pi; `pitvctl doctor` reports mpv 0.42.0 at `~/.local/opt/mpv/bin/mpv`. `[device]`
- [x] Same picture path as with 0.40: `vo=gpu-next` full screen on labwc, HEVC with `hwdec-current=drm`, the TV-sized OSD and the remote keys of `input.conf`. `[device]`
- [x] NFR-PERF-04 for 1080p60 avc1 at 1.0x (`tools/perf/frames.py`): 0.03 %, and all four cases pass. `[device]`
- [x] YouTube, headless on the Pi: direct streams wait for `available_at` (yes) and use 10 MiB requests (no: mpv keeps its curl backend off with FFmpeg 7.1, ADR-021); success rate and time to first frame measured for direct and HLS; `prefer_hls` stays true, written into ADR-021. `[device]`
- [x] `tools/perf/share_to_frame.py` re-measured (NFR-PERF-03): p50 2.93 s, p90 3.13 s. `[device]`

## Implementation notes

- **2026-12-08 · S03–S08, S10, S11 (hub side).** Added `backends/mpv.py` (JSON IPC, injectable spawner), `backends/process.py`, `formats.py`, `services/url_router.py`, `services/playback.py` (play/playback/queue commands, oEmbed metadata, resume file, yt-dlp update+retry once per 6 h, CEC wake). Tests: `test_mpv_backend` (mock IPC server), `test_url_router` (31 URLs, format builder), `test_playback` (fake player).
  - Ticked only `[fake]`/unit criteria. Not ticked: S01/S02 (need the Pi), S03 criteria 43 (real mpv), S07 queue-end window and `home_behavior` (E06 wires `nav home` to `PlaybackService.on_home`), S09 `docs/interim-share.md` (not written yet), S12 resume (implemented, untested), all `[device]` items.
  - SponsorBlock script option names (`sponsorblock_minimal-*`) are an assumption; confirm when the script is chosen on the Pi.
  - `playback`/`queue` have no HTTP routes, only WS/CLI commands, as in the protocol doc.

- **2026-12-08 · E04-S01 (partial, on the real Pi).** Measured 1080p60 avc1/vp9/av01 on `gpu`, `gpu-next` and `dmabuf-wayland`, plus 1.25x, and HEVC hardware decode. Key finding: mpv's default `vo=gpu` drops about 37% of 1080p60 frames with no decoder drops; `vo=gpu-next` drops 0 for avc1 and vp9 and 7% for av01. Use `vo=gpu-next`, `hwdec=auto-safe` (HEVC decodes in hardware as `drm`). Details and numbers in ADR-002. HEVC box ticked; the matrix, per-cell 60 s metrics and the final mpv.conf box stay open. Scripts used: `tools/perf/mpv-baseline.sh`.

- **2026-12-08 · E04 on the real Pi.** First real playback through the hub failed twice: (1) mpv exited with status 1 because SponsorBlock categories were joined with commas inside `--script-opts` (fixed with mpv's `%N%` length-prefix quoting; mpv's messages now go to `~/.local/state/pitv/mpv.log`), and (2) every YouTube video stayed "live" because `duration` arrives after the first `time-pos` (fixed). After that: play, pause, toggle, seek, speed, queue state and volume all work through `pitvctl`; remote keys in mpv work (Enter pauses, Right seeks +10 s). **E04-S02:** `pi/mpv/mpv.conf.block` and `input.conf.block` plus installer step `mpv` (marker blocks; the files are in `~/.config/mpv/`). `profile=fast` gave 0 dropped frames over 62 s at 1080p60 for avc1, vp9 and av01 (default profile: ~2.5%). Gap: 1080p60 at 1.25x drops ~20% (panel limit), see ADR-002. Boxes ticked: S02 conf, input.conf and installer step. Still open: NFR-PERF-04 acceptance, S01 matrix cells, first-frame latency, router timing, S05 device boxes.

- **2026-12-08 · E04 timings on the Pi.** Router 0.1 ms per URL (host table, not in-process yt-dlp: `yt_dlp` is not in the hub venv, so the E04-S04 "in-process extractors" box stays open). Share to first frame: mpv shows the first frame ~5.0 s after start, of which yt-dlp extraction is 4.5 s; hub request to first position about 5.5-6 s. NFR-PERF-03 (<=5 s p50) is therefore missed by ~0.5-1 s; see the E14 notes for the options. No play-request "Loading..." overlay measured yet.

- **2026-12-19 · YouTube playback failures and the "Updating yt-dlp…" text (owner report), ADR-020.** Reproduced through the hub: 3 of 4 music videos failed (Rick Astley, Gangnam Style, Despacito), plain videos played. mpv's own log showed `HTTP error 403 Forbidden` on the googlevideo stream URL; the hub reported only "mpv exited with status 2" and then updated yt-dlp, which could not help. Cause: stream URLs from yt-dlp's default `tv_samsung` client (and, for large ranges, some `visionos` ones) are refused without a PO token. Fixes: `visionos` client in `pi/mpv/mpv.conf.block` (applied to the Pi on 2026-12-19 with `install.sh --only mpv`, no hub restart; 90 % of mpv runs play against 35 %); hub code (**not deployed yet**: it restarts the hub, which would end the third 24 h soak; deploy after about 12:12 on 12-20): a refused stream gets up to two fresh extractions without an yt-dlp update, resuming where it was; the loading text is cleared on the first frame. Tests: `test_refused_stream_extracts_again_without_updating_ytdlp`, `test_refused_stream_in_the_middle_resumes_where_it_was`, `test_loading_text_is_taken_down_when_the_first_frame_arrives` (all fail without the change). Open: PO token provider (owner's decision, ADR-020); re-measure `share_to_frame.py` (extraction is faster with `visionos`); the `pitvctl ytdlp-update` and the daily timer are unchanged.
- **2026-12-19 · ADR-020 deployed; PO token provider tried.** Hub fix deployed with `tools/deploy.sh` (the soak was stopped for it: the owner postponed the soak to the very end of development, since the hub restarts often). 16 of 16 plays succeeded afterwards (earlier: 5 of 8 in a similar set), `share_to_frame.py` p50 2.38 s, p90 9.5 s (retries). The bgutil PO token provider was installed, works, and makes no difference for the clients that give direct URLs (details in ADR-020); it was removed again. Follow-ups: the p90 of NFR-PERF-03 is 9.5 s against 8 s (retries cost 3 to 5 s each; a cheaper retry would be to start the second extraction while mpv is still failing, not built); `~/bgutil-ytdlp-pot-provider` on the Pi can be deleted.
- **2026-12-19 · YouTube research (owner request): HLS first, ADR-020 amended.** Found why direct YouTube streams misbehave on mpv 0.40 / FFmpeg 7.1: yt-dlp's `available_at` (default-client URLs are refused for ~3 s, mpv < 0.42 does not wait) and throttled open-ended requests (~0.8 MB/s against 30-97 MB/s in 10 MiB ranges); details in ADR-020. Headless mpv on the Pi (no picture or sound): `visionos` HLS 17 of 17, direct 2 of 5; HLS time to first frame ~3.4 s against ~2 s; 2x speed stalls with direct streams, not with HLS. Changes: `formats.py` tries HLS before the direct stream for each codec (`playback.prefer_hls`, default true); the last retry switches to the other kind of stream instead of yt-dlp's default client (which nearly always failed: `available_at`); an `eof` after a refused stream more than 10 s before the end now counts as a refused stream, because FFmpeg skips refused HLS segments and mpv then exits 0 (measured with a doctored playlist). Tests: `test_hls_is_tried_before_the_direct_stream_of_the_same_codec`, `test_without_hls_the_format_has_only_direct_streams`, `test_refused_stream_extracts_again_without_updating_ytdlp` (now asserts the last retry), `test_hls_cut_short_by_refused_segments_extracts_again_and_resumes` (fails without the fix), `test_video_played_to_the_end_ends_normally_despite_a_skipped_segment`. Deployed; one play through the hub on the TV used HLS (1080p avc1, screenshot checked, no 403). A paired phone paused it during the check, so no timing was taken. Open: re-measure `share_to_frame.py` (p50 expected ~3.7 s, p90 should drop); mpv ≥ 0.42 is the owner's call (ADR-020 follow-up).

- **2026-12-19 · E04-S13 (part 1, offline): mpv 0.42 build steps and hub support (ADR-021).** `pi/install.sh` opt-in steps `mpv-deps` and `mpv-build` (pinned mpv `v0.42.0` and libplacebo `v7.387.0`, static libplacebo subproject, `cplugins` off, X11 off; installed into `~/.local/opt/mpv`, staged and swapped). Checked on the Pi without changing it: all 30 build packages exist on Trixie at the needed versions (meson 1.7, wayland 1.24, wayland-protocols 1.47, Vulkan 1.4.309, curl 8.14, Raspberry Pi FFmpeg 7.1.6 -dev), 94 packages in total with dependencies and none for X11 (`apt-get -s`); the system libavfilter links libplacebo, hence no `-rdynamic`. Hub: `paths.mpv_binary()`, a one-time `--list-options` probe in `MpvBackend` (adds `--curl-max-request-size=10485760` only for an mpv that has it: mpv 0.40 exits on an unknown option), `ytdl_hook-all_formats=no` always, doctor shows the path. The mapping from yt-dlp's `http_chunk_size` to the request size is only on mpv master, not in 0.42.0, so the hub sets it. Tests: `pi/tests/run.sh` (8 new checks), `test_mpv_argv.py` (5), `test_options_are_probed_once_and_the_new_curl_option_is_used`. Next: the owner runs `mpv-deps` (sudo), then the build and the device checks.
- **2026-12-19 · E04-S13 (part 2, on the Pi, headless).** The owner ran `mpv-deps`; `mpv-build` took 75 s (55 s for a rebuild), 7.3 MB, and a second run is a no-op. Two surprises, both in ADR-021: (1) the binary still exports the 64 libplacebo functions that the system libavfilter imports (GNU ld exports them even with `--exclude-libs`, tried and dropped; harmless, only FFmpeg's libplacebo filter uses them); (2) mpv 0.42.0 keeps its curl backend off with libavformat < 62.15.101 because of an FFmpeg nested-I/O cleanup bug, so `--curl-max-request-size` does nothing on the Pi (local Range server: one `bytes=0-` request; YouTube still 0.8 MB/s). Forcing it with `--curl-enabled=yes` splits requests and fills the cache at 34-54 MB/s, but is not done (the bug hits failed or aborted opens). Headless YouTube on 0.42: HLS 8 of 8, first frame median ~2.8 s (0.40: ~3.4 s; 0.42 reads each HLS playlist once instead of twice); direct 6 of 9 (bad-extraction 403s, as on 0.40). `prefer_hls` stays true. The build stamp now includes a digest of the meson options. Still open: the TV checks (picture path, HEVC, dropped frames, share_to_frame). The hub keeps the system mpv until its next restart, then it picks 0.42.
- **2026-12-19 · E04-S13 (part 3, on the TV).** Hub deployed: it runs `~/.local/opt/mpv/bin/mpv` with `--curl-max-request-size` and `ytdl_hook-all_formats=no`. YouTube through the hub: `gpu-next` on `waylandvk`, full screen 1080p60 H.264 over HLS, 0 dropped, PipeWire audio; every `mpv.conf` option accepted; seek OSD shown TV-sized (screenshot); remote Right seeks, Enter pauses and resumes. `frames.py` (now runs the hub's mpv and prints vo and hwdec): pass, 0.03 % at 1080p60, CPU 19 % (0.40: 23 %). `share_to_frame.py`: p50 2.93 s, p90 3.13 s, 10 of 10. Two findings: (1) **HEVC decodes in hardware but as `drm-copy`** (0.40: `drm`, no copy): mpv compiles its libplacebo dmabuf interop only with the VA-API feature, which the build had off; the installer now enables VA-API (DRM and Wayland, not X11) and needs `libva-dev` (3 packages, `apt-get -s`), so `mpv-deps` must run once more (sudo). (2) **Xwayland on the first video**, with 0.40 and 0.42 alike: for H.264, `hwdec=auto-safe` probed CUDA, VA-API and VDPAU, and FFmpeg's VDPAU probe opened X display `:0`, which made labwc start Xwayland (86 MB) and keep it after mpv ended. `hwdec-codecs=hevc` in `mpv.conf.block` stops the probes (checked: none left, first frame unchanged, HEVC still in hardware); applied with `install.sh --only mpv`. The Xwayland started during this check is still running (not stopped: not ours to stop; it goes with the next login). Tests: `pi/tests/run.sh` checks VA-API stays on.
- **2026-12-20 · E04-S13 (part 4, done).** The owner ran `mpv-deps` again (`libva-dev` installed); rebuilt with `install.sh --only mpv-build` and restarted the hub. `ldd` shows `libva`/`libva-drm`/`libva-wayland` linked (`libva-x11` too, pulled in as libva's own runtime-loadable winsys backend, not mpv's X11 video output, which stays off). Checked on the TV with a synthetic 1080p30 HEVC clip (`ffmpeg testsrc`, no real file was left from E04-S01): `hwdec-current=drm`, `hwdec-interop=drmprime`, `current-vo=gpu-next` — the same zero-copy path as mpv 0.40. All E04-S13 boxes now ticked; ADR-021 status updated to Accepted.
