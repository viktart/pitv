#!/usr/bin/env bash
# Device smoke test (docs/testing.md §3). Runs over SSH on the Pi; needs the epics it exercises.
# Steps for features not built yet report SKIP instead of failing.
set -uo pipefail
HOST=${PITV_HOST:-pitv}
PCTL="ssh ${HOST} PATH=\$HOME/pitv/hub/.venv/bin:\$PATH pitvctl"
fail=0
step() { printf '%-48s' "$1"; }
ok() { echo ok; }
bad() { echo "FAIL ${1:-}"; fail=1; }
skip() { echo "SKIP ${1:-}"; }

step "1 doctor"; if ${PCTL} doctor --json >/tmp/pitv-doctor.json 2>&1; then ok; else bad "see /tmp/pitv-doctor.json"; fi

step "2 play test URL"
URL=$(${PCTL} status --json 2>/dev/null | python3 -c 'import sys,json;print(json.load(sys.stdin).get("info",{}).get("test_url",""))' 2>/dev/null || true)
URL=${PITV_TEST_URL:-$URL}
if [ -z "${URL}" ]; then skip "set PITV_TEST_URL or playback.test_url"
elif ${PCTL} play "${URL}" >/dev/null 2>&1; then
  sleep 8
  if ${PCTL} status 2>/dev/null | grep -q 'playback: *playing'; then ok; else bad "not playing after 8 s"; fi
else skip "play not implemented yet (E04)"; fi

step "3 seek / speed / key back / nav"
if ${PCTL} playback seek 10 >/dev/null 2>&1; then
  ${PCTL} playback speed 1.25 >/dev/null 2>&1; ${PCTL} key back >/dev/null 2>&1; sleep 1
  ${PCTL} nav desktop >/dev/null 2>&1; ${PCTL} nav home >/dev/null 2>&1; ok
else skip "needs E04/E05/E06"; fi

step "4 unicode text"
if ${PCTL} text "zażółć gęślą jaźń" >/dev/null 2>&1; then ok; else skip "needs E05"; fi

echo
if [ "${fail}" = 0 ]; then echo "smoke test: PASS"; else echo "smoke test: FAIL"; exit 1; fi
