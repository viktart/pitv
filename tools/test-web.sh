#!/usr/bin/env bash
# Every check for the web client (E15-S11), in the order they fail fastest:
#   1. Deno: type check, lint, format check, unit tests          (web/)
#   2. hub tests of what the hub serves and how it pairs a browser (hub/tests/test_web_*.py)
#   3. contract test: the web client's own HubClient against a fake hub (tools/test-web-contract.sh)
#   5. browser UI tests: Playwright with WebKit as an iPhone and Chromium as a Pixel, phone-sized screens and touch input,
#      against a fake hub (hub/tests/web_ui/; skipped with a note until `cd hub && uv sync --group web-e2e &&
#      .venv/bin/playwright install webkit chromium`)
#   (step 4 checks the browser extension of the Pi, pi/native-host/extension)
# Needs Deno for 1 and 3. `--pi` runs step 1 on the Pi (rsync, then `~/.deno/bin/deno`) and skips step 3, for a Mac without Deno.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
on_pi=0
[ "${1:-}" = "--pi" ] && on_pi=1

step() { printf '\n== %s\n' "$*"; }

if [ "${on_pi}" = 1 ]; then
  step "1. Deno checks and tests on the Pi"
  rsync -a --delete "${root}/web/" pitv:pitv/web/
  ssh pitv 'export PATH="$HOME/.deno/bin:$PATH"; cd ~/pitv/web && deno task check && deno task test'
else
  deno_bin=$(command -v deno || true)
  [ -z "${deno_bin}" ] && [ -x "${HOME}/.deno/bin/deno" ] && deno_bin="${HOME}/.deno/bin/deno"
  [ -n "${deno_bin}" ] || { echo "deno not found: brew install deno, or run tools/test-web.sh --pi" >&2; exit 2; }
  step "1. Deno checks and tests"
  (cd "${root}/web" && PATH="$(dirname "${deno_bin}"):${PATH}" && export PATH && deno task check && deno task test)
fi

if [ -x "${root}/hub/.venv/bin/python" ]; then py=("${root}/hub/.venv/bin/python"); else py=(uv run python); fi

step "2. Hub: static files, cookie sessions, glyphs, /send"
(cd "${root}/hub" && "${py[@]}" -m pytest tests/test_web_client.py tests/test_web_session.py -q)

if [ "${on_pi}" = 1 ]; then
  step "3. Contract test: skipped (--pi); it needs Deno next to the hub, run tools/test-web-contract.sh where Deno is"
else
  step "3. Contract test"
  "${root}/tools/test-web-contract.sh"
fi

ext="${root}/pi/native-host/extension"
step "4. Browser extension (E13-S11): checks and tests"
if [ "${on_pi}" = 1 ]; then
  echo "skipped (--pi): it needs Deno on this machine"
else
  (cd "${ext}" && env PATH="$(dirname "${deno_bin}"):${PATH}" "${deno_bin}" task check && env PATH="$(dirname "${deno_bin}"):${PATH}" "${deno_bin}" task test)
fi

step "5. Browser UI tests"
(cd "${root}/hub" && PITV_WEB_UI=1 "${py[@]}" -m pytest tests/web_ui -q -rs)

echo
echo "web client checks: PASS"
