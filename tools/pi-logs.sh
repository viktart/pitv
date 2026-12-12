#!/usr/bin/env bash
# Hub logs from the Pi (E03-S03): tools/pi-logs.sh [-f] [--since 10m]
set -euo pipefail
FOLLOW=""; SINCE=""
while [ $# -gt 0 ]; do
  case "$1" in
    -f) FOLLOW="-f"; shift ;;
    --since) SINCE="--since -${2:?--since needs a value}"; shift 2 ;;
    *) echo "usage: $0 [-f] [--since 10m]" >&2; exit 2 ;;
  esac
done
# shellcheck disable=SC2086  # intentional word splitting of the optional flags
exec ssh "${PITV_HOST:-pitv}" "journalctl --user-unit pitv-hub -o cat --no-pager ${FOLLOW} ${SINCE}"
