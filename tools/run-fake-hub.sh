#!/usr/bin/env bash
# Fake hub on the Mac/Linux for app development (E03-S05). Binds 0.0.0.0:8765, advertises _pitv._tcp,
# prints pairing codes in this terminal. Extra args go to pitv-hub (e.g. --port 8766).
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../hub"
export PITV_CONFIG_DIR=${PITV_CONFIG_DIR:-../tmp/fake-hub/config}
export PITV_STATE_DIR=${PITV_STATE_DIR:-../tmp/fake-hub/state}
export PITV_RUNTIME_DIR=${PITV_RUNTIME_DIR:-/tmp/pitv-fake-$(id -u)}
mkdir -p "${PITV_CONFIG_DIR}" "${PITV_STATE_DIR}"
exec uv run pitv-hub --fake "$@"
