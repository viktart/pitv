#!/usr/bin/env bash
# Run `pitvctl doctor` on the Pi (E03-S03): tools/pi-doctor.sh [--json]
set -euo pipefail
exec ssh "${PITV_HOST:-pitv}" 'export PATH="$HOME/pitv/hub/.venv/bin:$PATH"; pitvctl doctor '"$*"
