#!/usr/bin/env bash
# iOS UI tests against the fake hub (E10-S09): starts the hub, pairs a throwaway device, runs the XCUITest target.
# Usage: tools/test-ui.sh ["iPhone 17 Pro"]
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
sim=${1:-iPhone 17 Pro}
port=${PORT:-18766}
work="$(mktemp -d /tmp/pitv-ui.XXXXXX)"
export PITV_CONFIG_DIR="${work}/config" PITV_STATE_DIR="${work}/state" PITV_RUNTIME_DIR="${work}/run"
mkdir -p "${PITV_CONFIG_DIR}" "${PITV_STATE_DIR}" "${PITV_RUNTIME_DIR}"
cleanup() {
  [ -n "${page_pid:-}" ] && kill "${page_pid}" 2>/dev/null || true
  [ -n "${hub_pid:-}" ] && kill "${hub_pid}" 2>/dev/null || true
  rm -rf "${work}"
}
trap cleanup EXIT

(cd "${root}/hub" && exec uv run pitv-hub --fake --port "${port}" --no-advertise >"${work}/hub.log" 2>&1) &
hub_pid=$!
for _ in $(seq 1 60); do curl -fsS "http://127.0.0.1:${port}/api/v1/info" >/dev/null 2>&1 && break; sleep 0.5; done

start=$(curl -fsS -X POST "http://127.0.0.1:${port}/api/v1/pair/start" -H 'content-type: application/json' -d '{"device_name":"UI test","platform":"ios"}')
pid=$(printf '%s' "${start}" | python3 -c 'import json,sys; print(json.load(sys.stdin)["pairing_id"])')
code=$(cd "${root}/hub" && uv run pitvctl pair | grep -Eo 'code [0-9]{6}' | grep -Eo '[0-9]{6}')
token=$(curl -fsS -X POST "http://127.0.0.1:${port}/api/v1/pair/confirm" -H 'content-type: application/json' -d "{\"pairing_id\":\"${pid}\",\"code\":\"${code}\"}" | python3 -c 'import json,sys; print(json.load(sys.stdin)["token"])')

cd "${root}/ios" && xcodegen generate >/dev/null
export TEST_RUNNER_PITV_UI_HOST="127.0.0.1:${port}" TEST_RUNNER_PITV_UI_TOKEN="${token}"
run_ui() {
  xcodebuild -project PiTV.xcodeproj -scheme PiTV -destination "platform=iOS Simulator,name=${sim}" \
    -derivedDataPath "${root}/tmp/ios-dd" CODE_SIGNING_ALLOWED=NO "-only-testing:$1" test 2>&1 | grep -E "error:|Test Case|\*\* TEST"
}
run_ui PiTVUITests

# E13-S11: a video in a web page, with the fake browser extension (it would get in the way of the tests above)
"${root}/hub/.venv/bin/python" "${root}/tools/fake-page-video.py" --series >"${work}/page.log" 2>&1 &
page_pid=$!
TEST_RUNNER_PITV_UI_PAGE=1 run_ui PiTVUITests/PageVideoUITests
kill "${page_pid}" 2>/dev/null || true

# E13-S12: the video of the YouTube app (the fake hub gives an opened app a window and a media session)
TEST_RUNNER_PITV_UI_APP=1 run_ui PiTVUITests/AppVideoUITests
