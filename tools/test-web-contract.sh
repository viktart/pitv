#!/usr/bin/env bash
# Web client contract test (E15-S04): starts the fake hub and runs web/tests/contract.test.js against it.
# Pairs like a browser (cookie session, code from `pitvctl pair`), connects HubClient with the cookie and the page's
# Origin, sends `play` and expects `evt playback`. Needs Deno (brew install deno; the Pi has ~/.deno/bin/deno).
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
port=${PORT:-18766}

deno_bin=$(command -v deno || true)
[ -z "${deno_bin}" ] && [ -x "${HOME}/.deno/bin/deno" ] && deno_bin="${HOME}/.deno/bin/deno"
[ -n "${deno_bin}" ] || { echo "deno not found: brew install deno (or run this on the Pi)" >&2; exit 2; }

if [ -x "${root}/hub/.venv/bin/pitv-hub" ]; then
  hub=("${root}/hub/.venv/bin/pitv-hub")
  ctl="${root}/hub/.venv/bin/pitvctl"
else
  hub=(uv run pitv-hub)
  ctl="uv run pitvctl"
fi

work="$(mktemp -d /tmp/pitv-web-contract.XXXXXX)"
export PITV_CONFIG_DIR="${work}/config" PITV_STATE_DIR="${work}/state" PITV_RUNTIME_DIR="${work}/run"
mkdir -p "${PITV_CONFIG_DIR}" "${PITV_STATE_DIR}" "${PITV_RUNTIME_DIR}"
cleanup() { [ -n "${hub_pid:-}" ] && kill "${hub_pid}" 2>/dev/null || true; rm -rf "${work}"; }
trap cleanup EXIT

(cd "${root}/hub" && exec "${hub[@]}" --fake --port "${port}" --no-advertise >"${work}/hub.log" 2>&1) &
hub_pid=$!
for _ in $(seq 1 60); do
  curl -fsS "http://127.0.0.1:${port}/api/v1/info" >/dev/null 2>&1 && break
  sleep 0.5
done
curl -fsS "http://127.0.0.1:${port}/api/v1/info" >/dev/null || { echo "fake hub did not start; log:"; cat "${work}/hub.log"; exit 1; }

export PITV_CONTRACT_HOST="127.0.0.1:${port}"
export PITV_PAIRING_CMD="cd '${root}/hub' && ${ctl} pair"
(cd "${root}/web" && PATH="$(dirname "${deno_bin}"):${PATH}" deno task test:contract)
echo "web contract test: PASS"
