#!/usr/bin/env bash
# Fake hub on the Mac/Linux for app development (E03-S05). Binds 0.0.0.0:8765, advertises _pitv._tcp,
# prints pairing codes in this terminal. Extra args go to pitv-hub (e.g. --port 8766).
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../hub"
export PITV_CONFIG_DIR=${PITV_CONFIG_DIR:-../tmp/fake-hub/config}
export PITV_STATE_DIR=${PITV_STATE_DIR:-../tmp/fake-hub/state}
export PITV_RUNTIME_DIR=${PITV_RUNTIME_DIR:-/tmp/pitv-fake-$(id -u)}
mkdir -p "${PITV_CONFIG_DIR}" "${PITV_STATE_DIR}"
# Web client (E15): same port as the API. Print where to open it before the hub takes over the terminal.
port=8765
args=("$@")
for i in "${!args[@]}"; do [ "${args[$i]}" = "--port" ] && port="${args[$((i + 1))]:-8765}"; done
lan_ip=$( (ipconfig getifaddr en0 || hostname -I | cut -d' ' -f1) 2>/dev/null || true)
echo "Web client: http://localhost:${port}/${lan_ip:+   (phone on this Wi-Fi: http://${lan_ip}:${port}/)}"
exec uv run pitv-hub --fake "$@"
