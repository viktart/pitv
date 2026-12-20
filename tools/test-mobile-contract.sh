#!/usr/bin/env bash
# Contract smoke test (E09-S04): starts the fake hub on the Mac and runs the iOS client test against it.
# Pairs with the code from `pitvctl pair`, connects, sends `play` and expects `evt playback`; then (E13-S10) checks the
# YouTube choices and `mode: app`.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
port=${PORT:-18765}
work="$(mktemp -d /tmp/pitv-contract.XXXXXX)"
export PITV_CONFIG_DIR="${work}/config" PITV_STATE_DIR="${work}/state" PITV_RUNTIME_DIR="${work}/run"
mkdir -p "${PITV_CONFIG_DIR}" "${PITV_STATE_DIR}" "${PITV_RUNTIME_DIR}"
cleanup() { [ -n "${hub_pid:-}" ] && kill "${hub_pid}" 2>/dev/null || true; rm -rf "${work}"; }
trap cleanup EXIT

(cd "${root}/hub" && exec uv run pitv-hub --fake --port "${port}" --no-advertise >"${work}/hub.log" 2>&1) &
hub_pid=$!
for _ in $(seq 1 60); do
  curl -fsS "http://127.0.0.1:${port}/api/v1/info" >/dev/null 2>&1 && break
  sleep 0.5
done
curl -fsS "http://127.0.0.1:${port}/api/v1/info" >/dev/null || { echo "fake hub did not start; log:"; cat "${work}/hub.log"; exit 1; }

export PITV_CONTRACT_HOST="127.0.0.1:${port}"
export PITV_PAIRING_CMD="cd '${root}/hub' && PITV_RUNTIME_DIR='${PITV_RUNTIME_DIR}' uv run pitvctl pair"
(cd "${root}/ios/PiTVKit" && swift test --no-parallel --filter 'pairConnectPlayAndReceivePlaybackEvent|youtubeLinksOfferTheAppFirstAndOpenInIt')
echo "contract test: PASS"
