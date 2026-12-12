#!/usr/bin/env bash
# Deploy the repo to the Pi (E03-S02).
#   tools/deploy.sh            quick: rsync + uv sync + restart hub + wait for /api/v1/info
#   tools/deploy.sh --full     rsync, then run pi/install.sh (asks for sudo interactively)
#   tools/deploy.sh --restart-only
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
HOST=${PITV_HOST:-pitv}
MODE=quick
case "${1:-}" in
  --full) MODE=full ;;
  --restart-only) MODE=restart ;;
  "") ;;
  *) echo "usage: $0 [--full|--restart-only]" >&2; exit 2 ;;
esac

wait_for_hub() {
  local _
  for _ in $(seq 1 30); do
    if ssh "${HOST}" 'curl -fsS --max-time 2 http://127.0.0.1:8765/api/v1/info' 2>/dev/null; then echo; return 0; fi
    sleep 0.5
  done
  echo "hub did not come back within 15 s; last log lines:" >&2
  ssh "${HOST}" 'journalctl --user-unit pitv-hub -o cat --no-pager -n 30' >&2 || true
  return 1
}

if [ "${MODE}" != restart ]; then
  rsync -az --delete \
    --exclude '.git/' --exclude 'ios/' --exclude 'android/' --exclude 'tmp/' \
    --exclude '.venv/' --exclude '__pycache__/' --exclude '.mypy_cache/' --exclude '.ruff_cache/' \
    --exclude '.pytest_cache/' --exclude '.DS_Store' --exclude 'build/' --exclude '.build/' \
    ./ "${HOST}:pitv/"
fi

if [ "${MODE}" = full ]; then
  # shellcheck disable=SC2088  # the tilde is meant to expand on the Pi
  ssh -t "${HOST}" '~/pitv/pi/install.sh'
fi

if [ "${MODE}" != restart ]; then
  ssh "${HOST}" 'cd ~/pitv/hub && export PATH="$HOME/.local/bin:$PATH" && uv sync --frozen --no-dev --extra linux'
fi
ssh "${HOST}" 'systemctl --user daemon-reload && systemctl --user restart pitv-hub'
wait_for_hub
