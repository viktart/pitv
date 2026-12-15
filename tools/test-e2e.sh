#!/usr/bin/env bash
# Real-device end-to-end suite (E17): the real apps on the real phones against the real Pi, checked on the TV.
#   tools/test-e2e.sh                     both phones (iPhone via Xcode, Android via adb); report in tmp/e2e/<run>/
#   tools/test-e2e.sh --ios | --android   one platform
#   tools/test-e2e.sh --only test05_Volume --ios      one test (iOS method or Android method name)
#   tools/test-e2e.sh --pairing           also the real discovery + pairing test
#   tools/test-e2e.sh --guided            the owner's manual checks, with the Pi side checked automatically
# Safety rules: docs/epics/E17-real-device-e2e.md. Uses the hub venv's Python (cd hub && uv sync, once).
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
py="${root}/hub/.venv/bin/python"
[ -x "${py}" ] || { echo "needs the hub venv: cd hub && uv sync" >&2; exit 1; }
exec "${py}" "${root}/tools/e2e/run.py" "$@"
