#!/bin/bash
# E04-S01 baseline: tools/perf/mpv-baseline.sh <avc1|vp9|av01> [mpv options]   (run ON the Pi; plays 25 s on the TV, prints drops + idle CPU)
export PATH=$HOME/.local/bin:$HOME/.deno/bin:$PATH XDG_RUNTIME_DIR=/run/user/$(id -u) WAYLAND_DISPLAY=wayland-0
c=$1; shift
case $c in avc1) f='bestvideo[height<=1080][fps>=50][vcodec^=avc1]+bestaudio';; vp9) f='bestvideo[height<=1080][fps>=50][vcodec^=vp09]+bestaudio';; av01) f='bestvideo[height<=1080][fps>=50][vcodec^=av01]+bestaudio';; esac
(sleep 14; top -bn2 -d3 | awk '/^%Cpu/{l=$0} END{split(l,a," "); print "cpu_idle%:",a[8]}') > /tmp/e04c.top &
timeout 90 mpv --fs --length=25 --ytdl-format="$f" --msg-level=all=no,statusline=status --term-status-msg='D drops=${frame-drop-count} dec=${decoder-frame-drop-count} vo=${current-vo} ${video-format}' "$@" "ytdl://aqz-KE-bpKQ" 2>&1 | tr '\r' '\n' | grep '^D ' | tail -1 | sed "s/^D/$c/"
wait; cat /tmp/e04c.top
