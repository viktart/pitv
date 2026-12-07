#!/usr/bin/env bash
# Screenshot of what the TV shows (E03-S04). Prints the local PNG path.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
HOST=${PITV_HOST:-pitv}
mkdir -p tmp/screens
OUT="tmp/screens/$(date +%Y%m%d-%H%M%S).png"
# grim needs the session's Wayland socket; find it from the runtime dir.
ssh "${HOST}" 'export XDG_RUNTIME_DIR=/run/user/$(id -u); sock=$(ls "$XDG_RUNTIME_DIR"/wayland-* 2>/dev/null | grep -v lock | head -1); export WAYLAND_DISPLAY=$(basename "$sock"); grim -' >"${OUT}"
[ -s "${OUT}" ] || { echo "empty screenshot (is the desktop session running?)" >&2; rm -f "${OUT}"; exit 1; }
echo "${OUT}"
