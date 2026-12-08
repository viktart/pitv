# Spike runbook (run once `ssh pitv` works and the first `tools/deploy.sh --full` is done)

Each block is a starting point for one spike; record results in the epic's Implementation notes and the ADR it names. Non-interactive commands only (CLAUDE.md). Items marked **owner** need a phone, a TV remote or a screen.

## E04-S01 mpv/yt-dlp baseline
```bash
ssh pitv 'yt-dlp -v --version; deno --version | head -1; mpv --version | head -1'
ssh pitv 'mpv --no-terminal --vo=gpu --hwdec=auto-safe --fs --length=30 --msg-level=all=v "ytdl://dQw4w9WgXcQ" 2>&1 | grep -iE "hwdec|dropped|vo:|vd:" | head'
# 30 s each for 1080p30 and 1080p60 videos, formats avc1 / vp9 / av01 via --ytdl-format; log "Dropped frames", CPU from: ssh pitv 'top -bn1 | head -12'
```
Record: dropped frames, CPU %, thermal (`vcgencmd measure_temp`), best default format; update ADR-002/003.

## E05-S01 input
```bash
ssh pitv 'libinput list-devices | grep -A3 -i pitv'      # after the hub created the uinput devices
ssh pitv 'pitvctl text "zażółć gęślą jaźń 😀"'            # focus Brave's URL bar, then a terminal: owner looks at the TV
ssh pitv 'timeout 5 libinput debug-events --show-keycodes' # timestamps vs. emit time for latency
ssh pitv 'pitvctl key down'
```
Pointer acceleration: send fixed `m` steps with `tools/wsclient.py` and compare cursor travel via screenshots (`tools/tv-screenshot.sh`); if accelerated, add a `<device name="pitv-pointer"><libinput><pointerAcceleration>0</pointerAcceleration><accelProfile>flat</accelProfile></libinput></device>` block to labwc `rc.xml` inside the pitv marker block. Record in ADR-005.

## E06-S01 launcher and window control
```bash
ssh pitv 'which flex-launcher || echo missing'; ssh pitv 'systemctl --user status pitv-hub | head -5'
ssh pitv 'wlrctl toplevel list'; ssh pitv 'wlrctl toplevel focus app_id:pitv-launcher'
ssh pitv 'ps -o rss,pcpu,cmd -C flex-launcher'      # idle RSS/CPU, target <80 MB, ~0%
```
Repeat list/focus/minimize/close/fullscreen for mpv, brave-browser, chromium, UxPlay, steamlink, moonlight; test both `OnLaunch` settings. Record app_ids; update ADR-004/012.

## E06-S07 overlay layer
```bash
ssh pitv 'XDG_RUNTIME_DIR=/run/user/$(id -u) python3 ~/pitv/overlay/pitv_overlay.py &'
ssh pitv 'pitvctl play <video>'    # then send: echo {"t":"toast","text":"Hello","level":"info","ms":3000} | socat - UNIX-CONNECT:$XDG_RUNTIME_DIR/pitv/overlay.sock
tools/tv-screenshot.sh              # toast visible above fullscreen mpv and Brave? idle: ps -o rss,pcpu -C python3
```
If layer-shell does not stack above fullscreen windows on labwc, implement the fallback in ADR-012 (notify-send via mako/swaync).

## E07-S02 CEC
```bash
ssh pitv 'cec-ctl --list-devices; for c in /sys/class/drm/*/status; do echo $c $(cat $c); done'
ssh pitv 'cec-ctl -d /dev/cec0 --playback -S'      # then: --user-control-pressed ... / --image-view-on / --standby
```
**owner**: confirm what the TV does for wake, standby, active source; record TV model and quirks.

## E12-S01 UxPlay
```bash
ssh pitv 'uxplay -n "Pi TV" -nh -fs 2>&1 | tee ~/uxplay-first-run.log'   # in the background; then **owner** mirrors an iPhone
ssh pitv 'wlrctl toplevel list | grep -i uxplay'    # app_id of the window
# try -hls for the YouTube app (FR-MIRROR-06); capture client connect/disconnect lines to update parse_uxplay_line
```
Copy the real log lines into `hub/tests/test_mirror_session.py` as parametrised cases.
