#!/usr/bin/env bash
# Update yt-dlp (daily) and Deno (weekly). Run by pitv-ytdlp-update.service and
# by `pitvctl ytdlp-update`. Logs old -> new versions. Exits 0 on success.
set -euo pipefail

export PATH="${HOME}/.local/bin:${HOME}/.deno/bin:${PATH}"

stamp_dir="${XDG_STATE_HOME:-${HOME}/.local/state}/pitv"
mkdir -p "${stamp_dir}"
deno_stamp="${stamp_dir}/deno-upgraded"

ytdlp_version() { yt-dlp --version 2>/dev/null || echo "none"; }

old=$(ytdlp_version)
# yt-dlp publishes nightlies to PyPI as pre-releases. The tool was installed with
# `--prerelease-package yt-dlp=allow` (pi/install.sh, step ytdlp); uv keeps that in
# the tool receipt, so upgrade follows nightlies for yt-dlp only.
uv tool upgrade yt-dlp
new=$(ytdlp_version)
echo "yt-dlp: ${old} -> ${new}"

# Deno: at most once every 7 days.
if command -v deno >/dev/null 2>&1; then
  if [ ! -e "${deno_stamp}" ] || [ -n "$(find "${deno_stamp}" -mtime +6 2>/dev/null)" ]; then
    old_deno=$(deno --version | head -1)
    deno upgrade --quiet || echo "deno upgrade failed (continuing)"
    touch "${deno_stamp}"
    echo "deno: ${old_deno} -> $(deno --version | head -1)"
  fi
fi
